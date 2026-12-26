"""D2 arithmetic over already verified contributions. No traversal, source selection or allocation."""

from decimal import Decimal, DecimalException, Inexact, ROUND_HALF_EVEN, localcontext
import re

from .errors import DeError


def _check(condition):
    if not condition:
        raise DeError("VERSION_INCOMPATIBLE", "运算与贡献键、单位、范围或完整性证据不一致", stage="D2")


def _amount(value):
    _check(type(value) is str and re.fullmatch(r"-?[0-9]{1,32}(?:\.[0-9]{1,12})?", value))
    return Decimal(value)


def supports(task):
    calc = task.get("calculation") or {}
    arity = {"POSITIVE_DIFFERENCE": 2, "SUM_PATH_PRODUCTS": 3}.get(calc.get("operation"))
    names = calc.get("operands")
    return bool(arity and calc.get("schema_version") == 2 and calc.get("missing") == "UNKNOWN"
                and isinstance(names, list) and len(names) == arity and all(type(s) is str and s for s in names)
                and len(set(names)) == arity and type(calc.get("scale")) is int
                and 0 <= calc["scale"] <= 12 and task.get("scale") == calc["scale"]
                and task.get("datatype") == "decimal" and task.get("result_key") and task.get("batch"))


def verified_quantity(task, verified):
    """This requires a trusted host port. A normal flat FACTS bundle is insufficient."""
    requested = task["requested"]
    scope = dict(unit=requested["unit"], grain=requested["grain"], key=task["result_key"],
                 snapshot=task["batch"], window=requested)
    _check(getattr(verified, "complete", None) is True
           and getattr(verified, "request_digest", None) == task["request"].request_digest
           and getattr(verified, "metric", None) == task["metric"]
           and getattr(verified, "review_ref", None) == task["review_ref"]
           and getattr(verified, "scope", None) == scope and getattr(verified, "evidence_ref", None))
    return calculate(task["calculation"], scope, getattr(verified, "contributions", None))


def calculate(calculation, scope, contributions):
    """Internal arithmetic only. The trusted reader must independently attest scope and row keys."""
    op = calculation.get("operation")
    arity = {"POSITIVE_DIFFERENCE": 2, "SUM_PATH_PRODUCTS": 3}.get(op)
    if not arity:
        raise DeError("CAPABILITY_UNAVAILABLE", "未支持的数量运算", stage="D2")
    try:
        operands = calculation["operands"]
        scale = calculation["scale"]
        _check(calculation["schema_version"] == 2 and calculation["missing"] == "UNKNOWN"
               and type(scale) is int and 0 <= scale <= 12 and isinstance(operands, (tuple, list))
               and len(operands) == len(set(operands)) == arity and all(type(s) is str and s for s in operands))
        _check(all(scope[k] for k in ("unit", "grain", "key", "window", "snapshot"))
               and set(contributions) == set(operands))
        for role, part in contributions.items():
            _check(part["scope"] == scope and part["evidence_ref"] and part["role"] == role)
        with localcontext() as ctx:
            ctx.prec = 1600
            ctx.traps[Inexact] = True
            parts = [contributions[key] for key in operands]
            lines = []
            if op == "POSITIVE_DIFFERENCE":
                left, right = parts
                _check(left["evidence_ref"] != right["evidence_ref"])
                total = max(Decimal(0), _amount(left["value"]) - _amount(right["value"]))
            else:
                root, usage, loss = parts
                amount = _amount(root["value"])
                _check(amount >= 0)
                paths = root["paths"]
                _check(0 < len(paths) <= 10000)
                used, seen = set(), set()
                total = Decimal(0)
                for path in paths:
                    _check(isinstance(path, (list, tuple)) and 0 < len(path) <= 16
                           and all(isinstance(k, str) and k for k in path)
                           and len(set(path)) == len(path) and tuple(path) not in seen)
                    seen.add(tuple(path))
                    value = amount
                    for key in path:
                        used.add(key)
                        rate, extra = _amount(usage["rows"][key]), _amount(loss["rows"][key])
                        _check(rate > 0 and extra >= 0)
                        value *= rate * (1 + extra)
                    lines.append(dict(path=list(path), value=format(value, "f")))
                    total += value
                _check(used == usage["rows"].keys() == loss["rows"].keys())
            ctx.traps[Inexact] = False
            result = total.quantize(Decimal(1).scaleb(-scale), rounding=ROUND_HALF_EVEN)
        return dict(value=format(result, "f"), unit=scope["unit"], lines=lines,
                    dependencies=[p["evidence_ref"] for p in parts])
    except (KeyError, TypeError, ValueError, AttributeError, DecimalException):
        raise DeError("VERSION_INCOMPATIBLE", "缺少可验证的完整数量贡献", stage="D2") from None
