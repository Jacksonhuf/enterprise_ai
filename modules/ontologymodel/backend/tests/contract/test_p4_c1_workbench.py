"""P4-1 ABC provider with isolated SQL storage and scoped native metadata fixtures."""

from dataclasses import replace
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

from fastapi.testclient import TestClient
from mysql.connector import Error
import pytest

from backend.tests.contract.test_t04_c1_a5_structure import (
    APP, Authority, DB, DIRECT, NativeFeed, REF, TABLE, TOKEN,
)
from backend.tests.fixtures.int02_provider import OfflineScene
from cognitive_platform.abc_provider import build_abc_providers
from cognitive_platform.c1_workbench import C1WorkbenchDependencies
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.c_resources.c1_inputs import GraphManifest
from cognitive_platform.domains.c_resources.c1_structure import MySQLRelationReader
from cognitive_platform.domains.c_resources.c2_model import C2Error
from cognitive_platform.domains.g_governance.access_control import Grant


class Store:
    """Translate connector placeholders and locking clauses only. No external database."""

    def __init__(self):
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.create_function("LOCATE", 2, lambda a, b: b.find(a) + 1)
        self.db.executescript("""
            CREATE TABLE c1_source (source_id TEXT PRIMARY KEY, kind, title, host, port,
                                     credential_ref, revision INTEGER DEFAULT 1, enabled INTEGER DEFAULT 1);
            CREATE TABLE c1_resource (resource_id TEXT PRIMARY KEY, source_id, kind, title, supply_mode,
                                       document_id, location, revision INTEGER DEFAULT 1);
            CREATE TABLE c1_resource_origin (resource_id, origin_resource_id, batch_id);
        """)

    def connect(self):
        return SimpleNamespace(start_transaction=lambda **_: self.db.execute("BEGIN"),
                               cursor=lambda **_: self, commit=self.db.commit, rollback=self.db.rollback,
                               close=lambda: None)

    def execute(self, sql, params):
        sql = sql.replace(" FOR SHARE", "").replace(" FOR UPDATE", "").replace("%s", "?")
        sql = sql.replace("CONVERT(source_id USING utf8mb4)", "source_id")
        try:
            self.result = self.db.execute(sql, params)
        except sqlite3.IntegrityError:
            raise Error(errno=1062) from None
        self.rowcount = self.result.rowcount

    def executemany(self, sql, params):
        self.db.executemany(sql.replace("%s", "?"), params)

    def fetchall(self):
        return [dict(row) for row in self.result.fetchall()]

    def close(self):
        pass


class Policy(Authority):
    def __init__(self):
        super().__init__()
        self.blocked = set()

    def grant(self, principal, request):
        if principal in self.denied or request.action in self.blocked:
            return None
        return Grant(principal, request.action, request.resource, request.scope)


SOURCE = dict(source_id=REF.source_id, title="财务库", kind="MYSQL", host="db.internal",
              port=3306, credential_ref="LEDGER.REPORTING")
SK = dict(source_id=REF.source_id, source_revision=1)
RK = dict(**SK, resource_id=REF.resource_id, resource_revision=1)
REL = dict(**SK, resource_id=REF.resource_id, title="分录", origins=[],
           location=dict(database=DB, object_type="TABLE", object_name=TABLE, supply_mode="REFERENCED"))


