"""Local operator gate and ABC-VAL routes using real services with offline stores."""

from contextlib import closing
from hashlib import sha256

from fastapi.testclient import TestClient
import pytest

from backend.tests.fixtures.abc_val import Scenario, bootstrap_facts
from cognitive_platform.abc_val_rest import LocalWorkbench, ORIGIN
from cognitive_platform.abc_val_workbench import Workbench
from cognitive_platform.domains.c_resources.c2_model import C2Error
from cognitive_platform.main import app
from scripts.poc.abc_val.demo import DemoSecurity
from scripts.poc.abc_val.scenario import MAPPING_ID


AUTH = ("operator", "contract-test-not-a-real-secret")
POST = {"Origin": ORIGIN, "X-ABC-VAL-Request": "workbench"}


@pytest.fixture
def local_client():
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 49152)) as client:
        yield client


@pytest.fixture
def mounted(monkeypatch, local_client):
    with closing(bootstrap_facts()) as facts:
        scene = Scenario(facts, security=DemoSecurity())
        active = scene.publish(scene.first_draft, 0)
        assert active.status == "ENABLED"
        scene.approve_count()
        service = Workbench(scene, active.candidate.ref, scene.be08, scene.queries, scene.reader,
                            {"vip": scene.vip, "key": scene.key_user})
        monkeypatch.setattr(app.state, "abc_val", LocalWorkbench(sha256(AUTH[1].encode()).digest(), service),
                            raising=False)
        yield local_client, scene, service


def query(client, operation, case="vip"):
    return client.post("/api/abc-val/query", auth=AUTH, headers=POST, json={"operation": operation, "case": case})


def test_disabled_by_default(local_client):
    assert local_client.get("/abc-val", auth=AUTH).status_code == 503
    assert local_client.get("/api/abc-val/status", auth=AUTH).json()["error"]["reason"] == "WORKBENCH_DISABLED"


def test_operator_and_origin_are_required(mounted):
    client, _, _ = mounted
    denied = client.get("/abc-val")
    assert denied.status_code == 401 and "Basic" in denied.headers["WWW-Authenticate"]
    assert client.get("/api/abc-val/status", auth=("operator", "wrong")).status_code == 401
    assert client.get("/api/abc-val/status", auth=AUTH, headers={"Host": "untrusted.local"}).status_code == 403
    assert client.post("/api/abc-val/query", auth=AUTH, json={"operation": "chain", "case": "vip"}).status_code == 403
    response = client.post("/api/abc-val/query", auth=AUTH, headers=POST,
                           json={"operation": "chain", "case": "operator", "identity": "vip"})
    assert response.status_code == 400
    assert query(client, "SELECT 1").status_code == 400
    assert client.get("/api/abc-val/evidence/" + "x" * 32, auth=AUTH).status_code == 404
    page = client.get("/abc-val", auth=AUTH)
    for text in ("企业认知平台后端验证台", "/api/abc-val/", "组合业务链"):
        assert text in page.text
    assert "__CSP_NONCE__" not in page.text and "frame-ancestors 'none'" in page.headers["Content-Security-Policy"]
    assert AUTH[1] not in page.text
    with TestClient(app, base_url=ORIGIN, client=("192.0.2.9", 49152)) as remote:
        assert remote.get("/abc-val", auth=AUTH).status_code == 403


def test_status_independently_checks_live_binding(mounted):
    client, scene, service = mounted
    ready = client.get("/api/abc-val/status", auth=AUTH).json()
    assert ready["status"] == "READY" and ready["ontop"]["available"]
    assert ready["activation"] == "ACTIVE"
    assert ready["mapping"]["generation"] == 1
    scene.endpoint.deployments.pop(service.ref)
    stopped = client.get("/api/abc-val/status", auth=AUTH).json()
    assert stopped["status"] == "NOT_READY" and not stopped["ontop"]["available"]
    assert stopped["configuration"] == ready["configuration"] and stopped["activation"] == "UNVERIFIED"
    assert query(client, "places").status_code == 503


