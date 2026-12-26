from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace

import pytest

from backend.tests.unit.test_a5_mapping import Memory
from cognitive_platform.domains.a_assets.a5_model import A5Error, Anchor, Candidate, ClassItem, DataItem, RelationStructure, Resource
from cognitive_platform.domains.a_assets.a5_service import A5Service, C1StructureReader
from cognitive_platform.domains.a_assets.a5_validation import structure_digest
from cognitive_platform.domains.c_resources.c1_model import C1Error
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c1_structure import MySQLRelationReader
from cognitive_platform.domains.c_resources.c2_dependencies import C1Readiness
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


REF = Resource(source_id="reporting-mysql", source_revision=3, resource_id="ledger-entries", revision=7)
BINDING = dict(source_id=REF.source_id, source_revision=REF.source_revision, resource_id=REF.resource_id, revision=REF.revision)
SOURCE_SCOPE = f"c1/source/{REF.source_id}"
RESOURCE_SCOPE = f"c1/resource/{REF.resource_id}"
EXACT = frozenset((SOURCE_SCOPE, RESOURCE_SCOPE, f"{SOURCE_SCOPE}/revision/3", f"{RESOURCE_SCOPE}/revision/7"))
USER = Principal(PrincipalKind.USER, "bookkeeper")
APP = Principal(PrincipalKind.APPLICATION, "ledger-audit")
TOKEN, DIRECT = object(), object()
DB, TABLE = "reporting", "entries"


class Authority:
    def __init__(self):
        self.denied = set()
        self.structure = EXACT

    def authenticate(self, evidence):
        if evidence is TOKEN:
            return SecurityContext(CallMode.DELEGATED, USER, APP, "contract")
        if evidence is DIRECT:
            return SecurityContext(CallMode.DIRECT, USER, source="contract")
        return None

    def grant(self, principal, request):
        if principal in self.denied:
            return None
        if request.action == "c1.structure.read":
            return Grant(principal, request.action, request.resource, self.structure)
        return Grant(principal, request.action, request.resource, request.scope)


class Catalog:
    def __init__(self):
        self.reads = 0
        self.source = {"source_id": REF.source_id, "revision": 3, "kind": "MYSQL", "title": "Ledger",
                       "host": "db.internal", "port": 3306, "credential_ref": "LEDGER.REPORTING"}
        self.resource = {"resource_id": REF.resource_id, "source_id": REF.source_id, "kind": "RELATIONAL",
                         "revision": 7, "supply_mode": "REFERENCED", "document_id": None,
                         "location": {"database": DB, "object_name": TABLE, "object_type": "TABLE"}}

    @contextmanager
    def transaction(self, *, readonly):
        assert readonly
        self.reads += 1
        yield self

    def list_sources(self, ids, query):
        return [deepcopy(self.source)] if self.source["source_id"] in ids else []

    def list_resources(self, ids, sources, *, kind, mode, document_id, query, primary_only):
        return [deepcopy(self.resource)] if self.resource["resource_id"] in ids and self.resource["source_id"] in sources else []

    def list_origins(self, *_):
        return []


class NativeFeed:
    def __init__(self):
        self.calls = []
        self.probe = None
        self.tables = [(DB, TABLE, "BASE TABLE", "Ledger entries")]
        self.columns = [
            (2, "entry_id", "bigint", "bigint unsigned", None, 20, 0, None, None, "NO", "Entry sequence"),
            (3, "amount", "decimal", "decimal(18,4)", None, 18, 4, None, None, "YES", "Amount"),
            (1, "ledger_id", "varchar", "varchar(20)", 20, None, None, None, "utf8mb4_0900_bin", "NO", "Ledger"),
        ]
        self.indexes = [("PRIMARY", 2, "entry_id", None), ("uq_reverse", 2, "ledger_id", 8),
                        ("PRIMARY", 1, "ledger_id", None), ("uq_reverse", 1, "entry_id", None)]
        self.references = [("fk_batch", 2, "entry_id", DB, "batches", "batch_id"),
                           ("fk_batch", 1, "ledger_id", DB, "batches", "ledger_id")]
        self.after = lambda: None
        self.database = DB

    def connect(self, source, database):
        assert (source.source_id, source.credential_ref, database) == (REF.source_id, "LEDGER.REPORTING", DB)
        self.calls.append([])
        probe = ([], self.probe) if self.probe is not None else ()
        rows = iter(([(self.database,)], self.tables, *probe, self.columns, self.indexes, self.references))

        def execute(sql, parameters):
            assert sql.startswith("SELECT ")
            if self.probe is not None and "FROM `reporting`.`entries`" in sql:
                assert parameters == ()
            else:
                assert parameters == (() if sql == "SELECT DATABASE()" else (DB, TABLE))
            self.calls[-1].append(sql)

        def begin(*, isolation_level, readonly):
            assert readonly and isolation_level == "REPEATABLE READ"

        cursor = SimpleNamespace(execute=execute, fetchall=lambda: next(rows), close=lambda: None)
        return SimpleNamespace(start_transaction=begin, cursor=lambda: cursor, close=self.after)


