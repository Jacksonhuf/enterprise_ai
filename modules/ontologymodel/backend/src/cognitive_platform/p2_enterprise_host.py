"""Restricted #479 standalone operator endpoint, not the live ABC API."""
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.concurrency import run_in_threadpool
from cognitive_platform.p2_enterprise_identity import EnterpriseAuthority, ORIGIN
from cognitive_platform.p2_native_b1 import DIGEST, execute
from cognitive_platform import p2_native_c1 as c1
from cognitive_platform import p2_native_terms as terms
from cognitive_platform.domains.c_resources import c1_mysql
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.domains.a_assets.a4_model import DiscoverQuery
from cognitive_platform.trusted_host import TrustedHostSettings
from cognitive_platform.weknora_preprod_host import WeKnoraPreprodConfig, _connect, _readiness, build_bindings

HEADER = {"Cache-Control":"no-store", "Content-Security-Policy":"default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; style-src 'unsafe-inline'",
          "X-Content-Type-Options":"nosniff", "Referrer-Policy":"same-origin", "X-Frame-Options":"DENY"}
PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cognara #479 专项验收</title><style>body{font:16px system-ui,sans-serif;max-width:680px;margin:60px auto;padding:0 24px;line-height:1.7;color:#243245}button{padding:12px 18px;font:inherit;background:#214a80;color:white;border:0;border-radius:6px;cursor:pointer}code{overflow-wrap:anywhere}</style>
<h1>#479 独立验收</h1><p>已通过 Cognara 企业认证。当前仅允许导入固定供应链模型 v1.3.0 并登记资产；审核与发布尚未授权。</p>
<p>模型包 SHA-256：<code>"""+DIGEST+"""</code></p>
<form method="post" action="/p2-479/import"><button name="confirm" value="import">导入并校验 B1 模型</button></form>
<form method="post" action="/p2-479/register" style="margin-top:16px"><button name="confirm" value="register">登记 A1 资产</button></form>
<p>每项操作分别执行并返回真实服务结果。不会自动审核或发布。</p></html>"""

REVIEW_PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cognara #479 版本审核</title><style>body{font:16px system-ui,sans-serif;max-width:680px;margin:60px auto;padding:0 24px;line-height:1.7;color:#243245}button{padding:12px 18px;font:inherit;background:#214a80;color:white;border:0;border-radius:6px;cursor:pointer}code{overflow-wrap:anywhere}</style>
<h1>#479 供应链本体版本审核</h1><p>已通过 Cognara 企业认证。仅对已登记的供应链模型 v1.3.0 执行独立审核通过，不发布、不变更正式环境。</p>
<p>审核版本摘要：<code>"""+DIGEST+"""</code></p>
<form method="post" action="/p2-479/review"><button name="confirm" value='"""+DIGEST+"""'>确认审核通过 v1.3.0</button></form>
<p>审核记录将由 A/B/C 服务以真实用户身份写入，重复提交不追加审核版本。</p></html>"""

ASSET_ID = "2f982446b06949ff8cb49c40f852340e"
ACTIVATE_REASON = "Issue #479 isolated acceptance: first publication of reviewed supply-chain v1.3.0"
ACTIVATE_PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cognara #479 资产发布</title><style>body{font:16px system-ui,sans-serif;max-width:680px;margin:60px auto;padding:0 24px;line-height:1.7;color:#243245}button{padding:12px 18px;font:inherit;background:#214a80;color:white;border:0;border-radius:6px;cursor:pointer}code{overflow-wrap:anywhere}</style>
<h1>#479 供应链资产发布生效</h1><p>仅发布已独立审核通过的供应链模型 v1.3.0。仅限 #479 验收环境，不改变正式环境。</p>
<p>资产 ID：<code>"""+ASSET_ID+"""</code></p><p>版本摘要：<code>"""+DIGEST+"""</code></p>
<form method="post" action="/p2-479/activate"><button name="confirm" value='"""+DIGEST+"""'>确认发布生效 v1.3.0</button></form>
<p><a href="/p2-479/status">查询运行态资产可见性（只读）</a></p></html>"""

C1_PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cognara #479 基础数据登记</title><style>body{font:16px system-ui,sans-serif;max-width:680px;margin:60px auto;padding:0 24px;line-height:1.7;color:#243245}button{padding:12px 18px;font:inherit;background:#214a80;color:white;border:0;border-radius:6px;cursor:pointer}form{margin:16px 0}</style>
<h1>#479 MySQL 来源及资源登记</h1><p>仅登记已核验的三个只读 MySQL 来源和 49 个资源。按顺序操作，事实资源依赖 ERP 资源。不修改源数据、已审核本体或正式环境。</p>""" + "".join(
    f'<form method="post" action="/p2-479/{operation}"><button name="confirm" value="{c1.PLAN_DIGEST}">{title}</button></form>'
    for operation,title in (("c1-erp","登记 ERP 业务源及 16 项资源"),("c1-lineage","登记图投影来源及 17 项资源"),
                            ("c1-facts","登记事实来源及 16 项资源"))
) + '<p>图谱接入与委托查询另行验收。</p><a href="/p2-479/status">查看已生效本体（只读）</a></html>'

TERMS_PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>#479 基线术语草稿</title>
<h1>#479 基线术语草稿</h1><p>只检查和保存原包 11 项术语；不审核或发布，不包含第二阶段新增资产。</p>""" + "".join(
    f'<form method="post" action="/p2-479/{op}"><button name="confirm" value="{terms.INPUT_DIGEST}">{label}</button></form>'
    for op,label in (("terms-check","核验 11 项原包术语"),("terms-save","保存 11 项原包术语草稿"))
) + '<a href="/p2-479/status">查看已生效本体（只读）</a></html>'

