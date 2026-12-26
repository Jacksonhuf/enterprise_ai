"""Independent, revocable Windows development grants for LOCAL-02 read paths."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta
import json
import subprocess
from uuid import uuid4

from . import local_02_mapping as ap3
from .initialize import ROOT, load
from .local_02_accounts import CONFIG, STORE, WINDOWS, protected_store
from .local_02_activation import (
    ASSET, DIGEST, MEMBER, LocalActivation, fingerprint, now, persist, read_record, sealed_bytes,
)
from .local_02_dev import DevelopmentAuthority, verify_connection
from .local_02_foundation import dry_run
from .validation.checks import require


DAILY = STORE / "05f-daily.dpapi"
DURATION = timedelta(days=30)
READ = frozenset(("b1.read", "b1.list_versions", "a1.read", "a123.read", "a6.read", "a6.history",
                  "a4.context.summary", "a4.context.standard", "c1.read", "c1.structure.read",
                  "a5.read", "a5.validate", "a5.derive", "c2.read", "c2.query", "c2.range", "c2.audit"))
SHORT = frozenset(("c2.prepare", "c2.validate", "c2.provision", "c2.activate", "c1.register",
                   "a5.create", "a5.publish"))


@contextmanager
def serialized():
    import msvcrt

    with (STORE / "r2-serial.lock").open("a+b") as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        yield


def confirm(title, text):
    import ctypes

    user = subprocess.run([WINDOWS / "whoami.exe"], check=True, text=True, capture_output=True).stdout.strip()
    message = f"Windows {user} · dev-only.t04.foundation-runner\n\n{text}"
    require(ctypes.windll.user32.MessageBoxW(None, message, "T04-05F · " + title,
                                            0x40000 | 0x10000 | 0x100 | 0x24) == 6, "Declined")


def enrollment(directory=STORE):
    sid = protected_store(directory)
    config = json.loads((directory / CONFIG.name).read_text(encoding="utf8"))
    require(config["sid"] == sid and fingerprint(config["uuid"]).startswith("6b9d0cbbf615")
            and not (directory / "revoked").exists(), "Untrusted or revoked enrollment")
    return sid, config


def scope(auth, config):
    return dict(user=fingerprint(auth.user.subject), app=fingerprint(auth.app.subject),
                instance=fingerprint(config["uuid"]), asset=ASSET, package=DIGEST, member=MEMBER,
                release=f"a5.release.{ap3.TARGET}.1", candidate=ap3.CANDIDATE, facts=ap3.FACTS,
                resource=ap3.RESOURCE.model_dump(), native=ap3.NATIVE, operations=["LIST", "COUNT"],
                ranges=["N1/N2/N3/S1/S2", "N1/N2"], actions=sorted(READ), deployment="private-loopback")


def issue():
    sid, config = enrollment()
    auth = DevelopmentAuthority(sid, now() + timedelta(minutes=5), lambda: False)
    grant = scope(auth, config)
    previous = read_record(DAILY) if DAILY.exists() else None
    if previous:
        require(previous["scope"] == grant and (now() >= datetime.fromisoformat(previous["expires"])
                or revoked_path(previous).exists()), "Existing grant still valid or different")
    confirm("独立签发 30 天日常开发查询授权",
            f"本机 MySQL 127.0.0.1:3306 · 实例 {grant['instance'][:12]}\n"
            f"B1 1.2.0 · A1 {ASSET}\nA5 {ap3.TARGET} 修订 1、代 1\n"
            f"C1 {ap3.RESOURCE.resource_id}@1 · 本机专用回环 Ontop\n"
            "只允许上游依赖读取、已批准部署的运行复验、LIST/COUNT、失效处理及本机审计。\n"
            "范围 SHIFT-WC-N1/N2/N3/S1/S2 及 N1/N2。图读另行确认。\n"
            "不授予管理员、审核、发布、激活、创建配置、图写或临时写权限。\n"
            "从点击“是”实际签发起 30 天，到期不自动延长，受上游证明约束。"
            "可随时运行 local_02_daily revoke 撤销本期授权。")
    issued = now()
    require(not (STORE / "revoked").exists(), "Enrollment revoked")
    record = dict(scope=grant, id=uuid4().hex, issued=issued.isoformat(), expires=(issued + DURATION).isoformat())
    if previous:
        DAILY.rename(STORE / ("05f-expired-" + previous["id"] + ".dpapi"))
    persist(DAILY, record)
    require(read_record(DAILY) == record, "Grant readback failed")
    print("issued UTC", record["issued"], record["expires"], record["id"][:10])


def revoked_path(record):
    return STORE / ("05f-" + record["id"] + ".revoked")


class DailyAuthority(DevelopmentAuthority):
    def __init__(self, sid, config):
        seal = sealed_bytes(DAILY)
        record = read_record(DAILY)
        issued, expiry = (datetime.fromisoformat(record[key]) for key in ("issued", "expires"))
        revoked = revoked_path(record)
        super().__init__(sid, expiry, lambda: (STORE / "revoked").exists() or revoked.exists()
                         or not DAILY.is_file() or sealed_bytes(DAILY) != seal or now() < issued)
        require(expiry == issued + DURATION and record["scope"] == scope(self, config)
                and self.authenticate(self.evidence) is not None, "Invalid development grant")
        self.grant_id = record["id"]
        self.extra = frozenset()
        self.deadline = None
        self.graph = None

    def grant(self, principal, request):
        if request.action in ("c1.register", "a5.create", "a5.publish") and (not self.graph or not self.graph()):
            return None
        if request.action not in READ:
            if request.action in ("c1.graph.read", "c1.graph.inspect"):
                if self.graph is None or not self.graph():
                    return None
            elif request.action not in self.extra or now() >= self.deadline:
                return None
        return super().grant(principal, request)

    @contextmanager
    def temporary(self, actions, deadline):
        require(set(actions) <= SHORT and not self.extra and now() < deadline <= now() + timedelta(minutes=30),
                "Unapproved short grant")
        self.extra, self.deadline = frozenset(actions), min(self.expiry, deadline)
        try:
            yield
        finally:
            for policy in self.policy.values():
                for key in tuple(policy):
                    if key[0] in self.extra:
                        policy.pop(key)
            self.extra, self.deadline = frozenset(), None


def setup(*, include_shift=True):
    sid, config = enrollment()
    auth = DailyAuthority(sid, config)
    scope_record = load("validation/LOCAL-01_SCOPE.json")
    if include_shift:
        member = dry_run(scope_record)[0]["b1"]["member"]
    else:
        # Do not regenerate offline business scenarios during a RESULT invocation.
        from .initialize import MEMBER as member, digest

        require(digest((ROOT / "package/manifest.json").read_bytes()) == scope_record["release_manifest_sha256"],
                "Release manifest changed")
        manifest = load("package/manifest.json")
        for name in ("ontology/" + member, "metadata/02-reused-migrations.sql"):
            require(digest((ROOT / "package" / name).read_bytes()) == manifest["files"][name], "Release file changed")
    active = LocalActivation(config, auth, member)
    ddl = (ROOT / "package/metadata/02-reused-migrations.sql").read_text(encoding="utf8")
    for domain in ("a123", "b1", "a6", "c1", "facts_ro"):
        verify_connection(active.read, domain, ddl)
    ap3.check_upstream(active)
    db = ap3.MappingConnections(ap3.credentials(active.instance), readonly=True)
    verify_connection(db, "a5", ddl)
    return active, db, ap3.check_facts(active.read) if include_shift else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("issue", "revoke", "status"))
    parser.add_argument("--confirm-local-development", required=True, action="store_true")
    mode = parser.parse_args().mode
    if mode == "revoke":
        enrollment()
        revoked_path(read_record(DAILY)).touch(exist_ok=True)
        print("Daily grant revoked")
        return
    with serialized():
        if mode == "issue":
            issue()
        auth = setup()[0].authority
        print("daily", auth.grant_id[:10], auth.expiry.isoformat())


if __name__ == "__main__":
    main()
