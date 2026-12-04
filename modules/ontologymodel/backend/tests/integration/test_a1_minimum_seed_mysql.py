"""Opt-in real database validation. Requires the OPT-02-03 execution approval."""

from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
import json
import os
from pathlib import Path
from uuid import UUID

from fastapi.testclient import TestClient
import pytest

from backend.tests.fixtures.a1_seed import REQUEST, TestAccess, TestApprovalSource, build_a4, interrupt_after, make_seeder
from cognitive_platform.domains.a_assets.a123_model import SubjectRef
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a6_service import LifecycleService
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from scripts.seeds.a1_minimum_trusted import CHECK, REFERENCE, SeedApproval, SeedError, SeedTarget, VERSION, WRITE_ACTIONS
from scripts.seeds.a1_seed_mysql import MySQLAccount, MySQLSeedStorage


pytestmark = pytest.mark.skipif(os.environ.get("OPT02_MYSQL_WRITE") != "1",
                                 reason="requires explicit OPT-02-03 MySQL write approval")

_EXPECTED = {"b1_model": 1, "b1_version": 1, "b1_member": 1, "b1_review": 1, "b1_reference": 7,
             "a1_asset": 1, "a2_asset_metadata": 1, "a3_asset_responsibility": 1,
             "a3_asset_responsibility_history": 1, "a6_asset_lifecycle_event": 1}


def approved_run():
    raw = json.loads(Path(os.environ["OPT02_APPROVAL_FILE"]).read_text(encoding="utf-8"))
    target = SeedTarget(UUID(raw["instance_id"]), raw["host"], raw["port"], raw["database"])
    if (raw["domain"], raw["model"], raw["version"]) != (VERSION.model.domain, VERSION.model.model, VERSION.version):
        raise SeedError("INVALID_ASSET_SPEC")
    request = replace(REQUEST, target=target, tenant=raw["tenant"], operator=raw["operator"],
                      application=raw["application"], owner=SubjectRef(raw["owner_kind"], raw["owner"]),
                      label=raw["label"], scope=raw["scope"], digest=raw["digest"], ttl_sha256=raw["ttl_sha256"])
    approval = SeedApproval(raw["reference"], request, frozenset(raw["actions"]),
                            datetime.fromisoformat(raw["valid_from"]), datetime.fromisoformat(raw["expires_at"]),
                            raw["revoked"])
    if os.environ.get("OPT02_CONFIRM_DATABASE") != target.database:
        raise SeedError("TARGET_CONFIRMATION_MISMATCH")
    if raw.get("purpose") != "OPT-02-03_MYSQL_TEST":
        raise SeedError("APPROVAL_DENIED")
    conflict = raw["conflict_check"]
    if conflict["reference"] == approval.reference or conflict["label"] == request.label:
        raise SeedError("INVALID_ASSET_SPEC")
    conflict_approval = replace(approval, reference=conflict["reference"], actions=frozenset({CHECK}),
                                request=replace(request, label=conflict["label"]))
    return request, approval, conflict_approval


def storage_for(target):
    return MySQLSeedStorage(target, **{
        role: MySQLAccount(os.environ[f"OPT02_{role.upper()}_USER"], os.environ[f"OPT02_{role.upper()}_PASSWORD"])
        for role in ("reader", "b1", "assets", "lifecycle")
    })


def observe_review(storage, claim):
    # Test audit observer only. The seeder and A4 use the injected verifier, not these tables.
    with closing(storage.read_connection()) as db, closing(db.cursor()) as cursor:
        cursor.execute(
            """SELECT r.actors, r.created_at FROM b1_review r
                 JOIN b1_version v ON v.id = r.version_id JOIN b1_model m ON m.model_key = v.model_key
                WHERE m.domain_key = %s AND m.model_key = %s AND v.version_key = %s
                  AND v.digest = %s AND r.revision = %s AND r.outcome = 'APPROVED'""",
            (VERSION.model.domain.encode(), VERSION.model.model.encode(), VERSION.version.encode(),
             claim.digest, claim.revision),
        )
        row = cursor.fetchone()
    return (json.loads(row[0]), row[1].replace(tzinfo=UTC)) if row else None


