"""Check public professional reads and MySQL statement contracts without live data."""

from contextlib import nullcontext
from dataclasses import asdict
from datetime import UTC, datetime
from json import dumps
from pathlib import Path
from unittest.mock import Mock

from mysql.connector import Error, IntegrityError
import pytest

from cognitive_platform.domains.a_assets.a123_model import (
    Actor, Asset, AssetError, AssetKind, DuplicateBinding, Metadata, ProfessionalRef,
    ProfessionalSnapshot, Responsibility, ResponsibilityChange, SubjectRef,
)
from cognitive_platform.domains.a_assets.a123_mysql import MySQLRepository
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a5_model import Anchor, Candidate, Resource, Snapshot
from cognitive_platform.domains.a_assets.a5_service import A5Service
from cognitive_platform.domains.b_cognition.b1_model import Model, Version
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


EVIDENCE = object()
USER = Principal(PrincipalKind.USER, "contract-user")
APP = Principal(PrincipalKind.APPLICATION, "contract-app")
MODEL = Model("supply", "orders")
VERSION = Version(MODEL, "package-2")
B1 = ProfessionalRef(AssetKind.B1_MODEL, MODEL.model, MODEL.domain)
C1 = ProfessionalRef(AssetKind.C1_RESOURCE, "resource-7")
A5 = ProfessionalRef(AssetKind.A5_MAPPING, "mapping-7")
SUBJECT = SubjectRef("GROUP", "contract-team")
DIGEST = "1" * 64


def repository(store):
    repo = Mock()
    repo.transaction.side_effect = lambda **kwargs: nullcontext(store)
    return repo


@pytest.fixture
def boundary():
    allowed = {
        ("b1.read", "b1.model", MODEL.scope()),
        ("b1.read", "b1.version", VERSION.scope()),
        ("c1.read", "c1.metadata", f"c1/resource/{C1.object_id}"),
        ("c1.read", "c1.metadata", "c1/source/source-7"),
        ("a5.read", "a5.mapping", f"a5/mapping/{A5.object_id}"),
        ("a5.read", "a5.mapping", f"c1/resource/{C1.object_id}"),
        ("a3.assign", "a1.binding", SUBJECT.scope()),
        *((action, "a1.binding", ref.scope()) for ref in (B1, C1, A5)
          for action in ("a1.register", "a1.read", "a3.assign")),
    }
    blocked_for_app = set()
    identity = Mock()
    identity.authenticate.side_effect = lambda evidence: (
        SecurityContext(CallMode.DELEGATED, USER, APP, "contract-fixture") if evidence is EVIDENCE else None
    )
    policy = Mock()

    def grant(principal, request):
        scopes = {scope for scope in request.scope if (request.action, request.resource, scope) in allowed}
        if principal == APP:
            scopes -= blocked_for_app
        return Grant(principal, request.action, request.resource, frozenset(scopes)) if scopes else None

    policy.grant.side_effect = grant
    providers = dict(identity_provider=identity, policy_provider=policy)

    b_store = Mock()
    b_store.model.return_value = {"key": MODEL, "label": "专业模型", "ignored": "not copied"}
    b_store.version.side_effect = lambda key: {"id": 1, "digest": DIGEST} if key == VERSION else None
    b_store.members.return_value = [("synthetic.ttl", b"synthetic bytes", DIGEST)]
    b_store.reviews.return_value = []
    b1 = B1Service(repository(b_store), **providers)
    c_store = Mock()
    c_store.list_sources.return_value = [{"source_id": "source-7", "kind": "MYSQL"}]
    c_row = {"resource_id": C1.object_id, "source_id": "source-7", "title": "专业资源", "kind": "RELATIONAL",
             "revision": 4, "document_id": None, "location": {"object_name": "ignored-table"}}
    c_store.list_resources.side_effect = lambda *args, **kwargs: [c_row.copy()]
    c_store.list_origins.return_value = []
    c1 = C1Service(repository(c_store), **providers)
    mapping = Snapshot(
        mapping_id=A5.object_id, revision=7, members=(), user="synthetic-author", client=None,
        recorded_at="fixture", structure_digest=None, diagnostics=(),
        candidate=Candidate(name="专业映射", description="excluded", kind="RELATIONAL",
                            b1=Anchor(domain=MODEL.domain, model=MODEL.model, version=VERSION.version, digest=DIGEST),
                            resources=(Resource(resource_id=C1.object_id, source_id="source-7", revision=4,
                                                source_revision=1),)),
    )
    a5_store = Mock()
    a5_store.get.return_value = mapping
    a5 = A5Service(repository(a5_store), b1=b1, c1=c1, **providers)
    a_store = Mock()
    a_store.find.return_value = None
    directory = Mock()
    directory.eligible.side_effect = lambda evidence, subject: evidence is EVIDENCE and subject == SUBJECT
    app = AssetService(repository(a_store), ProfessionalSources(b1=b1, c1=c1, a5=a5), directory=directory, **providers)
    return app, a_store, b_store, c_store, c_row, a5_store, blocked_for_app


