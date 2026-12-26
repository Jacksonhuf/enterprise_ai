"""Explicit AP-03 local A5 registration, approval and standalone publication."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta
import json
import subprocess
import sys
from uuid import uuid4

from cognitive_platform.domains.a_assets import a5_mysql
from cognitive_platform.domains.a_assets.a5_model import (
    A5Error, Anchor, Candidate, ClassItem, DataItem, Resource, candidate_digest,
)
from cognitive_platform.domains.a_assets.a5_service import A5Service, C1StructureReader
from cognitive_platform.domains.a_assets.a5_validation import structure_digest
from cognitive_platform.domains.a_assets.be11_professional import EffectiveVersions
from cognitive_platform.domains.c_resources import c1_mysql
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c1_structure import MySQLRelationReader
from cognitive_platform.shared.errors import AuthorizationDenied

from .initialize import ROOT, digest, json_bytes, load
from .local_02_accounts import DOMAINS, HOST, METADATA, PORT, STORE, WINDOWS, account, admin
from .local_02_activation import (
    ASSET, DIGEST, MEMBER, REF, VERSION, LocalActivation, binding, check_serial, environment, fingerprint,
    grants, now, persist, read_record, sealed_bytes,
)
from .local_02_dev import Connections, RESOURCE_IDS, SOURCE_IDS, verify_connection
from .validation.checks import require


TABLES = ("a5_mapping", "a5_mapping_revision", "a5_mapping_formal")
USER = account("a5")
PRINCIPAL = f"'{USER}'@'{HOST}'"
CREDENTIAL = STORE / "05d-a5.dpapi"
APPROVAL = STORE / "05d-approval.dpapi"
REVOKED = STORE / "05d-approval.revoked"
TARGET = "t04-work-center-shift-name"
GRAPH_TARGET = "t04-bom-line-alternatives"
RESULT_TARGET = "t04-otd-result"
STOCK_TARGET = "t04-stock-facts"
EVIDENCE_TARGET = "t04-substitution-evidence"
GRAPH_APPROVAL = STORE / "05f-graph-approval.dpapi"
GRAPH_REVOKED = STORE / "05f-graph-approval.revoked"
RESOURCE = Resource(source_id=SOURCE_IDS["facts"], source_revision=1, resource_id=RESOURCE_IDS["facts"], revision=1)
RESOURCE_SCOPE = f"c1/resource/{RESOURCE.resource_id}"
SOURCE_SCOPE = f"c1/source/{RESOURCE.source_id}"
REVIEW_REF = "local.r2.06320b808ee943969cab550989f6ce01"
NATIVE = "7c0b5f47a0497b3981b9d73d530b65e6c2c6437236ab7c12358df23f7a6df60b"
STRUCTURE = "37ecf0428a9f03eba3b645d236467b6f137db081614bb07c304ad4e3e31dde1f"
CANDIDATE = "97a81510f84b387899e392d1140b0a34de65ad7318e697ada5eb2a2370b0d931"
FACTS = "a1e881baaecc31cd87bb85f7059c34f4aa826aa7d402e4e19932672e025c9776"


class MappingConnections(Connections):
    domains = {"a5": (METADATA, dict.fromkeys(TABLES, ("SELECT",)))}


def prepare_account(instance):
    check_serial(instance)
    require(admin("SELECT @@general_log, @@log_raw, @@mandatory_roles, @@lower_case_table_names;", "settings")
            == [("0", "0", "", "1")], "Unexpected MySQL settings")
    plugins = admin("SELECT PLUGIN_NAME FROM information_schema.PLUGINS WHERE PLUGIN_TYPE='AUDIT' "
                    "AND PLUGIN_STATUS='ACTIVE';", "audit")
    require({row[0] for row in plugins} <= {"sha2_cache_cleaner", "mysqlx_cache_cleaner"}, "Unknown audit plugin")
    existing = admin(f"SELECT Host, account_locked FROM mysql.user WHERE User='{USER}';", "A5 account")
    require(not existing and not CREDENTIAL.exists(), "Existing A5 identity requires inspection")
    receipt = admin(f"CREATE USER {PRINCIPAL} IDENTIFIED BY RANDOM PASSWORD ACCOUNT LOCK;", "A5 enrollment")
    require(len(receipt) == 1 and receipt[0][:2] == (USER, HOST) and receipt[0][2], "Missing enrollment receipt")
    persist(CREDENTIAL, dict(instance=fingerprint(instance), user=USER, password=receipt[0][2]))
    credentials(instance)
    for table in TABLES:
        admin(f"GRANT SELECT ON {METADATA}.{table} TO {PRINCIPAL};", "A5 read access")
    admin(f"ALTER USER {PRINCIPAL} ACCOUNT UNLOCK;", "A5 enrollment completion")


def credentials(instance):
    entry = read_record(CREDENTIAL)
    require(entry["instance"] == fingerprint(instance) and entry["user"] == USER, "Different A5 enrollment")
    return {"uuid": instance, "passwords": {"a5": {"password": entry["password"], "staged": False}}}


def candidate():
    iri = "urn:enterprise-cognitive-platform:supply-chain#"
    model = VERSION.model
    value = Candidate(
        name="T04 ShiftDef name preflight", kind="RELATIONAL",
        b1=Anchor(domain=model.domain, model=model.model, version=VERSION.version, digest=DIGEST),
        resources=(RESOURCE,), items=(
            ClassItem(item_id="shift", iri=iri + "ShiftDef", resource_id=RESOURCE.resource_id,
                      keys=("shift_id",), template="https://example.invalid/t04/supply-chain/ShiftDef/{shift_id}"),
            DataItem(item_id="shift-name", subject="shift", iri=iri + "shift_name",
                     column="shift_name", datatype="string"),
        ),
    )
    require(candidate_digest(value) == CANDIDATE, "Candidate differs from AP-03")
    return value


def catalog_ids(connections, *, verification=False):
    # A5Service.list requires a bounded ID set. The local A5 scope provider reads identifiers only.
    with connections("a5") as connection, connection.cursor() as cursor:
        if verification:
            ids = (TARGET, GRAPH_TARGET, RESULT_TARGET, STOCK_TARGET, EVIDENCE_TARGET)
            cursor.execute("SELECT mapping_id FROM a5_mapping WHERE mapping_id IN (%s,%s,%s,%s,%s) ORDER BY mapping_id",
                           ids)
        else:
            # Keep the original duplicate guard for registration, approval and publication.
            cursor.execute("SELECT mapping_id FROM a5_mapping ORDER BY mapping_id LIMIT 6")
        return tuple(bytes(row[0]).decode("ascii") for row in cursor.fetchall())


def check_upstream(activation):
    reviews, events = activation.inspect()
    require(len(reviews) == len(events) == 1 and reviews[0]["revision"] == 1
            and events[0].revision == 1 and events[0].version.review_ref == REVIEW_REF, "B1/A6 history differs")
    activation.verify_review(reviews)
    activation.verify_event(events[0])


def check_facts(connections):
    with connections("facts_ro") as connection, connection.cursor() as cursor:
        cursor.execute("SELECT shift_id, shift_name FROM work_center_shifts ORDER BY shift_id")
        rows = cursor.fetchall()
    require(len(rows) == len({row[0] for row in rows}) == 5 and digest(json_bytes(rows)) == FACTS,
            "Independent shift facts differ from AP-03")
    return [row[0] for row in rows]


def setup(*, prepare=False):
    config, authority, member = environment()
    activation = LocalActivation(config, authority, member)
    check_upstream(activation)
    ddl = (ROOT / "package/metadata/02-reused-migrations.sql").read_text(encoding="utf-8")
    for domain in ("c1", "facts_ro"):
        verify_connection(activation.read, domain, ddl)
    keys = check_facts(activation.read)
    if prepare and not CREDENTIAL.exists():
        prepare_account(config["uuid"])
    connections = MappingConnections(credentials(config["uuid"]), readonly=True)
    verify_connection(connections, "a5", ddl)
    return activation, connections, keys


def select_mapping(rows):
    matches = []
    for row in rows:
        value = row.candidate
        if candidate_digest(value) == CANDIDATE:
            require(row.structure_digest == STRUCTURE and value == candidate(), "Stored binding differs")
            matches.append(row)
        elif row.mapping_id == TARGET or any(item.iri == candidate().items[0].iri for item in value.items):
            raise ValueError("Conflicting mapping ID or ShiftDef mapping")
    require(len(matches) <= 1, "Multiple exact candidates")
    return matches[0] if matches else None


def release_generation(release, snapshot):
    if release is None:
        return 0
    require(snapshot is not None and release.mapping_id == snapshot.mapping_id
            and release.revision == snapshot.revision and release.status == "PUBLISHED",
            "Different or revoked formal snapshot")
    return release.generation


def approval_scope(activation, snapshot, generation):
    identity = binding(activation.authority, activation.instance)
    return dict(user=identity["user"], application=identity["application"], instance=identity["instance"],
                database=METADATA, action="AP-03.a5.publish", mapping_id=snapshot.mapping_id,
                revision=snapshot.revision, candidate=candidate_digest(snapshot.candidate),
                structure=snapshot.structure_digest, generation=generation, resource=RESOURCE.model_dump(),
                native=NATIVE, model=snapshot.candidate.b1.model_dump(), asset=ASSET, review_ref=REVIEW_REF,
                review_revision=1, activation_revision=1, template=snapshot.candidate.items[0].template)


def verify_approval(record, expected, *, writing):
    issued = datetime.fromisoformat(record["issued"])
    deadline = datetime.fromisoformat(record["write_until"])
    expiry = datetime.fromisoformat(record["valid_until"])
    current = now()
    require(record["scope"] == expected and record["decision"] == "APPROVED" and not REVOKED.exists()
            and issued <= current < expiry == issued + timedelta(days=365)
            and issued < deadline <= issued + timedelta(minutes=30) and (not writing or current < deadline),
            "Mapping approval unavailable, expired or changed")
    return record["reference"]


def approve(activation, snapshot, generation):
    import ctypes

    require(not APPROVAL.exists() and not REVOKED.exists(), "Existing approval needs verification")
    scope = approval_scope(activation, snapshot, generation)
    name = subprocess.run([WINDOWS / "whoami.exe"], capture_output=True, text=True, check=True).stdout.strip()
    message = (
        f"Windows 用户 {name}  ·  应用 {activation.authority.app.subject}\n"
        f"本机 {HOST}:{PORT}/{METADATA}  ·  实例 {scope['instance'][:12]}\n\n"
        f"Mapping {snapshot.mapping_id}  ·  修订 {snapshot.revision}  ·  当前发布代 {generation}\n"
        f"候选 SHA-256 {scope['candidate']}\n"
        f"仅 ShiftDef(shift_id) 和 shift_name\n{scope['template']}\n\n"
        f"B1 supply-chain/supply-chain@1.2.0  ·  审核 1，A6 生效 1\n"
        f"包 {DIGEST}\nA1 {ASSET}\n"
        f"C1 {RESOURCE.source_id}@1 / {RESOURCE.resource_id}@1\n"
        f"结构绑定 {STRUCTURE}\n\n"
        "请确认本人担任本机 Mapping 专业批准人，批准上述实际候选，并授权应用在 30 分钟内"
        "按当前代独立发布一次。确认操作期间无其他写者。批准证明保留 365 天，可提前撤销。"
        "本次不启动 C2 或 Ontop。"
    )
    require(ctypes.windll.user32.MessageBoxW(None, message, "T04-05D · AP-03 本机 Mapping 专业批准",
                                            0x40000 | 0x10000 | 0x100 | 0x24) == 6, "Approval declined")
    issued = now()
    require(activation.authority.authenticate(activation.evidence) is not None, "Local identity expired")
    persist(APPROVAL, dict(scope=scope, reference="local.ap03." + uuid4().hex, decision="APPROVED",
                           issued=issued.isoformat(), valid_until=(issued + timedelta(days=365)).isoformat(),
                           write_until=min(issued + timedelta(minutes=30), activation.authority.expiry).isoformat()))


@contextmanager
def temporary_access(connections, authority, action, mapping_id):
    require(mapping_id in (TARGET, GRAPH_TARGET), "Unexpected write scope")
    approval, revoked, resource_scope = APPROVAL, REVOKED, RESOURCE_SCOPE
    if mapping_id == GRAPH_TARGET:
        approval, revoked, resource_scope = GRAPH_APPROVAL, GRAPH_REVOKED, "c1/resource/t04-supply-chain-graph"
        require(authority.graph() and f"a5.{action}" in authority.extra and now() < authority.deadline,
                "Missing temporary graph authorization")
    tables = {"create": TABLES[:2], "publish": TABLES[2:]}[action]
    original = grants(connections, "a5")
    baseline = {f"GRANT SELECT ON {METADATA}.{table} TO {USER}@{HOST}" for table in TABLES}
    require(original == baseline | {f"GRANT USAGE ON *.* TO {USER}@{HOST}"}, "A5 grants drifted")
    expected = original.copy()
    for table in tables:
        target = f"ON {METADATA}.{table} TO {USER}@{HOST}"
        expected.remove(f"GRANT SELECT {target}")
        expected.add(f"GRANT SELECT, INSERT {target}")
    check_serial(connections.config["uuid"])
    original_revoked = authority.revoked
    if action == "publish":
        seal = sealed_bytes(approval)
        deadline = datetime.fromisoformat(read_record(approval)["write_until"])
        authority.revoked = lambda: (original_revoked() or revoked.exists() or now() >= deadline
                                     or sealed_bytes(approval) != seal)
    attempted = []
    try:
        for table in tables:
            attempted.append(table)
            admin(f"GRANT INSERT ON {METADATA}.{table} TO {PRINCIPAL};", "A5 temporary permission")
        require(grants(connections, "a5") == expected, "Unexpected A5 grants")
        check_serial(connections.config["uuid"])
        authority.allow(f"a5.{action}", "a5.mapping", f"a5/mapping/{mapping_id}", resource_scope)
        yield
    finally:
        authority.revoked = original_revoked
        for policy in authority.policy.values():
            policy.pop((f"a5.{action}", "a5.mapping"), None)
        failures = []
        for table in reversed(attempted):
            try:
                admin(f"REVOKE INSERT ON {METADATA}.{table} FROM {PRINCIPAL};", "A5 permission cleanup")
            except (ValueError, OSError, subprocess.SubprocessError):
                failures.append(table)
        require(grants(connections, "a5") == original and not failures, "Inspect A5 temporary permission cleanup")


class LocalMapping:
    def __init__(self, activation, connections, keys):
        self.activation, self.connections, self.keys = activation, connections, keys
        self.authority, self.evidence = activation.authority, activation.evidence
        self.value = candidate()
        self.authority.allow("c1.read", "c1.metadata", SOURCE_SCOPE, RESOURCE_SCOPE,
                             f"c1/resource/{RESOURCE_IDS['erp']}")
        self.authority.allow("c1.structure.read", "c1.metadata", SOURCE_SCOPE, RESOURCE_SCOPE,
                             f"{SOURCE_SCOPE}/revision/1", f"{RESOURCE_SCOPE}/revision/1")

        def connect(source, database):
            if (source.credential_ref, source.host, source.port, database) != (
                    "T04R1.FACTS_RO", HOST, PORT, DOMAINS["facts_ro"][0]):
                raise AuthorizationDenied()
            return activation.read("facts_ro")

        self.c1 = C1Service(c1_mysql.MySQLRepository(lambda: activation.read("c1")),
                            relation_reader=MySQLRelationReader(connect), **activation.providers)
        self.structure = C1StructureReader(self.c1)
        self.reader = self.service(connections)

    def service(self, connections):
        active = self.activation
        effective = EffectiveVersions(active.assets, active.life, active.approval)
        return A5Service(a5_mysql.MySQLRepository(lambda: connections("a5")), b1=active.b1, c1=self.c1,
                         structure=self.structure, publication_version=effective.resolve, **active.providers)

    def inspect(self, *, verification=False):
        ids = catalog_ids(self.connections, verification=verification)
        require(not set(ids) - {TARGET, GRAPH_TARGET, RESULT_TARGET, STOCK_TARGET, EVIDENCE_TARGET}, "Additional catalog IDs require explicit read scope before deduplication")
        self.authority.allow("a5.read", "a5.mapping", f"a5/mapping/{TARGET}", RESOURCE_SCOPE)
        rows = self.reader.list(self.evidence, (TARGET,))
        require({row.mapping_id for row in rows} == set(ids) - {GRAPH_TARGET, RESULT_TARGET, STOCK_TARGET, EVIDENCE_TARGET}, "Directory changed or contains unverified mappings")
        snapshot = select_mapping(rows)
        mapping_id = snapshot.mapping_id if snapshot else TARGET
        if snapshot is None:
            try:
                self.reader.get(self.evidence, mapping_id)
            except A5Error as error:
                require(error.code == "NOT_FOUND", "A5 read failed")
            else:
                raise ValueError("Unlisted candidate")
        else:
            require(self.reader.get(self.evidence, mapping_id, revision=snapshot.revision) == snapshot,
                    "Stored revision changed")
        release = self.reader.get_formal_revision(self.evidence, mapping_id)
        release_generation(release, snapshot)
        return snapshot, release

    def validate(self, mapping_id):
        row = self.c1.get_resource(self.evidence, RESOURCE.resource_id, source_ids=(RESOURCE.source_id,),
                                   related_ids=(RESOURCE_IDS["erp"],))
        batch = load("package/manifest.json")["observation"]["batch"]
        require(row["supply_mode"] == "HELD" and row["revision"] == RESOURCE.revision
                and row["origins"] == [{"resource_id": RESOURCE_IDS["erp"], "batch_id": batch}],
                "C1 holding or origin changed")
        relation = self.structure.read(self.evidence, RESOURCE)
        require(relation is not None and relation.native_digest == NATIVE
                and (relation.database, relation.table) == ("cognitive_platform_data", "work_center_shifts")
                and structure_digest({RESOURCE.resource_id: relation}) == STRUCTURE, "C1 structure changed")
        self.authority.allow("a5.validate", "a5.mapping", f"a5/mapping/{mapping_id}", RESOURCE_SCOPE)
        require(self.reader.validate(self.evidence, mapping_id, self.value) == (), "Invalid A5 candidate")

    def denied_publish(self, snapshot, release, *, verification=False):
        mapping_id = snapshot.mapping_id
        for principal in (self.authority.app, self.authority.user):
            policy = self.authority.policy[principal]
            policy["a5.publish", "a5.mapping"] = frozenset((f"a5/mapping/{mapping_id}", RESOURCE_SCOPE))
            try:
                before = self.connections.opened
                try:
                    self.reader.publish(self.evidence, mapping_id, snapshot.revision,
                                        expected_generation=release_generation(release, snapshot))
                except AuthorizationDenied:
                    require(self.connections.opened == before, "Denied call reached A5 storage")
                else:
                    raise ValueError("Single-principal publication accepted")
            finally:
                policy.pop(("a5.publish", "a5.mapping"))
            require(self.inspect(verification=verification) == (snapshot, release),
                    "Formal state changed during denial check")

    def write(self, snapshot, release):
        require(release is None, "Refuse to replace a release")
        action = "create" if snapshot is None else "publish"
        mapping_id = snapshot.mapping_id if snapshot else TARGET
        if snapshot:
            scope = approval_scope(self.activation, snapshot, release_generation(release, snapshot))
            verify_approval(read_record(APPROVAL), scope, writing=True)
        check_upstream(self.activation)
        self.validate(mapping_id)
        writer = self.service(MappingConnections(self.connections.config, readonly=False))
        try:
            with temporary_access(self.connections, self.authority, action, mapping_id):
                require(self.inspect() == (snapshot, release), "State changed before write")
                if snapshot is None:
                    require(not APPROVAL.exists(), "Prior approval without candidate")
                    writer.create(self.evidence, mapping_id, self.value)
                else:
                    verify_approval(read_record(APPROVAL), scope, writing=True)
                    writer.publish(self.evidence, mapping_id, snapshot.revision, expected_generation=scope["generation"],
                                   expected_candidate_digest=scope["candidate"], expected_asset_id=ASSET)
        except Exception:
            self.inspect()  # Resolve uncertain state without replaying a non-idempotent operation.
            raise
        current, formal = self.inspect()
        if snapshot is None:
            require(current is not None and formal is None, "Unexpected state after registration")
        else:
            require(current == snapshot and formal is not None and formal.generation == scope["generation"] + 1,
                    "Unexpected state after publication")
        return current, formal

    def run(self, mode, phase):
        snapshot, release = self.inspect(verification=mode == "verify")
        self.validate(snapshot.mapping_id if snapshot else TARGET)
        before = dict(revision=snapshot.revision if snapshot else None,
                      formal=release.model_dump() if release else None)
        denials = 0
        if mode == "apply" and phase == "register" and snapshot is None:
            snapshot, release = self.write(None, None)
        if mode == "approve":
            require(snapshot is not None and release is None, "Expected a registered, unpublished candidate")
            check_serial(self.activation.instance)
            approve(self.activation, snapshot, release_generation(release, snapshot))
            require(self.inspect() == (snapshot, release), "State changed during approval")
        if mode == "apply" and phase == "publish" and release is None:
            require(snapshot is not None, "Missing approved snapshot")
            self.denied_publish(snapshot, release)
            denials += 2
            snapshot, release = self.write(snapshot, release)
        if mode == "verify" or phase == "publish":
            require(release is not None, "Formal release missing")
        approval_ref = None
        if snapshot:
            self.denied_publish(snapshot, release, verification=mode == "verify")
            denials += 2
            if APPROVAL.exists():
                record = read_record(APPROVAL)
                approved_generation = record["scope"]["generation"]
                require(approved_generation == 0 and (not release or release.generation == approved_generation + 1),
                        "Release does not match the approved initial generation")
                expected = approval_scope(self.activation, snapshot, approved_generation)
                approval_ref = verify_approval(record, expected, writing=False)
        if release:
            require(self.reader.get_effective_revision(self.evidence, snapshot.mapping_id) == release,
                    "Formal pointer changed")
            self.authority.allow("a5.derive", "a5.mapping", f"a5/mapping/{snapshot.mapping_id}", RESOURCE_SCOPE)
            data = self.reader.derivation_input(self.evidence, snapshot.mapping_id, revision=release.revision)
            require(data.snapshot == snapshot and len(data.relations) == len(data.members) == 1
                    and data.relations[0].native_digest == NATIVE and data.members[0][2] == MEMBER,
                    "Formal derivation input differs")
            require(approval_ref is not None, "No independent local approval for existing release")
        check_upstream(self.activation)
        require(self.inspect(verification=mode == "verify") == (snapshot, release), "State changed during verification")
        return dict(before=before, mapping_id=snapshot.mapping_id if snapshot else TARGET,
                    revision=snapshot.revision if snapshot else None, candidate=CANDIDATE,
                    native=NATIVE, structure=STRUCTURE, approval=approval_ref,
                    formal=release.model_dump() if release else None, release_ref=release.approval_ref if release else None,
                    facts=FACTS, keys=self.keys, single_principal_denials=denials)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "apply", "approve", "verify"), nargs="?", default="preflight")
    parser.add_argument("--phase", choices=("account", "register", "publish"))
    parser.add_argument("--confirm-local-development", required=True, action="store_true")
    args = parser.parse_args(argv)
    if (args.mode == "apply") != bool(args.phase):
        parser.error("Only apply takes a required phase")
    try:
        if args.mode in ("apply", "approve"):
            import msvcrt

            with (STORE / "r2-serial.lock").open("a+b") as lock:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                result = LocalMapping(*setup(prepare=args.phase == "account")).run(args.mode, args.phase)
        else:
            result = LocalMapping(*setup()).run(args.mode, args.phase)
        print(json.dumps(result))
    except Exception as error:
        reason = str(error) if type(error) is ValueError else getattr(error, "code", type(error).__name__)
        print(f"Local Mapping stopped ({reason})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
