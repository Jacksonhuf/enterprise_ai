"""V3 reviewed metric expressions. No query text, adapter choice or formulas from callers."""

from datetime import date, datetime
from decimal import Decimal, DecimalException, ROUND_HALF_EVEN, localcontext
from hashlib import sha256
import json
import operator
import re

from .errors import DeError
from .fg_json_store import loads_json


MATH = dict(ADD=operator.add, SUB=operator.sub, MUL=operator.mul, DIV=operator.truediv)
COMPARE = dict(EQ=operator.eq, NE=operator.ne, LT=operator.lt, LE=operator.le, GT=operator.gt,
               GE=operator.ge, IN=lambda x, y: x in y, CONTAINS=operator.contains)


def supports(program):
    def valid(node, depth=0):
        if depth > 16:
            return False
        if node["op"] in MATH:
            return valid(node["left"], depth + 1) and valid(node["right"], depth + 1)
        return node["op"] == "NUMBER" or (node["op"] in (
            "SUM", "AVG", "MAX", "MIN", "COUNT", "COUNT_DISTINCT") and "field" in node)

    try:
        source = loads_json(program["source_json"])
        if program["schema_version"] != 3:
            return False
        if source["mode"] == "RESULT":
            return source["merge"] in ("NONE", "SUM", "RATIO", "WEIGHTED_AVG", "DISTINCT")
        return source["mode"] == "FACTS" and valid(source["expression"])
    except (ValueError, KeyError, TypeError, RecursionError):
        return False


def describe(task):
    program = task["program"]
    src = loads_json(program["source_json"])
    scope = task["requested"]
    axes = {}
    for i, field in enumerate(src["dimensions"]):
        # Never expose physical columns, resource IDs, configuration or row scopes to F.
        axes[f"d{i}"] = dict(datatype=task["types"].get(f"source.dimensions.{i}", "string"),
                             label=task["window"].get("labels", {}).get(f"d{i}"),
                             semantic=field if isinstance(field, dict) else None)
    return dict(mode=src["mode"], grain=scope["grain"], unit=scope["unit"], date_role=scope["date_role"],
                start=scope["start"], end=scope["end"], observed_at=scope.get("observed_at"),
                period=(task["window"]["period"] if src["mode"] == "RESULT" else
                        "DAY" if src.get("date_field") else "WHOLE"),
                parameters=program["inputs"], dimensions=axes, groups=task["window"]["groups"],
                filters=task["window"]["filters"], operators=["eq", "in"])


def require(ok):
    if not ok:
        raise ValueError("metric contract mismatch")


def typed(value, kind):
    if kind == "boolean":
        require(type(value) is bool)
    elif kind == "string":
        require(isinstance(value, str) and 0 < len(value) <= 1024)
    elif kind == "date":
        require(date.fromisoformat(value).isoformat() == value)
    elif kind == "dateTime":
        value = datetime.fromisoformat(value)
        require(value.tzinfo is not None)
    else:
        require(kind in ("integer", "decimal", "double", "float") and type(value) in (str, int))
        require(re.fullmatch(r"-?\d{1,30}" + ("" if kind == "integer" else r"(\.\d{1,12})?"), str(value)))
        value = Decimal(value)
    return value


def bind(task, payload):
    if not supports(task["program"]):
        raise DeError("CAPABILITY_UNAVAILABLE", "不支持该正式指标定义")
    spec = describe(task)
    try:
        params = payload["parameters"]
        axes = payload.get("dimensions", [])
        filters = payload.get("filters", [])
        require(type(params) is dict and params.keys() == {s["name"] for s in spec["parameters"]})
        for arg in spec["parameters"]:
            typed(params[arg["name"]], arg["datatype"])
        if "start" in params:
            require(spec["start"] <= params["start"] < params["end"] <= spec["end"])
            if spec["period"] == "WHOLE":
                require(params["start"] == spec["start"] and params["end"] == spec["end"])
            if spec["period"] == "MONTH":
                require(params["start"].endswith("-01") and params["end"].endswith("-01"))
        require(axes in spec["groups"] and type(filters) is list and len(filters) <= 16)
        selected = {}
        for f in filters:
            key = f["property"]
            require(set(f) == {"property", "operator", "value"} and key in spec["filters"] and key not in selected)
            require(f["operator"] in ("eq", "in"))
            values = [f["value"]] if f["operator"] == "eq" else f["value"]
            require(type(values) is list and 1 <= len(values) <= 64)
            for value in values:
                typed(value, spec["dimensions"][key]["datatype"])
            fixed = task["window"].get("fixed_dimensions", {})
            if key in fixed and any(value != fixed[key] for value in values):
                raise DeError("AUTHORIZATION_DENIED", "筛选超出已审核的数据范围")
            selected[key] = values
        query = dict(parameters=params, dimensions=axes, filters=selected)
        digest = sha256(json.dumps(query, sort_keys=True, allow_nan=False).encode()).hexdigest()
        return dict(task, query=query, query_digest=digest)
    except (TypeError, KeyError, ValueError):
        raise DeError("INVALID_REQUEST", "参数、日期范围、过滤或分组与正式定义不符") from None


