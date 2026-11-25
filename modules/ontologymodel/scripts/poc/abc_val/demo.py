"""Manage the explicitly authorized ABC-VAL loopback workbench."""

import argparse
from contextlib import closing, contextmanager
from getpass import GetPassWarning, getpass
from hashlib import sha256
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
from threading import Lock, Thread
from time import monotonic, sleep
from uuid import uuid4
import warnings

import httpx
import mysql.connector
from mysql.connector.pooling import MySQLConnectionPool
import uvicorn

from cognitive_platform.abc_val_rest import HOST, ORIGIN, PORT, LocalWorkbench
from cognitive_platform.abc_val_workbench import Workbench, WorkbenchError
from cognitive_platform.domains.a_assets.a4_model import ContextLevel
from cognitive_platform.domains.c_resources.c2_model import C2Error
from cognitive_platform.domains.g_governance.access_control import Grant
from scripts.poc.abc_val.real_database import (
    FACTS, META, PORT as MYSQL_PORT, GateError, account, connect, expected_grants, grantee, lock_created,
    normalize_grant, planned_grants, preflight, require, rows, verified_inputs, verify_grants,
)
from scripts.poc.abc_val.real_ontop import RealEndpoint, check_components
from scripts.poc.abc_val.real_run import RealScenario, RunSecurity, load_checkpoint
from scripts.poc.abc_val.scenario import ROOT
from scripts.poc.be10.isolated_run import safe_java_env


HOME = ROOT / ".tmp" / "abc-val-demo"
CHECKPOINT = ROOT / ".tmp" / "abc-val-real-dba-05" / "result.json"
ROLES = ("a5", "c2", "be08", "readback", "ontop")
READ_META = frozenset({"b1", "a123", "a6", "c1"})
MODULE = "scripts.poc.abc_val.demo"
EVIDENCE_ACTIONS = frozenset({"be08.evidence.read", "a4.execution.evidence"})


class DemoSecurity(RunSecurity):
    def __init__(self):
        super().__init__()
        self.evidence_owners = {}

    def allow_evidence(self, evidence, call_id):
        self.evidence_owners[f"be08/evidence/{call_id}"] = self.authenticate(evidence).user

    def forget_evidence(self, evidence, call_id):
        name = f"be08/evidence/{call_id}"
        if self.evidence_owners.get(name) == self.authenticate(evidence).user:
            del self.evidence_owners[name]

    def grant(self, principal, request):
        if request.action not in EVIDENCE_ACTIONS:
            return super().grant(principal, request)
        if (principal.subject, request.action) in self.denied:
            return None
        ids = {scope for scope in request.scope if scope.startswith("be08/evidence/")}
        if len(ids) != 1:
            return None
        owner = self.evidence_owners.get(next(iter(ids)))
        if owner is None or principal not in (owner, self.app):
            return None
        return Grant(principal, request.action, request.resource,
                     frozenset(request.scope & (self.allowed_scopes | ids)))


def save(path, value):
    temporary = path.with_suffix(".pending")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@contextmanager
def lease():
    import msvcrt

    HOME.mkdir(parents=True, exist_ok=True)
    with (HOME / "owner.lock").open("a+b") as file:
        if file.tell() == 0:
            file.write(b"0")
            file.flush()
        file.seek(0)
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            yield False
        else:
            try:
                yield True
            finally:
                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)


def masked(label):
    require(sys.stdin.isatty() and sys.stderr.isatty(), "MASKED_LOCAL_CONSOLE_REQUIRED")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        return getpass(label)


def port_available():
    with closing(socket.socket()) as candidate:
        candidate.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        candidate.bind((HOST, PORT))


