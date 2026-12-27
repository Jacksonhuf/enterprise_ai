from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from backend.tests.contract.test_p1_workbench import make_scene
from backend.tests.fixtures.p72_methods import budget, confirm, output, prior, section, step, supply
from cognitive_platform import knowledge_workbench as kw
from cognitive_platform.domains.b_cognition import method_drafts as md
from cognitive_platform.domains.b_cognition.drafts import _MemoryRepository
from cognitive_platform.method_workbench import MethodWorkbench
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
from cognitive_platform.workbench_rest import mount_workbench


@pytest.fixture
def api(monkeypatch):
    scene = make_scene()
    scene.providers["identity_provider"].authenticate.side_effect = lambda user: SecurityContext(
        CallMode.DELEGATED, Principal(PrincipalKind.USER, user), Principal(PrincipalKind.APPLICATION, "app"), "test")
    repo = _MemoryRepository()
    monkeypatch.setattr(kw, "MySQLRepository", lambda _: repo)
    deps = SimpleNamespace(connect=None, owner_display=lambda e, user: user, audit=lambda _: None,
                           tenant_for=scene.tenant.get)
    service = MethodWorkbench(deps, scene.assets, scene.lifecycle, None, None, None, None, Mock(),
                              Mock(), None, Mock(), **scene.providers)
    app = FastAPI()
    mount_workbench(app, service, lambda user: user if user in scene.tenant else None, methods=True)
    with TestClient(app) as client:
        def post(op, body, key=None, status=200, user="alice"):
            headers = {"Authorization": "Bearer " + user}
            if key:
                headers["Idempotency-Key"] = key
            res = client.post("/api/b3/workbench/methods/" + op, json=body, headers=headers)
            assert res.status_code == status, (op, res.text)
            return res.json()

        yield SimpleNamespace(post=post, check=lambda data: post("check", data), service=service, scene=scene)


def codes(api, data):
    return {i["code"] for i in api.check(data)["issues"]}


def test_budget_roundtrip(api):
    request = dict(kind=md.KIND, domain="finance", name="预算复核")
    saved = api.post("save", request, "minimum")
    assert saved["display_status"] == "PENDING" and len(saved["issues"]) == 4
    selector = dict(kind=md.KIND, draft_id=saved["draft_id"], expected_draft_revision=1)
    api.post("publish", selector, "empty", 422)
    body = budget("finance")
    assert codes(api, body) == {"REVIEW_SOURCE"}
    ready = confirm(body, api.check)
    checked = api.check(ready)
    assert not checked["issues"]
    ready["content"].update(summary="更新说明", aliases=["费用核对"])
    assert api.check(ready)["steps"] == checked["steps"]
    first, second = checked["steps"]
    assert first["prerequisites"] == [] and second["prerequisites"] == ["balance"]
    assert second["inputs"] == ["额度上限"]
    assert second["bindings"][0]["selection"] == "EXPLICIT"
    edit = dict(ready, **selector)
    updated = api.post("save", edit, "edit", user="bob")
    assert updated == api.post("save", edit, "edit", user="bob")
    api.post("save", edit, "stale", 409)
    doc = dict(draft_id=saved["draft_id"])
    api.post("read", doc, status=404, user="other")
    result = api.post("read", doc)
    assert result["owner_display"] == "alice" and result["steps"] == checked["steps"]
    official = md.Form.model_validate(ready).compile()
    assert official.steps[0].outputs == ("可用额度",)
    assert official.steps[1].prerequisites == ("balance",) and official.steps[1].inputs == ("额度上限",)


def test_budget_ambiguity_and_changes(api):
    body = budget("finance")
    a, b = body["content"]["steps"]
    b["method"][1] = dict(prior=dict(role="available", unit="CNY", purpose="额度上限"))
    assert codes(api, body) == {"CONFIRM_SOURCE"}
    assert api.check(body)["steps"][1]["bindings"][0]["suggestion"]["step_id"] == "balance"
    other = dict(deepcopy(a), id="another")
    body["content"]["steps"].insert(1, other)
    assert codes(api, body) == {"AMBIGUOUS_SOURCE"}
    b["method"][1] = prior("balance", "available", "额度上限", unit="CNY")
    ready = confirm(body, api.check)
    assert not codes(api, ready)
    steps = ready["content"]["steps"]
    steps[0]["method"][1]["result"]["name"] = "部门可用额度"
    assert codes(api, ready) == {"REVIEW_SOURCE"}
    steps[0]["method"][1]["result"]["unit"] = "USD"
    assert codes(api, ready) == {"RESULT_MISMATCH"}
    steps.pop(0)
    assert codes(api, ready) == {"NOT_PREVIOUS"}


def test_budget_order_and_transitive_impact(api):
    body = budget("finance")
    body["content"]["steps"].append(step("explain", "说明", prior("evaluate", "note", "复核依据")))
    ready = confirm(body, api.check)
    steps = ready["content"]["steps"]
    steps[0]["name"] = "复核冻结额度"
    assert codes(api, ready) == {"REVIEW_SOURCE", "UPSTREAM_INVALID"}
    steps.reverse()
    assert "NOT_PREVIOUS" in codes(api, ready)
    steps[0]["method"] = [dict(before="explain")]
    assert "NOT_PREVIOUS" in codes(api, ready)