@pytest.fixture
def api():
    store, auth, feed = Store(), Policy(), NativeFeed()
    ctx = SimpleNamespace(auth=auth, feed=feed, events=[], store=store, manifest=None,
                          ids={"sources": [REF.source_id], "resources": [REF.resource_id]},
                          columns=frozenset({"ledger_id", "entry_id", "amount"}))
    def audit(event):
        if getattr(ctx, "audit_failure", False):
            raise RuntimeError()
        ctx.events.append(event)

    deps = C1WorkbenchDependencies(
        lambda e: "company", audit, lambda e, section: ctx.ids[section],
        MySQLRelationReader(lambda s, db: feed.connect(s, db)),
        lambda e, key, database: frozenset({TABLE, "balances"}),
        lambda e, key: ctx.manifest, lambda e, key: ctx.columns,
    )
    ports = OfflineScene().ports
    ports.update(connections=replace(ports["connections"], c1=store.connect),
                 identity_provider=auth, policy_provider=auth)
    host = TrustedHttpRuntime(lambda r: None, lambda token: {"test": TOKEN, "direct": DIRECT}.get(token))
    assert not any("/api/c1/workbench" in p for p in compose_api(build_abc_providers(**ports), host).openapi()["paths"])

    def client():
        return TestClient(compose_api(build_abc_providers(**ports, resource_workbench=deps), host))

    def send(path, data, status=200, token="test"):
        r = ctx.client.post("/api/c1/workbench/" + path, json=data, headers={"Authorization": "Bearer " + token})
        assert r.status_code == status, r.text
        assert r.headers["cache-control"] == "no-store"
        return r.json()

    ctx.send, ctx.client, ctx.restart = send, client(), client
    yield ctx
    store.db.close()


def test_register_restart_edit_and_revision_conflicts(api):
    post = api.send
    assert post("sources/check", SOURCE)["connectivity"] == "NOT_CHECKED"
    assert not api.feed.calls
    assert post("sources/save", SOURCE)["source_revision"] == 1
    post("sources/save", SOURCE, 409)
    assert post("resources/save", REL)["resource_revision"] == 1
    api.client = api.restart()
    assert post("sources/read", SK)["credential_ref"] == SOURCE["credential_ref"]
    assert post("resources/read", RK)["location"]["object_name"] == TABLE
    assert post("resources/save", REL | dict(expected_revision=1, title="新分录"))["resource_revision"] == 2
    post("resources/save", REL | dict(expected_revision=1), 409)
    post("resources/structure", RK, 409)
    post("sources/save", SOURCE | dict(expected_revision=1, title="更新"))
    post("sources/save", SOURCE | dict(expected_revision=1), 409)
    post("resources/save", REL | dict(expected_revision=2), 409)
    post("sources/save", dict(source_id=REF.source_id, kind="DOCUMENT", title="doc", expected_revision=2), 422)
    assert SOURCE["credential_ref"] not in str(api.events)


def test_legacy_source_before_and_after_isolated_enabled_column(api):
    db = api.store.db
    db.execute("ALTER TABLE c1_source DROP COLUMN enabled")
    db.execute("INSERT INTO c1_source(source_id,kind,title) VALUES (?,?,?)", (REF.source_id, "DOCUMENT", "档案"))
    db.commit()
    assert api.send("sources/read", SK, 503)["error"]["code"] == "C1_SCHEMA_REQUIRED"
    path = Path(__file__).resolve().parents[3] / "scripts/migrations/c1/002_source_enabled.sql"
    ddl = "\n".join(s for s in path.read_text(encoding="utf-8").splitlines() if not s.startswith("--"))
    # SQLite permits the constraint inline only. This verifies defaults and data preservation, not MySQL DDL.
    db.execute(ddl.replace(",\n    ADD CONSTRAINT", " CONSTRAINT"))
    assert api.send("sources/read", SK)["enabled"] is True
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE c1_source SET enabled=2")
    db.rollback()


def test_audit_failure_returns_unknown_and_allows_readback(api):
    api.send("sources/save", SOURCE)
    assert api.events[-1]["revision"] == 1
    assert "host" not in api.events[-1] and "location" not in api.events[-1]
    api.audit_failure = True
    assert api.send("resources/save", REL, 503)["error"]["code"] == "COMMIT_UNKNOWN"
    api.audit_failure = False
    assert api.send("resources/read", RK)["title"] == REL["title"]


