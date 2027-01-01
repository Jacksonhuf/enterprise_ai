"""Opt-in ABC workbench routes. The host verifies every operation, including retries."""

from functools import partial
import json
from uuid import uuid4

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import TypeAdapter, ValidationError
from starlette.concurrency import run_in_threadpool

from .domains.a_assets.workbench import IncompleteDefinition
from .domains.b_cognition.b1_browser import Browse
from .domains.b_cognition.b1_drafts import Domain, ModelSave, Review, Versions
from .domains.b_cognition.b1_references import Candidates, ValidateReference
from .domains.b_cognition.drafts import DraftError
from .domains.b_cognition import knowledge_drafts as kd
from .domains.b_cognition import method_drafts as md
from .domains.b_cognition.metric_drafts import MetricBase, MetricForm, MetricHistory, MetricIssue, MetricQuery, MetricSave
from .domains.b_cognition.rule_drafts import RuleForm, RuleIssue, RuleQuery, RuleSave
from .domains.b_cognition.term_drafts import (
    NameQuery, TermBase, TermCheck, TermHistory, TermIssue, TermPublish, TermQuery, TermSave,
)
from .domains.b_cognition.workbench_input import Create, DraftKey, Exact, Pick, Publish, Save, Search
from .domains.c_resources.c1_inputs import (
    CatalogQuery, ResourceForm, ResourceKey, Selection, SourceForm, SourceKey, SourceState, Tables,
)
from .domains.c_resources.c1_model import C1Error
from .domains.c_resources.c2_fact_evidence import FactRequest
from .domains.c_resources.c2_model import QueryRequest, ReviewedResultRequest, RuntimeKey
from . import mapping_workbench as mapping
from .graph_workbench import GraphQuery
from .metric_sources import SOURCE_MESSAGES
from .shared.errors import AuthorizationDenied, InternalCallError
from .workbench_service import issues


_ERRORS = {
    **{code: (422, message) for code, message in SOURCE_MESSAGES.items()},
    "INVALID_REQUEST": (400, "请核对请求字段和协议版本。"),
    "AUTHENTICATION_REQUIRED": (401, "请重新登录。"),
    "ACTION_DENIED": (403, "无权执行该操作。"),
    "ASSET_UNAVAILABLE": (404, "无法访问该版本。"),
    "REVISION_CONFLICT": (409, "版本已变化，请刷新后核对。"),
    "IDEMPOTENCY_CONFLICT": (409, "同一操作标识对应不同内容。"),
    "CURSOR_EXPIRED": (409, "请从第一页重新查询。"),
    "PAYLOAD_TOO_LARGE": (413, "请求正文过大。"),
    "UNRESOLVED_REFERENCE": (422, "请核对引用及所在段落。"),
    "INCOMPLETE_DEFINITION": (422, "请按详情中的缺项补齐后发布。"),
    "APPROVAL_REQUIRED": (422, "请核对专业版本的审核结果。"),
    "BINDING_REQUIRED": (422, "请核对执行绑定。"),
    "TERM_CONFLICT": (409, "请重新查重并确认当前冲突。"),
    "MODEL_CONFLICT": (409, "名称与已登记的模型不一致。"),
    "VERSION_CONFLICT": (409, "请核对模型包版本、摘要及使用记录。"),
    "NOT_FOUND": (404, "模型或指定版本不可用。"),
    "B1_VALIDATION_REQUIRED": (422, "模型包校验未通过。"),
    "B1_APPROVAL_REQUIRED": (422, "模型包尚未通过专业审核。"),
    "REVIEWER_AUTH_UNVERIFIED": (422, "未核实审核时的授权证明。"),
    "SOURCE_INTEGRITY_ERROR": (422, "原始模型包与登记摘要不一致。"),
    "VALIDATION_FAILED": (422, "原始模型包未通过校验。"),
    "COMMIT_UNKNOWN": (503, "暂时无法确认结果，请保留原键和请求内容。"),
    "STATUS_UNAVAILABLE": (503, "暂时无法确认版本状态。"),
    "UNAVAILABLE": (503, "工作台暂不可用。"),
}


def _error(rid, code):
    if code in ("B3_APPROVAL_UNVERIFIED", "B32_APPROVAL_UNVERIFIED"):
        code = "APPROVAL_REQUIRED"
    if code in ("WRITE_CONFLICT", "PROFESSIONAL_EVIDENCE_CHANGED", "VERSION_INCOMPATIBLE"):
        code = "REVISION_CONFLICT"
    if code not in _ERRORS:
        code = "UNAVAILABLE"
    status, message = _ERRORS[code]
    return status, dict(request_id=rid, error=dict(code=code, message=message))