def counts(storage):
    with closing(storage.read_connection()) as db, closing(db.cursor()) as cursor:
        result = {}
        for table in (*_EXPECTED, "b1_entity"):
            cursor.execute(f"SELECT COUNT(*) FROM `{table}`")
            result[table] = cursor.fetchone()[0]
        return result


def test_minimum_seed_real_mysql_resume_repeat_and_a4_readback(monkeypatch):
    request, approval, conflict = approved_run()
    storage = storage_for(request.target)

    def bound_asset():
        with storage.readers().assets.transaction(readonly=True) as repo:
            return repo.find(REFERENCE)

    security = TestAccess(request, bound_asset)
    def lookup(reference):
        _, current, current_conflict = approved_run()
        return next((record for record in (current, current_conflict) if record.reference == reference), None)

    approvals = TestApprovalSource(approval, lambda claim: observe_review(storage, claim),
                                   clock=lambda: datetime.now(UTC), lookup=lookup)

    def seeder():
        return make_seeder(request, security, approvals, storage, approval.reference)

    initial = seeder().check()
    before = counts(storage)
    pending = initial["next_actions"]
    if os.environ.get("OPT02_MYSQL_RESUME") == "1":
        # Reject other data before resuming. The public check has also verified the bound sample and approval.
        expected = {}
        for action, tables in (
            ("b1.register", ("b1_model",)), ("b1.import", ("b1_version", "b1_member", "b1_reference")),
            ("b1.review", ("b1_review",)),
            ("a1.register", ("a1_asset", "a2_asset_metadata", "a3_asset_responsibility", "a3_asset_responsibility_history")),
            ("a6.activate", ("a6_asset_lifecycle_event",)),
        ):
            expected.update((table, 0 if action in pending else _EXPECTED[table]) for table in tables)
        assert {key: before[key] for key in expected} == expected
        assert (before["b1_entity"] > 0) == ("b1.import" not in pending)
    else:
        assert pending == WRITE_ACTIONS and all(value == 0 for value in before.values())
    # Each injected exception discards a committed result, then a new seeder observes it independently.
    for action, service, method, remaining in (
        ("b1.import", B1Service, "import_package", WRITE_ACTIONS[2:]),
        ("b1.review", B1Service, "record_review", WRITE_ACTIONS[3:]),
        ("a1.register", AssetService, "register_asset", WRITE_ACTIONS[4:]),
        ("a6.activate", LifecycleService, "activate", ()),
    ):
        if action not in pending:
            continue
        with monkeypatch.context() as patch:
            interrupt_after(patch, service, method)
            with pytest.raises(InterruptedError):
                seeder().apply()
        assert seeder().check()["next_actions"] == remaining

    prior = counts(storage)
    assert prior["b1_entity"] > 0 and {key: prior[key] for key in _EXPECTED} == _EXPECTED
    observed = seeder().check()
    repeat = seeder().apply()
    assert repeat == observed and repeat["status"] == "ALREADY_READY" and repeat["applied"] == ()
    assert repeat["activation_revision"] == 1 and repeat["evidence_source"] == "MYSQL_TEST"

    with pytest.raises(SeedError, match="B1_MODEL_CONFLICT"):
        make_seeder(conflict.request, security, approvals, storage, conflict.reference).check()
    assert counts(storage) == prior

    _, app = build_a4(monkeypatch, storage.readers(), security, approvals, approval.reference)
    headers = {"Authorization": "Bearer fixture-observer"}
    with TestClient(app) as client:
        listing = client.get("/api/a4/assets", headers=headers)
        assert listing.status_code == 200 and [row["asset_id"] for row in listing.json()["items"]] == [repeat["asset_id"]]
        path = f"/api/a4/assets/{repeat['asset_id']}/context"
        exact = {field: repeat[field] for field in ("version", "digest", "activation_revision")}
        params = {"level": "STANDARD", **exact}
        context = client.get(path, params=params, headers=headers)
        assert context.status_code == 200
        assert {field: context.json()["exact_reference"][field] for field in exact} == exact
        assert client.get(path, params=params, headers={"Authorization": "Bearer fixture-other"}).status_code == 404
        security.revoked.add(security.observer)
        assert client.get(path, params=params, headers=headers).status_code == 404
    assert counts(storage) == prior
    print(json.dumps(repeat, sort_keys=True))