@pytest.fixture
def scene():
    catalog, feed, auth = Catalog(), NativeFeed(), Authority()
    c1 = C1Service(catalog, identity_provider=auth, policy_provider=auth, relation_reader=MySQLRelationReader(feed.connect))
    body = b"ledger contract"
    digest = sha256(body).hexdigest()
    iri = "urn:ledger:Entry"
    b1 = SimpleNamespace(
        read_package=lambda evidence, key: {"key": key, "digest": digest, "members": [("ledger.ttl", body, digest)]},
        browse=lambda *_: {"entities": [
            {"iri": iri, "kinds": ["CLASS"]},
            {"iri": "urn:ledger:amount", "kinds": ["DATATYPE_PROPERTY"], "domains": [iri],
             "ranges": ["http://www.w3.org/2001/XMLSchema#decimal"]},
        ]},
    )
    port = C1StructureReader(c1)
    a5 = A5Service(Memory(), b1=b1, c1=c1, structure=port, identity_provider=auth, policy_provider=auth)
    candidate = Candidate(name="Ledger entries", kind="RELATIONAL",
                          b1=Anchor(domain="ledger", model="accounting", version="1", digest=digest), resources=(REF,),
                          items=(ClassItem(item_id="entry", iri=iri, resource_id=REF.resource_id,
                                           keys=("ledger_id", "entry_id"), template="urn:ledger:entry/{ledger_id}/{entry_id}"),
                                 DataItem(item_id="amount", subject="entry", iri="urn:ledger:amount", column="amount",
                                          datatype="decimal")))
    return catalog, feed, auth, c1, port, a5, candidate


def test_disabled_source_rejected_even_with_current_revisions(scene):
    catalog, feed, _, c1, _, a5, candidate = scene
    catalog.source["enabled"] = 0
    with pytest.raises(C1Error, match="STRUCTURE_UNAVAILABLE"):
        c1.relation_readiness(TOKEN, **BINDING)
    with pytest.raises(A5Error, match="INVALID_C1_RESOURCE"):
        a5.validate(TOKEN, "ledger-candidate", candidate)
    assert not feed.calls


def test_native_compound_keys_and_binding_feed_a5_without_storage_or_sql_in_a5(scene):
    _, feed, _, c1, port, a5, candidate = scene
    observation = c1.read_relation_structure(TOKEN, **BINDING)
    shape = observation.native
    assert (observation.source_revision, observation.revision, observation.database, observation.table) == (3, 7, DB, TABLE)
    assert observation.observed_at.utcoffset() is not None
    assert [item.name for item in shape.columns] == ["ledger_id", "entry_id", "amount"]
    assert [(item.character_length, item.precision, item.scale, item.nullable) for item in shape.columns] == [
        (20, None, None, False), (None, 20, 0, False), (None, 18, 4, True),
    ]
    assert shape.primary_key == ("ledger_id", "entry_id")
    assert shape.unique_keys == (("uq_reverse", (("entry_id", None), ("ledger_id", 8))),)
    assert shape.foreign_keys == (("fk_batch", DB, "batches", (("ledger_id", "ledger_id"), ("entry_id", "batch_id"))),)
    projected = port.read(TOKEN, REF)
    assert projected.columns == (("ledger_id", "string"), ("entry_id", "integer"), ("amount", "decimal"))
    assert projected.native_digest == shape.digest
    assert a5.validate(TOKEN, "ledger-candidate", candidate) == ()
    assert len(feed.calls) == 3 and all(len(statements) == 5 for statements in feed.calls)


