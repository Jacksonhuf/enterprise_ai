"""Opt-in T04-05A-R1 owning-service runner for the enrolled local Windows operator."""

import argparse
from dataclasses import asdict, replace
from datetime import UTC, datetime
from hashlib import sha256
import json
import re
import subprocess
import sys
from uuid import uuid4

import mysql.connector

from cognitive_platform.domains.a_assets import a123_mysql, a6_mysql
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility, SubjectRef
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a5_model import Anchor, Candidate, ClassItem, DataItem, Resource, identifier
from cognitive_platform.domains.a_assets.a5_service import A5Service, C1StructureReader
from cognitive_platform.domains.a_assets.a5_validation import structure_digest
from cognitive_platform.domains.a_assets.a6_service import B1LifecycleAdapter, LifecycleService
from cognitive_platform.domains.b_cognition import b1_mysql
from cognitive_platform.domains.b_cognition.b1_model import B1Error, Member, Model, Version
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.c_resources import c1_mysql
from cognitive_platform.domains.c_resources.c1_model import C1Error, DataSource
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c1_structure import MySQLRelationReader
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied, InternalCallError
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext

from .initialize import ROOT, digest, load
from .local_02_accounts import CONFIG, DOMAINS, HOST, PORT, STORE, account, protected_store
from .local_02_foundation import dry_run
from .metadata.calls import c1_relational, matches_initial_source, matches_location
from .ontology.v1_2 import canonical_turtle
from .validation.checks import require
from .validation.local_verify import management_layout, query


SOURCE_IDS = {"erp": "t04-erp-mysql", "facts": "t04-facts-mysql"}
RESOURCE_IDS = {"erp": "t04-erp-work-center-shifts", "facts": "t04-facts-work-center-shifts"}
VERSION_KEYS = ("1.1", "1.1.0")


class DevelopmentAuthority:
    """In-process evidence bound to the Windows operator and one runner application."""

    def __init__(self, sid, expiry, revoked):
        self.user = Principal(PrincipalKind.USER, f"dev-only.t04.{sid}")
        self.app = Principal(PrincipalKind.APPLICATION, "dev-only.t04.foundation-runner")
        self.owner = SubjectRef("USER", self.user.subject)
        self._context = SecurityContext(CallMode.DELEGATED, self.user, self.app, "DEV_ONLY.t04-local")
        self.expiry, self.revoked = expiry, revoked
        self.evidence = object()
        self.policy = {self.user: {}, self.app: {}}

    def authenticate(self, evidence):
        if evidence is self.evidence and datetime.now(UTC) < self.expiry and not self.revoked():
            return self._context
        return None

    def grant(self, principal, request):
        allowed = self.policy.get(principal, {}).get((request.action, request.resource), frozenset())
        if (request.scope <= allowed and datetime.now(UTC) < self.expiry and not self.revoked()):
            return Grant(principal, request.action, request.resource, request.scope)
        return None

    def allow(self, action, resource, *scopes):
        for policy in self.policy.values():
            target = action, resource
            policy[target] = policy.get(target, frozenset()) | frozenset(scopes)

    def eligible(self, evidence, subject):
        return self.authenticate(evidence) is not None and subject == self.owner


class Connections:
    domains = DOMAINS

    def __init__(self, config, *, readonly):
        self.config = config
        self.readonly = readonly
        self.opened = 0

    def __call__(self, domain):
        database, _ = self.domains[domain]
        credentials = self.config["passwords"][domain]
        require(credentials["staged"] is False, f"Account preparation incomplete for {domain}")
        connection = mysql.connector.connect(host=HOST, port=PORT, database=database, user=account(domain),
                                             password=credentials["password"], connection_timeout=5,
                                             read_timeout=10, write_timeout=10)
        try:
            with connection.cursor() as cursor:
                actual = query(cursor, "SELECT @@server_uuid, @@port, @@lower_case_table_names, DATABASE(), "
                                       "CURRENT_USER(), CURRENT_ROLE()")
                require(actual == [(self.config["uuid"], PORT, 1, database, f"{account(domain)}@{HOST}", "NONE")],
                        f"Unexpected instance, database or authenticated account for {domain}")
            connection.rollback()
            if self.readonly:
                with connection.cursor() as cursor:
                    cursor.execute("SET SESSION TRANSACTION READ ONLY")
        except BaseException:
            connection.close()
            raise
        self.opened += 1
        return connection