def _header(request, name, limit, default=None):
    values = request.headers.getlist(name)
    if not values and default is not None:
        return default
    if len(values) != 1 or not values[0].strip() or len(values[0]) > limit or not values[0].isprintable():
        raise DraftError("INVALID_REQUEST")
    return values[0]


def _authenticate(request, verifier, service):
    values = request.headers.getlist("authorization")
    if len(values) != 1 or not values[0].startswith("Bearer ") or not values[0][7:].strip():
        raise DraftError("AUTHENTICATION_REQUIRED")
    try:
        evidence = verifier(values[0][7:])
    except AuthorizationDenied:
        evidence = None
    if evidence is None:
        raise DraftError("AUTHENTICATION_REQUIRED")
    return evidence, service.actor(evidence)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


async def _input(request, adapter, *, terms=False, mappings=False, metrics=False, rules=False, knowledge=False):
    if request.query_params or request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise DraftError("INVALID_REQUEST")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 3 * 1024 * 1024:
            raise DraftError("PAYLOAD_TOO_LARGE")
        raw.extend(chunk)
    try:
        parsed = json.loads(raw.decode(), object_pairs_hook=_unique)
        if mappings or knowledge:
            # Strict JSON arrays and timestamps for immutable records.
            return adapter.validate_json(bytes(raw))
        return adapter.validate_python(parsed)
    except ValidationError as error:
        if rules:
            loc = error.errors(include_input=False, include_context=False)[0]["loc"]
            fields = {*RuleSave.model_fields, "name", "id", "mode", "test", "count_op", "count", "op", "args",
                      "steps", "left", "right", "value", "field", "reference", "datatype", "scale", "unit",
                      "quantifier", "purpose", "bindings", "expected", "direction", "target", "relation"}
            path = ".".join(str(k) for k in loc if type(k) is int or k in fields)
            raise RuleIssue(path or "request") from None
        if metrics:
            loc = error.errors(include_input=False, include_context=False)[0]["loc"]
            path = loc[0] if loc and loc[0] in MetricSave.model_fields else "request"
            raise MetricIssue(path, "INVALID_REQUEST") from None
        if terms:
            loc = error.errors(include_input=False, include_context=False)[0]["loc"]
            path = loc[0] if loc and loc[0] in {*TermSave.model_fields, *TermPublish.model_fields, "name"} else "request"
            if path == "aliases" and len(loc) > 1 and type(loc[1]) is int:
                path += f".{loc[1]}"
            raise TermIssue(path, "INVALID_FIELD") from None
        raise DraftError("INVALID_REQUEST") from None
    except (ValueError, RecursionError):
        raise DraftError("INVALID_REQUEST") from None


def _resource_error(rid, code):
    if code in ("INVALID_INPUT", "INVALID_ASSOCIATION", "IMMUTABLE_KIND", "CREDENTIAL_REQUIRED"):
        return 422, dict(request_id=rid, error=dict(code=code, message="请核对来源、资源类型、凭据引用和关联。"))
    if code in ("ALREADY_EXISTS", "STRUCTURE_CHANGED", "SOURCE_DISABLED"):
        return 409, dict(request_id=rid, error=dict(code=code, message="请刷新来源、资源和结构后再操作。"))
    if code in ("STRUCTURE_UNAVAILABLE", "C1_SCHEMA_REQUIRED"):
        return 503, dict(request_id=rid, error=dict(code=code, message="资源结构或元数据服务暂不可用。"))
    return _error(rid, "ASSET_UNAVAILABLE" if code == "NOT_FOUND" else code)