def test_condition_and_local_identity(api):
    body = budget("finance")
    a, b = body["content"]["steps"]
    a.update(necessity="CONDITIONAL", condition=[dict(runtime="允许复核"), dict(text=" = 是")])
    assert codes(api, confirm(body, api.check)) == {"CONDITIONAL_SOURCE"}
    a["condition"] = []
    assert "REQUIRED_FOR_ACTIVATION" in codes(api, body)
    a["condition"] = [output("invalid", "条件内声明")]
    api.post("check", body, status=400)
    a["condition"] = [dict(text="确认额度 AND")]
    assert "INCOMPLETE_EXPRESSION" in codes(api, body)
    a["necessity"] = "OPTIONAL"
    assert "UNEXPECTED_CONDITION" in codes(api, body)
    b["id"] = "balance"
    api.post("check", body, status=400)


def test_multiple_views_and_plain_text(api):
    body = budget("finance")
    view = body["content"]["perspectives"][0]
    view.update(focus=["额度"], condition="按部门")
    body["content"]["perspectives"].append(dict(id="risk", name="风险", description=section("账期")))
    body["content"]["steps"][1]["perspective"] = "risk"
    official = md.Form.model_validate(confirm(body, api.check)).compile()
    assert official.perspectives[0].focus == ("额度",) and official.steps[1].perspective == "risk"
    assert official.perspectives[0].condition == "按部门"
    assert not official.references
    body["content"]["steps"][0]["method"].append(output("available", "另一份额度"))
    assert "DUPLICATE_RESULT" in codes(api, body)


def test_six_steps_and_optional_branch(api):
    data = confirm(supply("manufacturing"), api.check)
    result = api.check(data)
    assert not result["issues"]
    _, _, stock, gate, selection, summary = result["steps"]
    assert [(i["step_id"], i["result_id"]) for i in stock["bindings"]] == [
        ("S01", "demand"), ("S02", "available")]
    assert gate["prerequisites"] == ["S03", "S01"] and gate["inputs"] == ["要求评价替代", "缺口", "待评价行"]
    assert selection["prerequisites"] == ["S04"] and summary["optional"] == ["S04", "S05"]
    definition = md.Form.model_validate(data).compile()
    assert md.model.method_scope(definition, ("S06",))[0] == {"main", "S01", "S02", "S03", "S06"}
    assert md.model.method_scope(definition, ("S05",))[0] == {"main", "S01", "S02", "S03", "S04", "S05"}
    assert "S03/gap" in definition.steps[3].condition
    saved = api.post("save", data, "six")
    assert api.post("read", dict(draft_id=saved["draft_id"]))["steps"] == result["steps"]
    steps = data["content"]["steps"]
    steps[2]["method"][0]["prior"].update(step_id="S02", result_id="available")
    assert codes(api, data) == {"RESULT_MISMATCH", "UPSTREAM_INVALID"}
    steps[3]["condition"].clear()
    assert "REQUIRED_FOR_ACTIVATION" in codes(api, data)


def test_metric_binding_and_review_after_change(api):
    data = budget("finance")
    target = dict(source="B2", kind="METRIC", object_id="balance", revision=1, digest="b" * 64)
    data["references"] = [dict(ref_id="limit", target=target, position="balance", purpose="可用额度")]
    method = data["content"]["steps"][0]["method"]
    method.append(dict(ref_id="limit"))
    method[1]["result"].update(ref_id="limit")
    assert "RESULT_BINDING_REQUIRED" in codes(api, data)
    data["references"][0]["usage"] = "DETERMINISTIC"
    assert codes(api, data) == {"BINDING_REQUIRED", "UPSTREAM_INVALID"}
    api.service.support = lambda e, t: t.object_id == "balance"
    ready = confirm(data, api.check)
    assert not codes(api, ready)
    ready["references"][0]["target"].update(revision=2, digest="c" * 64)
    assert codes(api, ready) == {"REVIEW_SOURCE"}
    ready["references"][0]["position"] = "evaluate"
    api.post("check", ready, status=422)


def test_description_only_view_and_order_limits(api):
    data = budget("finance")
    view, = data["content"]["perspectives"]
    del view["name"]
    ready = confirm(data, api.check)
    assert md.Form.model_validate(ready).compile().perspectives[0].name == "按申请部门和预算期间核对"
    steps = ready["content"]["steps"]
    steps[1]["method"] = [dict(before="balance")]
    assert api.check(ready)["steps"][1]["optional"] == ["balance"]
    steps[0]["method"] = [output("x" + str(i), "结果") for i in range(13)]
    assert "STEP_LIMIT" in codes(api, ready)
    steps.extend(step("s" + str(i), "复核", "检查") for i in range(23))
    api.post("check", ready, status=400)
