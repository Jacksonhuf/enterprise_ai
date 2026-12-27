"""Definition-driven, single-capability B2 execution over trusted ABC ports."""

from decimal import Decimal, InvalidOperation, localcontext
from hashlib import sha256
import json
import operator
from time import monotonic, perf_counter

from . import c2_inproc, metric_facts, metric_program, quantity_results, resolver, rule_groups
from .errors import DeError


RULE = "rule.b2.v2"
METRIC = "metric.b2.reviewed"
_OPS = dict(EQ=operator.eq, GT=operator.gt, GE=operator.ge, LT=operator.lt, LE=operator.le)


def supports_rule(expression, metrics):
    """Stateless capability check for publication. No asset names or business reads."""
    if (expression.get("schema_version") != 2 or not expression.get("decision")
            or expression.get("policy") not in ("STRONG_KLEENE", "REQUIRE_COMPLETE")):
        return False
    slices = [{k: v for k, v in task["requested"].items() if k != "unit"} for task in metrics.values()
              if "requested" in task]
    if any(item != slices[0] for item in slices[1:]):
        return False
    if ":plan" in metrics:
        return rule_groups.supports(expression, metrics)
    for node in (expression.get("applies") or []) + list(expression["decision"]):
        if node["op"] in ("AND", "OR", "NOT"):
            continue
        if node["op"] != "COMPARE" or node["operator"] not in _OPS:
            return False
        for value in (node["left"], node["right"]):
            if value["source"] in ("VALUE", "INPUT"):
                continue
            if value["source"] != "METRIC" or value.get("scope_inputs"):
                return False
            task = metrics.get(value["reference"]["object_id"])
            if (not task or task["metric"] != value["reference"] or task["mode"] not in ("FACTS", "RESULT", "QUANTITY")
                    or task["requested"]["unit"] != value["unit"] or task["scale"] != value["scale"]
                    or task["datatype"] != value["datatype"]
                    or not metric_program.accepts(task, value.get("bindings", ()), expression.get("inputs", []))
                    or task["mode"] == "FACTS" and not task.get("program") and not metric_facts.supports(task["calculation"])
                    or task["mode"] == "QUANTITY" and not quantity_results.supports(task)):
                return False
    return True


def handler(cap, payload):
    providers = c2_inproc.configured()
    if cap == "BASIC_RULE" and set(payload) == {"inputs"} and getattr(providers, "rule_workbench", None):
        return RULE
    if (cap == "BASIC_METRIC" and "parameters" in payload
            and not set(payload).difference({"parameters", "dimensions", "filters"})
            and getattr(providers, "metric_workbench", None)):
        return METRIC


def _error(exc):
    code = getattr(exc, "code", "")
    if code in ("INVALID_BINDING", "INVALID_REQUEST"):
        raise DeError("INVALID_REQUEST", "输入与正式参数的名称、类型、单位或精度不一致") from None
    if code in ("APPROVAL_REQUIRED", "RESULT_DENIED", "QUERY_DENIED"):
        raise DeError("AUTHORIZATION_DENIED", "审核失效或数据范围不足") from None
    metric_facts._failure(exc)


def _pin(env, task):
    body = json.dumps([env["task_id"], env["principal_context"], env["target"], env["payload"],
                       task["review_ref"], task["base"], task.get("requested"), task.get("batch"),
                       getattr(task.get("request"), "request_digest", None)], sort_keys=True, allow_nan=False)
    return sha256(body.encode()).hexdigest()