def prepare(admin, recovered, checkpoint_path):
    checkpoint, _ = load_checkpoint(checkpoint_path, complete_initialization=True)
    require(checkpoint["inputs"] == verified_inputs()[0], "CHECKPOINT_INPUTS_MISMATCH")
    with closing(admin.cursor()) as cursor:
        identity = preflight(cursor, checkpoint)
        grants = planned_grants(identity["partial_revokes"])
        for role in ROLES:
            actual = {normalize_grant(line) for line, in rows(cursor, f"SHOW GRANTS FOR {grantee(role)}")}
            require(actual == expected_grants(role, grants[role]), "EFFECTIVE_GRANT_MISMATCH")
        passwords = {}
        for role in ROLES:
            result = rows(cursor, f"ALTER USER {grantee(role)} IDENTIFIED BY RANDOM PASSWORD ACCOUNT UNLOCK")[0]
            recovered.append(role)
            require(result[:2] == (account(role), HOST) and bool(result[2]), "TEST_CREDENTIAL_FAILED")
            passwords[role] = result[2]
    def factory(role, schema=META):
        return lambda: connect(account(role), passwords[role], schema)

    verify_grants(factory, {role: grants[role] for role in ROLES}, {})
    return passwords, checkpoint


class Connections:
    def __init__(self, passwords):
        self._passwords, self._pools, self._lock = passwords, {}, Lock()
        self.preparation_ms = []

    def factory(self, role, schema=META):
        require(schema in (META, FACTS), "DATABASE_NOT_APPROVED")
        role = "readback" if role in READ_META else role
        require(role in ROLES, "ACCOUNT_NOT_APPROVED")

        def get_connection():
            start = monotonic()
            key = role, schema
            with self._lock:
                if key not in self._pools:
                    self._pools[key] = MySQLConnectionPool(
                        pool_size=3, host=HOST, port=MYSQL_PORT, user=account(role), password=self._passwords[role],
                        database=schema, connection_timeout=5, read_timeout=8, write_timeout=8, allow_local_infile=False,
                    )
                pool = self._pools[key]
            connection = pool.get_connection()
            self.preparation_ms.append(round((monotonic() - start) * 1000, 3))
            if len(self.preparation_ms) > 5000:
                del self.preparation_ms[:1000]
            return connection

        return get_connection


def error_code(error):
    value = getattr(error, "code", None)
    return value if isinstance(value, str) and re.fullmatch("[A-Z0-9_]{1,100}", value) else type(error).__name__


def worker(directory):
    payload = json.loads(sys.stdin.readline())
    operator = payload.pop("operator")
    attachment = LocalWorkbench(sha256(operator.encode()).digest(), reason="STANDBY")
    state = {"status": "STARTING", "url": ORIGIN + "/abc-val", "bundles": []}
    target = directory / "worker.json"
    endpoint = None
    observer = None
    try:
        if payload.get("passwords"):
            try:
                java, _ = check_components()
                passwords = payload["passwords"]
                connections = Connections(passwords)
                endpoint = RealEndpoint(java, directory, passwords["ontop"], state["bundles"])
                run = RealScenario(connections.factory, endpoint, lambda _: None,
                                   existing_asset=payload["asset_id"], security=DemoSecurity())
                draft = run.draft("abc-val-workbench-" + directory.name[:12])
                publication, _ = run.publish(draft, 0)
                state["operation_id"] = publication.operation_id
                require(publication.status == "ENABLED" and publication.candidate is not None,
                        publication.failure_code or "PUBLISH_NOT_ENABLED")
                ref = publication.candidate.ref
                integration, reader, _ = run.be08(ref, context_only=True)
                _, queries = run.count_queries(ref)
                service = Workbench(run, ref, integration, queries, reader, {"vip": run.vip, "key": run.key})
                attachment = LocalWorkbench(attachment.operator_proof, service)
                state.update(configuration=ref.model_dump(mode="json"), status="READY")
            except Exception as error:
                if endpoint is not None:
                    endpoint.close()
                    endpoint = None
                attachment = LocalWorkbench(attachment.operator_proof, reason=error_code(error))
                state.update(status="NOT_READY", reason=attachment.reason)
        else:
            state.update(status="NOT_READY", reason=attachment.reason)
        from cognitive_platform.main import app

        app.state.abc_val = attachment
        server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT, access_log=False, proxy_headers=False))

        def stop():
            sys.stdin.readline()
            server.should_exit = True

        def observe():
            nonlocal operator
            finish = monotonic() + 12
            while not server.started and monotonic() < finish:
                sleep(0.1)
            if not server.started:
                return
            state["serving"] = True
            save(target, state)
            try:
                state["smoke"] = smoke(operator, attachment, connections if attachment.service else None)
            except Exception as error:
                state["smoke"] = {"status": "FAILED", "reason": error_code(error)}
            finally:
                operator = None
                save(target, state)

        Thread(target=stop, daemon=True).start()
        observer = Thread(target=observe, daemon=True)
        observer.start()
        server.run()
    finally:
        if observer is not None:
            observer.join()
        if endpoint is not None:
            endpoint.close()
        state["serving"] = False
        state["status"] = "STOPPED"
        save(target, state)