def verify_connection(connections, domain, ddl):
    database, tables = connections.domains[domain]
    with connections(domain) as connection, connection.cursor() as cursor:
        actual = {}
        for row, in query(cursor, "SHOW GRANTS"):
            row = row.replace("`", "")
            match = re.fullmatch(r"GRANT (.+) ON (.+) TO (.+)", row)
            require(match is not None and match[3] == f"{account(domain)}@{HOST}", f"Unexpected grant for {domain}")
            if match[2] != "*.*" or match[1] != "USAGE":
                actual.setdefault(match[2], set()).update(match[1].split(", "))
        require(actual == {f"{database}.{table}": set(grants) for table, grants in tables.items()},
                f"Privileges do not match approved table and column permissions for {domain}")
        if domain in ("b1", "a123", "a6", "c1", "a5"):
            layouts, _ = management_layout(ddl)
            columns = query(cursor, "SELECT TABLE_NAME,COLUMN_NAME,COLUMN_TYPE FROM information_schema.COLUMNS "
                                   "WHERE TABLE_SCHEMA=%s ORDER BY TABLE_NAME,ORDINAL_POSITION", (database,))
            expected = [(table, name, kind) for table in sorted(tables) for name, kind in layouts[table]]
            require(columns == expected, f"Owning tables or columns differ for {domain}")
    return {"account": f"{account(domain)}@{HOST}", "database": database, "tables": len(tables)}


def optional(read):
    try:
        return read()
    except InternalCallError as error:
        if error.code != "NOT_FOUND":
            raise
        return None


def denied(call, connections):
    before = connections.opened
    try:
        call()
    except AuthorizationDenied:
        require(connections.opened == before, "Denied call opened an owning connection")
    else:
        raise ValueError("A negative authorization request was accepted")


def verify_policy(authority, call, connections):
    for principal in (authority.user, authority.app):
        policy = authority.policy[principal]
        authority.policy[principal] = {}
        try:
            denied(lambda: call(authority.evidence), connections)
        finally:
            authority.policy[principal] = policy
    denied(lambda: call(object()), connections)
    denied(lambda: call(None), connections)
    expiry, revoked = authority.expiry, authority.revoked
    try:
        authority.expiry = datetime.min.replace(tzinfo=UTC)
        denied(lambda: call(authority.evidence), connections)
        authority.expiry = expiry
        authority.revoked = lambda: True
        denied(lambda: call(authority.evidence), connections)
    finally:
        authority.expiry, authority.revoked = expiry, revoked
    return ("user_only", "app_only", "forged", "missing", "expired", "revoked")


