"""AP-04. Explicit local Windows composition, restricted to the approved A5 release."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta
import json
import re
from uuid import uuid4

from cognitive_platform.domains.c_resources.c2_dependencies import C1Readiness, PublicDependencies
from cognitive_platform.domains.c_resources.c2_model import (
    ActivationConfirmation, AuditReceipt, C2Error, Limits, Query, QueryRequest, RuntimeKey, Scope,
    digest, result_context_digest,
)
from cognitive_platform.domains.c_resources.c2_mysql import MySQLRuntimeRepository
from cognitive_platform.domains.c_resources.c2_obda import compile_config
from cognitive_platform.domains.c_resources.c2_service import C2Service
from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from . import local_02_mapping as ap3
from .initialize import ROOT, json_bytes
from .local_02_accounts import HOST, METADATA, STORE, account, admin
from .local_02_activation import ASSET, check_serial, fingerprint, grants, now, persist, read_record
from .local_02_dev import Connections
from .validation.checks import require
from .validation.local_verify import management_layout


KEY = RuntimeKey(asset_id=ASSET, mapping_id=ap3.TARGET)
TARGETS = (f"a1/asset/{ASSET}", f"a5/mapping/{ap3.TARGET}")
LIMITS = Limits(timeout=12, rows=10, response_bytes=65536, max_offset=10, scope_iris=5)
USER = account("c2")
PRINCIPAL = f"'{USER}'@'{HOST}'"
CREDENTIAL = STORE / "05e-c2.dpapi"
CONSENT = STORE / "05e-activation.dpapi"
REVOKED = STORE / "05e-activation.revoked"
SLOT, CONFIG = "c2_runtime_slot", "c2_runtime_config"
# Queries lock the slot and may invalidate a stale deployment. No configuration creation at rest.
NORMAL = {SLOT: "SELECT, INSERT (asset_id, mapping_id), UPDATE (asset_id, current_revision)",
          CONFIG: "SELECT, UPDATE (runtime_status)"}
TEMP = {SLOT: "UPDATE (last_revision)", CONFIG: "INSERT"}


class RuntimeConnections(Connections):
    domains = {"c2": (METADATA, NORMAL)}

    def check(self, preparing=False):
        expected = {f"GRANT USAGE ON *.* TO {USER}@{HOST}"}
        for table, rights in NORMAL.items():
            if preparing:
                rights = (rights.replace("current_revision)", "current_revision, last_revision)")
                          if table == SLOT else "SELECT, INSERT, UPDATE (runtime_status)")
            expected.add(f"GRANT {rights} ON {METADATA}.{table} TO {USER}@{HOST}")
        require(grants(self, "c2") == expected, "Unexpected C2 permissions")

    @contextmanager
    def preparation(self):
        self.check()
        attempted = []
        try:
            for table, rights in TEMP.items():
                attempted.append(table)
                admin(f"GRANT {rights} ON {METADATA}.{table} TO {PRINCIPAL};", "C2 prepare")
            self.check(True)
            yield
        finally:
            failures = []
            for table in reversed(attempted):
                try:
                    admin(f"REVOKE {TEMP[table]} ON {METADATA}.{table} FROM {PRINCIPAL};", "C2 cleanup")
                except Exception:
                    failures.append(table)
            self.check()
            require(not failures, "Inspect C2 grants before continuing")


def connect_runtime(instance, *, enroll=False):
    if enroll and not CREDENTIAL.exists():
        check_serial(instance)
        require(admin("SELECT @@general_log, @@log_raw, @@mandatory_roles, @@lower_case_table_names;", "settings")
                == [("0", "0", "", "1")], "Unexpected MySQL settings")
        plugins = admin("SELECT PLUGIN_NAME FROM information_schema.PLUGINS WHERE PLUGIN_TYPE='AUDIT' "
                        "AND PLUGIN_STATUS='ACTIVE';", "audit")
        require({row[0] for row in plugins} <= {"sha2_cache_cleaner", "mysqlx_cache_cleaner"}, "Unknown audit plugin")
        require(not admin(f"SELECT Host FROM mysql.user WHERE User='{USER}';", "C2 lookup"), "Existing C2 identity")
        receipt = admin(f"CREATE USER {PRINCIPAL} IDENTIFIED BY RANDOM PASSWORD ACCOUNT LOCK;", "C2 enrollment")
        require(len(receipt) == 1 and receipt[0][:2] == (USER, HOST) and receipt[0][2], "Invalid C2 receipt")
        persist(CREDENTIAL, dict(instance=fingerprint(instance), user=USER, password=receipt[0][2]))
        require(read_record(CREDENTIAL)["password"] == receipt[0][2], "Credential not recoverable")
        for table, rights in NORMAL.items():
            admin(f"GRANT {rights} ON {METADATA}.{table} TO {PRINCIPAL};", "C2 runtime")
        admin(f"ALTER USER {PRINCIPAL} ACCOUNT UNLOCK;", "C2 enable")
    entry = read_record(CREDENTIAL)
    require(entry["instance"] == fingerprint(instance) and entry["user"] == USER, "Unexpected C2 enrollment")
    db = RuntimeConnections(dict(uuid=instance, passwords={"c2": dict(password=entry["password"], staged=False)}),
                            readonly=False)
    db.check()
    layouts, _ = management_layout((ROOT / "package/metadata/02-reused-migrations.sql").read_text(encoding="utf-8"))
    with db("c2") as connection, connection.cursor() as cursor:
        cursor.execute("SELECT TABLE_NAME,COLUMN_NAME,COLUMN_TYPE FROM information_schema.COLUMNS "
                       "WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME,ORDINAL_POSITION")
        require(cursor.fetchall() == [(t, n, k) for t in sorted(NORMAL) for n, k in layouts[t]], "C2 schema drift")
    return db


class LocalDependencies(PublicDependencies):
    def __init__(self, mapping):
        self.mapping = mapping
        active = mapping.activation
        snapshot, release = mapping.inspect()
        require(release and release.revision == release.generation == 1
                and release.approval_ref == f"a5.release.{ap3.TARGET}.1", "Wrong formal release")
        self.approved = ap3.approval_scope(active, snapshot, 0)
        self.live = mapping.c1.relation_readiness(mapping.evidence, **ap3.RESOURCE.model_dump())
        require(self.live.relation.native.digest == ap3.NATIVE, "Readiness drift")
        super().__init__(a5=mapping.reader, b1=active.b1, c1=mapping.c1, a6=active.life,
                         approvals=active.approval, readiness=C1Readiness(mapping.c1))

    def observe(self, evidence, key):
        require(key == KEY, "Different runtime key")
        ap3.verify_approval(read_record(ap3.APPROVAL), self.approved, writing=False)
        obs = super().observe(evidence, key)
        deps = obs.dependencies
        require(deps.mapping_revision == deps.lifecycle_revision == deps.review_revision == 1
                and deps.structure_digest == ap3.STRUCTURE and deps.review_ref == ap3.REVIEW_REF
                and deps.mapping_approval_ref == f"a5.release.{ap3.TARGET}.1"
                and tuple(r.availability_ref for r in deps.resources) == (self.live.availability_ref,)
                and obs.derivation.snapshot.candidate == self.mapping.value, "Release or dependencies changed")
        return obs


def upstream(setup=ap3.setup):
    mapping = ap3.LocalMapping(*setup())
    snapshot, release = mapping.inspect()
    require(snapshot and release, "Missing AP-03")
    mapping.validate(ap3.TARGET)
    mapping.authority.allow("a5.derive", "a5.mapping", TARGETS[1], ap3.RESOURCE_SCOPE)
    deps = LocalDependencies(mapping)
    observation = deps.observe(mapping.evidence, KEY)
    print(json.dumps(dict(readiness=deps.live.availability_ref, observed=deps.live.relation.observed_at.isoformat(),
                          native=deps.live.relation.native.digest, release=observation.dependencies.mapping_approval_ref,
                          facts=ap3.FACTS)))
    return deps, compile_config(observation, 1)


def runtime(deps, db, ports, ontop):
    authority = deps.mapping.authority
    return C2Service(MySQLRuntimeRepository(lambda: db("c2")), dependencies=deps, ontop=ontop,
                     access=AccessControl(authority, authority), identities=authority,
                     confirmations=ports, scopes=ports, audit=ports, limits=LIMITS)


def allow(authority, *actions):
    for name in actions:
        authority.allow("c2." + name, "c2.runtime", *TARGETS)


def inspect_slot(service, evidence, config, previous=None):
    pointer = service.get_runtime_pointer(evidence, KEY)
    print("pointer", pointer.model_dump_json(), flush=True)
    require(pointer.last_revision in (0, config.ref.revision) and pointer.current in (previous, config.ref),
            "Conflicting C2 history")
    if pointer.last_revision == 0:
        return None
    status = service.get_runtime_status(evidence, KEY, ref=config.ref)
    require(status.dependencies == config.dependencies and status.obda_digest == config.obda_digest
            and status.ontology_digest == config.ontology_digest and status.publication is None
            and (status.status == "ACTIVE") == (pointer.current == config.ref)
            and status.status in ("PREPARED", "FAILED", "VALIDATED", "ACTIVE"), "Inconsistent C2 history")
    return status


def prepare(deps, db, config):
    auth, evidence = deps.mapping.authority, deps.mapping.evidence
    allow(auth, "read", "provision")
    service = runtime(deps, db, None, None)
    status = inspect_slot(service, evidence, config)
    if status is None:
        check_serial(deps.mapping.activation.instance)
        with db.preparation():
            check_serial(deps.mapping.activation.instance)
            require(inspect_slot(service, evidence, config) is None, "C2 slot changed")
            allow(auth, "prepare")
            try:
                created = service.prepare_runtime_config(evidence, KEY)
            finally:
                for policy in auth.policy.values():
                    policy.pop(("c2.prepare", "c2.runtime"), None)
        status = inspect_slot(service, evidence, config)
        require(status == created and status.status == "PREPARED", "Read back uncertain C2 preparation")
    require(service.export_candidate(evidence, status.ref) == config, "Export differs")
    print(status.status, config.ref.digest, config.obda_digest, config.ontology_digest)


def serve_candidate():
    from .local_02_ontop import serve

    deps, config = upstream()
    active = deps.mapping.activation
    db = connect_runtime(active.instance)
    allow(active.authority, "read", "provision")
    service = runtime(deps, db, None, None)
    status = inspect_slot(service, active.evidence, config)
    require(status and status.status in ("PREPARED", "FAILED"), "Candidate required")
    exported = service.export_candidate(active.evidence, status.ref)
    require(exported == config, "Export changed")
    check_serial(active.instance)
    serve(exported, active)


def independent(active):
    with active.read("facts_ro") as conn, conn.cursor() as cursor:
        cursor.execute("SELECT shift_id, shift_name FROM work_center_shifts ORDER BY shift_id")
        rows = cursor.fetchall()
    require(ap3.digest(json_bytes(rows)) == ap3.FACTS and len(dict(rows)) == len(rows) == 5, "Facts differ")
    return rows


def request_for(ref, operation, subject=None):
    return QueryRequest(config=ref, call_id=uuid4().hex, query=Query(
        object_item="shift", operation=operation, subject=subject,
        field_item="shift-name" if operation == "LIST" else None))


def compare(rows, operation, expected):
    if operation == "COUNT":
        require(len(rows) == 1 and rows[0]["count"].value == str(len(expected)), "Count mismatch")
    else:
        actual = [(r["subject"].value, r["value"].value) for r in rows]
        require(actual == expected and all(r["subject"].type == "uri" and r["value"].type == "literal"
                and r["value"].language is None and r["value"].datatype in (None, "http://www.w3.org/2001/XMLSchema#string")
                for r in rows), "IRI, order, type or name mismatch")


class LocalPorts:
    def __init__(self, deps, config):
        self.deps, self.config = deps, config
        self.active = deps.mapping.activation
        self.auth = self.active.authority
        self.access = AccessControl(self.auth, self.auth)
        self.context = self.auth.authenticate(self.active.evidence)
        self.actor = result_context_digest(self.context)
        self.facts = independent(self.active)
        self.template = deps.mapping.value.items[0].template
        self.scope = None
        self.activation = None
        self.previous = None
        self.receipts = []

    def permit(self, evidence, action, *extra):
        self.access.authorize(evidence, AccessRequest("c2." + action, "c2.runtime", frozenset(TARGETS + extra)))

    def select_range(self, limited):
        # The runner sets the local delegated policy. QueryRequest has no scope selector.
        self.allowed = self.facts[:2] if limited else self.facts
        self.expected = [(self.template.format(shift_id=key), name) for key, name in self.allowed]
        self.scope = "local.range." + digest((self.actor, self.config.ref.digest, self.expected))
        self.expires = now() + timedelta(minutes=3)
        for policy in self.auth.policy.values():
            policy.pop(("c2.range", "c2.runtime"), None)
        self.auth.allow("c2.range", "c2.runtime", *TARGETS, self.scope)

    def resolve(self, evidence, context, request):
        if (context != self.context or request.config != self.config.ref or not self.scope
                or self.expires <= now() or REVOKED.exists()):
            return None
        if self.activation:
            self.approval()
        self.permit(evidence, "range", self.scope)
        self.permit(evidence, "query")
        return Scope(request, context, self.scope, self.expires, tuple(x[0] for x in self.expected))

    def audit(self, evidence, data):
        self.permit(evidence, "audit")
        event = dict(source="LOCAL_DEV", actor=self.actor, timestamp=now().isoformat(), **data)
        ref = "local.audit." + digest(event)
        path = receipt_path(ref)
        persist(path, event)
        require(read_record(path) == event, "Audit receipt differs")
        self.receipts.append(ref)
        return ref

    def record(self, evidence, event):
        require(event.config == self.config.ref, "Wrong audit target")
        if event.kind == "ACTIVATION_AUTHORIZED":
            self.verify(evidence, event.config, self.previous, event.reference)
        return AuditReceipt(ref=self.audit(evidence, dict(event=event.model_dump())), event=event)

    def verify(self, evidence, config, expected, confirmation):
        self.permit(evidence, "activate")
        record = self.approval()
        require(expected == self.previous and config == self.config.ref and confirmation == record["ref"]
                and now() < datetime.fromisoformat(record["deadline"]), "Activation not approved")
        return ActivationConfirmation(config=config, expected_current=expected, actor_ref=self.actor,
                                      confirmation_ref=confirmation, expires_at=datetime.fromisoformat(record["deadline"]))

    def approval(self):
        from .local_02_ontop import artifact

        record = read_record(artifact(CONSENT, self.config))
        issued = datetime.fromisoformat(record["issued"])
        require(self.activation and record["scope"] == self.activation and not REVOKED.exists()
                and not artifact(REVOKED, self.config).exists()
                and issued <= now() < datetime.fromisoformat(record["expires"]) == issued + timedelta(days=365)
                and issued < datetime.fromisoformat(record["deadline"]) <= issued + timedelta(minutes=30),
                "Missing, changed, expired or revoked AP-04 approval")
        return record


def receipt_path(ref):
    require(re.fullmatch(r"local\.audit\.[0-9a-f]{64}", ref) is not None, "Untrusted receipt name")
    return STORE / (ref + ".dpapi")


def check_audit(ports, status):
    ref = status.activation_event_ref
    event = read_record(receipt_path(ref))
    body = event["event"]
    require(ref == "local.audit." + digest(event) and event["actor"] == body["actor_ref"] == ports.actor
            and body["kind"] == "ACTIVATION_AUTHORIZED" and body["config"] == status.ref.model_dump()
            and body["dependency_digest"] == digest(status.dependencies.model_dump(mode="json"))
            and body["reference"] == ports.approval()["ref"], "Activation receipt unavailable")


def probe_candidate(ports, service):
    from cognitive_platform.domains.c_resources.c2_query import compile_query, normalize
    from . import local_02_ontop as host

    evidence = ports.active.evidence
    config = service.export_candidate(evidence, ports.config.ref)
    require(config == ports.config, "Candidate export differs")
    row = host.session_for(config)
    client = host.adapter(None, LIMITS, config)
    probes = []
    for limited in (True, False):
        ports.select_range(limited)
        for operation in ("LIST", "COUNT"):
            request = request_for(config.ref, operation)
            scope = ports.resolve(evidence, ports.context, request)
            compiled = compile_query(config, request.query, scope, LIMITS)
            submitted = fingerprint(compiled.sparql)
            before = set(host.receipts(row["session"], submitted))
            payload = client._fetch(host.endpoint(row), compiled.sparql, LIMITS.timeout)
            result = normalize(payload, compiled, edge=False)
            compare(result, operation, ports.expected)
            sql = host.reformulation(row, submitted, before)
            check_bounds(sql, [key for key, _ in ports.allowed], operation)
            probes.append(dict(operation=operation, scope=scope.scope_ref, submitted=submitted, sql=fingerprint(sql)))
            print("Candidate", operation, len(ports.allowed), submitted, fingerprint(sql), flush=True)
    return dict(session=row["session"], config=config.ref.model_dump(), probes=probes)


def check_bounds(sql, keys, operation):
    """Certify the observed Ontop 5.5 equality join, failing closed on any new plan shape."""
    statement = " ".join(sql[sql.index("SELECT "):].split())
    base, _, tail = statement.partition(" ORDER BY ")
    key_rows = re.findall(r"\(SELECT '([A-Z0-9-]+)' AS (`shift_id\w+`) FROM \(SELECT 1 \) tdummy \)", base)
    require(sorted(k for k, _ in key_rows) == sorted(keys) and len({v for _, v in key_rows}) == 1,
            "Unexpected bound keys")
    col = key_rows[0][1]
    values = r"\(" + "UNION ALL ".join(re.escape(f"(SELECT '{key}' AS {col} FROM (SELECT 1 ) tdummy )")
                                        for key, _ in key_rows) + r"\)"
    if operation == "COUNT":
        pattern = (rf"SELECT COUNT\(DISTINCT\((v\d+)\.{col}\)\) AS `v\d+` FROM {values} \1, "
                   rf"`work_center_shifts` (v\d+) WHERE \1\.{col} = \2\.`shift_id`")
        require(not tail, "Unexpected COUNT ordering")
    else:
        pattern = (rf"SELECT (v\d+)\.`shift_id` AS `shift_id\w+`, \1\.`shift_name` AS `shift_name\w+` "
                   rf"FROM `work_center_shifts` \1, {values} (v\d+) WHERE \1\.`shift_id` = \2\.{col}")
        require(tail.startswith("CONCAT(") and tail.endswith(f" LIMIT {LIMITS.rows + 1}")
                and not re.search(r"\b(?:UNION|SELECT|WHERE)\b|;", tail.replace("';'", "")), "Unexpected LIST ordering")
    require(re.fullmatch(pattern, base) is not None, "No exact pushed key join")


def approve(ports, status):
    import ctypes
    import subprocess

    from .local_02_ontop import artifact

    target = artifact(CONSENT, ports.config)
    require(not REVOKED.exists() and not artifact(REVOKED, ports.config).exists()
            and not target.exists(), "Review existing AP-04 decision")
    name = subprocess.run([ap3.WINDOWS / "whoami.exe"], capture_output=True, text=True, check=True).stdout.strip()
    message = (
        f"本机用户 {name}  ·  应用 {ports.auth.app.subject}\n"
        f"MySQL {HOST}:3306 / {METADATA}  ·  实例 {fingerprint(ports.active.instance)[:12]}\n"
        f"A1 {ASSET}  ·  B1 1.2.0  ·  审核 1 / 生效 1\n"
        f"A5 {ap3.TARGET}  ·  修订 1 / 发布代 1\n"
        f"C1 {ap3.RESOURCE.resource_id}@1  ·  只读事实\n"
        f"C2 原指针 {ports.previous.revision if ports.previous else '无'} → VALIDATED 修订 {status.ref.revision}\n"
        f"配置 SHA-256 {status.ref.digest}\n"
        f"Ontop {status.binding.ontop_version}  ·  {status.binding.instance_ref}\n\n"
        "请确认无其他写者，批准 30 分钟内激活上述本机配置一次。仅限本机受控 LIST、COUNT，"
        "五键 SHIFT-WC-N1/N2/N3/S1/S2 及 N1/N2 子集，保留本机审计。"
        "证明 365 天内有效，可提前撤销。仅在当前部署和上游授权仍有效时使用。"
    )
    require(ctypes.windll.user32.MessageBoxW(None, message, "T04-05E · AP-04 本机 C2 激活确认",
                                            0x40000 | 0x10000 | 0x100 | 0x24) == 6, "Activation declined")
    issued = now()
    require(ports.auth.authenticate(ports.active.evidence) == ports.context, "Delegation expired")
    persist(target, dict(scope=ports.activation, ref="local.ap04." + uuid4().hex, issued=issued.isoformat(),
                          deadline=min(issued + timedelta(minutes=30), ports.auth.expiry).isoformat(),
                          expires=(issued + timedelta(days=365)).isoformat()))


def control(mode, deps, db, config, previous=None):
    from . import local_02_ontop as host

    ports = LocalPorts(deps, config)
    ports.previous = previous
    auth, evidence = ports.auth, ports.active.evidence
    allow(auth, "read", "query", "audit")
    host.check_components()
    if mode == "validate":
        allow(auth, "provision")
        service = runtime(deps, db, ports, None)
        pointer = service.get_runtime_pointer(evidence, KEY)
        require(pointer.current == previous and pointer.last_revision == config.ref.revision, "Unexpected validation pointer")
        proof = probe_candidate(ports, service)
        target = host.artifact(host.PROOF, config)
        if not target.exists():
            persist(target, proof)
        require(read_record(target) == proof, "Changed deployment proof")
    deployment = host.LocalDeployment(config)
    service = runtime(deps, db, ports, host.adapter(deployment, LIMITS))
    status = inspect_slot(service, evidence, config, previous)
    require(status, "Missing runtime candidate")
    if mode == "validate" and status.status in ("PREPARED", "FAILED"):
        check_serial(ports.active.instance)
        allow(auth, "validate")
        status = service.validate_runtime_config(evidence, config.ref)
        require(inspect_slot(service, evidence, config, previous) == status, "Validation not persisted")
    require(status.status in ("VALIDATED", "ACTIVE") and status.binding is not None, "No validated deployment")
    expected = deployment.resolve(config, deps.observe(evidence, KEY).connection)
    require(expected and expected.binding == status.binding, "Deployment mismatch")
    print(status.status, status.binding.model_dump_json(), flush=True)
    bind_scope(ports, status)
    if mode == "validate":
        return
    if mode == "activate" and status.status == "VALIDATED":
        check_serial(ports.active.instance)
        if not host.artifact(CONSENT, config).exists():
            approve(ports, status)
        decision = ports.approval()
        check_serial(ports.active.instance)
        require(inspect_slot(service, evidence, config, previous) == status, "Pointer changed before confirmation")
        allow(auth, "activate")
        try:
            status = service.activate_runtime_config(evidence, config.ref, expected_current=previous,
                                                     confirmation=decision["ref"])
        finally:
            for policy in auth.policy.values():
                policy.pop(("c2.activate", "c2.runtime"), None)
    require(status.status == "ACTIVE" and inspect_slot(service, evidence, config) == status, "Inactive slot")
    check_audit(ports, status)
    print("ACTIVE", status.activation_event_ref, ports.approval()["issued"], flush=True)
    if mode == "verify":
        verify_queries(service, ports, status, deployment, db)
    require(inspect_slot(service, evidence, config) == status, "Pointer or binding changed")
    ap3.check_upstream(ports.active)
    db.check()
    print("C2 permissions baseline, R2 and AP-03 rechecked", flush=True)


def bind_scope(ports, status):
    ports.activation = dict(actor=ports.actor, instance=fingerprint(ports.active.instance),
                            deployment=status.binding.model_dump(), facts=ap3.FACTS,
                            expected_current=ports.previous.model_dump() if ports.previous else None,
                            release=status.dependencies.mapping_approval_ref, operations=["LIST", "COUNT"],
                            ranges=[[k for k, _ in ports.facts], [k for k, _ in ports.facts[:2]]])


def verify_queries(service, ports, status, deployment, db):
    from . import local_02_ontop as host

    evidence = ports.active.evidence
    row = deployment.row
    for limited in (False, True):
        ports.select_range(limited)
        for operation in ("LIST", "COUNT"):
            request = request_for(status.ref, operation)
            probe, = (p for p in deployment.proof["probes"]
                      if p["scope"] == ports.scope and p["operation"] == operation)
            before = set(host.receipts(row["session"], probe["submitted"]))
            ports.approval()
            result = service.execute_semantic_query(evidence, request)
            require(result.call_id == request.call_id and result.config == status and result.scope_ref == ports.scope
                    and not result.has_more and result.submitted_sparql_digest == probe["submitted"], "Query mismatch")
            compare(result.rows, operation, ports.expected)
            sql = host.reformulation(row, probe["submitted"], before)
            keys = [k for k, _ in ports.allowed]
            check_bounds(sql, keys, operation)
            require(fingerprint(sql) == probe["sql"], "Different reformulation")
            ports.approval()
            record = dict(request=request.model_dump(), keys=keys, proof=probe, instance=status.binding.instance_ref,
                          release=status.dependencies.mapping_approval_ref, resources=[r.model_dump() for r in
                          status.dependencies.resources], result=digest([{k: v.model_dump() for k, v in r.items()}
                                                                       for r in result.rows]))
            receipt = ports.audit(evidence, record)
            print("query", request.call_id, operation, len(keys), record["result"], receipt, flush=True)

    def denied(label, code, request):
        start = len(ports.receipts)
        try:
            service.execute_semantic_query(evidence, request)
        except (AuthorizationDenied, C2Error) as error:
            actual = "DENIED" if isinstance(error, AuthorizationDenied) else error.code
            require(actual == code, "Different denial")
        else:
            raise ValueError("Negative query succeeded")
        if len(ports.receipts) == start:
            ports.audit(evidence, dict(denial=label, code=code, request=request.model_dump()))
        print("denied", label, code, request.call_id, ports.receipts[-1], flush=True)

    denied("outside", "SCOPE_UNENFORCEABLE",
           request_for(status.ref, "LIST", ports.template.format(shift_id=ports.facts[-1][0])))
    unknown = status.ref.model_copy(update={"revision": status.ref.revision + 1})
    denied("revision", "CONFIG_NOT_FOUND", request_for(unknown, "LIST"))
    if ports.previous:
        denied("superseded", "CONFIG_NOT_ACTIVE", request_for(ports.previous, "LIST"))
    denied("digest", "CONFIG_NOT_FOUND", request_for(status.ref.model_copy(update={"digest": "0" * 64}), "COUNT"))
    ports.expires = now() - timedelta(seconds=1)
    denied("expired", "QUERY_DENIED", request_for(status.ref, "COUNT"))
    ports.select_range(True)
    for principal, kind in ((ports.auth.user, "user"), (ports.auth.app, "app")):
        policy = ports.auth.policy[principal]
        for action, code in (("c2.range", "QUERY_DENIED"), ("c2.query", "DENIED")):
            saved = policy.pop((action, "c2.runtime"))
            try:
                opened = db.opened
                denied(kind + "." + action, code, request_for(status.ref, "LIST"))
                if action == "c2.query":
                    require(opened == db.opened, "Denied query reached C2 storage")
            finally:
                policy[action, "c2.runtime"] = saved
    require(independent(ports.active) == ports.facts, "Independent facts changed")
    check_audit(ports, status)
    print("verified", len(ports.receipts), "local receipts")


def main():
    import msvcrt

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("inspect", "prepare", "serve", "validate", "activate", "verify"),
                        default="inspect", nargs="?")
    parser.add_argument("--confirm-local-development", action="store_true", required=True)
    mode = parser.parse_args().mode
    try:
        if mode in ("inspect", "verify") and (STORE / "05f-daily.dpapi").exists():
            from .local_02_recovery import read_current

            read_current(mode)
            return 0
        if mode == "serve":
            serve_candidate()
            return 0
        with (STORE / "r2-serial.lock").open("a+b") as lock:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            deps, config = upstream()
            db = connect_runtime(deps.mapping.activation.instance, enroll=mode == "prepare")
            check_serial(deps.mapping.activation.instance)
            if mode == "prepare":
                prepare(deps, db, config)
            elif mode == "inspect":
                allow(deps.mapping.authority, "read")
                service = runtime(deps, db, None, None)
                print(service.get_runtime_pointer(deps.mapping.evidence, KEY).model_dump_json())
            else:
                control(mode, deps, db, config)
    except Exception as error:
        reason = getattr(error, "code", type(error).__name__)
        if type(error) is ValueError and re.fullmatch(r"[A-Za-z0-9 ,.-]{1,96}", str(error)):
            reason = str(error)
        print("Local runtime stopped", reason, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
