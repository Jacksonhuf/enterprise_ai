"""Single approved output and explicit D3 references. The host owns step ordering and branching."""

from . import c2_inproc, d3, metric_program, resolver, store
from .errors import DeError
from .fg_json_store import loads_json


def require(ok, code="VERSION_INCOMPATIBLE"):
    if not ok:
        raise DeError(code, "方法、来源、审核切片或结果证据不匹配，不能使用该结果", stage="D2")


def _check_target(output, task):
    ref = task.get("metric") or task["rule"]
    base = task["base"]
    require(output["target"] == ref and output["asset_id"] == base["asset_id"]
            and output["activation_revision"] == base["lifecycle_revision"])
    if "metric" in task:
        shape = output["shape"]
        for key in ("unit", "grain", "datatype"):
            if key in shape:
                require(shape[key] == (task[key] if key == "datatype" else task["requested"][key]))
    else:
        shape = output["shape"]
        require(not shape.get("unit") and not shape.get("grain") and shape.get("datatype", "outcome") == "outcome")


def _slice(metric):
    # Exclude the per-task call ID. Include the complete requested window, dimensions and source.
    return d3._digest(dict(base=metric["base"], metric=metric["metric"], review=metric["review_ref"],
                           requested=metric["requested"], mode=metric["mode"], datatype=metric["datatype"],
                           scale=metric["scale"], config=metric["request"].config.model_dump(mode="json"),
                           observation=metric.get("observation"), batch=metric.get("batch"),
                           result_key=metric.get("result_key"), calculation=metric.get("calculation")))


def _receipt(evidence_id, principal, *, replay=False):
    event = store.get_evidence(evidence_id)
    require(event and event["evidence_id"] == evidence_id, "CAPABILITY_UNAVAILABLE")
    g1 = resolver.g1()
    if callable(getattr(g1, "check", None)):
        decision = g1.check("EXECUTION", event["execution_id"], "evidence.read")
    else:
        decision = g1.decide(principal, dict(type="EXECUTION", id=event["execution_id"]), "evidence.read",
                             dict(task_id=event["task_id"], capability_type=event["capability"]["type"]))
    require(decision.get("decision") == "ALLOW" and not decision.get("obligations"), "AUTHORIZATION_DENIED")
    record = store.get_task(event["task_id"])
    require(record and record["execution_id"] == event["execution_id"]
            and (record["status"] == "SUCCESS" or replay and record["status"] == "EMPTY"))
    result = loads_json(record["result"])
    envelope = loads_json(record["envelope"])
    selection = envelope["_method_selection"]
    require(envelope["principal_context"] == principal and event["scope"]["digest"]
            == d3._digest(dict(principal=principal, obligations=[])), "AUTHORIZATION_DENIED")
    require(result["execution_id"] == event["execution_id"] and result["task_id"] == event["task_id"]
            and result["status"] == record["status"] and result["evidence_ref"] == evidence_id
            and event["query_digest"] == d3._digest(envelope["payload"])
            and not result["meta"]["degraded"] and not event["obligations_applied"]
            and event["result_digest"] == d3._digest(result["data"])
            and event["upstream"]["source"] == "B2_REVIEWED")
    proof = event["upstream"]["receipt"]
    trace = proof["method"]
    output = trace["output"]
    asset = event["asset"]
    require(trace["base"] == selection["base"] and trace["run_id"] == selection["run_id"]
            and output["step_id"] == selection["step_id"] and output["result_id"] == selection["result_id"]
            and [item["evidence_id"] for item in trace["sources"]] == selection["evidence"]
            and output["asset_id"] == asset["id"] == envelope["target"]["asset_id"]
            and output["target"]["digest"] == asset["digest"]
            and str(output["target"]["revision"]) == asset["version"]
            and output["activation_revision"] == asset["activation_revision"])
    require(proof["review_ref"] == trace["review"] and proof["task_digest"])
    return proof, result, envelope