@pytest.mark.parametrize(("ref", "title", "tech", "revision"), (
    (B1, "专业模型", "SEMANTIC_MODEL", None),
    (C1, "专业资源", "RELATIONAL", 4),
    (A5, "专业映射", "RELATIONAL_MAPPING", 7),
))
def test_register_from_real_public_services_with_synthetic_storage(boundary, ref, title, tech, revision):
    app, store, b_store, c_store, _, a5_store, _ = boundary
    asset_id = app.register_asset(EVIDENCE, ref, responsibility=Responsibility(SUBJECT))
    asset, initial = store.insert.call_args.args
    assert asset.asset_id == asset_id
    assert asset.snapshot == ProfessionalSnapshot(ref, title, tech, revision)
    assert initial.current == Responsibility(SUBJECT)
    assert repr(asset).find("ignored-table") == -1 and repr(asset).find("synthetic-author") == -1
    if ref == B1:
        b_store.model.assert_called_once_with(MODEL)
        b_store.version.assert_not_called()
    if ref == C1:
        assert c_store.list_resources.call_args.args == ((C1.object_id,), ())
    if ref == A5:
        a5_store.get.assert_called_once_with(A5.object_id, None)
        b_store.version.assert_called_once_with(VERSION)


def test_source_denial_mismatch_missing_and_derivative_use_same_result(boundary):
    app, store, b_store, _, c_row, _, blocked = boundary
    blocked.add(MODEL.scope())
    with pytest.raises(AuthorizationDenied, match="^Authorization denied$"):
        app.prepare_registration(EVIDENCE, B1)
    b_store.model.assert_not_called()
    blocked.clear()
    b_store.model.return_value = None
    with pytest.raises(AuthorizationDenied, match="^Authorization denied$"):
        app.prepare_registration(EVIDENCE, B1)
    b_store.model.return_value = {"key": Model("wrong-domain", MODEL.model), "label": "ambiguous fixture"}
    with pytest.raises(AuthorizationDenied, match="^Authorization denied$"):
        app.prepare_registration(EVIDENCE, B1)
    c_row["kind"] = "CHUNK"
    with pytest.raises(AuthorizationDenied, match="^Authorization denied$"):
        app.prepare_registration(EVIDENCE, C1)
    c_row["kind"] = "RELATIONAL"
    blocked.add(VERSION.scope())
    with pytest.raises(AuthorizationDenied, match="^Authorization denied$"):
        app.prepare_registration(EVIDENCE, A5)
    store.find.assert_not_called()
    store.insert.assert_not_called()


def test_source_projection_omits_free_text_with_embedded_credentials(boundary):
    app, store, _, _, row, _, _ = boundary
    row["title"] = "password=synthetic"
    app.register_asset(EVIDENCE, C1, responsibility=Responsibility(SUBJECT))
    assert store.insert.call_args.args[0].snapshot.title == C1.object_id


@pytest.fixture
def mysql_objects():
    connection, cursor = Mock(), Mock()
    connection.cursor.return_value = cursor
    now, actor = datetime.now(UTC), Actor(DIGEST)
    responsibility = Responsibility(SUBJECT)
    asset = Asset("a" * 32, ProfessionalSnapshot(B1, "显示名称", "SEMANTIC_MODEL"), now, now, actor,
                  Metadata("显示名称", technical_types=("SEMANTIC_MODEL",)), responsibility)
    return MySQLRepository(lambda: connection), connection, cursor, asset, ResponsibilityChange(
        1, None, responsibility, actor, now, "registration",
    )


def test_transaction_writes_four_tables_and_commits_once(mysql_objects):
    repo, connection, cursor, asset, initial = mysql_objects
    with repo.transaction() as store:
        store.insert(asset, initial)
    tables = [call.args[0].split()[2] for call in cursor.execute.call_args_list]
    assert tables == ["a1_asset", "a2_asset_metadata", "a3_asset_responsibility", "a3_asset_responsibility_history"]
    assert cursor.execute.call_args_list[0].args[1][1:5] == ("B1", "MODEL", MODEL.model, MODEL.domain)
    assert asset.metadata.name not in cursor.execute.call_args_list[1].args[0]
    connection.start_transaction.assert_called_once_with(isolation_level="READ COMMITTED", readonly=False)
    connection.commit.assert_called_once()
    connection.rollback.assert_not_called()
    cursor.close.assert_called_once()
    connection.close.assert_called_once()


def test_late_sql_failure_rolls_back_the_whole_transaction(mysql_objects):
    repo, connection, cursor, asset, initial = mysql_objects
    cursor.execute.side_effect = (None, None, None, Error("private detail"))
    with pytest.raises(AssetError, match="^STORAGE_ERROR$") as failure, repo.transaction() as store:
        store.insert(asset, initial)
    assert failure.value.__context__ is None
    assert cursor.execute.call_count == 4
    connection.rollback.assert_called_once()
    connection.commit.assert_not_called()
    cursor.close.assert_called_once()
    connection.close.assert_called_once()