def smoke(operator, attachment, connections):
    with httpx.Client(base_url=ORIGIN, auth=("operator", operator), trust_env=False, timeout=35) as client:
        page = client.get("/abc-val")
        require(page.status_code == 200 and "组合业务链" in page.text, "HTML_SMOKE_FAILED")
        status = client.get("/api/abc-val/status").json()
        if attachment.service is None:
            require(status["status"] == "NOT_READY", "STANDBY_SMOKE_FAILED")
            return {"status": "NOT_READY", "page": 200, "reason": status["ontop"]["reason"]}
        require(status["status"] == "READY", "C2_STATUS_NOT_READY")
        observed = {}
        for case, order in (("vip", "SO1001"), ("key", "SO1002")):
            def query(operation):
                response = client.post("/api/abc-val/query", json={"operation": operation, "case": case},
                                       headers={"Origin": ORIGIN, "X-ABC-VAL-Request": "workbench"})
                require(response.status_code == 200, response.json().get("error", {}).get("reason", "HTTP_QUERY_FAILED"))
                return response.json()

            chain = query("chain")
            require(len(chain["rows"]) == 1 and chain["rows"][0]["order"].endswith("/" + order)
                    and chain["rows"][0]["item"].endswith("/FG_A100"), "HTTP_SCOPE_MISMATCH")
            count = query("count_orders")
            require(count["counts"] == [1], "HTTP_COUNT_MISMATCH")
            uri = "/api/abc-val/evidence/" + count["evidence_id"]
            other = "key" if case == "vip" else "vip"
            require(client.get(uri, params={"case": other}).status_code == 404, "HTTP_EVIDENCE_LEAK")
            reads = []
            for _ in range(6 if case == "vip" else 1):
                connection_index = len(connections.preparation_ms)
                evidence = client.get(uri, params={"case": case})
                require(evidence.status_code == 200, "HTTP_EVIDENCE_READ_FAILED")
                receipt = evidence.json()
                current = receipt["a4"]
                data = current.get("data") or {}
                references = data.get("references") or {}
                reads.append({"status": current["status"], "elapsed_ms": current["elapsed_ms"],
                              "id_matches": references.get("evidence_id") == count["evidence_id"],
                              "connection_prepare_ms": round(sum(connections.preparation_ms[connection_index:]), 2)})
            observed[case] = {"evidence": count["evidence_id"], "query_ids": {
                name: result["call_id"] for name, result in chain["calls"].items()}, "a4_reads": reads}
        service = attachment.service
        evidence = service.cases["vip"]
        uri = "/api/abc-val/evidence/" + observed["vip"]["evidence"]
        with service.lock:
            service.run.security.denied.add(("vip", "a4.execution.evidence"))
        try:
            a4 = client.get(uri).json()["a4"]
            data = a4.get("data") or {}
            references = data.get("references") or {}
            require(references.get("evidence_id") is None, "HTTP_REVOKED_A4_REFERENCE_VISIBLE")
        finally:
            with service.lock:
                service.run.security.denied.discard(("vip", "a4.execution.evidence"))
        with service.lock:
            service.run.security.forget_evidence(evidence, observed["vip"]["evidence"])
        try:
            require(client.get(uri).status_code == 404,
                    "HTTP_REVOKED_EVIDENCE_VISIBLE")
        finally:
            with service.lock:
                service.run.security.allow_evidence(evidence, observed["vip"]["evidence"])
        with service.lock:
            drift = verify_drift(service)
        a4_passed = all(row["status"] == "COMPATIBLE" and row["id_matches"] and row["elapsed_ms"] < 2000
                        for case in observed.values() for row in case["a4_reads"])
        return {"status": "PASSED", "page": 200, "cases": observed, "evidence_revocation": "PASSED",
                "a4_execution_context": "PASSED" if a4_passed else "PARTIAL",
                "a4_revocation_state": a4["status"], "formal_drift": drift}