def accepts(task, bindings, inputs):
    if not task.get("program"):
        return not bindings
    names = dict(bindings)
    spec = describe(task)
    required = {arg["name"]: arg["datatype"] for arg in spec["parameters"]}
    types = {arg["name"]: arg["datatype"] for arg in inputs}
    return (supports(task["program"]) and [] in spec["groups"] and required.keys() <= names.keys()
            and names.keys() - required.keys() <= set(spec["filters"])
            and all(types.get(v) == (required[k] if k in required else spec["dimensions"][k]["datatype"])
                    for k, v in names.items()))


def bound_metric(task, item, inputs):
    metric = task["metrics"][item["reference"]["object_id"]]
    if not metric.get("program"):
        return metric
    params, filters = {}, []
    for k, v in dict(item.get("bindings", {})).items():
        if k in metric["window"]["filters"]:
            filters.append(dict(property=k, operator="eq", value=inputs[v]["value"]))
        else:
            params[k] = inputs[v]["value"]
    return bind(metric, dict(parameters=params, filters=filters))


def condition(node, path, row, types, params):
    if not node:
        return True
    op = node["op"]
    if op in ("AND", "OR", "NOT"):
        parts = [condition(x, f"{path}.args.{i}", row, types, params) for i, x in enumerate(node["args"])]
        if op == "NOT":
            return None if parts[0] is None else not parts[0]
        decisive = op == "OR"
        return decisive if decisive in parts else None if None in parts else not decisive
    field = path + ".field"
    kind = types[field]
    right = node.get("value")
    if isinstance(right, dict):
        right = params[right["parameter"]] if "parameter" in right else row[path + ".value"]

    def compare(value):
        if op in ("IS_NULL", "NOT_NULL"):
            return (value is None) == (op == "IS_NULL")
        if value is None or right is None:
            return None
        other = ([typed(v, kind) for v in right] if op == "IN"
                 else typed(right, types.get(path + ".value", kind)))
        return COMPARE[op](typed(value, kind), other)

    if node.get("quantifier"):
        require(type(row[field]) is list)
        values = [compare(x) for x in row[field]]
        decisive = node["quantifier"] == "ANY"
        if not values:
            return False if decisive else None
        return decisive if decisive in values else None if None in values else not decisive
    return compare(row[field])


class ZeroDivisor(Exception):
    pass


def expression(node, buckets, types, params, path="source.expression"):
    op = node["op"]
    if op == "NUMBER":
        return Decimal(node["value"])
    if op in MATH:
        a = expression(node["left"], buckets, types, params, path + ".left")
        b = expression(node["right"], buckets, types, params, path + ".right")
        if op == "DIV" and b == 0:
            raise ZeroDivisor()
        if a is None or b is None:
            return None
        return MATH[op](a, b)
    field = path + ".field"
    rows, = [rows for fields, rows in buckets if field in fields]
    seen, values = {}, []
    for row in rows:
        matches = condition(node.get("where"), path + ".where", row, types, params)
        if matches is None:
            return None
        if not matches:
            continue
        value = typed(row[field], types[field]) if row[field] is not None else None
        if node.get("keys"):
            key = tuple(typed(row[k], types[k]) for k in
                        (f"{path}.keys.{i}" for i in range(len(node["keys"]))))
            if key in seen:
                require(seen[key] == value)
                continue
            seen[key] = value
        if value is not None:
            values.append(value)
        elif op not in ("COUNT", "COUNT_DISTINCT"):
            return None
    if op in ("COUNT", "COUNT_DISTINCT"):
        return Decimal(len(set(values) if op == "COUNT_DISTINCT" else values))
    if not values:
        return None
    if op == "SUM":
        return sum(values)
    if op == "AVG":
        return sum(values) / len(values)
    return {"MIN": min, "MAX": max}[op](values)