def test_catalog_scoped_filtered_and_summary_only(api):
    api.send("sources/save", SOURCE)
    api.send("resources/save", REL)
    api.ids["sources"] += [f"other-{i}" for i in range(34)]
    api.auth.blocked.add("c1.physical")
    result = api.send("catalog", dict(section="sources", query="财务"))
    assert result["items"] == [dict(**SK, enabled=True, title="财务库", kind="MYSQL")]
    assert api.send("catalog", dict(section="resources", offset=1)) == dict(items=[], total=1)
    assert "location" not in str(api.send("catalog", dict(section="resources")))
    api.send("sources/read", SK, 403)
    api.send("resources/read", RK, 403)
    api.ids["sources"] = []
    assert not api.send("catalog", dict(section="resources"))["total"]


def test_structure_is_not_readiness_and_drift_invalidates_selection(api):
    api.send("sources/save", SOURCE)
    api.send("resources/save", REL)
    first = api.send("resources/structure", RK)
    assert first["primary_key"] == ["ledger_id", "entry_id"] and first["evidence"] == "STRUCTURE"
    assert not any("LIMIT" in sql for sql in api.feed.calls[-1])
    key = RK | dict(digest=first["digest"])
    api.columns = frozenset({"entry_id"})
    api.send("resources/structure", key, 409)
    partial = api.send("resources/structure", RK)
    assert len(partial["columns"]) == 1 and not partial["primary_key"] and not partial["unique_keys"]
    api.columns = frozenset()
    api.send("resources/structure", key, 403)
    api.columns = frozenset({"amount"})
    api.feed.probe = [(1,)]
    api.send("resources/readiness", key, 409)
    available = api.send("resources/readiness", RK)
    assert available["evidence"] == "READINESS"
    key = RK | dict(digest=available["digest"])
    api.feed.columns.pop()
    assert api.send("resources/readiness", key, 503)["error"]["code"] == "STRUCTURE_UNAVAILABLE"
    api.feed.columns = NativeFeed().columns
    api.feed.columns[1] = (*api.feed.columns[1][:3], "decimal(20,4)", *api.feed.columns[1][4:])
    assert api.send("resources/readiness", key, 409)["error"]["code"] == "STRUCTURE_CHANGED"
    api.feed.after = lambda: api.auth.denied.add(APP)
    api.send("resources/readiness", RK, 403)


def test_disable_blocks_current_and_stale_resources(api):
    post = api.send
    post("sources/save", SOURCE)
    post("resources/save", REL)
    assert post("sources/state", SK | dict(enabled=False))["source_revision"] == 2
    post("sources/state", SK | dict(enabled=False), 409)
    post("resources/structure", RK, 409)
    disabled = RK | dict(source_revision=2)
    assert not post("resources/read", disabled)["enabled"]
    assert post("resources/structure", disabled, 409)["error"]["code"] == "SOURCE_DISABLED"
    post("resources/save", REL | dict(source_revision=2, expected_revision=1), 409)
    post("sources/state", SK | dict(enabled=True, source_revision=2))
    post("resources/structure", RK, 409)
    assert len(post("resources/structure", RK | dict(source_revision=3))["columns"]) == 3


def test_disabled_source_never_reaches_ontop():
    scene = OfflineScene()
    providers = scene.build()
    scene.c1.sources["s"]["enabled"] = 0
    with pytest.raises(C2Error):
        providers.c2_query.execute_semantic_query(scene.security.first, scene.request("blocked-source"))
    assert not scene.endpoint.requests


def test_edit_preserves_observed_metadata_only_for_same_location(api):
    api.send("sources/save", SOURCE)
    api.send("resources/save", REL)
    db = api.store.db
    def current():
        return json.loads(db.execute("SELECT location FROM c1_resource").fetchone()[0])
    observed = current() | dict(table_comment="ledger", comments_observed_at="2026-01-01T00:00:00Z",
                                column_comments=[dict(column="amount", comment="金额")])
    db.execute("UPDATE c1_resource SET location=?", (json.dumps(observed),))
    db.commit()
    api.send("resources/save", REL | dict(expected_revision=1, title="编辑"))
    assert current() == observed
    api.send("resources/save", REL | dict(expected_revision=2, location=REL["location"] | dict(object_name="other")))
    assert not current()["table_comment"] and not current()["column_comments"]