def test_native_fingerprint_normalizes_order_and_drifts_for_precision_and_key_shape(scene):
    _, feed, _, c1, port, a5, candidate = scene
    snapshot = a5.create(TOKEN, "ledger-candidate", candidate)
    original = c1.read_relation_structure(TOKEN, **BINDING).native.digest
    feed.columns.reverse()
    feed.indexes.reverse()
    feed.references.reverse()
    feed.tables = [(DB, TABLE, "BASE TABLE", "Documentation changed")]
    unchanged = port.read(TOKEN, REF)
    assert unchanged.native_digest == original
    assert structure_digest({REF.resource_id: unchanged}) == snapshot.structure_digest
    assert a5.derivation_input(TOKEN, "ledger-candidate", revision=1).snapshot == snapshot

    feed.columns = [col if col[1] != "amount" else (*col[:3], "decimal(20,4)", None, 20, *col[6:])
                    for col in feed.columns]
    changed = port.read(TOKEN, REF)
    assert changed.columns == unchanged.columns and changed.native_digest != original
    assert a5.validate(TOKEN, "ledger-candidate", candidate) == ()
    with pytest.raises(A5Error, match="C1_STRUCTURE_MISMATCH"):
        a5.derivation_input(TOKEN, "ledger-candidate", revision=1)
    feed.indexes = [(name, 3 - pos if name == "PRIMARY" else pos, column, prefix)
                    for name, pos, column, prefix in feed.indexes]
    assert c1.read_relation_structure(TOKEN, **BINDING).native.primary_key == ("entry_id", "ledger_id")
    assert port.read(TOKEN, REF).native_digest != changed.native_digest


def test_legacy_structure_digest_preserves_persisted_mapping_value():
    old = RelationStructure(REF.source_id, 3, REF.resource_id, 7, DB, TABLE,
                            (("ledger_id", "string"), ("entry_id", "integer")))
    serialized = b'[["reporting-mysql",3,"ledger-entries",7,"reporting","entries",[["entry_id","integer"],["ledger_id","string"]]]]'
    assert structure_digest({REF.resource_id: old}) == sha256(serialized).hexdigest()


@pytest.mark.parametrize("missing", [USER, APP, None, "direct"])
def test_dual_identity_required_before_catalog_or_physical_connection(scene, missing):
    catalog, feed, auth, c1, *_ = scene
    auth.denied.add(missing)
    evidence = DIRECT if missing == "direct" else None if missing is None else TOKEN
    with pytest.raises(AuthorizationDenied):
        c1.read_relation_structure(evidence, **BINDING)
    assert catalog.reads == 0 and feed.calls == []


@pytest.mark.parametrize(("field", "value"), [("resource_id", "unknown"), ("source_id", "other"),
                                               ("revision", 8), ("source_revision", 4)])
def test_unknown_scope_denied_before_lookup(scene, field, value):
    catalog, feed, _, c1, *_ = scene
    with pytest.raises(AuthorizationDenied):
        c1.read_relation_structure(TOKEN, **{**BINDING, field: value})
    assert catalog.reads == 0 and feed.calls == []


def test_current_version_rechecked_even_if_policy_grants_stale_revision(scene):
    catalog, feed, auth, c1, *_ = scene
    auth.structure |= {f"{RESOURCE_SCOPE}/revision/6"}
    with pytest.raises(C1Error, match="STRUCTURE_UNAVAILABLE"):
        c1.read_relation_structure(TOKEN, **{**BINDING, "revision": 6})
    assert catalog.reads == 1 and feed.calls == []


@pytest.mark.parametrize("drift", ["revoke", "version", "source"])
def test_mid_read_drift_and_revocation_do_not_disclose_structure(scene, drift):
    catalog, feed, auth, c1, *_ = scene

    def change():
        if drift == "revoke":
            auth.denied.add(APP)
        elif drift == "version":
            catalog.resource["revision"] += 1
        else:
            catalog.source["credential_ref"] = "LEDGER.NEW"

    feed.after = change
    with pytest.raises(AuthorizationDenied if drift == "revoke" else C1Error):
        c1.read_relation_structure(TOKEN, **BINDING)
    assert len(feed.calls) == 1