def _source(evidence_id, principal, checked):
    """Reauthorize the original request and all its inputs. No dispatch, no reading facts."""
    from . import d1

    if evidence_id not in checked:
        require(len(checked) < 48, "CAPABILITY_UNAVAILABLE")
        checked[evidence_id] = None
        proof, result, env = _receipt(evidence_id, principal)
        selection = env.pop("_method_selection")
        resolved = d1.validate(env)
        require(resolved["asset"].get("reviewed_task") == proof["task_digest"])
        current = _prepare(resolved, selection, checked)
        require(current["trace"] == proof["method"])
        checked[evidence_id] = (proof, result["data"], env["payload"])
    require(checked[evidence_id] is not None)
    return checked[evidence_id]


def _value(edge, task, metric, payload, receipt, data):
    """Select exactly the reviewed key. A scalar must cover the identical rule query."""
    require(data["unit"] == metric["requested"]["unit"] and receipt["evidence_ref"]
            and receipt["evidence_ref"] == data["evidence_ref"] and receipt["base"] == metric["base"]
            and receipt["metric"] == metric["metric"] and receipt["review_ref"] == metric["review_ref"])
    keys = edge.get("row_bindings", {})
    if not metric.get("program"):
        require(not keys and data["row_count"] == 1 and data["value"] is not None)
        return None, data["value"]

    source = metric_program.bind(metric, payload)
    query = source["query"]
    require(receipt["query_digest"] == source["query_digest"] and keys.keys() == set(query["dimensions"]))
    params = query["parameters"]
    filters = dict(query["filters"])
    selected = {}
    for axis, local in keys.items():
        value = task["inputs"][local]["value"]
        if axis in filters:
            require(value in filters[axis])
        filters[axis] = [value]
        selected[axis] = value
    target = metric_program.bind(metric, dict(parameters=params, filters=[
        dict(property=k, operator="in", value=v) for k, v in filters.items()]))
    expr = task["expression"]
    require(any(item.get("source") == "METRIC" and item["reference"] == metric["metric"]
                and keys.items() <= dict(item.get("bindings", {})).items()
                and metric_program.bound_metric(task, item, task["inputs"])["query_digest"] == target["query_digest"]
                for node in (expr.get("applies") or []) + list(expr["decision"]) if node["op"] == "COMPARE"
                for item in (node["left"], node["right"])))
    if keys:
        require(data["row_count"] == len(data["rows"]))
        row, = [r for r in data["rows"] if r["dimensions"] == selected]
        value = row["value"]
    else:
        require(data["row_count"] == 1)
        value = data["value"]
    require(value is not None)
    return target["query_digest"], value


