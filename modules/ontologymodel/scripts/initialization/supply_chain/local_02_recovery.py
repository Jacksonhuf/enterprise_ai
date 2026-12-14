"""AP-04 recovery under a separate development grant. Only recover may prepare or switch."""

import argparse
from datetime import datetime, timedelta
import subprocess
import sys
from time import monotonic, sleep
from uuid import uuid4

from . import local_02_daily as daily, local_02_ontop as host, local_02_runtime as rt
from .local_02_accounts import STORE
from .local_02_activation import check_serial, now, persist, read_record
from .validation.checks import require


def revision(base, number):
    ref = base.ref.model_copy(update={"revision": number})
    return base.model_copy(update={"ref": ref})


def previous(config):
    return revision(config, config.ref.revision - 1).ref if config.ref.revision > 1 else None


def current(deps, db, base):
    auth, evidence = deps.mapping.authority, deps.mapping.evidence
    rt.allow(auth, "read", "audit", "query")
    service = rt.runtime(deps, db, None, None)
    pointer = service.get_runtime_pointer(evidence, rt.KEY)
    ref = pointer.current
    require(ref and ref.digest == base.ref.digest and pointer.last_revision in (ref.revision, ref.revision + 1),
            "Unrecognized current or additional history")
    config = revision(base, ref.revision)
    # Read the C2-owned snapshot even when the deployment is offline. Never use it as a query grant.
    with rt.MySQLRuntimeRepository(lambda: db("c2")).transaction(rt.KEY, readonly=True) as slot:
        stored, status = slot.get(ref.revision)
        require(slot.current == ref.revision and slot.last == pointer.last_revision and stored == config
                and status.ref == ref and status.status == "ACTIVE" and status.dependencies == config.dependencies
                and status.obda_digest == config.obda_digest and status.ontology_digest == config.ontology_digest,
                "C2 slot changed")
    ports = rt.LocalPorts(deps, config)
    ports.previous = previous(config)
    rt.bind_scope(ports, status)
    rt.check_audit(ports, status)
    host.bundle(config)
    row = read_record(host.artifact(host.SESSION, config))
    proof = read_record(host.artifact(host.PROOF, config))
    require(row["config"] == proof["config"] == ref.model_dump() and proof["session"] == row["session"]
            and row["properties"] == rt.fingerprint(host.SETTINGS)
            and status.binding.instance_ref == "local.ontop." + row["session"]
            and status.binding.scope_proof_ref == "local.sql." + rt.digest(proof), "Previous deployment drift")
    print("readback", ref.revision, pointer.last_revision, ref.digest, status.binding.instance_ref, flush=True)
    return service, pointer, config, row


def ticket_scope(auth, old, config):
    return dict(daily=auth.grant_id, before=old.model_dump(), next=config.ref.model_dump(),
                obda=config.obda_digest, ontology=config.ontology_digest)


def supervise(ticket):
    require(len(ticket) == 32 and all(c in "0123456789abcdef" for c in ticket), "Invalid ticket")
    record = read_record(STORE / ("05f-start-" + ticket + ".dpapi"))
    deps, base = rt.upstream(daily.setup)
    active = deps.mapping.activation
    db = rt.connect_runtime(active.instance)
    service, pointer, old, _ = current(deps, db, base)
    config = revision(base, pointer.last_revision)
    require(config.ref.revision == old.ref.revision + 1 and record["scope"] == ticket_scope(
        active.authority, old.ref, config), "Different handover")
    with active.authority.temporary(("c2.provision",), datetime.fromisoformat(record["deadline"])):
        rt.allow(active.authority, "provision")
        exported = service.export_candidate(active.evidence, config.ref)
        require(exported == config, "Export changed")
    host.serve(exported, active)


def running(row):
    return host.listener(row["pid"], row["port"])