def run_b1(connections, authority, plan, apply):
    model = Model(plan["domain"], plan["model"])
    version = Version(model, plan["version"])
    ref = ProfessionalRef(AssetKind.B1_MODEL, model.model, model.domain)
    member = Member(plan["member"], (ROOT / "package" / "ontology" / plan["member"]).read_bytes())
    require(member.digest == plan["member_sha256"], "Candidate member digest differs")
    evidence = authority.evidence
    providers = {"identity_provider": authority, "policy_provider": authority}
    for action in ("read", "list_versions", "register"):
        authority.allow(f"b1.{action}", "b1.model", model.scope())
    authority.allow("b1.read", "b1.version", version.scope(), *(Version(model, v).scope() for v in VERSION_KEYS))
    authority.allow("b1.import", "b1.version", version.scope())
    for action in ("a1.read", "a1.register"):
        authority.allow(action, "a1.binding", ref.scope())
    authority.allow("a3.assign", "a1.binding", ref.scope(), authority.owner.scope())

    b1 = B1Service(b1_mysql.MySQLRepository(lambda: connections("b1")), **providers)
    assets = AssetService(a123_mysql.MySQLRepository(lambda: connections("a123")),
                          ProfessionalSources(b1=b1, c1=None, a5=None), directory=authority, **providers)
    life = LifecycleService(a6_mysql.MySQLRepository(lambda: connections("a6")), assets,
                            B1LifecycleAdapter(b1), **providers)
    negatives = verify_policy(authority, lambda proof: b1.import_package(proof, version, (member,)), connections)
    denied(lambda: b1.read_package(evidence, Version(model, "9.9.9")), connections)
    denied(lambda: b1.record_review(evidence, version, "APPROVED"), connections)

    catalog = b1.catalog(evidence, (model,))
    versions = b1.list_versions(evidence, model)["versions"] if catalog else []
    prior = optional(lambda: b1.read_package(evidence, version))
    asset_id = assets.find_by_professional_ref(evidence, ref)
    if asset_id is not None:
        authority.allow("a123.read", "a123.asset", f"a1/asset/{asset_id}")
        require(assets.get_asset(evidence, asset_id).snapshot.ref == ref, "Existing B1 asset binding differs")
    baseline = []
    if any(v in versions for v in VERSION_KEYS):
        from rdflib import Graph

        for v in (v for v in VERSION_KEYS if v in versions):
            package = b1.read_package(evidence, Version(model, v))
            combined = Graph()
            for _, content, _ in package["members"]:
                combined.parse(data=content, format="turtle")
            require(digest(canonical_turtle(combined)) == plan["baseline_rdf_sha256"], "Stored B1 V1.1 baseline differs")
            baseline.append({"version": v, "digest": package["digest"]})
    if prior:
        require(prior["digest"] == plan["package_sha256"], "Existing B1 version has different content")
    if apply:
        if not catalog:
            b1.register(evidence, model, "供应链业务语义候选")
        receipt = b1.import_package(evidence, version, (member,))
        require(receipt["digest"] == plan["package_sha256"], "Candidate receipt digest differs")
        asset_id = assets.register_asset(evidence, ref, responsibility=Responsibility(authority.owner))
    else:
        receipt = None

    state = optional(lambda: b1.read_package(evidence, version))
    result = {"baseline_versions": baseline, "registered": state is not None, "asset_id": asset_id,
              "authorization_denied": (*negatives, "wrong_version", "unapproved_review")}
    if state:
        require(state["digest"] == plan["package_sha256"] and state["members"] == [
            (member.name, member.content, member.digest)], "Persisted B1 member or digest differs")
        require(b1.browse(evidence, version)["triples"] == plan["triples"], "Persisted B1 index triple count differs")
        result.update(digest=state["digest"], technical_status=state["technical_status"], reviews=len(state["reviews"]))
    if apply:
        result["write"] = "CREATED" if receipt["created"] else "REUSED"
        require(b1.import_package(evidence, version, (member,))["created"] is False, "B1 retry did not reuse")
        try:
            b1.import_package(evidence, version, (Member(member.name, member.content + b"\n"),))
        except B1Error as error:
            require(error.code == "VERSION_CONFLICT", "B1 conflict produced an unexpected status")
            require(b1.read_package(evidence, version)["digest"] == plan["package_sha256"], "Conflict changed B1 digest")
            result["conflict"] = error.code
        else:
            raise ValueError("B1 accepted a duplicate version with changed bytes")
    if asset_id is not None:
        require(asset_id == assets.find_by_professional_ref(evidence, ref), "Persisted A1 binding differs")
        authority.allow("a123.read", "a123.asset", f"a1/asset/{asset_id}")
        authority.allow("a6.read", "a6.lifecycle", f"a1/asset/{asset_id}")
        active = life.get_lifecycle(evidence, asset_id)
        result["lifecycle"] = active.status.value if active is not None else "NO_EVENT"
    return result