def _mapping_error(rid, code):
    if code == "GRAPH_TIMEOUT":
        status, message = 504, "图查询超时，请缩小范围。"
    elif code in ("INVALID_INPUT", "INVALID_REVISION", "NOT_RELATIONAL", "IMMUTABLE_KIND", "STATIC_INVALID",
                  "INVALID_GRAPH_MAPPING", "QUERY_SHAPE_UNSUPPORTED", "QUERY_TERM_UNSUPPORTED", "INVALID_SLICE",
                  "INVALID_DEFINITION"):
        status, message = 422, "请核对映射项、查询条件或指标切片。"
    elif code in ("C1_STRUCTURE_MISMATCH", "C1_VERSION_MISMATCH", "INVALID_C1_RESOURCE", "C1_KIND_MISMATCH",
                  "B1_VERSION_MISMATCH", "ACTIVATION_CONFLICT", "ALREADY_EXISTS", "ALREADY_PUBLISHED",
                  "GRAPH_CHANGED", "GRAPH_VERSION_MISMATCH", "GRAPH_INCOMPLETE", "GRAPH_CYCLE", "GRAPH_TYPE_MISMATCH",
                  "FORMAL_REVISION_REVOKED", "FORMAL_REVISION_NOT_FOUND", "CONFIG_NOT_ACTIVE", "DEPENDENCY_CHANGED",
                  "MAPPING_UNAVAILABLE", "MAPPING_NOT_PUBLISHED", "REFERENCE_UNAVAILABLE", "RESOURCE_INACTIVE",
                  "ASSET_INACTIVE", "CONFIG_NOT_VALIDATED", "SCOPE_RESULT_MISMATCH", "OPERATION_CONFLICT"):
        status, message = 409, "请刷新版本、发布代次和运行指针后重新核对。"
    elif code in ("RESULT_DENIED", "FACT_DENIED", "SCOPE_UNENFORCEABLE", "QUERY_DENIED"):
        return _error(rid, "ACTION_DENIED")
    elif code in ("RESULT_LIMIT", "RESULT_BYTES_LIMIT", "PAGE_LIMIT", "GRAPH_LIMIT"):
        status, message = 429, "请缩小读取范围。"
    elif code in ("CONFIG_NOT_FOUND", "NOT_FOUND"):
        return _error(rid, "ASSET_UNAVAILABLE")
    elif code in ("DEPENDENCY_UNAVAILABLE", "STRUCTURE_UNAVAILABLE", "RESULT_UNAVAILABLE", "FACT_UNAVAILABLE",
                  "GRAPH_UNAVAILABLE",
                  "ONTOP_UNAVAILABLE", "ONTOP_TIMEOUT", "AUDIT_UNAVAILABLE", "RUNTIME_STORE_UNAVAILABLE"):
        status, message = 503, "受控服务暂不可用，请核对状态。"
    else:
        return _error(rid, code)
    return status, dict(request_id=rid, error=dict(code=code, message=message))