def merge(src, rows, unit):
    if not rows:
        return None
    op = src["merge"]
    if op == "DISTINCT":
        keys = set()
        for row in rows:
            ids = row["distinct_keys"]
            require(type(ids) is list and all(type(i) is str and i.strip() for i in ids)
                    and len(set(ids)) == len(ids) == typed(row[src["measure"]], "integer"))
            keys.update(ids)
        return Decimal(len(keys))
    if op in ("RATIO", "WEIGHTED_AVG"):
        numerator = sum(typed(row[src["numerator"]], "decimal") for row in rows)
        weights = [typed(row[src["denominator"]], "decimal") for row in rows]
        require(all(v >= 0 for v in weights))
        if not sum(weights):
            raise ZeroDivisor()
        return numerator * (100 if op == "RATIO" and unit == "%" else 1) / sum(weights)
    require(op == "SUM" or len(rows) == 1)
    return sum(typed(row[src["measure"]], "decimal") for row in rows)


def _calculate(task, collections):
    src = loads_json(task["program"]["source_json"])
    query, types = task["query"], task["types"]
    axes, params = query["dimensions"], query["parameters"]
    facts = src["mode"] == "FACTS"
    unit = task["requested"]["unit"]
    indexed, groups = [], set() if axes else {()}
    unknown = set()
    for part in task["layout"]:
        by_key = {}
        grains = set()
        for raw in collections[part["name"]]:
            if facts:
                row = {path: raw[field] for path, field in part["fields"].items()}
                when = "source.date_field" if "date_field" in src else None
            else:
                row, when = raw, src.get("date_column")
                if any(row[k] != v for k, v in src["fixed"].items()):
                    continue
                grain = tuple(row[k] for k in src["grain"])
                require(None not in grain and grain not in grains)
                grains.add(grain)
            if when:
                day = typed(row[when], "date")
                require(task["requested"]["start"] <= day < task["requested"]["end"])
                if not facts and task["window"]["period"] == "MONTH":
                    require(day.endswith("-01"))
                if not params["start"] <= day < params["end"]:
                    continue
            dims = {}
            for axis in set(axes).union(query["filters"]):
                pos = "source.dimensions." + axis[1:]
                kind = types.get(pos, "string")
                value = typed(row[pos if facts else src["dimensions"][int(axis[1:])]], kind)
                if axis in query["filters"] and value not in [typed(x, kind) for x in query["filters"][axis]]:
                    break
                dims[axis] = str(value) if isinstance(value, (Decimal, datetime)) else value
            else:
                group = tuple(dims[k] for k in axes)
                if facts:
                    applies = condition(src.get("where"), "source.where", row, types, params)
                    if applies is False:
                        continue
                    if applies is None:
                        unknown.add(group)
                groups.add(group)
                require(len(groups) <= 1000)
                by_key.setdefault(group, []).append(row)
        indexed.append((part["fields"], by_key))

    results = []
    for group in sorted(groups):
        buckets = [(fields, index.get(group, [])) for fields, index in indexed]
        reason = "UNKNOWN"
        try:
            if group in unknown:
                value = None
            elif facts:
                value = expression(src["expression"], buckets, types, params)
            else:
                value = merge(src, buckets[0][1], unit)
        except ZeroDivisor:
            value, reason = None, "ZERO_DIVISOR"
        if value is not None:
            rounded = value.quantize(Decimal(1).scaleb(-(task["scale"] or 0)), rounding=ROUND_HALF_EVEN)
            require(rounded.adjusted() < 30 and (task["datatype"] != "integer" or value == rounded))
            value = format(rounded, "f")
        results.append(dict(dimensions=dict(zip(axes, group)), value=value, reason=reason if value is None else None))
    if axes:
        return dict(unit=unit, rows=results, row_count=len(results))
    return dict(unit=unit, value=results[0]["value"], reason=results[0]["reason"],
                row_count=int(results[0]["value"] is not None))


def evaluate(task, collections):
    try:
        with localcontext() as ctx:
            ctx.prec = 150
            return _calculate(task, collections)
    except (KeyError, TypeError, ValueError, DecimalException, OverflowError):
        raise DeError("VERSION_INCOMPATIBLE", "来源字段、粒度、类型或合并证据不符合正式定义", stage="D2") from None
