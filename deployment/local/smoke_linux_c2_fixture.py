"""Run the synthetic BE-10 cases on disposable Linux MySQL and loopback Ontop."""

import argparse
from contextlib import ExitStack
from dataclasses import replace
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep, time

import httpx

from cognitive_platform.domains.c_resources.c2_model import digest
from cognitive_platform.domains.c_resources.c2_obda import compile_config
from scripts.poc.be10 import run as poc

READER = "ecp_be10_ontop_ro"  # Same identity reference as poc.probe's binding.

def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(12)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(5)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def check(condition, name):
    if not condition:
        raise RuntimeError(name)


def wait(process, probe, stage):
    for _ in range(100):
        check(process.poll() is None, stage + " exited")
        if probe():
            return
        sleep(.25)
    raise RuntimeError(stage + " did not become ready")


def check_mcp_query(endpoint, db_port, expected, *, d3_check=False):
    """Use actual provider and HTTP adapter; identity and metadata are fixtures."""
    from types import SimpleNamespace

    from fastapi import FastAPI
    import uvicorn

    from backend.tests.fixtures.int02_provider import OfflineScene
    from cognitive_platform.c2_http import mount_c2_http

    root = Path(__file__).resolve().parents[2] / "business-mcp"
    sys.path[:0] = [str(root), str(root / "tools")]
    from business_mcp.mcp_broker import Broker, serve
    from smoke_shared_demo import envelopes

    scene = OfflineScene(live_ontop=endpoint, mysql_port=db_port)
    providers = scene.build()
    token, delegation, client = (secrets.token_urlsafe(32) for _ in range(3))

    def evidence(request):
        if (request.headers.get("Authorization") == "Bearer " + token
                and request.headers.get("X-Delegation-Token") == delegation
                and request.headers.get("X-Invocation-Purpose", "application_turn") == "application_turn"):
            return scene.security.first
        return None

    app = FastAPI()
    mount_c2_http(app, providers, SimpleNamespace(a4_evidence=evidence))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="critical", access_log=False))
        worker = Thread(target=server.run, kwargs={"sockets": [sock]})
        worker.start()
        try:
            for _ in range(40):
                if server.started:
                    break
                sleep(.05)
            check(server.started, "Fixture C2 HTTP startup failed")
            broker = Broker(dict(de_url=url, abc_url=url, service_token=token, client_token=client,
                                 expires_at=int(time()) + 60, delegations={"application_turn": delegation},
                                 tools=["query_relational_facts"]))
            with serve(broker, 0) as http:
                thread = Thread(target=http.serve_forever, kwargs={"poll_interval": .025})
                thread.start()
                try:
                    env = {**os.environ, "COGNARA_MCP_CLIENT_TOKEN": client, "COGNARA_MCP_CLIENT_TOKEN_FILE": "",
                           "COGNARA_MCP_BROKER_URL": f"http://127.0.0.1:{http.server_port}"}
                    with subprocess.Popen([sys.executable, "-m", "business_mcp.mcp_server"], cwd=root, env=env,
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
                        try:
                            call = envelopes(proc)
                            query = {"object_item": "order", "field_item": "flag", "operation": "LIST",
                                     "subject": poc.S1}
                            ref = scene.status.ref.model_dump(mode="json")
                            result = call("query_relational_facts", {"config": ref, "query": query})
                            meta = result["meta"]
                            check(result["rows"] == [{"subject": poc.S1, "value": expected}]
                                  and meta["has_more"] is False and meta["config"] == ref
                                  and meta["mapping_revision"] == scene.status.dependencies.mapping_revision
                                  and re.fullmatch(r"mcp_[0-9a-f]{32}", meta["call_id"])
                                  and re.fullmatch(r"[0-9a-f]{64}", meta["generated"]["submitted_sparql_digest"]),
                                  "MCP fact or same-query receipt mismatch")
                            call("query_relational_facts", {"config": ref, "query": {**query, "subject": poc.S3}},
                                 error_code="SCOPE_DENIED")
                            event = scene.audit.record.call_args.args[1]
                            check(event.kind == "QUERY_REJECTED" and event.call_id != meta["call_id"],
                                  "Missing rejection audit")
                            if d3_check:
                                check_d3_query(url, token, delegation, ref, query, expected)
                        finally:
                            proc.stdin.close()
                finally:
                    http.shutdown()
                    thread.join(5)
        finally:
            server.should_exit = True
            worker.join(6)
    print("PASS: MCP stdio → broker → real C2 provider → Ontop → MySQL, SQL match, C2 receipt and audited scope denial. Synthetic only.")


def check_d3_query(url, token, delegation, ref, query, expected):
    """A separate direct D execution uses this live C2 server and a fresh evidence store."""
    from types import SimpleNamespace
    from unittest.mock import patch

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ontoexec"))
    from app import asset_resolver, d, resolver, store
    from app.fg_context import authorization

    asset = ref["key"]["asset_id"]
    context = SimpleNamespace(context=lambda *_: ({"asset": {"kind": "B1_MODEL"},
            "execution_readiness": "READY", "execution": {"config_ref": ref}}, "v1"))
    auth = SimpleNamespace(headers={"Authorization": "Bearer " + token, "X-Delegation-Token": delegation,
                                     "X-Request-ID": "fixture-d3-request"})
    with TemporaryDirectory(prefix="c2-d3-fixture-") as folder, ExitStack() as stack:
        stack.enter_context(patch.object(store, "PLATFORM_DB", Path(folder) / "platform.db"))
        stack.enter_context(patch.object(d.d3, "audit", lambda *_: None))
        stack.enter_context(patch.object(asset_resolver, "configured", lambda: context))
        stack.enter_context(patch.object(resolver, "g1", lambda: SimpleNamespace(decide=lambda *_: {"decision": "ALLOW"})))
        stack.enter_context(patch.dict(os.environ, {"DE_C2_MODE": "http", "DE_C2_URL": url,
                                                  "DE_FG_DOWNSTREAM": "integrated", "DE_MODULE_TRACE": "0"}))
        store.init()
        handle = authorization.set(auth)
        try:
            task_id = "fixture_d3_" + secrets.token_hex(8)
            result, status = d.handle({"task_id": task_id, "capability_type": "RELATIONAL_SEMANTIC_QUERY",
                                      "target": {"asset_id": asset}, "payload": {"query_ir": {"query": query}},
                                      "principal_context": {"user_id": "fixture", "application_id": "fixture"},
                                      "correlation_context": {"request_id": "fixture-d3"},
                                      "execution_options": {"limit": 1}})
        finally:
            authorization.reset(handle)
        if status != 200 or result.get("status") != "SUCCESS":
            error = result.get("error") or {}
            raise RuntimeError(f"Direct D/C2 execution failed: {status} {error.get('code')} {error.get('stage')}")
        data = result["data"]
        evidence = store.get_evidence_by_execution(result["execution_id"])
        check(data["rows"] == [{"subject": poc.S1, "value": expected}]
              and data["c2"]["config"] == ref and data["c2"]["call_id"] == task_id + "-d2-1"
              and evidence["execution_id"] == result["execution_id"] and evidence["c2"] == data["c2"]
              and evidence["result_digest"] == d.d3._digest(data)
              and evidence["upstream"]["source"] == "GOVERNED_C2", "Direct D/C2 and D3 evidence did not reconcile")
        print("PASS: one direct D execution → live C2/Ontop/MySQL → matching D3 digest and receipt. Synthetic only.")


def check_replenishment(observation, config, binding, adapter, limits, context, expected, *, mcp=False, live_fg=None):
    from datetime import UTC, datetime, timedelta
    from decimal import Decimal
    from types import SimpleNamespace
    from unittest.mock import patch

    from fastapi import FastAPI
    import uvicorn

    from backend.tests.unit.test_be10_c2_runtime import Repository
    from cognitive_platform.c2_http import mount_c2_http
    from cognitive_platform.domains.a_assets.a123_model import (
        Actor, Asset, AssetKind, Metadata, ProfessionalRef, ProfessionalSnapshot, Responsibility, SubjectRef,
    )
    from cognitive_platform.domains.a_assets.a4_model import ContextLevel, ExecutionCandidate, ExecutionConfigRef
    from cognitive_platform.domains.a_assets.a4_service import A4Service
    from cognitive_platform.domains.a_assets.a6_model import (
        AssetVersion, ConsumerDependency, LifecycleEvent, LifecycleStatus, ProfessionalVersion,
    )
    from cognitive_platform.domains.b_cognition.b1_model import Model
    from cognitive_platform.domains.c_resources.c2_model import ActivationConfirmation, AuditReceipt, C2Error, Scope
    from cognitive_platform.domains.c_resources.c2_service import C2Service
    from cognitive_platform.domains.g_governance.access_control import AccessControl, Grant
    from scripts.poc.abc_val import replenishment_chain_fixture as trial

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ontoexec"))
    from app import config as de_config, d3, e, fg_idempotency, fg_support, resolver, store
    from app.fg_context import authorization
    from app.fg_json_store import loads_json

    identity = object()
    identities = SimpleNamespace(authenticate=lambda evidence: context if evidence is identity else None)
    policy = SimpleNamespace(grant=lambda principal, request: Grant(principal, request.action, request.resource, request.scope))
    subjects_for = {(q.object_item, q.field_item, q.operation): (subjects, objects)
                    for q, subjects, objects in trial.query_fixture()}
    resolved = []

    def scope(evidence, current, request):
        q = request.query
        key = (q.object_item, q.field_item, q.operation)
        if evidence is not identity or current != context or key not in subjects_for:
            return None
        subjects, objects = subjects_for[key]
        resolved.append((request.call_id, q.field_item))
        return Scope(request, context, "fixture.scope", datetime.now(UTC) + timedelta(seconds=60), subjects, objects)

    repo = Repository(config.ref.key)
    confirmation = object()
    events = []

    def confirm(evidence, ref, current, proof):
        if evidence is identity and proof is confirmation and ref == config.ref and current is None:
            return ActivationConfirmation(config=ref, expected_current=current, actor_ref="fixture-operator",
                                          confirmation_ref="fixture-confirmation")
        return None

    def audit(_, event):
        events.append(event)
        return AuditReceipt(ref=f"fixture-audit-{len(events)}", event=event)

    c2 = C2Service(repo, dependencies=SimpleNamespace(observe=lambda *_: observation), ontop=adapter,
                   access=AccessControl(identities, policy), identities=identities,
                   confirmations=SimpleNamespace(verify=confirm), scopes=SimpleNamespace(resolve=scope),
                   limits=limits, audit=SimpleNamespace(record=audit))
    prepared = c2.prepare_runtime_config(identity, config.ref.key)
    check(prepared.status == "PREPARED" and prepared.ref == config.ref, "Prepared C2 configuration mismatch")
    try:
        c2.activate_runtime_config(identity, config.ref, expected_current=None, confirmation=confirmation)
    except C2Error as exc:
        check(exc.code == "CONFIG_NOT_VALIDATED", "Unexpected early C2 activation failure")
    else:
        raise RuntimeError("Unvalidated C2 configuration was activated")
    validated = c2.validate_runtime_config(identity, config.ref)
    check(validated.status == "VALIDATED" and validated.binding == binding, "C2 validation did not bind Ontop")
    active = c2.activate_runtime_config(identity, config.ref, expected_current=None, confirmation=confirmation)
    check(active.status == "ACTIVE" and active.binding == binding and active.activation_event_ref
          and any(event.kind == "ACTIVATION_AUTHORIZED" for event in events), "C2 activation proof missing")
    print("PASS: C2Service prepared, rejected early activation, validated live Ontop and activated with audit")
    token, delegation = (secrets.token_urlsafe(32) for _ in range(2))
    if live_fg:
        token, delegation = live_fg["token"], live_fg["delegation"]
    headers = {"Authorization": "Bearer " + token, "X-Delegation-Token": delegation}
    app = FastAPI()
    from fastapi import HTTPException, Request

    a4_reads = []
    a4_ready = True
    dep = config.dependencies
    model = Model(dep.model_domain, dep.model_id)
    professional = ProfessionalRef(AssetKind.B1_MODEL, model.model, model.domain)
    version = AssetVersion(config.ref.key.asset_id, dep.lifecycle_revision,
                           ProfessionalVersion(professional, dep.model_version), dep.model_digest,
                           dep.review_revision, dep.review_ref)
    now, actor = datetime.now(UTC), Actor("fixture")
    asset = Asset(version.asset_id, ProfessionalSnapshot(professional, "Synthetic replenishment", "SEMANTIC_MODEL"),
                  now, now, actor, Metadata("Synthetic replenishment", "Disposable trial", ("fixture",), ("B1",),
                                            ("SEMANTIC_MODEL",), ()), Responsibility(SubjectRef("USER", "fixture")))
    event = LifecycleEvent(dep.lifecycle_revision, version, LifecycleStatus.EFFECTIVE, None, actor, now,
                           "fixture", "1" * 32)
    dependency = ConsumerDependency("be08.query", "fixture-replenishment", config.ref.digest)

    def execution_references(evidence, current):
        if evidence is not identity or current != version or not a4_ready:
            return None
        status = c2.get_runtime_status(evidence, config.ref.key)
        if status.status != "ACTIVE" or status.ref != config.ref:
            return None
        return ExecutionCandidate(current, dependency, config_ref=ExecutionConfigRef(
            status.ref.key.asset_id, status.ref.key.mapping_id, status.ref.revision, status.ref.digest))

    a4 = A4Service(SimpleNamespace(get_asset=lambda *_: asset), SimpleNamespace(get_lifecycle=lambda *_: event),
                   SimpleNamespace(catalog=lambda *_: ({"key": model, "label": "Synthetic replenishment"},)),
                   SimpleNamespace(read_approval=lambda *_: (version.digest, version.review_revision, version.review_ref)),
                   access=AccessControl(identities, policy), execution_references=SimpleNamespace(read=execution_references),
                   compatibility=SimpleNamespace(proof_ref=lambda _, d, v: "fixture.compat" if d == dependency and v == version else None))

    @app.get("/api/a4/assets/{asset_id}/context")
    def a4_context(asset_id: str, request: Request):
        if (asset_id != config.ref.key.asset_id or any(request.headers.get(k) != v for k, v in headers.items())
                or request.query_params.get("level") != "EXECUTION_CONTEXT"
                or request.query_params.get("view") != "CONSUMER"):
            raise HTTPException(403)
        a4_reads.append(request.headers.get("X-Request-ID"))
        return a4.get_context(identity, asset_id, level=ContextLevel.EXECUTION_CONTEXT)

    mount_c2_http(app, SimpleNamespace(c2_query=c2), SimpleNamespace(a4_evidence=lambda r: identity
                  if all(r.headers.get(k) == v for k, v in headers.items()) else None))
    ref = config.ref.model_dump(mode="json")
    principal = {"tenant_id": "42", "user_id": "fixture", "application_id": "fixture"}
    with socket.socket() as sock, TemporaryDirectory(prefix="replenishment-d3-") as folder, ExitStack() as stack:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="critical", access_log=False))
        worker = Thread(target=server.run, kwargs={"sockets": [sock]})
        worker.start()
        try:
            for _ in range(60):
                if server.started:
                    break
                sleep(.05)
            check(server.started, "Fixture replenishment HTTP startup failed")
            stack.enter_context(patch.object(store, "PLATFORM_DB", Path(folder) / "platform.db"))
            stack.enter_context(patch.object(de_config, "DATA_DIR", Path(folder)))
            stack.enter_context(patch.object(fg_idempotency, "DATA_DIR", Path(folder)))
            stack.enter_context(patch.object(d3, "audit", lambda *_: None))
            stack.enter_context(patch.object(resolver, "g1", lambda: SimpleNamespace(decide=lambda *_: {"decision": "ALLOW"})))
            stack.enter_context(patch.dict(os.environ, {"DE_A4_MODE": "abc", "DE_A4_URL": url, "DE_FG_DOWNSTREAM": "integrated",
                                                      "DE_MODULE_TRACE": "0", "DE_REPLENISHMENT_V12_ASSET": config.ref.key.asset_id}))
            store.init()
            fg_support.ensure_fg_validation_services()
            if mcp:
                result = invoke_mcp_replenishment(url, token, delegation, trial.ORDER, stack, folder, live_fg=live_fg)
            else:
                handle = authorization.set(SimpleNamespace(headers={**headers, "X-Request-ID": "fixture-replenishment"}, principal=principal))
                try:
                    result = e.invoke("replenishment-gap", "v1.2", {"order_id": trial.ORDER, "target_quantity": 50},
                                      channel="INTERNAL_APPLICATION", principal=principal)
                finally:
                    authorization.reset(handle)
            check(result["status"] == "SUCCESS", "Governed fixture service failed: " + str((result.get("error") or {}).get("code")))
            eid, = result["execution_ids"]
            evidence = store.get_evidence_by_execution(eid)
            receipts = evidence["c2"]
            task = store.get_task(evidence["task_id"])
            saved = loads_json(task["result"])["data"]
            check(len(a4_reads) == 1 and isinstance(a4_reads[0], str) and a4_reads[0]
                  and len(result["data"]["rows"]) == 1 and Decimal(result["data"]["rows"][0][3]) == expected
                  and evidence["execution_id"] == eid and evidence["upstream"]["source"] == "GOVERNED_C2"
                  and evidence["result_digest"] == d3._digest(saved)
                  and len(receipts) == len({x["call_id"] for x in receipts}) == len(set(resolved)) == 11
                  and {(x["call_id"], x["field_item"]) for x in receipts} == set(resolved)
                  and all(x["config"] == ref and x["submitted_sparql_digest"] for x in receipts),
                  "Replenishment SQL, C2 receipts and D3 did not agree")
            print(f"PASS: E v1.2 → D → real C2/Ontop/MySQL → same-run D3 {eid}; shortage={expected:.0f}; 11 receipts. Synthetic only.")
            a4_ready = False
            before = len(resolved)
            handle = authorization.set(SimpleNamespace(headers={**headers, "X-Request-ID": "fixture-a4-drift"}, principal=principal))
            try:
                refused = e.invoke("replenishment-gap", "v1.2", {"order_id": trial.ORDER, "target_quantity": 50},
                                   channel="INTERNAL_APPLICATION", principal=principal)
            finally:
                authorization.reset(handle)
            check(refused["status"] == "FAILED" and len(a4_reads) == 2 and len(resolved) == before,
                  "Unexpected C2 read after invalid A4 binding")
            print("PASS: A4Service produced the exact active C2 binding, then stopped execution before C2 when the dependency was unavailable")
        finally:
            server.should_exit = True
            worker.join(6)


