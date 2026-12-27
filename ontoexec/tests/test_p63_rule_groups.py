"""Independent business oracles. No grant, production binding or initialized asset is created."""

from hashlib import sha256
import json

import pytest

from app import metric_facts, rule_groups as groups
from app.errors import DeError
from test_metric_facts import sample


def row(key, **values):
    return dict(key={"id": key}, values=values, links={})


def predicate(field, value, op="EQ", datatype="string"):
    return dict(op=op, left=dict(source="FIELD", field=dict(iri=field)),
                right=dict(source="VALUE", datatype=datatype, value=value))


def plan(subject, tests, *, count=False, context="same"):
    fields = {}
    clauses = []
    for i, test in enumerate(tests):
        group = dict(id=f"C{i+1}", mode="DIRECT", test=test)
        if count:
            group.update(mode="COUNT", count=1, count_op="EQ")
        clauses.append(group)
        if test["op"] == "AND":
            for j, p in enumerate(test["args"]):
                fields[f"groups.{i}.test.args.{j}.left"] = p["right"]["datatype"]
        elif test.get("left", {}).get("source") == "FIELD":
            fields[f"groups.{i}.test.left"] = test["right"]["datatype"]
    ids = [dict(op="GROUP", id=g["id"]) for g in clauses]
    form = dict(subject=dict(iri=subject), constraint="HARD", groups=clauses,
                combination=ids[0] if len(ids) == 1 else dict(op="AND", args=ids))
    pins = dict(binding=dict(keys={subject: ["id"]}, parameters={}, count=1, context=context), fields=fields)
    marker = sha256(json.dumps([form, pins], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    expr = dict(subject=form["subject"], constraint="HARD", policy="STRONG_KLEENE",
                decision=[dict(left=dict(name=marker))])
    return dict(expression=expr, inputs={}, metrics={":plan": dict(form=form, pins=pins)}, call_id=subject)


def run(task, rows, read=None, child=None):
    return groups.evaluate(task, read, lambda binding, call: rows, child)


def header(key, start, end, plant="P-N", status="RELEASED"):
    return row(key, item="P001", plant=plant, start=start, end=end, status=status)


@pytest.mark.parametrize("day,total", [("2026-05-31", 1), ("2026-06-01", 1), ("2026-06-10", 1), ("2027-01-01", 0)])
def test_bom_half_open_unique_header(day, total):
    filters = [predicate("item", "P001"), predicate("plant", "P-N"), predicate("status", "RELEASED"),
               predicate("start", day, "LE", "date"), predicate("end", day, "GT", "date")]
    task = plan("BOMHeader", [dict(op="AND", args=filters)], count=True)
    assert groups.supports(task["expression"], task["metrics"])
    rows = [header("BH-OLD", "2026-01-01", "2026-06-01"), header("BH-01", "2026-06-01", "2027-01-01"),
            header("BH-S1", "2026-01-01", "2027-01-01", plant="P-S"),
            header("draft", "2026-01-01", "2027-01-01", status="DRAFT")]
    outcome, proof = run(task, rows + rows)
    assert proof[0]["count"] == total
    assert outcome["outcome"] == ("SATISFIED" if total == 1 else "UNSATISFIED")
    if total:
        assert run(task, rows + [header("overlap", "2026-01-01", "2027-01-01")])[1][0]["count"] == 2
    assert run(task, [row("missing")])[0]["outcome"] == "UNKNOWN"
    assert run(task, [])[1][0]["count"] == 0
    with pytest.raises(DeError):
        run(task, rows + [row("BH-01")])


def convert(net, ratios):
    task, data = sample([net, ratios], names=("approved_net", "factor"))
    task["calculation"]["operation"] = "CONVERT_NET"
    for r in data.collections[1].rows:
        r.unit = "1"
    return metric_facts.calculate(task, data)


def test_conversion_coverage():
    assert convert([28, 20], ["0.5000"]) == "24.0000"
    assert convert([0], ["0.5000"]) == "0.0000"
    assert convert([], ["0.5000"]) is None
    for ratios in ([], [0], [-1], [1, 2]):
        with pytest.raises(DeError):
            convert([48], ratios)


@pytest.mark.parametrize("fault,expected", [
    ("none", "SATISFIED"), ("line", "UNSATISFIED"), ("approval", "UNSATISFIED"),
    ("net", "UNSATISFIED"), ("certificate", "UNSATISFIED"), ("contract", "UNSATISFIED"),
    ("missing", "UNKNOWN"), ("wrong_key", "ERROR"), ("wrong_context", "ERROR"),
    ("out_of_scope", "UNKNOWN"), ("contra_missing", "UNSATISFIED"), ("failure", "ERROR"),
])
def test_cr03_four_checks(fault, expected):
    ref = dict(object_id="converted")
    quantity = dict(op="GE", left=dict(source="METRIC", reference=ref),
                    right=dict(source="VALUE", datatype="decimal", value="20.0000"))
    identity = dict(op="AND", args=[predicate("line", "BL-02"), predicate("status", "APPROVED"),
                                   predicate("item", "M005"), predicate("plant", "P-N")])
    docs = {"cert": ("CERT-01", "QUAL-01"), "contract": ("CV-01", "C01")}
    uses = [dict(op="RULE", reference=dict(object_id=name), expected="SATISFIED") for name in docs]
    task = plan("AlternativeItem", [identity, quantity, *uses])
    dep = task["metrics"]
    dep["converted"] = dict(metric=ref)
    root = row("ALT-01", item="M005", plant="P-N", line="BL-03" if fault == "line" else "BL-02",
               status="REJECTED" if fault in ("approval", "contra_missing") else "APPROVED")
    sources = {}
    for i, (name, (key, owner)) in enumerate(docs.items(), 2):
        passed = fault != ("certificate" if name == "cert" else "contract")
        values = dict(owner=owner, approved=passed, start="2026-01-01", end="2027-01-01")
        values.update(purpose="SUBSTITUTION" if name == "cert" else "P001", plant="P-N")
        checks = [predicate(k, v) for k, v in values.items() if k not in ("approved", "start", "end")]
        checks += [predicate("approved", True, datatype="boolean"), predicate("start", "2026-06-10", "LE", "date"),
                   predicate("end", "2026-06-10", "GT", "date")]
        sub = plan(name, [dict(op="AND", args=checks)], context="other" if fault == "wrong_context" else "same")
        sub["rule"] = dict(object_id=name)
        dep["RULE:" + name] = sub
        sources[name] = row(key, **values)
        root["links"]["OUTGOING:" + name] = [row(key if fault != "wrong_key" else "other")]
        steps = [dict(direction="OUTGOING", relation=dict(iri=name), target=dict(iri=name))]
        dep[":plan"]["pins"]["binding"]["keys"][name] = ["id"]
        dep[":plan"]["form"]["groups"][i].update(subject=dict(iri=name), steps=steps)
    proof = dep[":plan"]
    task["expression"]["decision"][0]["left"]["name"] = sha256(
        json.dumps([proof["form"], proof["pins"]], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    assert groups.supports(task["expression"], dep) == (fault != "wrong_context")
    if fault == "wrong_context":
        return

    def read(_):
        if fault == "failure":
            raise DeError("EXECUTION_ERROR", "controlled read failed")
        net = [] if fault in ("missing", "contra_missing") else [38 if fault == "net" else 48]
        return convert(net, ["0.5000"])

    def child(t, inputs):
        if fault == "out_of_scope":
            return groups.NA
        return run(t, [sources[t["call_id"]]])[0]["outcome"]

    if expected == "ERROR":
        with pytest.raises(DeError):
            run(task, [root], read, child)
    else:
        result, proof = run(task, [root], read, child)
        assert result["outcome"] == expected and len(proof) == 4
        if fault == "contra_missing":
            task["expression"]["policy"] = "REQUIRE_COMPLETE"
            assert run(task, [root], read, child)[0]["outcome"] == "UNKNOWN"


def test_q3_and_empty_sets():
    assert groups.combine("NOT", [groups.NA]) is None
    assert groups.combine("AND", [groups.NA, False]) is False
    assert groups.combine("AND", [groups.NA, True]) is None
    assert groups.combine("OR", [groups.NA, False]) is None
    assert groups.combine("OR", [groups.NA, groups.NA]) == groups.NA
    assert groups.quantify("ANY", []) is False and groups.quantify("NONE", []) is True
    assert groups.quantify("ALL", []) is None
    t = plan("Reimbursement", [predicate("status", "signed"), predicate("status", "signed")])
    p = t["metrics"][":plan"]
    p["form"]["combination"]["op"] = "OR"
    for i in range(2):
        p["form"]["groups"][i]["applies"] = predicate("region", "A")
        p["pins"]["fields"][f"groups.{i}.applies.left"] = "string"
    assert run(t, [row(1, status="signed", region="B")])[0]["outcome"] == groups.NA
    del p["form"]["groups"][0]["applies"]
    assert run(t, [row(1, status="signed", region="B")])[0]["outcome"] == "UNKNOWN"


def test_approval_path_multivalued_field_and_missing():
    test = predicate("codes", "ok")
    test["left"]["quantifier"] = "ANY"
    t = plan("Expense", [test])
    p = t["metrics"][":plan"]
    p["pins"]["binding"]["keys"]["Approval"] = ["id"]
    step = dict(direction="INCOMING", relation=dict(iri="for"), target=dict(iri="Approval"))
    p["form"]["groups"][0].update(steps=[step], subject=step["target"], mode="COUNT", count=1, count_op="EQ")
    source = row("claim")
    approved = row("ref", codes=["other", "ok"])
    source["links"]["INCOMING:for"] = [approved, approved, row("second", codes=[])]
    assert run(t, [source])[0]["outcome"] == "SATISFIED"
    approved["values"].clear()
    assert run(t, [source])[0]["outcome"] == "UNKNOWN"
    source["links"].clear()
    with pytest.raises(DeError):
        run(t, [source])


def test_region_and_product_must_belong_to_the_same_factory():
    product = predicate("code", "P-1")
    product["left"].update(quantifier="ANY", steps=[
        dict(direction="OUTGOING", relation=dict(iri="canProduce"), target=dict(iri="Product"))])
    condition = dict(op="AND", args=[predicate("region", "华东"), product])
    t = plan("Factory", [condition], count=True)
    t["metrics"][":plan"]["pins"]["binding"]["keys"]["Product"] = ["id"]
    east, west = row("A", region="华东"), row("B", region="华西")
    east["links"]["OUTGOING:canProduce"] = [row("2", code="P-2")]
    west["links"]["OUTGOING:canProduce"] = [row("1", code="P-1")]
    assert run(t, [east, west])[0]["outcome"] == "UNSATISFIED"
    east["links"]["OUTGOING:canProduce"].append(row("1", code="P-1"))
    result, findings = run(t, [east, west])
    assert result["outcome"] == "SATISFIED" and findings[-1]["count"] == 1
    east["links"].clear()
    with pytest.raises(DeError):
        run(t, [east, west])


def test_reviewed_marker_and_scope_cannot_drift():
    task = plan("Expense", [predicate("status", "accepted")])
    plan_data = task["metrics"][":plan"]
    assert groups.supports(task["expression"], task["metrics"])
    plan_data["pins"]["binding"]["parameters"]["office"] = "West"
    assert not groups.supports(task["expression"], task["metrics"])
    task["inputs"]["office"] = {"value": "East"}
    with pytest.raises(DeError):
        groups.evaluate(task, None, lambda *_: pytest.fail("scope mismatch before read"), None)