@pytest.mark.parametrize("failure", ["missing", "database", "connection", "keys", "type"])
def test_a5_fails_closed_on_unavailable_native_metadata(scene, failure):
    catalog, feed, auth, _, _, a5, candidate = scene
    if failure == "missing":
        feed.tables = []
    elif failure == "database":
        feed.database = "unapproved"
    elif failure == "keys":
        feed.indexes = [("PRIMARY", 2, "entry_id", None)]
    elif failure == "type":
        feed.tables = [(DB, TABLE, "VIEW", "View replacing a table")]
    else:
        def unavailable(*_):
            raise OSError("sensitive connection details")

        c1 = C1Service(catalog, identity_provider=auth, policy_provider=auth, relation_reader=MySQLRelationReader(unavailable))
        a5 = A5Service(None, b1=a5._b1, c1=c1, structure=C1StructureReader(c1), identity_provider=auth, policy_provider=auth)
    with pytest.raises(A5Error, match="^STRUCTURE_UNAVAILABLE$"):
        a5.validate(TOKEN, "ledger-candidate", candidate)


def test_view_may_have_no_keys(scene):
    catalog, feed, _, c1, *_ = scene
    catalog.resource["location"]["object_type"] = "VIEW"
    feed.tables = [(DB, TABLE, "VIEW", "Ledger view")]
    feed.indexes = []
    feed.references = []
    native = c1.read_relation_structure(TOKEN, **BINDING).native
    assert native.object_type == "VIEW"
    assert native.primary_key == native.unique_keys == native.foreign_keys == ()


@pytest.mark.parametrize("mode", ["HELD", "REFERENCED"])
@pytest.mark.parametrize("probe", [[], [(1,)]])
def test_readiness_is_live_even_for_empty_ledger_and_not_a_structure_grant(scene, mode, probe):
    catalog, feed, _, c1, *_ = scene
    catalog.resource["supply_mode"] = mode
    feed.probe = probe
    first = c1.relation_readiness(TOKEN, **BINDING)
    assert first.availability_ref == C1Readiness(c1).resource(TOKEN, REF)
    assert first.relation.observed_at.utcoffset() is not None
    assert first.relation.native.primary_key == ("ledger_id", "entry_id")
    assert len(feed.calls) == 2
    for calls in feed.calls:
        assert calls[2:4] == ["SELECT * FROM `reporting`.`entries` LIMIT 0",
                              "SELECT 1 FROM `reporting`.`entries` LIMIT 1"]
    catalog.resource["supply_mode"] = "REFERENCED" if mode == "HELD" else "HELD"
    assert c1.relation_readiness(TOKEN, **BINDING).availability_ref != first.availability_ref


@pytest.mark.parametrize("principal", [USER, APP])
def test_readiness_demands_both_grants_before_opening_store(scene, principal):
    catalog, feed, auth, c1, *_ = scene
    auth.denied.add(principal)
    with pytest.raises(AuthorizationDenied):
        c1.relation_readiness(TOKEN, **BINDING)
    assert not feed.calls and not catalog.reads


@pytest.mark.parametrize("fault", ["probe", "revoked", "revision", "credentials", "unreachable"])
def test_readiness_never_reuses_prior_observation_after_failure(scene, fault):
    catalog, feed, auth, c1, *_ = scene
    feed.probe = [(1,)]
    assert c1.relation_readiness(TOKEN, **BINDING).availability_ref
    if fault == "probe":
        feed.probe = [(0,)]
    elif fault == "revoked":
        feed.after = lambda: auth.denied.add(APP)
    elif fault == "revision":
        feed.after = lambda: catalog.source.update(revision=4)
    elif fault == "credentials":
        catalog.source["credential_ref"] = None
    else:
        def failed():
            raise OSError("connection lost")
        feed.after = failed
    with pytest.raises(AuthorizationDenied if fault == "revoked" else C1Error):
        c1.relation_readiness(TOKEN, **BINDING)