def verify_drift(service):
    run = service.run
    draft = run.draft("abc-val-workbench-drift-" + uuid4().hex[:12])
    publication, _ = run.publish(draft, 0)
    require(publication.status == "ENABLED", "DRIFT_FIXTURE_NOT_ENABLED")
    ref = publication.candidate.ref
    try:
        integration, reader, _ = run.be08(ref, context_only=True)
        _, queries = run.count_queries(ref)
        separate = Workbench(run, ref, integration, queries, reader, service.cases)
        result = separate.query("vip", "count_orders")
        later = run.a5.revise(run.operator, draft.mapping_id, draft.candidate, expected_revision=1)
        run.a5.publish(run.operator, draft.mapping_id, later.revision, expected_generation=1)
        for action in (lambda: separate.query("vip", "chain"),
                       lambda: separate.evidence("vip", result["evidence_id"])):
            try:
                action()
            except WorkbenchError as error:
                require(error.code == "NOT_READY", "FORMAL_DRIFT_NOT_RECOGNIZED")
            except C2Error as error:
                require(error.code in {"DEPENDENCY_CHANGED", "CONFIG_NOT_ACTIVE"}, "FORMAL_DRIFT_NOT_RECOGNIZED")
            else:
                raise GateError("FORMAL_DRIFT_WAS_STILL_CONSUMABLE")
        context = separate._context(run.vip, ContextLevel.EXECUTION_CONTEXT, result["evidence_id"])
        require(context["status"] in {"NOT_READY", "TIMEOUT", "UNAVAILABLE"}, "DRIFT_A4_REFERENCE_VISIBLE")
        return {"status": "PASSED", "mapping": draft.mapping_id, "a4": context["status"]}
    finally:
        run.endpoint.retire(ref)