def _prepare(resolved, selection, checked):
    from . import b2_execution as b2

    providers, token = c2_inproc.configured(), c2_inproc.evidence_var.get()
    env, asset = resolved["envelope"], resolved["asset"]
    require(token and asset.get("reviewed_task") and not resolved.get("obligations")
            and getattr(providers, "method_workbench", None), "CAPABILITY_UNAVAILABLE")
    require(type(selection) is dict and set(selection) == {"base", "step_id", "result_id", "run_id", "evidence"}
            and type(selection["evidence"]) is list and len(selection["evidence"]) <= 48 and all(
                type(s) is str and s.strip() and len(s) <= 128 for s in
                (selection["run_id"], selection["step_id"], selection["result_id"], *selection["evidence"])),
            "INVALID_REQUEST")
    view = providers.method_workbench.step_contract(
        token, selection["base"], selection["step_id"], selection["result_id"])
    task = b2.resolve(asset, env)
    require(asset["reviewed_task"] == b2._pin(env, task))
    output = view["output"]
    _check_target(output, task)
    triggers = [e for e in view["sources"] if e.get("expected_outcome")]
    require(view["necessity"] in ("REQUIRED", "OPTIONAL", "CONDITIONAL")
            and len(triggers) == int(view["necessity"] == "CONDITIONAL"), "CAPABILITY_UNAVAILABLE")
    require(len(selection["evidence"]) == len(view["sources"]), "CAPABILITY_UNAVAILABLE")
    trace = dict(base=selection["base"], run_id=selection["run_id"], output=output, sources=[])
    prior = {}
    origins = {}
    for edge, evidence_id in zip(view["sources"], selection["evidence"], strict=True):
        proof, data, payload = _source(evidence_id, env["principal_context"], checked)
        origin = proof["method"]
        expected = {k: v for k, v in edge.items() if k not in ("purpose", "row_bindings", "expected_outcome")}
        require(origin["base"] == trace["base"] and origin["run_id"] == trace["run_id"]
                and origin["output"] == expected)
        for item in [*origin["sources"], dict(edge, evidence_id=evidence_id)]:
            key = item["step_id"], item["result_id"]
            require(origins.setdefault(key, item["evidence_id"]) == item["evidence_id"])
        link = dict(edge, evidence_id=evidence_id)
        if edge.get("expected_outcome"):
            require(edge["target"]["kind"] == "RULE" and not edge.get("row_bindings"))
            # A condition for one context may not enable another context within the same run.
            current = env["payload"].get("inputs", env["payload"].get("parameters"))
            require(all(k in current and type(current[k]) is type(v) and current[k] == v
                        for k, v in payload["inputs"].items()))
            require(edge["expected_outcome"] in ("SATISFIED", "UNSATISFIED"))
            if data["outcome"] != edge["expected_outcome"]:
                reason = {"UNKNOWN": "CONDITION_UNKNOWN", "NOT_APPLICABLE": "NOT_APPLICABLE"}.get(
                    data["outcome"], "NOT_TRIGGERED")
                raise DeError("CAPABILITY_UNAVAILABLE", "前序规则未确认本步执行条件", stage="D2",
                              detail={"reason": reason})
            link["outcome"] = data["outcome"]
        else:
            uid = edge["target"]["object_id"]
            metric = task.get("metrics", {}).get(uid)
            require(metric and "metric" in metric, "CAPABILITY_UNAVAILABLE")
            _check_target(edge, metric)
            b2._authorize_dependency(env, metric)
            require(origin["slice"] == _slice(metric) and proof["review_ref"] == metric["review_ref"])
            receipt, = proof["dependencies"]
            digest, value = _value(edge, task, metric, payload, receipt, data)
            key = (uid, digest)
            require(key not in prior or prior[key]["evidence_id"] == evidence_id)
            prior[key] = dict(value=value, evidence_id=evidence_id, receipt=receipt)
            if digest:
                link["consumed_query_digest"] = digest
        trace["sources"].append(link)
    if "metric" in task:
        trace["slice"] = _slice(task)
        if task.get("program"):
            # metric_task rechecks the full approved window through B2/C2 and G1.
            trace["query_digest"] = task["query_digest"]
        else:
            require(callable(getattr(providers, "authorize_metric_reuse", None)), "CAPABILITY_UNAVAILABLE")
            require(providers.authorize_metric_reuse(token, task["request"]) is True, "AUTHORIZATION_DENIED")
    else:
        require({uid for uid, _ in prior} == set(task["metrics"]) - {":plan"}, "CAPABILITY_UNAVAILABLE")
    trace["review"] = task["review_ref"]
    return dict(trace=trace, prior=prior)


def prepare(resolved, selection):
    from . import b2_execution as b2

    try:
        return _prepare(resolved, selection, {})
    except DeError:
        raise
    except (KeyError, ValueError, TypeError, AttributeError):
        raise DeError("VERSION_INCOMPATIBLE", "缺少有效的正式来源或回执") from None
    except Exception as exc:
        b2._error(exc)


def replay(resolved, result):
    try:
        proof, original, _ = _receipt(result["evidence_ref"], resolved["envelope"]["principal_context"], replay=True)
        require(proof["task_digest"] == resolved["asset"]["reviewed_task"])
        require(proof["method"] == resolved["method"]["trace"] and result == original, "IDEMPOTENCY_CONFLICT")
    except (KeyError, ValueError, TypeError):
        raise DeError("VERSION_INCOMPATIBLE", "无法重验已存结果") from None