def native_structure(connections, key, record):
    params = (record["schema"], record["table"])
    with connections(f"{key}_ro") as connection, connection.cursor() as cursor:
        objects = query(cursor, "SELECT TABLE_TYPE,TABLE_COMMENT FROM information_schema.TABLES "
                                "WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s", params)
        columns = query(cursor, "SELECT COLUMN_NAME,COLUMN_TYPE,IS_NULLABLE,COLUMN_COMMENT "
                                "FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s "
                                "ORDER BY ORDINAL_POSITION", params)
        keys = query(cursor, "SELECT COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE "
                             "WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND CONSTRAINT_NAME='PRIMARY' "
                             "ORDER BY ORDINAL_POSITION", params)
    primary = [name for name, in keys]
    expected = [(column["name"], column["type"].lower(), "YES" if column["nullable"] else "NO", column["comment"])
                for column in record["columns"]]
    require(objects == [("BASE TABLE", record["table_comment"])] and columns == expected
            and primary == record["primary_key"], f"Native structure differs for {key}")
    snapshot = {"object_type": "TABLE", "table_comment": objects[0][1], "columns": columns, "primary_key": primary}
    return {**snapshot, "structure_sha256": digest(json.dumps(snapshot, sort_keys=True).encode()),
            "observed_at": datetime.now(UTC).isoformat()}


def run_c1(connections, authority, apply):
    evidence = authority.evidence
    c1 = C1Service(c1_mysql.MySQLRepository(lambda: connections("c1")),
                   identity_provider=authority, policy_provider=authority)
    catalog = {record["key"]: record for record in load("package/metadata/resources.json")["resources"]}
    batch = load("package/manifest.json")["observation"]["batch"]
    sources = {key: DataSource(source_id, "MYSQL", f"T04 {key}", HOST, PORT, f"T04R1.{key.upper()}_RO")
               for key, source_id in SOURCE_IDS.items()}
    allowed = [*(f"c1/source/{item}" for item in SOURCE_IDS.values()),
               *(f"c1/resource/{item}" for item in RESOURCE_IDS.values())]
    for action in ("read", "register"):
        authority.allow(f"c1.{action}", "c1.metadata", *allowed)
    negatives = verify_policy(authority, lambda proof: c1.register_source(proof, sources["facts"]), connections)
    denied(lambda: c1.get_resource(evidence, "out-of-scope"), connections)
    denied(lambda: c1.update_source(evidence, replace(sources["facts"], title="unauthorized"), expected_revision=1),
           connections)
    snapshots, resources = {}, {}
    for key in SOURCE_IDS:
        record = catalog[f"{key}.work_center_shifts"]
        observation = native_structure(connections, key, record)
        snapshots[key] = observation
        resources[key] = c1_relational(
            record, resource_id=RESOURCE_IDS[key], source_id=SOURCE_IDS[key],
            origins={origin: (RESOURCE_IDS["erp"], batch) for origin in record["origins"]},
            observation={**observation, "columns": {name: comment for name, _, _, comment in observation["columns"]}})

    def read_source(source):
        row = optional(lambda: c1.get_source(evidence, source.source_id))
        if row is not None:
            require(matches_initial_source(row, source),
                    f"Existing C1 source differs for {source.source_id}")
        return row

    def read_resource(resource):
        row = optional(lambda: c1.get_resource(evidence, resource.resource_id, source_ids=(resource.source_id,),
                                                related_ids=tuple(origin.resource_id for origin in resource.origins)))
        if row is not None:
            location = json.loads(json.dumps(asdict(resource.location)))
            mode = location.pop("supply_mode")
            location["comments_observed_at"] = row["location"].get("comments_observed_at")
            stored_time = location["comments_observed_at"]
            require(row["source_id"] == resource.source_id and row["title"] == resource.title
                    and row["kind"] == resource.kind and row["supply_mode"] == mode and row["revision"] == 1
                    and row["origins"] == [asdict(origin) for origin in resource.origins]
                    and matches_location(row["location"], location) and stored_time is not None
                    and datetime.fromisoformat(stored_time).utcoffset() is not None,
                    f"Existing C1 resource differs for {resource.resource_id}")
        return row

    before = {key: (read_source(sources[key]), read_resource(resources[key])) for key in SOURCE_IDS}
    result = {}
    for key in SOURCE_IDS:
        source, resource = sources[key], resources[key]
        source_row, resource_row = before[key]
        if apply and source_row is None:
            c1.register_source(evidence, source)
        if apply and resource_row is None:
            c1.register_resource(evidence, resource)
        confirmed_source, confirmed_resource = read_source(source), read_resource(resource)
        if apply:
            require(confirmed_source is not None and confirmed_resource is not None, "C1 candidate readback missing")
        result[key] = {"source_id": source.source_id, "resource_id": resource.resource_id,
                       "credential_ref": source.credential_ref, "physical": snapshots[key],
                       "source_revision": confirmed_source["revision"] if confirmed_source else None,
                       "resource_revision": confirmed_resource["revision"] if confirmed_resource else None,
                       "write": ("REUSED" if resource_row else "CREATED") if apply else "NOT_REQUESTED"}
    return {"relations": result, "authorization_denied": (*negatives, "other_resource", "unapproved_update")}