def result(status, payload):
    return JSONResponse(payload, status_code=status, headers=HEADER)

def create_app():
    settings = TrustedHostSettings.from_env()
    if settings.identity_mode != "authkit-p2":
        raise RuntimeError("Isolated AuthKit mode required")
    config = WeKnoraPreprodConfig.from_environment(settings)
    _readiness(config, lambda:_connect(config), require_assets=False)
    phase = os.getenv("ABC_P2_PHASE", "candidate")
    if phase not in ("candidate", "review", "activate", "c1", "terms"):
        raise RuntimeError("Unknown P2 phase")
    allowed = {"review": ("review",), "activate": ("activate",), "candidate": ("import", "register"), "c1": tuple(c1.GROUPS), "terms": terms.OPERATIONS}[phase]
    member = Path(os.environ["ABC_P2_MEMBER_FILE"])
    authority = EnterpriseAuthority(os.environ["ABC_P2_ENTERPRISE_SUBJECT"])
    providers = build_bindings(settings).providers
    if phase == "c1":
        c1_inputs = c1.load_inputs(Path(os.environ["ABC_P2_C1_INPUTS"]))
        c1_service = C1Service(c1_mysql.MySQLRepository(lambda:_connect(config)),
                               identity_provider=authority,policy_provider=c1.ExactC1Policy(authority.subject,c1_inputs))
    if phase == "terms":
        term_inputs = terms.load_inputs(Path(os.environ["ABC_P2_TERMS_FILE"]))
        if providers.term_workbench is None:
            raise RuntimeError("P2 term workbench unavailable")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)

    @app.get("/p2-479/")
    def index(request: Request):
        if authority.request_evidence(request) is None:
            return result(401, {"error":"AUTHENTICATION_REQUIRED","message":"请先登录 Cognara 企业账号"})
        return HTMLResponse({"review": REVIEW_PAGE, "activate": ACTIVATE_PAGE, "candidate": PAGE, "c1": C1_PAGE, "terms": TERMS_PAGE}[phase],headers=HEADER)

    @app.get("/p2-479/status")
    def status(request: Request):
        if phase not in ("activate","c1","terms"):
            return result(404, {"error":"NOT_FOUND"})
        evidence = authority.request_evidence(request)
        if evidence is None:
            return result(401, {"error":"AUTHENTICATION_REQUIRED"})
        try:
            page = providers.a4.discover(evidence, DiscoverQuery(kind="B1_MODEL"))
            items = page["items"]
            if any(item["asset_id"] != ASSET_ID for item in items) or len(items) > 1:
                raise AuthorizationDenied()
            return result(200, {"visible":len(items)==1, "assets":items})
        except AuthorizationDenied:
            return result(403, {"error":"AUTHORIZATION_DENIED"})
        except Exception as exc:
            return result(409, {"error":"OPERATION_STOPPED","code":str(getattr(exc,"code",type(exc).__name__))})

    @app.post("/p2-479/{operation}")
    async def action(operation: str, request: Request):
        if operation not in allowed:
            return result(404, {"error":"NOT_FOUND"})
        # A no-referrer policy causes browser form POSTs to send Origin: null.
        # Retain same-origin referrers only; never accept absent/null/cross-site origins.
        if request.headers.getlist("origin") != [ORIGIN]:
            return result(403, {"error":"REQUEST_ORIGIN_DENIED","reason":"ORIGIN_MISMATCH"})
        if request.headers.get("sec-fetch-site","same-origin") != "same-origin":
            return result(403, {"error":"REQUEST_ORIGIN_DENIED","reason":"FETCH_SITE_MISMATCH"})
        if request.headers.get("content-type") != "application/x-www-form-urlencoded":
            return result(403, {"error":"REQUEST_ORIGIN_DENIED","reason":"CONTENT_TYPE_MISMATCH"})
        body=b""
        async for part in request.stream():
            body += part
            if len(body)>128:
                return result(413, {"error":"INVALID_REQUEST"})
        if body != ("confirm="+(c1.PLAN_DIGEST if operation in c1.GROUPS else terms.INPUT_DIGEST if operation in terms.OPERATIONS else DIGEST if operation in ("review", "activate") else operation)).encode():
            return result(400, {"error":"CONFIRMATION_REQUIRED"})
        evidence = await run_in_threadpool(authority.request_evidence, request)
        if evidence is None:
            return result(401, {"error":"AUTHENTICATION_REQUIRED"})
        try:
            if operation in c1.GROUPS:
                receipt = await run_in_threadpool(c1.register_group,c1_service,evidence,operation,c1_inputs)
            elif operation in terms.OPERATIONS:
                receipt=await run_in_threadpool(terms.run,providers.term_workbench,evidence,operation,term_inputs)
            elif operation == "review":
                receipt = await run_in_threadpool(execute,providers,evidence,operation,
                                                  approval_path=config.approval_file,approve_digest=DIGEST)
            elif operation == "activate":
                receipt = await run_in_threadpool(execute,providers,evidence,operation,
                                                  asset_id=ASSET_ID,reason=ACTIVATE_REASON)
            else:
                receipt = await run_in_threadpool(execute,providers,evidence,operation,member=member)
            return result(200, receipt)
        except AuthorizationDenied:
            return result(403, {"error":"AUTHORIZATION_DENIED"})
        except Exception as exc:
            return result(409, {"error":"OPERATION_STOPPED","code":str(getattr(exc,"code",type(exc).__name__))})
    return app