def invoke_mcp_replenishment(abc_url, token, delegation, order, stack, folder, *, live_fg=None):
    """Exercise the real D/E HTTP contract using an explicitly fake F/G authority."""
    from unittest.mock import patch

    from fastapi import FastAPI, Request
    import uvicorn

    from app import fg_api, fg_events
    from app.fg_sync_runtime import service_runtime

    # FastAPI resolves annotations against module globals.
    root = Path(__file__).resolve().parents[2] / "business-mcp"
    sys.path[:0] = [str(root), str(root / "tools")]
    from business_mcp.mcp_broker import Broker, serve
    from smoke_shared_demo import envelopes

    client, proof_delegation = (secrets.token_urlsafe(32) for _ in range(2))
    release, turn = "fixture-release", "fixture-turn"
    if live_fg:
        release, turn = live_fg["release"], live_fg["turn"]
        proof_delegation = live_fg["evidence_delegation"]
    principal = {"actor_user_id": "fixture", "tenant_id": "42", "application_id": "fixture",
                 "application_release_id": release, "turn_id": turn, "audience": "cognitive-business"}

    def within_loopback(app):
        listener = stack.enter_context(socket.socket())
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        server = uvicorn.Server(uvicorn.Config(app, log_level="critical", access_log=False))
        worker = Thread(target=server.run, kwargs={"sockets": [listener]})
        worker.start()

        def stop_server():
            server.should_exit = True
            worker.join(8)

        stack.callback(stop_server)
        for _ in range(60):
            if server.started:
                return f"http://127.0.0.1:{listener.getsockname()[1]}"
            sleep(.05)
        raise RuntimeError("Fixture HTTP service unavailable")

    fg = FastAPI()
    allowed = {"application_turn": delegation, "evidence_read": proof_delegation}

    @fg.post("/internal/v1/identity/introspect")
    def introspect(request: Request, body: dict):
        active = (request.headers.get("Authorization") == "Bearer " + token
                  and body.get("audience") == "cognitive-business" and body.get("purpose") in allowed
                  and request.headers.get("X-Delegation-Token") == allowed[body["purpose"]])
        return {"active": active, "principal_context": {**principal, "purpose": body.get("purpose")} if active else {}}

    @fg.post("/internal/v1/authorization/check")
    def authorize(request: Request, body: dict):
        resource = body.get("resource", {})
        action = body.get("action")
        credential = request.headers.get("X-Delegation-Token")
        permitted = ((credential == delegation and resource.get("type") == "SERVICE" and
                      resource.get("id") == "replenishment-gap" and action == "service.invoke")
                     or (credential == proof_delegation and resource.get("type") == "EXECUTION" and action == "evidence.read"))
        return {"decision": "ALLOW" if permitted and request.headers.get("Authorization") == "Bearer " + token else "DENY"}

    fg_url = live_fg["url"] if live_fg else within_loopback(fg)
    stack.enter_context(patch.dict(os.environ, {"DE_FG_URL": fg_url, "COGNARA_SERVICE_TOKEN": token}))
    stack.enter_context(patch.object(fg_events, "deliver_staged_completion_events", lambda *_: None))
    # Mount only the production handlers needed for the fixture; stay out of
    # production startup/background workers and use the private execution store.
    de = FastAPI()
    de.post("/internal/v1/service-executions")(fg_api.invoke)
    de.get("/internal/v1/executions/{execution_id}/evidence")(fg_api.execution_evidence)
    stack.enter_context(service_runtime())
    url = within_loopback(de)
    broker = Broker(dict(de_url=url, abc_url=abc_url, service_token=token, client_token=client,
                         expires_at=int(time()) + 60, release_id=release, turn_id=turn, delegations=allowed,
                         tools=["invoke_business_service", "get_execution_trace"],
                         service_refs=[{"service_id": "replenishment-gap", "version": "v1.2"}]))
    with serve(broker, 0) as response:
        worker = Thread(target=response.serve_forever, kwargs={"poll_interval": .025})
        worker.start()
        try:
            env = {**os.environ, "COGNARA_MCP_CLIENT_TOKEN": client, "COGNARA_MCP_CLIENT_TOKEN_FILE": "",
                   "COGNARA_MCP_BROKER_URL": f"http://127.0.0.1:{response.server_port}"}
            with subprocess.Popen([sys.executable, "-m", "business_mcp.mcp_server"], cwd=root, env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
                try:
                    call = envelopes(proc)
                    result = call("invoke_business_service", {"service_id": "replenishment-gap", "version": "v1.2",
                                  "arguments": {"order_id": order, "target_quantity": 50}})
                    eid, = result["execution_ids"]
                    proof = call("get_execution_trace", {"execution_id": eid})
                    check(proof["execution_id"] == eid and proof["answer"]["rows"] == result["result"]["rows"],
                          "MCP result and evidence mismatch")
                    print("PASS: one MCP request traversed D/E HTTP and read same-run evidence; F/G="
                          + ("live server with isolated signed identity" if live_fg else "simulated callbacks"))
                    if live_fg:
                        with httpx.Client(trust_env=False, follow_redirects=False, timeout=8) as http:
                            revoked = http.delete(fg_url + "/api/v1/cognitive/governance/grants/grant-service",
                                                  headers={"Authorization": "Bearer demo-admin"})
                            check(revoked.status_code == 200, "Isolated F/G grant revocation failed")
                        call("get_execution_trace", {"execution_id": eid}, error_code="SCOPE_DENIED")
                        call("invoke_business_service", {"service_id": "replenishment-gap", "version": "v1.2",
                             "arguments": {"order_id": order, "target_quantity": 50}}, error_code="SCOPE_DENIED")
                        print("PASS: same signed delegations rejected by live F/G after isolated grant revocation")
                    return {**result, "data": result["result"]}
                finally:
                    proc.stdin.close()
        finally:
            response.shutdown()
            worker.join(5)


def smoke(ontop_home, mcp=False, d3_check=False, replenishment=False, mcp_replenishment=False, live_fg=None):
    from scripts.poc.abc_val import replenishment_chain_fixture as trial

    check((ontop_home / "lib/ontop-cli-5.5.0.jar").is_file(), "Expected Ontop 5.5.0")
    with TemporaryDirectory(prefix="c2-fixture-") as tmp, ExitStack() as stack:
        root = Path(tmp)
        root.chmod(0o711)
        data = root / "db"
        data.mkdir(mode=0o700)
        shutil.chown(data, "mysql", "mysql")
        sock = data / "fixture.sock"
        db_port = free_port()
        common = ["mysqld", "--no-defaults", f"--datadir={data}", "--user=mysql"]
        init = subprocess.run(common + ["--initialize-insecure"], capture_output=True, timeout=60)
        check(init.returncode == 0, "Disposable MySQL initialization failed")
        db = subprocess.Popen(common + [f"--port={db_port}", "--bind-address=127.0.0.1", "--mysqlx=OFF",
                              f"--socket={sock}", f"--pid-file={data}/fixture.pid", f"--log-error={data}/error.log",
                              "--innodb-buffer-pool-size=64M", "--performance-schema=OFF", "--skip-log-bin"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        stack.callback(stop, db)

        def sql(command, *, reader=False, password=""):
            args = ["mysql", "--no-defaults", "-NB", "--connect-timeout=2"]
            if reader:
                args += ["--protocol=TCP", "-h127.0.0.1", f"-P{db_port}", f"-u{READER}"]
            else:
                args += ["--protocol=SOCKET", f"--socket={sock}", "-uroot"]
            env = {"PATH": os.environ["PATH"], "MYSQL_PWD": password}
            return subprocess.run(args, input=command, env=env, capture_output=True, text=True, timeout=6)

        wait(db, lambda: sql("SELECT 1;").returncode == 0, "Disposable MySQL")
        password = secrets.token_hex(32)
        schema = trial.SCHEMA if replenishment else "ecp_be10_facts"
        fixture = ";\n".join(trial.SQL) + ";" if replenishment else (
            "CREATE DATABASE ecp_be10_facts;\n" + Path(poc.__file__).with_name("fixture.sql").read_text(encoding="utf-8"))
        seeded = sql(fixture +
                     f"\nCREATE USER '{READER}'@'127.0.0.1' IDENTIFIED BY '{password}';"
                     + "".join(f"GRANT SELECT ON {schema}.{table} TO '{READER}'@'127.0.0.1';"
                               for table in (("orders", "items", "bom", "stock") if replenishment else ("orders",))))
        check(seeded.returncode == 0, "Synthetic seed failed")
        rows = sql(trial.EXPECTED_SQL if replenishment else "SELECT id,parent_id,flag,status FROM ecp_be10_facts.orders ORDER BY id;",
                   reader=True, password=password)
        from decimal import Decimal
        check(rows.returncode == 0 and (Decimal(rows.stdout.strip()) == 68 if replenishment else rows.stdout.splitlines() == ["1\t2\t1\tOPEN", "2\t3\t0\tOPEN",
                                                                   "3\t1\t1\tCLOSED", "4\tNULL\t9\tOPEN"]),
              "Independent SQL readback did not match")
        denied = sql(f"UPDATE {schema}.orders SET {'item_id=item_id' if replenishment else 'flag=flag'} WHERE 1=0;",
                     reader=True, password=password)
        check(denied.returncode != 0 and "1142" in denied.stderr, "Write denial not confirmed")

        bundle = root / "bundle"
        if replenishment:
            observation = trial.observation(db_port, READER)
            connection = observation.connection
            config = compile_config(observation, 1)
            bundle.mkdir()
            (bundle / "mapping.obda").write_text(config.obda, encoding="utf-8")
            (bundle / "ontology.ttl").write_bytes(config.ontology)
        else:
            observation = poc.specimen()
            connection = replace(observation.connection, port=db_port)
            dependencies = observation.dependencies.model_copy(update={
                "connection_digest": digest((connection.host, db_port, connection.credential_ref))})
            config = compile_config(replace(observation, connection=connection, dependencies=dependencies), 1)
            poc.prepare(bundle, config)
        props = bundle / "ontop.properties"
        fd = os.open(props, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(f"jdbc.url=jdbc:mysql://127.0.0.1:{db_port}/{schema}\n"
                       f"jdbc.driver=com.mysql.cj.jdbc.Driver\njdbc.user={READER}\n"
                       f"jdbc.password={password}\n")
        ontop_port = free_port()
        cmd = ["java", "-Xmx320m", "-Djava.net.preferIPv4Stack=true", "-Dserver.address=127.0.0.1", "-cp", f"{ontop_home}/lib/*:{ontop_home}/jdbc/*",
               "it.unibz.inf.ontop.cli.Ontop", "endpoint", "--port", str(ontop_port),
               "-m", str(bundle / "mapping.obda"), "-t", str(bundle / "ontology.ttl"), "-p", str(props),
               "--disable-portal-page"]
        process = subprocess.Popen(cmd, cwd=bundle, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        stack.callback(stop, process)
        endpoint = f"http://127.0.0.1:{ontop_port}/sparql"
        with httpx.Client(trust_env=False, timeout=2) as client:
            def reachable():
                try:
                    return client.post(endpoint, content="ASK { ?s a ?o }",
                                       headers={"Content-Type": "application/sparql-query",
                                                "Accept": "application/sparql-results+json"}).json().get("boolean") is True
                except (httpx.HTTPError, ValueError):
                    return False
            wait(process, reachable, "Disposable Ontop")
        for name, candidate_port in (("MySQL", db_port), ("Ontop", ontop_port)):
            listener = subprocess.check_output(["ss", "-ltnH", f"sport = :{candidate_port}"], text=True)
            check(listener and all(row.split()[3] == f"127.0.0.1:{candidate_port}" for row in listener.splitlines()),
                  name + " endpoint is not isolated")
        if replenishment:
            from datetime import UTC, datetime, timedelta
            from cognitive_platform.domains.c_resources.c2_model import Binding, Limits, QueryRequest, Scope
            from cognitive_platform.domains.c_resources.c2_ontop import Deployment, OntopAdapter
            from cognitive_platform.domains.c_resources.c2_query import compile_query, normalize
            from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
            from types import SimpleNamespace

            limits = Limits(timeout=8, rows=100, response_bytes=65536, max_offset=20, scope_iris=10)
            binding = Binding(config=config.ref, validation_ref="fixture.replenishment", instance_ref="fixture.linux",
                              ontop_version="5.5.0", readonly_identity_ref=READER, scope_proof_ref="fixture.scope")
            deployment = Deployment(binding, endpoint, config.obda_digest, config.ontology_digest,
                                    config.dependencies.connection_digest)
            adapter = OntopAdapter(SimpleNamespace(resolve=lambda *_: deployment), limits)
            context = SecurityContext(CallMode.DELEGATED, Principal(PrincipalKind.USER, "fixture"),
                                      Principal(PrincipalKind.APPLICATION, "fixture"), "fixture")
            count = 0
            for count, (query, subjects, objects) in enumerate(trial.query_fixture(), 1):
                request = QueryRequest(config=config.ref, call_id=f"fixture-replenishment-{count}", query=query)
                scope = Scope(request, context, "fixture.scope", datetime.now(UTC) + timedelta(seconds=30), subjects, objects)
                compiled = compile_query(config, query, scope, limits)
                result = normalize(adapter.execute(config, connection, binding, compiled, timeout=8), compiled,
                                   edge=bool(objects))
                check({row["subject"].value for row in result} == set(subjects), "Replenishment source coverage mismatch")
                if objects:
                    check({row["value"].value for row in result} == set(objects), "Replenishment relationship range mismatch")
            check(count == 11, "Missing replenishment source queries")
            print("PASS: 11 governed replenishment selectors exercised over live Ontop/MySQL; independent SQL shortage=68. Synthetic only.")
            check_replenishment(observation, config, binding, adapter, limits, context, Decimal(rows.stdout.strip()),
                                mcp=mcp_replenishment, live_fg=live_fg)
            return
        old = poc.ENDPOINT
        try:
            poc.ENDPOINT = endpoint
            poc.probe(bundle, config, connection, config.ref.digest, "5.5.0", "isolated-linux-fixture")
        finally:
            poc.ENDPOINT = old
        print("PASS: independent SQL readback, read-only writer denial and five real Ontop query cases. Synthetic only.")
        if mcp:
            expected = sql("SELECT CASE WHEN status='OPEN' THEN 'true' ELSE 'false' END "
                           "FROM ecp_be10_facts.orders WHERE id=1;", reader=True, password=password)
            check(expected.returncode == 0 and expected.stdout.strip() in ("true", "false"), "SQL comparison unavailable")
            check_mcp_query(endpoint, db_port, expected.stdout.strip(), d3_check=d3_check)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--ontop-home", type=Path, default=Path("/opt/ontop"))
    cli.add_argument("--run-disposable-fixture", action="store_true", required=True)
    cli.add_argument("--mcp", action="store_true", help="Also exercise a real MCP query and C2 audit receipt")
    cli.add_argument("--d3", action="store_true", help="Run a separate direct D query with persisted D3 evidence")
    cli.add_argument("--replenishment", action="store_true", help="Exercise all eleven replenishment selectors")
    cli.add_argument("--mcp-replenishment", action="store_true", help="Drive the replenishment case through MCP and D/E HTTP")
    cli.add_argument("--live-fg-replenishment", action="store_true", help="Read isolated Go test delegations from stdin")
    opts = cli.parse_args()
    if (opts.replenishment or opts.mcp_replenishment or opts.live_fg_replenishment) and (opts.mcp or opts.d3):
        cli.error("Replenishment and the single-field MCP/D3 cases run separately")
    live_fg = None
    if opts.live_fg_replenishment:
        import json
        live_fg = json.load(sys.stdin)
        if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", live_fg["url"]):
            cli.error("Expected an isolated loopback F/G test server")
    smoke(opts.ontop_home.resolve(), mcp=opts.mcp or opts.d3, d3_check=opts.d3,
          replenishment=opts.replenishment or opts.mcp_replenishment or opts.live_fg_replenishment,
          mcp_replenishment=opts.mcp_replenishment or opts.live_fg_replenishment, live_fg=live_fg)