def test_probe_failure_even_with_activated_pointer(mounted, monkeypatch):
    client, scene, _ = mounted

    def unavailable(*_):
        raise C2Error("ONTOP_UNAVAILABLE")

    monkeypatch.setattr(scene.c2, "execute_semantic_query", unavailable)
    state = client.get("/api/abc-val/status", auth=AUTH).json()
    assert state["configuration"]["revision"] == 1
    assert state["status"] == "NOT_READY"
    assert state["ontop"] == {"available": False, "reason": "ONTOP_UNAVAILABLE"}


@pytest.mark.parametrize(("case", "customer", "order"), [("vip", "CUST_VIP_01", "SO1001"), ("key", "CUST_KEY_01", "SO1002")])
def test_each_scope_has_two_real_one_hop_calls(mounted, case, customer, order):
    client, _, _ = mounted
    result = query(client, "chain", case).json()
    assert result["status"] == "OK"
    assert len(result["rows"]) == 1
    assert result["rows"][0]["customer"].endswith("/" + customer)
    assert result["rows"][0]["order"].endswith("/" + order)
    assert result["rows"][0]["item"].endswith("/FG_A100")
    calls = result["calls"]
    assert calls["places"]["call_id"] != calls["orders"]["call_id"]
    assert calls["places"]["scope_ref"] != calls["orders"]["scope_ref"]
    for operation in ("places", "orders"):
        response = query(client, operation, case)
        assert list(response.json()["calls"]) == [operation]


def test_empty_result_is_success(mounted):
    client, scene, _ = mounted
    scene.security.target_override = ("urn:abc-val:finished-item/FG_D400",)
    response = query(client, "orders")
    assert response.status_code == 200 and response.json()["rows"] == []


def test_count_uses_be08_and_evidence_is_scoped(mounted):
    client, scene, _ = mounted
    for case, other in (("vip", "key"), ("key", "vip")):
        response = query(client, "count_orders", case)
        assert response.status_code == 200, response.json()
        record = response.json()
        assert record["counts"] == [1] and record["call_id"] == record["evidence_id"]
        assert record["evidence_id"] in scene.store.rows
        assert record["authorization_ref"] and record["scope_ref"]
        uri = "/api/abc-val/evidence/" + record["evidence_id"]
        assert client.get(uri, auth=AUTH, params={"case": other}).status_code == 404
        evidence = client.get(uri, auth=AUTH, params={"case": case}).json()
        assert evidence["a4"]["data"]["references"]["evidence_id"] == record["evidence_id"]
        scene.security.denied.add((case, "a4.execution.evidence"))
        evidence = client.get(uri, auth=AUTH, params={"case": case}).json()
        assert evidence["a4"]["data"]["references"]["evidence_id"] is None
        scene.security.denied.add((case, "be08.evidence.read"))
        assert client.get(uri, auth=AUTH, params={"case": case}).status_code == 404


def test_formal_drift_disables_queries_and_old_evidence(mounted):
    client, scene, _ = mounted
    receipt = query(client, "count_orders").json()
    draft = scene.a5.revise(scene.operator, MAPPING_ID, scene.candidate, expected_revision=1)
    scene.a5.publish(scene.operator, MAPPING_ID, draft.revision, expected_generation=1)
    assert query(client, "chain").status_code == 503
    uri = "/api/abc-val/evidence/" + receipt["evidence_id"]
    assert client.get(uri, auth=AUTH).status_code == 503


def test_drift_while_projecting_a4_withholds_receipt(mounted, monkeypatch):
    client, scene, service = mounted
    call_id = query(client, "count_orders").json()["evidence_id"]
    original = service._context

    def change(*args):
        draft = scene.a5.revise(scene.operator, MAPPING_ID, scene.candidate, expected_revision=1)
        scene.a5.publish(scene.operator, MAPPING_ID, draft.revision, expected_generation=1)
        return original(*args)

    monkeypatch.setattr(service, "_context", change)
    assert client.get("/api/abc-val/evidence/" + call_id, auth=AUTH).status_code == 503


def test_standby_reports_unavailable(monkeypatch, local_client):
    monkeypatch.setattr(app.state, "abc_val", LocalWorkbench(sha256(AUTH[1].encode()).digest(), reason="STANDBY"),
                        raising=False)
    assert local_client.get("/abc-val", auth=AUTH).status_code == 200
    assert local_client.get("/api/abc-val/status", auth=AUTH).json()["ontop"]["available"] is False
    assert query(local_client, "places").json()["error"]["reason"] == "STANDBY"