def _structure_reference(ref):
    return {"source_id": ref.source_id, "source_revision": ref.source_revision,
            "resource_id": ref.resource_id, "revision": ref.revision}


def _check_native_readback(connections, domain, observation):
    # Independent SHOW path. Only use the C1-verified database and table.
    database, table = observation.database, observation.table
    require(identifier(database) and identifier(table), "Unexpected SQL identifier in structure proof")
    with connections(domain) as connection, connection.cursor(dictionary=True) as cursor:
        table_name = f"Tables_in_{database}"
        tables = query(cursor, f"SHOW FULL TABLES FROM `{database}` WHERE `{table_name}`=%s", (table,))
        columns = query(cursor, f"SHOW FULL COLUMNS FROM `{database}`.`{table}`")
        indexes = query(cursor, f"SHOW INDEX FROM `{database}`.`{table}`")
        foreign = query(cursor, "SELECT CONSTRAINT_NAME, REFERENCED_TABLE_NAME FROM "
                        "information_schema.REFERENTIAL_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=%s AND TABLE_NAME=%s",
                        (database, table))
    native = observation.native
    require([(row[table_name], row["Table_type"]) for row in tables] == [
        (table, "BASE TABLE" if native.object_type == "TABLE" else "VIEW"),
    ], "Independent object metadata does not match C1")
    require([(row["Field"], row["Type"], row["Collation"], row["Null"] == "YES", row["Comment"]) for row in columns]
            == [(col.name, col.column_type, col.collation, col.nullable, col.comment) for col in native.columns],
            "Independent column metadata does not match C1")
    native_indexes = [("PRIMARY", pos, column, None) for pos, column in enumerate(native.primary_key, 1)]
    native_indexes.extend((name, pos, column, prefix) for name, parts in native.unique_keys
                          for pos, (column, prefix) in enumerate(parts, 1))
    require(sorted((row["Key_name"], row["Seq_in_index"], row["Column_name"], row["Sub_part"])
                   for row in indexes if not row["Non_unique"]) == sorted(native_indexes)
            and {(row["CONSTRAINT_NAME"], row["REFERENCED_TABLE_NAME"]) for row in foreign}
            == {(name, table) for name, _, table, _ in native.foreign_keys},
            "Independent key metadata does not match C1")