def test_only_identity_insert_duplicate_is_retryable(mysql_objects):
    repo, connection, cursor, asset, initial = mysql_objects
    cursor.execute.side_effect = IntegrityError(errno=1062, msg="private detail")
    with pytest.raises(DuplicateBinding), repo.transaction() as store:
        store.insert(asset, initial)
    connection.rollback.assert_called_once()
    assert cursor.execute.call_count == 1
    cursor.execute.reset_mock(side_effect=True)
    cursor.execute.side_effect = (None, None, None, IntegrityError(errno=1062, msg="private detail"))
    with pytest.raises(AssetError, match="^STORAGE_ERROR$"), repo.transaction() as store:
        store.insert(asset, initial)


def test_queries_keep_exact_selectors_and_revisions_in_parameters(mysql_objects):
    repo, conn, cursor, asset, _ = mysql_objects
    cursor.fetchone.return_value = {"asset_id": asset.asset_id}
    cursor.fetchall.return_value = []
    cursor.rowcount = 0
    with repo.transaction(readonly=True) as store:
        assert store.find(B1) == asset.asset_id
        assert store.list_assets(("a" * 32, "b" * 32)) == ()
        assert store.history(asset.asset_id, 3, 10) == ()
    conn.start_transaction.assert_called_once_with(isolation_level="READ COMMITTED", readonly=True)
    assert cursor.execute.call_args_list[0].args[1] == ("B1", "MODEL", MODEL.model, MODEL.domain)
    assert "WHERE a.asset_id IN (%s, %s)" in cursor.execute.call_args_list[1].args[0]
    assert cursor.execute.call_args_list[2].args[1] == (asset.asset_id, 3, 10)
    cursor.execute.reset_mock()
    with repo.transaction() as store:
        assert not store.update_metadata(asset.asset_id, asset.metadata, 1)
        assert not store.update_responsibility(asset.asset_id, asset.responsibility, 2)
        assert not store.update_snapshot(asset.asset_id, asset.snapshot, asset.verified_at, 3)
    for expected, call in enumerate(cursor.execute.call_args_list, start=1):
        assert "WHERE asset_id = %s" in call.args[0] and "revision = %s" in call.args[0]
        assert call.args[1][-2:] == (asset.asset_id, expected)


def test_repository_decodes_metadata_subjects_and_history(mysql_objects):
    repo, _, cursor, asset, initial = mysql_objects
    cursor.fetchone.return_value = {
        "asset_id": asset.asset_id, "module_code": "B1", "object_type": "MODEL", "object_id": MODEL.model,
        "domain_key": MODEL.domain, "title": asset.snapshot.title, "technical_type": "SEMANTIC_MODEL",
        "source_revision": None, "verified_at": asset.verified_at.replace(tzinfo=None),
        "created_at": asset.created_at.replace(tzinfo=None), "registered_by": dumps(asdict(asset.registered_by)),
        "snapshot_revision": 1, "metadata_json": dumps(asdict(asset.metadata)), "metadata_revision": 1,
        "owner_kind": SUBJECT.kind, "owner_subject": SUBJECT.subject, "maintainer_kind": None,
        "maintainer_subject": None, "responsibility_revision": 1,
    }
    cursor.fetchall.return_value = [{
        "revision": 1, "previous_subjects": None, "current_subjects": dumps(asdict(initial.current)),
        "actor": dumps(asdict(initial.actor)), "changed_at": initial.changed_at.replace(tzinfo=None),
        "reason": initial.reason,
    }]
    with repo.transaction(readonly=True) as store:
        assert store.get(asset.asset_id) == asset
        assert store.history(asset.asset_id, 0, 10) == (initial,)


def test_migration_draft_enforces_unique_binding_and_non_null_owner():
    root = Path(__file__).resolve().parents[3]
    sql = (root / "scripts/migrations/a1_a2_a3/001_create_a123_assets.sql").read_text(encoding="utf-8")
    statements = "\n".join(line for line in sql.splitlines() if not line.startswith("--"))
    tables = [part.strip().split()[2] for part in statements.split(";") if part.strip()]
    assert tables == ["a1_asset", "a2_asset_metadata", "a3_asset_responsibility", "a3_asset_responsibility_history"]
    assert "UNIQUE KEY a1_professional_binding (module_code, object_type, object_id, domain_key)" in statements
    assert "domain_key VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL" in statements
    assert "owner_subject VARCHAR(160) NOT NULL" in statements
    assert statements.count("ENGINE=InnoDB") == 4
    assert tables == [line.split()[2] for line in statements.splitlines() if line.startswith("CREATE TABLE")]
    assert not any(keyword in statements for keyword in ("CREATE DATABASE", "ALTER TABLE", "DROP", "CASCADE"))