def resolve(asset, env):
    providers = c2_inproc.configured()
    token = c2_inproc.evidence_var.get()
    rule = asset["handler_ref"] == RULE
    if (not providers or not token or asset["status"] != "EFFECTIVE"
            or asset["kind"] != ("B2_RULE" if rule else "B2_METRIC")
            or env["capability_type"] != ("BASIC_RULE" if rule else "BASIC_METRIC")
            or handler(env["capability_type"], env["payload"]) != asset["handler_ref"]
            or env["target"]["asset_id"] != asset["id"]
            or env["target"].get("asset_version", asset["version"]) != asset["version"]
            or not str(asset["version"]).isdecimal()):
        raise DeError("VERSION_INCOMPATIBLE", "任务必须指向当前获准的精确专业版本")
    base = dict(asset_id=asset["id"], revision=int(asset["version"]), digest=asset["digest"],
                lifecycle_revision=asset["activation_revision"])
    try:
        if rule:
            task = providers.rule_workbench.rule_task(token, base, env["payload"]["inputs"], env["task_id"])
        else:
            task = providers.metric_workbench.metric_task(token, base, env["task_id"])
    except Exception as exc:
        _error(exc)
    ref = task["rule" if rule else "metric"]
    if (task["base"] != base or ref["object_id"] != asset["b2_object_id"] or ref["digest"] != base["digest"]
            or ref["revision"] != base["revision"] or ref["kind"] != ("RULE" if rule else "METRIC")):
        raise DeError("VERSION_INCOMPATIBLE", "正式引用不一致")
    if rule:
        if not supports_rule(task["expression"], task["metrics"]):
            raise DeError("CAPABILITY_UNAVAILABLE", "规则包含未支持的表达")
    else:
        if task.get("program"):
            if task["request"].call_id != env["task_id"]:
                raise DeError("VERSION_INCOMPATIBLE", "正式请求标识不一致")
            return metric_program.bind(task, env["payload"])
        if env["payload"].get("dimensions", []) != [] or env["payload"].get("filters", []) != []:
            raise DeError("CAPABILITY_UNAVAILABLE", "当前正式切片不允许追加分组或过滤")
        expected = {a["name"]: a["value"] for a in task["requested"]["arguments"]}
        supplied = env["payload"]["parameters"]
        if (supplied != expected or any(type(supplied[k]) is not type(v) for k, v in expected.items())
                or task["request"].call_id != env["task_id"]):
            raise DeError("INVALID_REQUEST", "指标参数必须与获批切片一致")
    return task


def _authorize_dependency(env, task):
    decision = resolver.g1().decide(
        env["principal_context"], {"type": "asset", "id": task["base"]["asset_id"]}, "EXECUTE",
        dict(task_id=env["task_id"], capability_type="BASIC_RULE" if "rule" in task else "BASIC_METRIC",
             request_id=(env.get("correlation_context") or {}).get("request_id")))
    if decision.get("decision") != "ALLOW" or decision.get("obligations"):
        raise DeError("AUTHORIZATION_DENIED", "未取得完整的依赖执行授权", stage="D2")


def _program_read(task):
    started = perf_counter()
    request = task["request"]
    try:
        rows, ref = c2_inproc.configured().metric_workbench.read_window(
            c2_inproc.evidence_var.get(), task["base"], request, task["query_digest"])
    except Exception as exc:
        _error(exc)
    if not ref:
        raise DeError("VERSION_INCOMPATIBLE", "缺少受控读取证据", stage="D2")
    data = metric_program.evaluate(task, rows)
    receipt = {k: task[k] for k in ("mode", "base", "metric", "review_ref", "query_digest", "observation", "batch")}
    receipt.update(request_digest=request.request_digest, config=request.config.model_dump(), evidence_ref=ref,
                   unit=data["unit"], read_ms=int((perf_counter() - started) * 1000))
    return dict(data, evidence_ref=ref), receipt


