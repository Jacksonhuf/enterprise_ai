"""P6-2: formal B2 rule versions, typed dependencies and lifecycle at the ABC boundary."""

from types import SimpleNamespace

import pytest

from backend.tests.contract.test_p51_metric_workbench import api, metrics, post as metric_post, storage, supply
from backend.tests.contract.test_p52_metric_publication import published, selector
from backend.tests.contract.test_p61_rule_workbench import clause, post
from cognitive_platform.domains.b_cognition.b2_model import B2Error
from cognitive_platform.shared.errors import InternalCallError


support = SimpleNamespace(supports_rule=lambda expr, tasks: expr["schema_version"] == 2)
pytestmark = pytest.mark.parametrize("published", [support], indirect=True)


def basic(p):
    test = dict(op="GE", left=dict(source="INPUT", name="cost"),
                right=dict(source="VALUE", datatype="integer", value=20))
    form = clause(p.form["subject"], test)
    return dict(form, name="费用门槛", inputs=[dict(name="cost", datatype="integer")])


def release(p, form, key="a"):
    draft = post(p, "save", form, key)
    assert "publish" in draft["allowed_actions"]
    return post(p, "publish", selector(draft), key + "-publish")


def test_replay_versions_change_and_old_base(published):
    p = published
    form = basic(p)
    first = release(p, form)
    key = dict(draft_id=first["draft_id"], expected_draft_revision=1)
    assert post(p, "publish", key, "a-publish") == first
    original = post(p, "read", first["base"])
    assert original["executable"] and original["original"]["expression"]["decision"][0]["operator"] == "GE"
    task = p.providers.rule_workbench.rule_task
    inputs = p.providers.rule_workbench.rule_inputs("m:alice", first["base"], "describe")
    assert inputs["base"] == first["base"] and [spec["name"] for spec in inputs["inputs"]] == ["cost"]
    assert task("m:alice", first["base"], {"cost": 30}, "t")["inputs"]["cost"]["datatype"] == "integer"
    for value in (True, 30.0, "30", {"value": 30, "datatype": "integer"}):
        with pytest.raises(B2Error, match="INVALID_BINDING"):
            task("m:alice", first["base"], {"cost": value}, "t")
    assert post(p, "search", dict(domain=form["domain"]))["items"][0]["base"] == first["base"]
    edit = dict(original["form"], base=first["base"])
    edit["groups"][0]["test"]["op"] = "LT"
    draft = post(p, "save", edit, "next")
    assert post(p, "read", first["base"])["executable"]
    second = post(p, "publish", selector(draft), "switch")
    assert second["base"]["revision"] == 2
    versions = post(p, "versions", dict(asset_id=first["base"]["asset_id"]))
    assert [v["display_status"] for v in versions["items"]] == ["INACTIVE", "EFFECTIVE"]
    assert len(p.ledger.events) == 2
    post(p, "read", first["base"], status=409)
    assert post(p, "read", second["base"])["original"]["expression"]["decision"][0]["operator"] == "LT"


def test_result_metric_is_pinned_and_revocation_blocks(published):
    p = published
    result = metric_post(p, "publish", selector(metric_post(p, "save", p.form, "rate")), "rate-publish")
    metric = metric_post(p, "read", result["base"])["binding"]["metric"]
    test = dict(op="GE", left=dict(source="METRIC", reference=metric),
                right=dict(source="VALUE", datatype="decimal", value="70.00", unit="%", scale=2))
    published_rule = release(p, clause(p.form["subject"], test))
    base = published_rule["base"]
    wb = p.providers.rule_workbench
    task = wb.rule_task("m:alice", base, {}, "run")
    dependency = task["metrics"][metric["object_id"]]
    assert dependency["mode"] == "RESULT" and dependency["base"] == result["base"]
    assert post(p, "read", base)["metrics"][metric["object_id"]]["review_ref"] == dependency["review_ref"]
    with pytest.raises(B2Error):
        wb.rule_task("m:alice", base, {"rate": 100}, "fake")
    p.authority.live = False
    with pytest.raises(InternalCallError) as exc:
        wb.rule_task("m:alice", base, {}, "again")
    assert getattr(exc.value, "code", "") in ("REFERENCE_UNAVAILABLE", "BINDING_REQUIRED", "APPROVAL_REQUIRED") or (
        type(exc.value).__name__ == "AuthorizationDenied")


def test_missing_approval_and_unsupported_form_do_not_activate(published):
    p = published
    form = basic(p)
    form["groups"][0].update(mode="COUNT", count=1, count_op="EQ")
    draft = post(p, "save", form, "count")
    post(p, "publish", selector(draft), "not-supported", 422)
    p.blocked.add(("workbench", "b2.review"))
    other = post(p, "save", basic(p), "other")
    post(p, "publish", selector(other), "no-approval", 403)
    assert not p.ledger.events
    assert post(p, "read", dict(draft_id=other["draft_id"]))["display_status"] == "PENDING"
    assert not post(p, "search", dict(domain=form["domain"]))["items"]


def test_concurrent_publish_stages_one_version(published):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    p = published
    wb = p.providers.rule_workbench
    # SQLite's shared test connection does not support concurrent requests.
    wb._repository = None
    wb._drafts = wb._publisher().drafts
    wb._repository = wb._drafts._repository
    doc = post(p, "save", basic(p), "save")
    barrier = Barrier(2)

    def publish(_):
        barrier.wait(timeout=5)
        return wb._publisher().publish("m:alice", doc["draft_id"], 1, key="same", kind="B2_RULE")

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(publish, range(2))
    assert first == second and first.lifecycle_revision == 1
    assert len(p.ledger.events) == len(p.ledger.versions) == 1
    assert len(post(p, "versions", dict(asset_id=first.asset_id))["items"]) == 1


def test_formal_read_rejects_changed_review(published):
    p = published
    pub = release(p, basic(p))
    record, = p.ledger.events.values()
    record["event_digest"] = "0" * 64
    with pytest.raises(InternalCallError):
        p.providers.rule_workbench.rule_task("m:alice", pub["base"], {"cost": 20}, "test")