def test_graph_inventory_requires_exact_batch_and_visible_endpoints(api):
    api.send("sources/save", SOURCE | dict(kind="NEO4J"))
    api.send("resources/save", REL | dict(location=dict(database="ledger", subgraph="transfers",
                                                       load_batch_id="q1", supply_mode="HELD", description="流向")))
    api.send("resources/structure", RK, 503)
    api.manifest = GraphManifest(**RK, load_batch_id="q2", nodes=[dict(label="Account", keys=["no"], properties=[])],
                                 edges=[dict(start="Account", relationship="TO", end="Account", properties=["value"])])
    api.send("resources/structure", RK, 503)
    api.manifest.load_batch_id = "q1"
    result = api.send("resources/structure", RK)
    assert result["edges"][0]["properties"] == ["value"] and "columns" not in result
    api.manifest.edges[0].end = "Private"
    api.send("resources/structure", RK, 503)
    api.send("resources/readiness", RK, 422)


def test_document_metadata_binding_and_lineage(api):
    api.send("sources/save", dict(source_id=REF.source_id, title="制度", kind="DOCUMENT"))
    api.send("resources/save", REL, 422)
    doc = REL | dict(location=dict(storage_key="docs/001", document_type="policy", author="审计", summary="说明"))
    api.send("resources/save", doc)
    assert api.send("resources/read", RK)["location"]["author"] == "审计"
    api.send("resources/save", doc | dict(resource_id="two", origins=[dict(resource_id=REF.resource_id)]))
    assert api.send("resources/read", RK | dict(resource_id="two"))["origins"][0]["resource_id"] == REF.resource_id
    api.send("resources/structure", RK, 422)
    api.send("resources/save", doc | dict(location=dict(storage_key="../private")), 422)


def test_discovery_uses_whitelist_and_checks_physical_database(api):
    api.send("sources/save", SOURCE)
    def connect(source, database):
        results = iter(([(DB,)], [(DB, TABLE, "BASE TABLE"), (DB, "balances", "VIEW"),
                                  (DB, "private", "VIEW"), ("other", TABLE, "BASE TABLE")]))
        cursor = SimpleNamespace(execute=lambda sql, params: api.feed.calls.append((sql, params)),
                                 fetchall=lambda: next(results), close=lambda: None)
        return SimpleNamespace(start_transaction=lambda **_: None, cursor=lambda: cursor, close=lambda: None)
    api.feed.connect = connect
    result = api.send("sources/tables", SK | dict(database=DB))
    assert result["items"] == [dict(object_name=TABLE, object_type="TABLE"),
                               dict(object_name="balances", object_type="VIEW")]
    assert "private" not in str(api.feed.calls)
    api.send("sources/tables", SK | dict(database="other"), 503)


def test_reject_direct_forged_plaintext_and_unauthorized_credentials(api):
    post = api.send
    post("sources/save", SOURCE, 401, "unknown")
    post("sources/save", SOURCE, 403, "direct")
    post("sources/save", SOURCE | dict(password="x"), 400)
    post("sources/save", SOURCE | dict(tenant="other"), 400)
    post("sources/save", SOURCE | dict(credential_ref=None), 422)
    post("sources/save", SOURCE | dict(title="token=unsafe"), 422)
    api.auth.blocked.add("c1.credential.use")
    post("sources/save", SOURCE, 403)
    assert post("catalog", dict(section="sources"))["total"] == 0
    api.auth.denied.add(APP)
    post("catalog", dict(section="resources"), 403)
    assert "unsafe" not in str(api.events)
