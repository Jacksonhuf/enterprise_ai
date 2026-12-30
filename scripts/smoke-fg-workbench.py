"""Smoke the F/G workbench gateway against scripts/fg_workbench_fixture_host.py.

Saves, reopens and publishes one term, metric, rule and experience through the gateway,
checks that an author without publish rights is refused, and replays an idempotency key.
"""

import argparse
from datetime import UTC, datetime, timedelta
import json
import sys
import urllib.error
import urllib.request
from uuid import uuid4

PREFIX = "/api/v1/cognitive/workbench/v1"
SECTIONS = ("background", "insights", "applicability", "limitations", "sources")


class Gateway:
    def __init__(self, base):
        self.base = base.rstrip("/") + PREFIX

    def post(self, path, body, user="demo-admin", key=None, expect=200):
        headers = {"Authorization": "Bearer " + user, "Content-Type": "application/json"}
        if key:
            headers["Idempotency-Key"] = key
        req = urllib.request.Request(self.base + path, json.dumps(body).encode(), headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as reply:
                status, out = reply.status, json.load(reply)
        except urllib.error.HTTPError as err:
            status, out = err.code, json.load(err)
        if status != expect:
            sys.exit(f"FAIL {path}: expected {expect}, got {status} {out}")
        return out

    def release(self, group, form, extra=None):
        key = uuid4().hex
        saved = self.post(f"/{group}/save", form, key=key)
        again = self.post(f"/{group}/save", form, key=key)
        assert (saved["draft_id"], saved["draft_revision"]) == (again["draft_id"], again["draft_revision"])
        draft = dict(draft_id=saved["draft_id"], expected_draft_revision=saved["draft_revision"], **(extra or {}))
        reopened = self.post(f"/{group}/read", {"draft_id": saved["draft_id"]}, user="demo-user")
        assert "publish" not in reopened["allowed_actions"], reopened
        self.post(f"/{group}/publish", draft, user="demo-user", key=uuid4().hex, expect=403)
        assert "publish" in saved["allowed_actions"], saved
        base = self.post(f"/{group}/publish", draft, key=uuid4().hex)["base"]
        view = self.post(f"/{group}/read", base)
        assert view["display_status"] == "EFFECTIVE" and "revise" in view["allowed_actions"], view
        versions = self.post(f"/{group}/versions", {"asset_id": base["asset_id"]})["items"]
        assert versions[-1]["base"] == base, versions
        print(f"PASS {group}: saved, replayed, reopened, denied for author, published v{base['revision']}, read back")
        return view


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8080")
    gw = Gateway(parser.parse_args().base)
    tag = uuid4().hex[:6]

    model = gw.post("/models/discover", {})["items"][0]
    domain = model["domain"]
    history = gw.post("/models/versions", dict(domain=domain, model=model["model"]))
    version = next(v for v in history["items"] if v["display_status"] == "EFFECTIVE")
    package = dict(domain=domain, model=model["model"], version=version["version"], digest=version["digest"])
    subject = next(c["target"] for c in gw.post("/metrics/reference-candidates", dict(package, position="subject"))["items"]
                   if c["target"]["iri"].endswith("Order"))

    def field(name):
        return {"field": dict(package, source="B1", iri=subject["iri"][:-5] + name, kind="DATATYPE_PROPERTY")}

    row = gw.post("/mappings/read", {"mapping_id": "orders"})
    mapping = dict(mapping_id="orders", revision=row["revision"], mapping_digest=row["mapping_digest"],
                   generation=row["formal"]["generation"])
    print("PASS models/mappings: discovered model, subject and published mapping")
    metric = gw.release("metrics", dict(
        kind="B2_METRIC", execution_version=3, name="订单金额合计" + tag, domain=domain, subject=subject,
        unit="元", scale=2, date_policy="FIELD",
        source=dict(mode="FACTS", expression=dict(op="SUM", id="total", field=field("amount")),
                    dimensions=[field("plant")], date_field=field("due_date"), mappings=[mapping])))

    rule = dict(kind="B2_RULE", name="工厂订单金额达标" + tag, domain=domain, subject=subject, constraint="HARD",
                inputs=[dict(name="start", datatype="date"), dict(name="end", datatype="date"),
                        dict(name="plant", datatype="string")],
                groups=[dict(id="C1", name="金额门槛", test=dict(
                    op="GE", left=dict(source="METRIC", reference=metric["binding"]["metric"],
                                       bindings=dict(start="start", end="end", d0="plant")),
                    right=dict(source="VALUE", datatype="decimal", value="1000.00", unit="元", scale=2)))],
                combination=dict(op="GROUP", id="C1"))
    gw.release("rules", rule)

    choices = gw.post("/terms/name-candidates", dict(domain=domain, subject=subject, limit=100))["items"]
    choice = next(c for c in choices if c["name_source"].get("target") == metric["binding"]["metric"])
    term = dict(kind="B2_TERM", domain=domain, subject=subject, name_source=choice["name_source"],
                aliases=["订单总额" + tag])
    gw.post("/terms/conflicts", term)
    gw.release("terms", dict(term, definition="统计期内订单金额之和"))

    sections = {k: [{"segments": [{"text": "示例内容"}]}] for k in SECTIONS}
    sections["insights"] = [{"segments": [{"text": "关注"}, {"ref_id": "r1"}]}]
    gw.release("knowledge", dict(kind="B31_EXPERIENCE", name="大额订单跟进" + tag, domain=domain,
                                 content=dict(definition="大额订单需提前跟进", sections=sections),
                                 references=[dict(ref_id="r1", position="insights", purpose="判断依据",
                                                  target=metric["binding"]["metric"])]),
               {"kind": "B31_EXPERIENCE"})

    res = row["candidate"]["resources"][0]
    shape = gw.post("/resources/resources/structure", dict(
        source_id=res["source_id"], source_revision=res["source_revision"], resource_id=res["resource_id"],
        resource_revision=res["revision"]))
    selections, mapping_id = {res["resource_id"]: shape["digest"]}, "smoke-" + tag
    copy = gw.post("/mappings/save", dict(mapping_id=mapping_id, candidate=row["candidate"], selections=selections))
    key = dict(asset_id=history["asset_id"], mapping_id=mapping_id)
    intent = dict(action="PUBLISH_ENABLE", operation_id=uuid4().hex, key=key, revision=copy["revision"],
                  mapping_digest=copy["mapping_digest"], expected_generation=0,
                  before=gw.post("/mappings/runtime", key)["before"],
                  expires_at=(datetime.now(UTC) + timedelta(minutes=5)).isoformat())
    done = gw.post("/mappings/execute", dict(intent=intent, selections=selections))
    assert done["status"] == "ENABLED", done
    assert gw.post("/mappings/runtime", key)["current"]["status"] == "ACTIVE"
    print("PASS mappings/execute: consent resolved at G, mapping published and C2 runtime active")


if __name__ == "__main__":
    main()