def _read(task):
    started = perf_counter()
    providers, token = c2_inproc.configured(), c2_inproc.evidence_var.get()
    if task.get("mode") not in ("RESULT", "FACTS", "QUANTITY") or (
            task["mode"] == "FACTS" and not metric_facts.supports(task["calculation"])):
        raise DeError("CAPABILITY_UNAVAILABLE", "不支持该正式来源或计算结构")
    facts = task["mode"] == "FACTS"
    quantity = task["mode"] == "QUANTITY"
    port = {"FACTS": "c2_facts", "RESULT": "c2_result", "QUANTITY": "verified_contributions"}.get(task["mode"])
    reader = getattr(providers, port, None) if port else None
    if not reader or not token or quantity and not quantity_results.supports(task):
        raise DeError("CAPABILITY_UNAVAILABLE", "指标受控读取未装配", stage="D2")
    request = task["request"]
    try:
        verified = reader(token, request)
    except Exception as exc:
        _error(exc)
    if not getattr(verified, "evidence_ref", None):
        raise DeError("VERSION_INCOMPATIBLE", "缺少受控读取证据", stage="D2")
    receipt = dict(mode=task["mode"], base=task["base"], metric=task["metric"], review_ref=task["review_ref"],
                   evidence_ref=verified.evidence_ref, request_digest=request.request_digest,
                   config=request.config.model_dump(), unit=task["requested"]["unit"],
                   start=task["requested"]["start"], end=task["requested"]["end"],
                   observed_at=task["requested"].get("observed_at"),
                   grain=task["requested"]["grain"], date_role=task["requested"]["date_role"])
    if quantity:
        calculated = quantity_results.verified_quantity(task, verified)
        value = calculated["value"]
        receipt.update(operation=task["calculation"]["operation"], result_key=task["result_key"],
                       batch=task["batch"], contributions=calculated["dependencies"],
                       line_count=len(calculated["lines"]))
    elif facts:
        value = metric_facts.calculate(task, verified)
        receipt.update(observation=task["observation"], collections=[
            dict(name=s.name, count=len(s.rows), evidence_ref=s.evidence_ref) for s in verified.collections])
    else:
        value = verified.value
        receipt.update(result_key=task["result_key"], batch=task["batch"])
    if value is not None:
        number = Decimal(value)
        scale = task["scale"] or 0
        with localcontext() as ctx:
            ctx.prec = 150
            if not number.is_finite() or number != number.quantize(Decimal(1).scaleb(-scale)):
                raise DeError("VERSION_INCOMPATIBLE", "指标精度错误", stage="D2")
    receipt["read_ms"] = int((perf_counter() - started) * 1000)
    return value, receipt


def judge(task, read):
    expr, inputs = task["expression"], task["inputs"]
    findings, values = [], {}

    def operand(item):
        if item["source"] == "INPUT":
            item = inputs[item["name"]]
        if item["source"] == "METRIC":
            metric = metric_program.bound_metric(task, item, inputs)
            key = (item["reference"]["object_id"], metric.get("query_digest"))
            if key not in values:
                values[key] = read(metric)
            return None if values[key] is None else Decimal(values[key])
        return Decimal(item["value"]) if item["datatype"] in ("integer", "decimal") else item["value"]

    def clause(nodes, phase):
        states = {}
        for node in nodes:
            op = node["op"]
            if op == "COMPARE":
                a, b = operand(node["left"]), operand(node["right"])
                value = None if a is None or b is None else _OPS[node["operator"]](a, b)
            else:
                parts = [states[key] for key in node["children"]]
                if op == "NOT":
                    value = None if parts[0] is None else not parts[0]
                else:
                    decisive = op == "OR"
                    value = decisive if decisive in parts else None if None in parts else not decisive
            states[node["name"]] = value
            findings.append(dict(phase=phase, node=node["name"], state={True: "TRUE", False: "FALSE",
                                                                       None: "MISSING"}[value]))
        if expr["policy"] == "REQUIRE_COMPLETE" and None in states.values():
            return None
        return states[nodes[-1]["name"]]

    applicable = clause(expr["applies"], "applies") if expr["applies"] else True
    if applicable is True:
        outcome = {True: "SATISFIED", False: "UNSATISFIED", None: "UNKNOWN"}[clause(expr["decision"], "decision")]
    else:
        outcome = "NOT_APPLICABLE" if applicable is False else "UNKNOWN"
    return dict(outcome=outcome, applicable=applicable, constraint=expr["constraint"], policy=expr["policy"],
                missing=[f["node"] for f in findings if f["state"] == "MISSING"],
                counterevidence=[f["node"] for f in findings if f["state"] == "FALSE"]), findings


