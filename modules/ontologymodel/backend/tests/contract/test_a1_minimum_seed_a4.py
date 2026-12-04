import pytest
from fastapi.testclient import TestClient

from backend.tests.fixtures.a1_seed import DEPENDENCY, SeedFixture, build_a4
from cognitive_platform.main import app as default_app


OBSERVER = {"Authorization": "Bearer fixture-observer"}
OTHER = {"Authorization": "Bearer fixture-other"}


@pytest.fixture(scope="module")
def seeded():
    fixture = SeedFixture()
    return fixture, fixture.seeder().apply()


@pytest.fixture
def composed(monkeypatch, seeded):
    fixture, receipt = seeded
    providers, app = build_a4(monkeypatch, fixture.storage.readers(), fixture.security, fixture.approvals)
    with TestClient(app) as client:
        yield fixture, client, receipt, providers
    fixture.security.revoked.clear()
    fixture.approvals.available = True


def exact_params(receipt):
    return {"level": "STANDARD", **{field: receipt[field] for field in ("version", "digest", "activation_revision")}}


def test_seed_is_discoverable_with_standard_and_exact_context(composed):
    fixture, client, receipt, providers = composed
    asset_id = receipt["asset_id"]
    listing = client.get("/api/a4/assets", headers=OBSERVER)
    assert listing.status_code == 200 and [item["asset_id"] for item in listing.json()["items"]] == [asset_id]
    path = f"/api/a4/assets/{asset_id}/context"
    standard = client.get(path, params={"level": "STANDARD"}, headers=OBSERVER)
    assert standard.status_code == 200
    assert standard.json()["asset"]["name"] == fixture.security.request.label
    assert standard.json()["professional"]["package_digest"] == receipt["digest"]
    assert standard.json()["asset"]["version"] == {"package_version": receipt["version"], "activation_revision": 1}
    params = exact_params(receipt)
    exact = client.get(path, params=params, headers=OBSERVER)
    assert exact.status_code == 200
    assert {key: exact.json()["exact_reference"][key] for key in params if key != "level"} == {
        key: params[key] for key in params if key != "level"
    }
    effective = providers.resolve_effective(fixture.security.observer, asset_id, dependency=DEPENDENCY)
    assert (effective.asset_id, effective.key.version, effective.digest, effective.lifecycle_revision) == (
        asset_id, receipt["version"], receipt["digest"], receipt["activation_revision"],
    )


@pytest.mark.parametrize(("field", "value"), (("version", "2.0.0"), ("digest", "a" * 64), ("activation_revision", 2)))
def test_bad_exact_selector_is_hidden(composed, field, value):
    _, client, receipt, _ = composed
    path = f"/api/a4/assets/{receipt['asset_id']}/context"
    response = client.get(path, params={**exact_params(receipt), field: value}, headers=OBSERVER)
    assert response.status_code == 404 and response.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize("revoked", (False, True), ids=("other-tenant", "revoked"))
def test_cross_tenant_or_revoked_consumer_cannot_discover_or_read(composed, revoked):
    fixture, client, receipt, _ = composed
    headers = OBSERVER if revoked else OTHER
    if revoked:
        fixture.security.revoked.add(fixture.security.observer)
    listing = client.get("/api/a4/assets", headers=headers)
    assert listing.status_code == 200 and listing.json()["items"] == []
    path = f"/api/a4/assets/{receipt['asset_id']}/context"
    assert client.get(path, params=exact_params(receipt), headers=headers).status_code == 404


def test_unavailable_approval_source_fails_closed(composed):
    fixture, client, receipt, _ = composed
    fixture.approvals.available = False
    path = f"/api/a4/assets/{receipt['asset_id']}/context"
    response = client.get(path, params=exact_params(receipt), headers=OBSERVER)
    assert response.status_code in {404, 503} and "professional" not in response.json()


def test_unavailable_candidate_source_fails_closed(composed, monkeypatch):
    fixture, client, receipt, _ = composed

    def unavailable(*args):
        raise OSError("test candidate provider unavailable")

    monkeypatch.setattr(fixture.security, "asset_ids", unavailable)
    assert client.get("/api/a4/assets", headers=OBSERVER).status_code == 503
    path = f"/api/a4/assets/{receipt['asset_id']}/context"
    assert client.get(path, params=exact_params(receipt), headers=OBSERVER).status_code == 503


def test_default_app_has_no_opt02_authentication_override():
    with TestClient(default_app) as client:
        assert client.get("/api/a4/assets", headers=OBSERVER).status_code == 503