def recover(deps, db, base, service, pointer, old, row, *, ticket=None):
    auth, evidence = deps.mapping.authority, deps.mapping.evidence
    active = deps.mapping.activation
    config = revision(base, old.ref.revision + 1)
    session = host.artifact(host.SESSION, config)
    check_serial(active.instance)
    host.check_components()
    live = running(row)
    if live:
        deployment = host.LocalDeployment(old)
        host.adapter(deployment, rt.LIMITS).check(old, deps.observe(evidence, rt.KEY).connection,
                                                deployment.resolve(old, deps.observe(evidence, rt.KEY).connection).binding)
    text = (
        f"本机 MySQL 实例 {rt.fingerprint(active.instance)[:12]} · A1 {rt.ASSET}\n"
        f"{rt.ap3.TARGET} · A5 代 1 · C2 当前 {old.ref.revision} → {config.ref.revision}\n"
        f"相同配置 SHA-256 {base.ref.digest}\n"
        f"旧部署 {row['session']} · {'在线' if live else '已离线'}\n"
        "请确认目前无其他使用者和写者。批准 30 分钟内仅为上述修订准备或复用候选、临时授予配置 INSERT 和"
        " last_revision 更新、回收临时权限、停止旧专用进程并恢复独立实例、验证新绑定。\n"
        "原工件及历史保留。停机后如恢复失败将拒绝查询，须按实际指针重新核验，不能切回无效端点。"
        "切换激活另行确认，B1/A5 均不重发。")
    if ticket is None:
        daily.confirm("恢复准备与停机 · 独立短时授权", text)
        deadline = min(now() + timedelta(minutes=30), auth.expiry)
        ticket = uuid4().hex
        persist(STORE / ("05f-start-" + ticket + ".dpapi"),
                dict(scope=ticket_scope(auth, old.ref, config), issued=now().isoformat(), deadline=deadline.isoformat()))
    else:
        require(len(ticket) == 32 and all(c in "0123456789abcdef" for c in ticket), "Invalid ticket")
        record = read_record(STORE / ("05f-start-" + ticket + ".dpapi"))
        deadline = datetime.fromisoformat(record["deadline"])
        issued = datetime.fromisoformat(record["issued"])
        require(record["scope"] == ticket_scope(auth, old.ref, config)
                and issued <= now() < deadline <= issued + timedelta(minutes=30), "Wrong recovery scope or window")
    with auth.temporary(("c2.prepare", "c2.provision", "c2.validate", "c2.activate"), deadline):
        check_serial(active.instance)
        rt.allow(auth, "provision")
        if pointer.last_revision == old.ref.revision:
            require(not session.exists(), "Unmatched session")
            with db.preparation():
                check_serial(active.instance)
                require(service.get_runtime_pointer(evidence, rt.KEY) == pointer, "Pointer changed")
                rt.allow(auth, "prepare")
                created = service.prepare_runtime_config(evidence, rt.KEY)
                require(created.ref == config.ref and created.status == "PREPARED", "Inspect uncertain preparation")
        db.check()
        status = rt.inspect_slot(service, evidence, config, old.ref)
        require(service.export_candidate(evidence, status.ref) == config, "Bundle changed")
        host.bundle(config)
        if live:
            require(running(row) and not host.artifact(host.STOP, old).exists(), "Old process changed")
            host.artifact(host.STOP, old).touch(exist_ok=False)
            until = monotonic() + 25
            while running(row) and monotonic() < until:
                sleep(.5)
            require(not running(row), "Old endpoint still live")
            print("normal stop", row["pid"], flush=True)
        if not session.exists():
            require(status.status in ("PREPARED", "FAILED"), "Binding missing for validated revision")
            child = subprocess.Popen([sys.executable, "-B", "-m", "scripts.initialization.supply_chain.local_02_recovery",
                                      "supervise", "--ticket", ticket, "--confirm-local-development"],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
            until = monotonic() + 110
            while not session.exists() and monotonic() < until:
                require(child.poll() is None, "Supervisor failed")
                sleep(.5)
        new = host.session_for(config)
        require(new["session"] != row["session"], "Deployment was not replaced")
        print("new deployment", new["pid"], new["session"], flush=True)
        if status.status != "VALIDATED":
            rt.control("validate", deps, db, config, old.ref)
        rt.control("activate", deps, db, config, old.ref)
    db.check()


def read_current(mode):
    with daily.serialized():
        deps, base = rt.upstream(daily.setup)
        db = rt.connect_runtime(deps.mapping.activation.instance)
        _, _, config, row = current(deps, db, base)
        live = running(row) and not host.artifact(host.STOP, config).exists()
        print("deployment listener", "BOUND" if live else "OFFLINE_OR_STOPPING", flush=True)
        if mode == "verify":
            require(live, "Inspect offline deployment before recovery")
            rt.control("verify", deps, db, config, previous(config))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("inspect", "verify", "recover", "supervise"))
    parser.add_argument("--ticket")
    parser.add_argument("--confirm-local-development", required=True, action="store_true")
    args = parser.parse_args()
    if args.mode == "supervise":
        supervise(args.ticket)
        return
    if args.mode in ("inspect", "verify"):
        read_current(args.mode)
        return
    with daily.serialized():
        deps, base = rt.upstream(daily.setup)
        db = rt.connect_runtime(deps.mapping.activation.instance)
        state = current(deps, db, base)
        recover(deps, db, base, *state, ticket=args.ticket)


if __name__ == "__main__":
    main()