def run_structure(connections, authority, plan):
    evidence = authority.evidence
    providers = {"identity_provider": authority, "policy_provider": authority}
    model = Model(plan["domain"], plan["model"])
    version = Version(model, plan["version"])
    authority.allow("b1.read", "b1.version", version.scope())
    b1 = B1Service(b1_mysql.MySQLRepository(lambda: connections("b1")), **providers)
    observed = []
    physical_access = []

    def connect(source, database):
        bindings = {"T04R1.ERP_RO": "erp_ro", "T04R1.FACTS_RO": "facts_ro"}
        domain = bindings.get(source.credential_ref)
        if domain is None or (source.host, source.port, database) != (HOST, PORT, DOMAINS[domain][0]):
            raise AuthorizationDenied()
        physical_access.append(domain)
        return connections(domain)

    class RecordedReader(C1StructureReader):
        def read(self, proof, ref):
            answer = super().read(proof, ref)
            observed.append(answer)
            return answer

    c1 = C1Service(c1_mysql.MySQLRepository(lambda: connections("c1")),
                   relation_reader=MySQLRelationReader(connect), **providers)
    a5 = A5Service(None, b1=b1, c1=c1, structure=RecordedReader(c1), **providers)
    package = b1.read_package(evidence, version)
    require(package["digest"] == plan["package_sha256"], "B1 anchor differs")

    refs, records = {}, {}
    for key in SOURCE_IDS:
        source_id, resource_id = SOURCE_IDS[key], RESOURCE_IDS[key]
        source_scope, resource_scope = f"c1/source/{source_id}", f"c1/resource/{resource_id}"
        related_ids = (RESOURCE_IDS["erp"],) if key == "facts" else ()
        authority.allow("c1.read", "c1.metadata", source_scope, resource_scope,
                        *(f"c1/resource/{item}" for item in related_ids))
        source = c1.get_source(evidence, source_id)
        row = c1.get_resource(evidence, resource_id, source_ids=(source_id,), related_ids=related_ids)
        require((source["revision"], row["revision"], row["source_id"], row["kind"]) ==
                (1, 1, source_id, "RELATIONAL"), "R1 source/resource binding changed")
        ref = Resource(source_id=source_id, source_revision=source["revision"],
                       resource_id=resource_id, revision=row["revision"])
        refs[key], records[key] = ref, row
        authority.allow("c1.structure.read", "c1.metadata", source_scope, resource_scope,
                        f"{source_scope}/revision/{ref.source_revision}", f"{resource_scope}/revision/{ref.revision}")
        authority.allow("a5.validate", "a5.mapping", f"a5/mapping/t04-05b-{key}", resource_scope)

    facts = refs["facts"]
    batch = load("package/manifest.json")["observation"]["batch"]
    require(records["facts"]["origins"] == [{"resource_id": refs["erp"].resource_id, "batch_id": batch}],
            "R1 fact lineage changed")
    def read_facts(proof):
        return c1.read_relation_structure(proof, **_structure_reference(facts))

    negatives = verify_policy(authority, read_facts, connections)
    denied(lambda: c1.read_relation_structure(evidence, **{
        **_structure_reference(facts), "revision": facts.revision + 1,
    }), connections)
    denied(lambda: c1.read_relation_structure(evidence, **{
        **_structure_reference(facts), "resource_id": "out-of-scope",
    }), connections)
    before = len(physical_access)
    try:
        c1.read_relation_structure(evidence, source_id=refs["erp"].source_id, source_revision=refs["erp"].source_revision,
                                   resource_id=facts.resource_id, revision=facts.revision)
    except C1Error as error:
        require(error.code == "STRUCTURE_UNAVAILABLE" and len(physical_access) == before,
                "Cross-source request reached the physical reader")
    else:
        raise ValueError("Cross-source request was accepted")

    results = {}
    iri = "urn:enterprise-cognitive-platform:supply-chain#"
    for key, ref in refs.items():
        observation = c1.read_relation_structure(evidence, **_structure_reference(ref))
        _check_native_readback(connections, f"{key}_ro", observation)
        candidate = Candidate(
            name="C1 relation structure check", kind="RELATIONAL",
            b1=Anchor(domain=model.domain, model=model.model, version=version.version, digest=package["digest"]),
            resources=(ref,), items=(
                ClassItem(item_id="shift", iri=iri + "ShiftDef", resource_id=ref.resource_id,
                          keys=("shift_id",), template="https://example.invalid/t04/shift/{shift_id}"),
                DataItem(item_id="shift-name", iri=iri + "shift_name", subject="shift",
                         column="shift_name", datatype="string"),
            ),
        )
        associated = uuid4().hex
        before = len(observed)
        diagnostics = a5.validate(evidence, f"t04-05b-{key}", candidate)
        require(not diagnostics and len(observed) == before + 1 and observed[-1] is not None
                and observed[-1].native_digest == observation.native.digest, "A5 did not validate the C1 observation")
        valid = observed[-1]
        wrong_type = candidate.model_copy(update={"items": (candidate.items[0], candidate.items[1].model_copy(
            update={"column": "start_time"}))})
        require("TYPE_MISMATCH" in {item.code for item in a5.validate(evidence, f"t04-05b-{key}", wrong_type)},
                "A5 failed to use the native type in candidate validation")
        results[key] = {"trace_id": associated, "reference": _structure_reference(ref),
                        "database": observation.database, "table": observation.table,
                        "native": asdict(observation.native), "native_digest": observation.native.digest,
                        "mapping_structure_digest": structure_digest({ref.resource_id: valid}),
                        "observed_at": observation.observed_at.isoformat(), "a5_diagnostics": [],
                        "independent_readback": "MATCHED", "wrong_type": "TYPE_MISMATCH"}
    return {"relations": results, "b1_status": package["technical_status"], "b1_reviews": len(package["reviews"]),
            "denied": (*negatives, "wrong_revision", "unknown_resource", "wrong_source")}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("verify", "apply", "structure"))
    parser.add_argument("--scope", choices=("b1", "c1", "all"), default="all")
    parser.add_argument("--confirm-local-development", action="store_true", required=True)
    args = parser.parse_args(argv)
    if args.mode == "structure" and args.scope != "all":
        parser.error("Structure verification uses B1 and both C1 sources")
    try:
        sid = protected_store()
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        scope = load("validation/LOCAL-01_SCOPE.json")
        require(config["sid"] == sid and sha256(config["uuid"].encode()).hexdigest().startswith(
            scope["mysql"]["expected_historical_uuid_sha256_prefix"]), "Wrong local operator or approved instance")
        authority = DevelopmentAuthority(sid, datetime.fromisoformat(config["expires_at"]),
                                         lambda: (STORE / "revoked").exists())
        require(authority.authenticate(authority.evidence) is not None, "Local development policy expired or revoked")
        report, ddl = dry_run(scope)
        connections = Connections(config, readonly=args.mode != "apply")
        domains = ("a123", "a6", "b1") if args.scope == "b1" else ("c1", "erp_ro", "facts_ro")
        if args.scope == "all":
            domains = tuple(DOMAINS)
        result = {"mode": args.mode, "authority": "DEV_ONLY", "team_g": "NOT_RUN",
                  "accounts": {domain: verify_connection(connections, domain, ddl) for domain in domains}}
        if args.mode == "structure":
            result["structure"] = run_structure(connections, authority, report["b1"])
        else:
            if args.scope in ("b1", "all"):
                result["b1"] = run_b1(connections, authority, report["b1"], args.mode == "apply")
            if args.scope in ("c1", "all"):
                result["c1"] = run_c1(connections, authority, args.mode == "apply")
        result["owning_connections_opened"] = connections.opened
        print(json.dumps(result, ensure_ascii=True))
    except InternalCallError as error:
        print(f"Owning service stopped ({type(error).__name__}/{getattr(error, 'code', 'DENIED')}).", file=sys.stderr)
        return 1
    except (mysql.connector.Error, OSError, ValueError, subprocess.SubprocessError) as error:
        if type(error) is ValueError:
            print(f"Local development run stopped: {error}", file=sys.stderr)
        else:
            print(f"Local development run stopped ({type(error).__name__}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