def up(standby, checkpoint_path=CHECKPOINT):
    with lease() as acquired:
        if not acquired:
            print("ABC-VAL supervisor already holds the lease. Use demo status.")
            return 0
        previous = read(HOME / "current.json")
        require(not previous or previous.get("status") == "STOPPED", "PREVIOUS_RUN_NEEDS_RECONCILIATION")
        port_available()
        operator = masked("Set a local operator password (at least 16 characters): ")
        require(16 <= len(operator) <= 128 and operator == masked("Confirm local operator password: "),
                "OPERATOR_PASSWORD_INVALID")
        directory = HOME / uuid4().hex
        directory.mkdir()
        marker = directory / "stop.request"
        state = {"run_id": directory.name, "status": "STARTING", "url": ORIGIN + "/abc-val", "roles": []}
        admin, child, recovered = None, None, []
        try:
            payload = {"operator": operator}
            if not standby:
                check_components()
                require(sys.stdin.isatty(), "MASKED_LOCAL_CONSOLE_REQUIRED")
                dba = input("Authorized local DBA account (blank for root): ").strip() or "root"
                admin = connect(dba, masked("Local DBA password: "))
                passwords, checkpoint = prepare(admin, recovered, checkpoint_path)
                payload.update(passwords=passwords, asset_id=checkpoint["s2"]["asset_id"])
            state["roles"] = list(recovered)
            env = safe_java_env() | {"PYTHONPATH": str(ROOT / "backend/src"), "PYTHON_DOTENV_DISABLED": "1"}
            child = subprocess.Popen([sys.executable, "-B", "-m", MODULE, "_worker", directory.name],
                                     cwd=ROOT, env=env, stdin=subprocess.PIPE, text=True, encoding="utf-8",
                                     creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            child.stdin.write(json.dumps(payload) + "\n")
            child.stdin.flush()
            del payload, operator
            if not standby:
                del passwords
            state["status"] = "MANAGED"
            save(HOME / "current.json", state)
            print("ABC-VAL starting at " + state["url"] + ". Keep this supervisor open.", flush=True)
            last_ping = monotonic()
            while child.poll() is None and not marker.exists():
                if admin is not None and monotonic() - last_ping > 60:
                    admin.ping(reconnect=False)
                    last_ping = monotonic()
                sleep(0.4)
        finally:
            try:
                if child is not None:
                    if child.poll() is None:
                        try:
                            child.stdin.write("\n")
                            child.stdin.flush()
                        except OSError:
                            pass
                    child.stdin.close()
                    child.wait(timeout=150)
            except (OSError, subprocess.TimeoutExpired):
                state.setdefault("cleanup_errors", []).append("WORKER_STOP_UNVERIFIED")
            finally:
                if admin is not None:
                    state["locked_accounts"] = []
                    try:
                        lock_created(admin, recovered, state)
                    except mysql.connector.Error:
                        state.setdefault("cleanup_errors", []).append("ACCOUNT_LOCK_UNVERIFIED")
                    finally:
                        admin.close()
            state["status"] = "STOPPED" if not state.get("cleanup_errors") else "CLEANUP_REQUIRED"
            save(HOME / "current.json", state)
        return 0 if child is not None and child.returncode == 0 and not state.get("cleanup_errors") else 2


def manage(command):
    with lease() as free:
        state = read(HOME / "current.json")
        run_id = state.get("run_id", "")
        if free:
            prior = read(HOME / run_id / "worker.json") if re.fullmatch(r"[a-f0-9]{32}", run_id) else {}
            print(json.dumps({"status": "NOT_RUNNING" if state.get("status") in (None, "STOPPED") else
                              "RECONCILIATION_REQUIRED", "previous": state, "worker": prior}, ensure_ascii=False))
            return 0
        if state.get("status") != "MANAGED" or re.fullmatch(r"[a-f0-9]{32}", run_id) is None:
            print("NOT_READY: SUPERVISOR_STARTING")
            return 2
        directory = HOME / run_id
        if command == "down":
            (directory / "stop.request").touch(exist_ok=True)
            print("Shutdown requested for " + run_id + ".")
            return 0
        details = read(directory / "worker.json")
        if details.get("serving") and sys.stdin.isatty() and sys.stderr.isatty():
            try:
                with httpx.Client(trust_env=False, auth=("operator", masked("Local operator password: ")),
                                  timeout=25) as client:
                    response = client.get(ORIGIN + "/api/abc-val/status")
                    details["current_api"] = response.json()
            except (httpx.HTTPError, ValueError):
                details["current_api"] = {"status": "NOT_READY", "reason": "HTTP_UNREACHABLE"}
        elif details.get("serving"):
            details["current_api"] = {"status": "NOT_CHECKED", "reason": "OPERATOR_AUTH_REQUIRED"}
        print(json.dumps({"supervisor": state, "workbench": details}, ensure_ascii=False))
        return 0


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "_worker" and re.fullmatch(r"[a-f0-9]{32}", sys.argv[2]):
        worker(HOME / sys.argv[2])
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("up", "status", "down"))
    parser.add_argument("--standby", action="store_true", help="serve a protected NOT_READY page with no DB access")
    parser.add_argument("--checkpoint", type=Path, help="completed ABC-VAL receipt under the workspace .tmp")
    args = parser.parse_args()
    if args.standby and args.command != "up":
        parser.error("--standby requires up")
    checkpoint = args.checkpoint.resolve() if args.checkpoint is not None else CHECKPOINT
    if args.checkpoint is not None and (args.command != "up" or args.standby
                                       or not checkpoint.is_relative_to((ROOT / ".tmp").resolve())
                                       or checkpoint.name != "result.json"):
        parser.error("--checkpoint requires real up and an ABC-VAL result.json under .tmp")
    try:
        return up(args.standby, checkpoint) if args.command == "up" else manage(args.command)
    except (GateError, mysql.connector.Error, OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        print("NOT_READY: " + error_code(error))
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
