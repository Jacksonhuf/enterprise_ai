"""Bounded group evaluation over versioned definitions and verified row sets."""

from datetime import date
from decimal import Decimal
from hashlib import sha256
import json
import operator

from . import metric_program
from .errors import DeError


OPS = dict(EQ=operator.eq, NE=operator.ne, GT=operator.gt, GE=operator.ge, LT=operator.lt, LE=operator.le)
NA = "NOT_APPLICABLE"
STATE = {True: "SATISFIED", False: "UNSATISFIED", None: "UNKNOWN", NA: NA}
ABSENT = object()


def supports(expr, tasks):
    plan = tasks[":plan"]
    form, pins = plan["form"], plan["pins"]
    marker = sha256(json.dumps([form, pins], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    decision = expr["decision"]
    if (len(decision) != 1 or decision[0].get("left", {}).get("name") != marker
            or expr["subject"] != form["subject"] or expr["constraint"] != form["constraint"]):
        return False
    proof = pins["binding"]
    contexts = {proof["context"]} if proof else set()
    if proof and proof["count"] > 1 and (form.get("applies") or any(
            not g.get("steps") and g["mode"] == "DIRECT" and not g.get("quantifier") for g in form["groups"])):
        return False
    for name, task in tasks.items():
        if name.startswith("RULE:"):
            binding = task["metrics"].get(":plan", {}).get("pins", {}).get("binding")
            if binding:
                contexts.add(binding["context"])
    if (proof and any(t not in ("date", "string", "boolean", "integer", "decimal")
                      for t in pins["fields"].values())):
        return False
    if len(contexts) > 1:
        return False

    def valid(node):
        if isinstance(node, list):
            return all(map(valid, node))
        if not isinstance(node, dict):
            return True
        if node.get("source") == "FIELD" and not proof:
            return False
        if node.get("source") == "METRIC":
            ref = node["reference"]
            target = tasks.get(ref["object_id"], {})
            return (not node.get("steps") and target.get("metric") == ref
                    and metric_program.accepts(target, node.get("bindings", {}), form.get("inputs", [])))
        if node.get("steps") and (not proof or any(s["target"]["iri"] not in proof["keys"] for s in node["steps"])):
            return False
        if node.get("op") == "RULE":
            ref = node["reference"]
            dep = tasks.get("RULE:" + ref["object_id"])
            if node.get("steps") and (not dep or not dep["metrics"].get(":plan", {}).get("pins", {}).get("binding")):
                return False
            return (dep and dep["rule"] == ref
                    and (expr["constraint"] != "HARD" or dep["expression"]["constraint"] == "HARD"))
        return all(map(valid, node.values()))

    return valid(form)


def combine(op, states):
    if op == "NOT":
        return None if states[0] in (None, NA) else not states[0]
    if states and all(s == NA for s in states):
        return NA
    decisive = op == "OR"
    if decisive in states:
        return decisive
    return None if any(s in (None, NA) for s in states) else not decisive


def quantify(mode, states):
    if mode == "ALL":
        return combine("AND", states) if states else None
    result = combine("OR", states)
    return combine("NOT", [result]) if mode == "NONE" else result


def require(ok):
    if not ok:
        raise DeError("VERSION_INCOMPATIBLE", "规则证据与审核范围、键或类型不符", stage="D2")


def scalar(value, datatype):
    if value is ABSENT or value is None:
        return value
    if datatype == "decimal":
        require(type(value) in (str, int) and len(str(value)) <= 128)
        number = Decimal(value)
        require(number.is_finite())
        return number
    if datatype == "date":
        return date.fromisoformat(value)
    require(type(value) is {"integer": int, "boolean": bool, "string": str}.get(datatype))
    return value


def evaluate(task, read, load, child):
    plan = task["metrics"][":plan"]
    form, pins = plan["form"], plan["pins"]
    binding = pins["binding"]
    inputs = task["inputs"]
    findings, cache, results = [], {}, {}
    budget = 65536

    def distinct(rows, iri):
        nonlocal budget
        require(type(rows) is list and len(rows) <= 4096)
        budget -= len(rows)
        require(budget >= 0)
        unique = {}
        fields = binding["keys"][iri]
        for row in rows:
            key = row["key"]
            require(set(key) == set(fields) and all(type(v) in (str, int) and v != "" for v in key.values()))
            identity = tuple(key[k] for k in fields)
            require(unique.setdefault(identity, row) is row or json.dumps(unique[identity], sort_keys=True) == json.dumps(row, sort_keys=True))
        return list(unique.values())

    def follow(rows, steps):
        for step in steps:
            name = step["direction"] + ":" + step["relation"]["iri"]
            linked = []
            for row in rows:
                links = row.get("links", {}).get(name)
                require(type(links) is list and len(linked) + len(links) <= 4096)
                linked.extend(links)
            rows = distinct(linked, step["target"]["iri"])
        return rows

    def operand(item, row, path):
        if item["source"] == "INPUT":
            item = inputs[item["name"]]
        if item["source"] == "FIELD":
            rows = follow([row], item.get("steps", []))
            require(len(rows) <= 1)
            value = rows[0]["values"].get(item["field"]["iri"], ABSENT) if rows else ABSENT
            return scalar(value, pins["fields"][path])
        if item["source"] == "METRIC":
            metric = metric_program.bound_metric(task, item, inputs)
            key = (item["reference"]["object_id"], metric.get("query_digest"))
            if key not in cache:
                cache[key] = read(metric)
            return scalar(cache[key], "decimal")
        return scalar(item["value"], item["datatype"])

    def condition(node, row, path):
        op = node["op"]
        if op in ("AND", "OR", "NOT"):
            parts = [condition(n, row, f"{path}.args.{i}") for i, n in enumerate(node["args"])]
            value = combine(op, parts)
            if NA in parts:
                findings.append(dict(phase="condition", node=path, state=NA))
            return value
        if op in ("EXISTS", "NOT_EXISTS"):
            return bool(follow([row], node["steps"])) == (op == "EXISTS")
        if op == "RULE":
            key = "RULE:" + node["reference"]["object_id"]
            args = {name: dict(inputs[local]) for name, local in node.get("bindings", {}).items()}
            target = follow([row], node.get("steps", []))
            if not target:
                return None
            require(len(target) == 1)
            selected = target[0]
            dep = task["metrics"][key]
            proof = dep["metrics"].get(":plan", {}).get("pins", {}).get("binding")
            if selected is not None and proof:
                dep = dict(dep, selected=selected["key"])
            memo = key, json.dumps([args, dep.get("selected")], sort_keys=True)
            if memo not in cache:
                cache[memo] = child(dep, args)
            outcome = cache[memo]
            if outcome == NA:
                return NA
            return None if outcome == "UNKNOWN" else outcome == node["expected"]
        left = node["left"]
        if left.get("quantifier"):
            target = dict(left, steps=[], quantifier=None)
            states = []
            iri = left["field"]["iri"]
            for item in follow([row], left.get("steps", [])):
                raw = item["values"].get(iri, ABSENT)
                values = raw if isinstance(raw, list) else [raw]
                require(len(states) + len(values) <= 4096)
                for value in values:
                    states.append(compare(node, target, {"values": {iri: value}}, row, path))
            return quantify(left["quantifier"], states)
        return compare(node, left, row, row, path)

    def compare(node, left, row, origin, path):
        a = operand(left, row, path + ".left")
        op = node["op"]
        if a is ABSENT:
            return None
        if op in ("IS_NULL", "NOT_NULL"):
            return (a is None) == (op == "IS_NULL")
        if a is None:
            return None
        if op == "IN":
            return a in [operand(x, origin, path + ".right") for x in node["right"]]
        b = operand(node["right"], origin, path + ".right")
        if b is None or b is ABSENT:
            return None
        return b in a if op == "CONTAINS" else OPS[op](a, b)

    if binding:
        for key, value in binding["parameters"].items():
            require(type(inputs[key]["value"]) is type(value) and inputs[key]["value"] == value)
        roots = distinct(load(binding, task["call_id"]), form["subject"]["iri"])
        if "selected" in task:
            require(len(roots) == 1 and roots[0]["key"] == task["selected"])
    else:
        roots = [None]
    applies = form.get("applies")
    if applies:
        require(len(roots) <= 1)
        applicable = condition(applies, roots[0], "applies") if roots else None
        findings.append(dict(phase="applies", node="scope", state=STATE[applicable]))
    else:
        applicable = True

    def group(g, path):
        rows = follow(roots, g.get("steps", []))
        states = []
        for row in rows:
            scope = condition(g["applies"], row, path + ".applies") if g.get("applies") else True
            states.append(condition(g["test"], row, path + ".test") if scope is True
                          else NA if scope is False else None)
        if g["mode"] == "COUNT":
            if any(s in (None, NA) for s in states):
                return (NA if all(s == NA for s in states) else None), None
            count = states.count(True)
            return OPS[g["count_op"]](count, g["count"]), count
        if g.get("quantifier"):
            return quantify(g["quantifier"], states), None
        require(len(states) <= 1)
        return (states[0] if states else None), None

    def combine_groups(node):
        return results[node["id"]] if node["op"] == "GROUP" else combine(
            node["op"], [combine_groups(n) for n in node["args"]])

    outcome = NA if applicable is False else None
    if applicable is True:
        for i, g in enumerate(form["groups"]):
            state, count = group(g, f"groups.{i}")
            results[g["id"]] = state
            findings.append(dict(phase="decision", node=g["id"], state=STATE[state], count=count))
        outcome = combine_groups(form["combination"])
        if (outcome is True and any(f["state"] == NA for f in findings)
                or task["expression"]["policy"] == "REQUIRE_COMPLETE" and None in results.values()):
            outcome = None
    return dict(outcome=STATE[outcome], applicable=applicable, constraint=form["constraint"],
                policy=task["expression"]["policy"],
                missing=[f["node"] for f in findings if f["state"] == "UNKNOWN"],
                not_applicable=[f["node"] for f in findings if f["state"] == NA],
                counterevidence=[f["node"] for f in findings if f["state"] == "UNSATISFIED"]), findings