def mount_workbench(app, service, verifier, *, b1=False, terms=False, resources=False, mappings=False,
                    metrics=False, rules=False, knowledge=False, methods=False):
    def mount(path, operation, model, handler, *, write=False):
        adapter = TypeAdapter(model)

        async def endpoint(request: Request):
            rid = uuid4().hex
            event = dict(operation=operation)
            try:
                rid = _header(request, "x-request-id", 160, rid)
                evidence, (tenant, actor) = await run_in_threadpool(_authenticate, request, verifier, service)
                event.update(tenant=tenant, actor=actor)
                profile = _header(request, "x-workbench-profile", 16, "0.14.0")
                if (profile not in ("0.14.0", "0.14.1")
                        or not (b1 or metrics or rules) and model is Publish and profile != "0.14.1"):
                    raise DraftError("INVALID_REQUEST")
                event["profile"] = profile
                needs_key = write and not (resources or mappings) and model is not Review
                key = _header(request, "idempotency-key", 128) if needs_key else None
                data = await _input(request, adapter, terms=terms, mappings=mappings, metrics=metrics,
                                    rules=rules, knowledge=knowledge or methods)
                if mappings:
                    event.update({k: getattr(data, k) for k in ("mapping_id", "operation_id", "call_id", "revision")
                                  if hasattr(data, k)})
                    if model is mapping.Execute:
                        event.update(operation_id=data.intent.operation_id, mapping_id=data.intent.key.mapping_id,
                                     action=data.intent.action, revision=data.intent.revision)
                if resources:
                    event.update({k: getattr(data, k) for k in ("source_id", "resource_id", "source_revision",
                                  "resource_revision", "expected_revision", "enabled") if hasattr(data, k)})
                if model is TermPublish:
                    event.update(draft_id=data.draft_id, draft_revision=data.expected_draft_revision,
                                 confirmation=data.confirmation)
                result = await run_in_threadpool(handler, evidence, data, extended=profile == "0.14.1",
                                                 key=key, rid=rid)
                status = 200
                if write and mappings:
                    event.update(receipt=result["request_id"], outcome=result.get("status"),
                                 failure_code=result.get("failure_code"))
                elif write and resources:
                    event.update(receipt=result["request_id"], revision=result.get("resource_revision",
                                                                                  result["source_revision"]))
                elif write:
                    event.update(receipt=result["request_id"], draft_id=result.get("draft_id") or data.draft_id)
                if model in (TermPublish, kd.Release, md.Release) or (metrics or rules) and model is Publish:
                    event.update(result["base"])
                if model is Review:
                    event.update({k: result[k] for k in ("domain", "model", "version", "digest",
                                                         "review_revision", "reviewed_at", "outcome")})
            except AuthorizationDenied:
                status, result = _error(rid, "ACTION_DENIED")
            except (MetricIssue, RuleIssue) as exc:
                status, result = _error(rid, exc.code)
                result["error"]["issues"] = [dict(path=exc.path, code=exc.code)]
            except TermIssue as exc:
                status, result = _error(rid, exc.reason if exc.reason == "UNRESOLVED_REFERENCE" else exc.code)
                result["error"]["issues"] = [dict(path=exc.path, code=exc.reason)]
            except IncompleteDefinition as exc:
                status, result = _error(rid, exc.code)
                result["error"]["issues"] = issues(exc.paths)
            except InternalCallError as exc:
                mapper = _resource_error if (resources or metrics) and isinstance(exc, C1Error) else _error
                if mappings:
                    mapper = _mapping_error
                status, result = mapper(rid, getattr(exc, "code", None))
                if mappings and getattr(exc, "diagnostics", None):
                    result["error"]["issues"] = [d.model_dump() for d in exc.diagnostics]
                if (metrics or rules) and getattr(exc, "code", None) in ("REFERENCE_UNAVAILABLE", "INVALID_BINDING"):
                    status, result = _error(rid, "BINDING_REQUIRED")
                if terms and result["error"]["code"] == "UNRESOLVED_REFERENCE":
                    result["error"].update(message="请重新核对相关对象。", issues=[dict(
                        path="subject", code="UNRESOLVED_REFERENCE")])
            except Exception:
                status, result = _error(rid, "UNAVAILABLE")
            try:
                await run_in_threadpool(service.audit, dict(event, request_id=rid, status=status,
                                                           code=result.get("error", {}).get("code")))
            except Exception:
                if status == 200:
                    status, result = _error(rid, "COMMIT_UNKNOWN" if write else "UNAVAILABLE")
            return JSONResponse(result, status_code=status, headers={"Cache-Control": "no-store", "X-Request-ID": rid})

        prefix = "/api/b1/workbench" if b1 else "/api/workbench/v1"
        if terms:
            prefix = "/api/b2/workbench/terms"
        if metrics:
            prefix = "/api/b2/workbench/metrics"
        if rules:
            prefix = "/api/b2/workbench/rules"
        if knowledge:
            prefix = "/api/b3/workbench/knowledge"
        if methods:
            prefix = "/api/b3/workbench/methods"
        if resources:
            prefix = "/api/c1/workbench"
        if mappings:
            prefix = "/api/a5/workbench"
        app.add_api_route(prefix + path, endpoint, methods=["POST"], operation_id=operation)

    if knowledge or methods:
        name, inputs = ("method", md) if methods else ("knowledge", kd)
        mount("/reference-candidates", name + "Candidates", inputs.Semantic, service.candidates)
        mount("/dependencies", name + "Dependencies", inputs.Dependencies, service.dependencies)
        mount("/check", name + "Check", inputs.Form, service.check)
        mount("/save", name + "Save", inputs.Save, service.save, write=True)
        mount("/read", name + "Read", DraftKey | MetricBase, service.read)
        mount("/drafts", name + "Drafts", inputs.Query, service.drafts)
        mount("/publish", name + "Publish", inputs.Release, service.publish, write=True)
        mount("/versions", name + "Versions", MetricHistory, service.versions)
        mount("/search", name + "Search", inputs.Query, service.search)
        return

    if rules:
        mount("/reference-candidates", "ruleCandidates", Candidates, service.candidates)
        mount("/dependencies", "ruleDependencies", RuleQuery, service.dependencies)
        mount("/check", "ruleCheck", RuleForm, service.check)
        mount("/save", "ruleSave", RuleSave, service.save, write=True)
        mount("/read", "ruleRead", DraftKey | MetricBase, service.read)
        mount("/drafts", "ruleDrafts", MetricQuery, service.drafts)
        if service.ledger:
            mount("/publish", "rulePublish", Publish, service.publish, write=True)
            mount("/versions", "ruleVersions", MetricHistory, service.versions)
            mount("/search", "ruleSearch", MetricQuery, service.search)
        return
    if metrics:
        mount("/reference-candidates", "metricCandidates", Candidates, service.candidates)
        mount("/check", "metricCheck", MetricForm, service.check)
        mount("/save", "metricSave", MetricSave, service.save, write=True)
        mount("/read", "metricRead", DraftKey | MetricBase, service.read)
        mount("/drafts", "metricDrafts", MetricQuery, service.drafts)
        if service.ledger:
            mount("/publish", "metricPublish", Publish, service.publish, write=True)
            mount("/search", "metricSearch", MetricQuery, service.search)
            mount("/versions", "metricVersions", MetricHistory, service.versions)
        return
    if mappings:
        mount("/catalog", "a5Catalog", mapping.Search, service.catalog)
        mount("/check", "a5Check", mapping.Form, service.check)
        mount("/save", "a5Save", mapping.Form, service.save, write=True)
        mount("/read", "a5Read", mapping.Lookup, service.read)
        mount("/verify", "a5Verify", mapping.Version, service.verify)
        mount("/runtime", "a5Runtime", RuntimeKey, service.runtime)
        mount("/execute", "a5Execute", mapping.Execute, service.execute, write=True)
        mount("/operation", "a5Operation", mapping.Operation, service.operation)
        mount("/revoke", "a5Revoke", mapping.Revoke, service.revoke, write=True)
        mount("/bindings/check", "a5Binding", mapping.BindingCheck, service.binding)
        mount("/graph/inspect", "a5GraphInspect", GraphQuery, partial(service.graph, structure=True))
        mount("/graph/read", "a5GraphRead", GraphQuery, service.graph)
        mount("/query", "a5Query", QueryRequest, service.query)
        mount("/facts", "a5Facts", FactRequest, service.facts)
        mount("/result", "a5Result", ReviewedResultRequest, service.result)
        return
    if resources:
        mount("/catalog", "c1Catalog", CatalogQuery, service.catalog)
        mount("/sources/read", "c1Source", SourceKey, service.source)
        mount("/sources/check", "c1Check", SourceForm, service.check)
        mount("/sources/save", "c1SaveSource", SourceForm, service.save_source, write=True)
        mount("/sources/state", "c1State", SourceState, service.state, write=True)
        mount("/sources/tables", "c1Tables", Tables, service.tables)
        mount("/resources/read", "c1Resource", ResourceKey, service.resource)
        mount("/resources/save", "c1SaveResource", ResourceForm, service.save_resource, write=True)
        mount("/resources/structure", "c1Structure", Selection, service.structure)
        mount("/resources/readiness", "c1Readiness", Selection, service.readiness)
        return
    if terms:
        mount("/name-candidates", "termNames", NameQuery, service.names)
        mount("/publish", "termPublish", TermPublish, service.publish, write=True)
        mount("/search", "termSearch", TermQuery, service.search)
        mount("/versions", "termVersions", TermHistory, service.versions)
        mount("/save", "termSave", TermSave, service.save, write=True)
        mount("/read", "termRead", DraftKey | TermBase, service.read)
        mount("/drafts", "termDrafts", TermQuery, service.drafts)
        mount("/conflicts", "termConflicts", TermCheck, service.conflicts)
        return
    if b1:
        mount("/save", "b1Save", ModelSave, service.save, write=True)
        mount("/drafts", "b1Drafts", Domain, service.drafts)
        mount("/read", "b1Read", DraftKey, service.read)
        mount("/versions", "b1Versions", Versions, service.versions)
        mount("/browse", "b1Browse", Browse, service.browse)
        mount("/reference-candidates", "b1ReferenceCandidates", Candidates, service.references)
        mount("/validate-reference", "b1ValidateReference", ValidateReference, service.references)
        mount("/review", "b1Review", Review, service.review, write=True)
        mount("/publish", "b1Publish", Publish, service.publish, write=True)
        return

    mount("/catalog/search", "wbSearch", Search, service.search)
    mount("/versions/read", "wbSelector", DraftKey | Exact, service.read)
    mount("/references/search", "wbPick", Pick, service.pick)
    mount("/drafts/create", "wbCreate", Create, service.write, write=True)
    mount("/drafts/save", "wbSave", Save, service.write, write=True)
    mount("/drafts/publish", "wbPublish", Publish, service.publish, write=True)
