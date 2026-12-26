"""Trusted selection and replay for definition-driven D requests. No client-selected adapter."""

from . import asset_resolver, b2_execution, c2_inproc, d1, d3, resolver, store
from .errors import DeError
from .fg_context import authorization
from .fg_json_store import loads_json


def _check(ok, code="VERSION_INCOMPATIBLE"):
    if not ok:
        raise DeError(code, "正式目标、授权或执行回执不可用")


def candidates(domain, name, *, subject=None):
    """For F's trusted host after A4 discovery. Never choose from ambiguous matches."""
    token = c2_inproc.evidence_var.get()
    port = getattr(c2_inproc.configured(), "term_workbench", None)
    _check(authorization.get() and token, "AUTHORIZATION_DENIED")
    _check(port, "CAPABILITY_UNAVAILABLE")
    try:
        return port.execution_targets(token, domain, name, subject=subject)
    except Exception as exc:
        b2_execution._error(exc)


def describe_inputs(selection, call_id):
    """Read input constraints of the selected version without executing a business query."""
    ports = c2_inproc.configured()
    token = c2_inproc.evidence_var.get()
    _check(authorization.get() and token, "AUTHORIZATION_DENIED")
    reader = asset_resolver.configured()
    _check(reader, "CAPABILITY_UNAVAILABLE")
    capability = selection["capability_type"]
    _check(capability in ("BASIC_METRIC", "BASIC_RULE"), "INVALID_REQUEST")
    base = selection["base"]
    uid = base["asset_id"]
    auth = authorization.get()
    _check(selection["target"] == dict(asset_id=uid, asset_version=str(base["revision"])))
    item, version = reader.context(auth, uid, "EXECUTION_CONTEXT")
    asset = item["asset"]
    _check(asset["status"] == "EFFECTIVE" and asset["kind"] == capability.replace("BASIC_", "B2_")
           and version == str(base["revision"]) and asset["digest"] == base["digest"]
           and asset["lifecycle_revision"] == base["lifecycle_revision"])
    _check(callable(getattr(auth, "native_principal", None)), "AUTHORIZATION_DENIED")
    decision = resolver.g1().decide(auth.native_principal(), dict(type="asset", id=uid), "EXECUTE",
                                    dict(task_id=call_id, capability_type=capability, request_id=call_id))
    _check(decision.get("decision") == "ALLOW" and not decision.get("obligations"), "AUTHORIZATION_DENIED")
    try:
        if capability == "BASIC_RULE":
            view = ports.rule_workbench.rule_inputs(token, base, call_id)
            _check(view["base"] == base)
            return dict(inputs=view["inputs"])
        task = ports.metric_workbench.metric_task(token, selection["base"], call_id)
        _check(task["base"] == base and task["metric"]["object_id"] == asset["professional_ref"]["object_id"])
        if task.get("program"):
            return b2_execution.metric_program.describe(task)
        _check(ports.authorize_metric_reuse(token, task["request"]) is True, "AUTHORIZATION_DENIED")
        inputs = task["requested"]
        return dict(mode=task["mode"], grain=inputs["grain"], unit=inputs["unit"],
                    date_role=inputs["date_role"], start=inputs["start"], end=inputs["end"],
                    observed_at=inputs.get("observed_at"), fixed=inputs["arguments"],
                    dimensions=[], filters=[])
    except DeError:
        raise
    except Exception as exc:
        b2_execution._error(exc)


def replay(resolved, result):
    """Only replay a complete, still approved fixed metric. Other reads need fresh evidence."""
    from .fg_support import guard_capability

    asset, env = resolved["asset"], resolved["envelope"]
    if not asset.get("reviewed_task") and not asset.get("config_ref") and not asset.get("fact_review"):
        return
    _check(asset.get("reviewed_task") and asset.get("handler_ref") == b2_execution.METRIC,
           "REFERENCE_NOT_READY")
    _check(not resolved.get("obligations"), "AUTHORIZATION_DENIED")
    guard_capability(env["capability_type"], env["payload"])
    try:
        evidence = store.get_evidence(result["evidence_ref"])
        _check(evidence and evidence["execution_id"] == result["execution_id"]
               and evidence["task_id"] == env["task_id"] == result["task_id"]
               and evidence["result_digest"] == d3._digest(result["data"])
               and evidence["query_digest"] == d3._digest(env["payload"])
               and evidence["upstream"]["receipt"]["task_digest"] == asset["reviewed_task"]
               and result["status"] in ("SUCCESS", "EMPTY"))
        task = b2_execution.resolve(asset, env)
        _check(b2_execution._pin(env, task) == asset["reviewed_task"])
        if not task.get("program"):
            _check(c2_inproc.configured().authorize_metric_reuse(
                c2_inproc.evidence_var.get(), task["request"]) is True, "AUTHORIZATION_DENIED")
    except DeError:
        raise
    except (KeyError, TypeError, AttributeError):
        raise DeError("REFERENCE_NOT_READY", "缺少可重新核对的正式执行记录") from None
    except Exception as exc:
        b2_execution._error(exc)


def check_cached(auth, cached):
    """Both HTTP idempotency and recovery must pass the same D1 and source checks."""
    if not (cached.get("resource") or {}).get("formal"):
        if c2_inproc.configured() is not None and asset_resolver.configured() is not None:
            raise DeError("REFERENCE_NOT_READY", "旧执行缺少可复核的数据授权，请重新请求")
        return
    from .fg_execution_response import project_direct_execution

    saved = store.get_task_by_execution(cached["execution_id"])
    _check(saved, "REFERENCE_NOT_READY")
    env, result = loads_json(saved["envelope"]), loads_json(saved["result"])
    _check(result["execution_id"] == cached["execution_id"]
           and project_direct_execution(result) == cached["result"])
    _check(auth.native_principal() == env["principal_context"]
           and cached["resource"]["id"] == env["target"]["asset_id"], "AUTHORIZATION_DENIED")
    current = authorization.set(auth)
    try:
        with c2_inproc.delegated(auth):
            resolved = d1.validate(env)
            _check(resolved["asset"].get("reviewed_task"), "REFERENCE_NOT_READY")
            replay(resolved, result)
    finally:
        authorization.reset(current)
