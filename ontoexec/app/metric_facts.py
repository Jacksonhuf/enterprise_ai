"""D's bounded, definition-driven V2 quantity calculation. No business-specific dispatch."""

from datetime import datetime
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from time import monotonic

from . import c2_inproc
from .errors import DeError


HANDLER = "metric.b2.facts.v2"


def supports(calculation):
    names = calculation.get("operands")
    arity = {"SUM_DIFFERENCE_PLUS_SUM": 3, "CONVERT_NET": 2}.get(calculation.get("operation"))
    return (calculation.get("schema_version") == 2 and arity is not None
            and calculation.get("missing") == "UNKNOWN" and type(calculation.get("scale")) is int
            and 0 <= calculation["scale"] <= 12 and isinstance(names, list) and len(names) == arity
            and all(isinstance(n, str) and n for n in names) and len(set(names)) == arity)


def _check(condition):
    if not condition:
        raise DeError("VERSION_INCOMPATIBLE", "指标、切片或完整集合与审核版本不符", stage="D2")


def resolve(asset, payload, call_id):
    providers = c2_inproc.configured()
    token = c2_inproc.evidence_var.get()
    if (not providers or not token or not providers.metric_workbench or not providers.c2_facts
            or asset["kind"] != "B2_METRIC" or asset["status"] != "EFFECTIVE"
            or set(payload) != {"metric_ref", "parameters"} or payload["metric_ref"] != HANDLER):
        raise DeError("CAPABILITY_UNAVAILABLE", "缺少受信明细执行绑定")
    base = dict(asset_id=asset["id"], revision=int(asset["version"]), digest=asset["digest"],
                lifecycle_revision=asset["activation_revision"])
    try:
        task = providers.metric_workbench.fact_task(token, base, call_id)
    except Exception as exc:
        _failure(exc)
    _check(task["base"] == base and task["metric"]["object_id"] == asset["b2_object_id"]
           and task["metric"]["digest"] == base["digest"] and task["metric"]["revision"] == base["revision"]
           and task["request"].call_id == call_id and supports(task["calculation"]))
    if payload["parameters"] != dict(task["request"].dimensions):
        raise DeError("INVALID_REQUEST", "参数必须与获批明细切片一致")
    return task


def _failure(exc):
    code = getattr(exc, "code", "")
    if type(exc).__name__ == "AuthorizationDenied" or code == "FACT_DENIED":
        raise DeError("AUTHORIZATION_DENIED", "明细数据范围未获授权") from None
    if code in ("REVISION_CONFLICT", "FACT_MISMATCH", "CONFIG_NOT_ACTIVE"):
        raise DeError("VERSION_INCOMPATIBLE", "指标或运行版本已变化") from None
    if code in ("BINDING_REQUIRED", "REFERENCE_UNAVAILABLE"):
        raise DeError("CAPABILITY_UNAVAILABLE", "缺少可用的完整事实来源") from None
    raise DeError("EXECUTION_ERROR", "未能取得完整的明细证据", stage="D2") from None


def calculate(task, verified):
    calculation = task["calculation"]
    _check(supports(calculation))
    operands = calculation["operands"]
    plans = {item["name"]: item for item in task["collections"]}
    sets = {item.name: item for item in verified.collections}
    factor = operands[1] if calculation["operation"] == "CONVERT_NET" else None
    _check(len(verified.collections) == len(task["collections"]) == len(operands)
           and plans.keys() == sets.keys() == set(operands) and verified.evidence_ref
           and len({item.evidence_ref for item in sets.values()}) == len(operands))
    scope = task["requested"]
    dims = dict(task["request"].dimensions)
    at = datetime.fromisoformat(scope["observed_at"])
    totals = {}
    # C2 decimals are bounded to 128 characters. Round only the final quantity.
    with localcontext() as ctx:
        ctx.prec = 280
        for name in operands:
            part, plan = sets[name], plans[name]
            _check(part.evidence_ref and len(part.rows) == plan["count"])
            if name == factor:
                _check(len(part.rows) == 1)
            seen = set()
            total = Decimal(0)
            for row in part.rows:
                _check(tuple(k for k, _ in row.key) == tuple(plan["keys"]) and row.key not in seen
                       and row.effective_at == at and len(row.dimensions) == len(dims)
                       and dict(row.dimensions) == dims and row.unit == ("1" if name == factor else scope["unit"])
                       and row.grain == scope["grain"] and row.time_role == scope["date_role"])
                seen.add(row.key)
                amount = Decimal(row.value)
                _check(amount.is_finite())
                total += amount
            totals[name] = total if seen else None
        if None in totals.values():
            return None
        if factor:
            _check(totals[factor] > 0)
            value = totals[operands[0]] * totals[factor]
        else:
            a, b, c = (totals[n] for n in operands)
            value = a - b + c
        return format(value.quantize(Decimal(1).scaleb(-calculation["scale"]), rounding=ROUND_HALF_EVEN), "f")


def execute(resolved):
    start = monotonic()
    env, asset = resolved["envelope"], resolved["asset"]
    if (env["capability_type"] != "BASIC_METRIC" or env["target"]["asset_id"] != asset["id"]
            or resolved.get("obligations")):
        raise DeError("AUTHORIZATION_DENIED", "无法对获批切片追加执行条件", stage="D2")
    task = resolve(asset, env["payload"], env["task_id"])
    _check(asset.get("fact_review") == task["review_ref"] and asset.get("fact_request") == task["request"].request_digest
           and env["target"].get("asset_version") == asset["version"])
    try:
        verified = c2_inproc.configured().c2_facts(c2_inproc.evidence_var.get(), task["request"])
    except Exception as exc:
        _failure(exc)
    value = calculate(task, verified)
    _check(task == resolve(asset, env["payload"], env["task_id"]))
    elapsed = (monotonic() - start) * 1000
    if elapsed > resolved["timeout_ms"]:
        raise DeError("EXECUTION_TIMEOUT", "完整明细执行超时", stage="D2")
    receipt = dict(metric=task["metric"], activation_revision=task["base"]["lifecycle_revision"],
                   review_ref=task["review_ref"], observation=task["observation"],
                   config=task["request"].config.model_dump(), request_digest=task["request"].request_digest,
                   evidence_ref=verified.evidence_ref,
                   collections=[dict(name=s.name, count=len(s.rows), evidence_ref=s.evidence_ref)
                                for s in verified.collections])
    step = dict(step=1, adapter=HANDLER, capability_type="BASIC_METRIC", duration_ms=int(elapsed),
                facts=receipt, ok=True)
    return dict(status="SUCCESS" if value is not None else "EMPTY", degraded=False, steps=[step],
                data=dict(value=value, row_count=int(value is not None), unit=task["requested"]["unit"],
                          reason=None if value is not None else "UNKNOWN", evidence_ref=verified.evidence_ref),
                rules_applied=[dict(id=HANDLER, version="2", operation=task["calculation"]["operation"], result=value)])