def execute(resolved):
    started = monotonic()
    env, asset = resolved["envelope"], resolved["asset"]
    if resolved.get("obligations"):
        raise DeError("AUTHORIZATION_DENIED", "不能在已审范围上追加条件", stage="D2")
    task = resolve(asset, env)
    if asset.get("reviewed_task") != _pin(env, task):
        raise DeError("VERSION_INCOMPATIBLE", "规则或参数已变化", stage="D2")
    receipts = []

    values = {}

    def read(metric):
        _authorize_dependency(env, metric)
        key = (metric["request"].call_id, metric.get("query_digest"))
        if key in values:
            return values[key]
        if "method" in resolved:
            selected = resolved["method"]["prior"].get((metric["metric"]["object_id"], metric.get("query_digest")))
            if not selected or selected["receipt"]["base"] != metric["base"]:
                raise DeError("VERSION_INCOMPATIBLE", "缺少本次正式指标结果", stage="D2")
            value = selected["value"]
            receipt = dict(selected["receipt"], prior_evidence_id=selected["evidence_id"])
            if metric.get("program"):
                receipt["consumed_query_digest"] = metric["query_digest"]
        elif metric.get("program"):
            data, receipt = _program_read(metric)
            value = data["value"]
        else:
            value, receipt = _read(metric)
        receipts.append(receipt)
        values[key] = value
        return value

    collections = {}

    def load(binding, call_id):
        if call_id in collections:
            return collections[call_id]
        try:
            rows, ref = c2_inproc.configured().rule_workbench.read_collection(
                c2_inproc.evidence_var.get(), binding, call_id)
        except Exception as exc:
            _error(exc)
        receipts.append(dict(mode="COLLECTION", evidence_ref=ref, source_ref=binding["source_ref"],
                             snapshot=binding["snapshot"], context=binding["context"], count=binding["count"]))
        collections[call_id] = rows
        return rows

    def child(dep, args):
        _authorize_dependency(env, dep)
        result, proof = evaluate(dict(dep, inputs=args))
        receipts.append(dict(mode="RULE", base=dep["base"], review_ref=dep["review_ref"],
                             rule=dep["rule"], findings=proof, outcome=result["outcome"]))
        return result["outcome"]

    def evaluate(current):
        if ":plan" not in current["metrics"]:
            return judge(current, read)
        try:
            return rule_groups.evaluate(current, read, load, child)
        except (KeyError, TypeError, ValueError, InvalidOperation, AttributeError):
            raise DeError("VERSION_INCOMPATIBLE", "规则集合或依赖不符合版本要求", stage="D2") from None

    findings = []
    if asset["handler_ref"] == RULE:
        data, findings = evaluate(task)
        data.update(value=data["outcome"], row_count=1)
    elif task.get("program"):
        data, receipt = _program_read(task)
        receipts.append(receipt)
    else:
        value, receipt = _read(task)
        receipts.append(receipt)
        data = dict(value=value, unit=receipt["unit"], evidence_ref=receipt["evidence_ref"],
                    row_count=int(value is not None), reason="UNKNOWN" if value is None else None)
    if resolve(asset, env) != task:
        raise DeError("VERSION_INCOMPATIBLE", "执行期间依赖发生变化", stage="D2")
    elapsed = (monotonic() - started) * 1000
    if elapsed > resolved["timeout_ms"]:
        raise DeError("EXECUTION_TIMEOUT", "正式任务执行超时", stage="D2")
    step = dict(step=1, adapter=asset["handler_ref"], capability_type=env["capability_type"],
                duration_ms=int(elapsed), ok=True, reviewed=dict(review_ref=task["review_ref"],
                dependencies=receipts, findings=findings, task_digest=asset["reviewed_task"]))
    return dict(status="SUCCESS" if data["row_count"] else "EMPTY", data=data, steps=[step], degraded=False,
                rules_applied=[dict(id=asset["b2_object_id"], version=asset["version"], result=data.get("value"))])
