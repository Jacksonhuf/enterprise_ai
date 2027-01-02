from dataclasses import replace
import json
from unittest.mock import Mock
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from starlette.datastructures import Headers
from cognitive_platform.p2_enterprise_identity import EnterpriseAuthority, EnterpriseEvidence, COOKIE, SESSION, ORIGIN
from cognitive_platform import p2_enterprise_host as host
from cognitive_platform.trusted_host import TrustedHostSettings, TrustedHostConfigurationError
from cognitive_platform.shared.errors import AuthorizationDenied

SUBJECT="42/usr_fixture123"
TOKEN="test.payload.signature"
USER={"user_id":"usr_fixture123","tenant_id":"42","role":"admin","scope":"east","groups":["tenant-42"]}
class Response:
    status=200
    def __init__(self,user): self.user=user
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def read(self,size): return json.dumps(self.user).encode()
def request(*headers):
    return SimpleNamespace(headers=Headers(raw=[(k.encode(),v.encode()) for k,v in headers]))
def authority(user=USER):
    a=EnterpriseAuthority(SUBJECT)
    a._opener=Mock()
    a._opener.open.return_value=Response(user)
    return a

def test_fresh_authority_rechecks_real_session_and_forwards_only_access_cookie():
    a=authority()
    evidence=a.request_evidence(request(("cookie",COOKIE+"="+TOKEN+"; other=unused")))
    assert evidence.context.user.subject==SUBJECT
    sent=a._opener.open.call_args.args[0]
    assert sent.full_url==SESSION and sent.get_header("Cookie")==COOKIE+"="+TOKEN
    assert a.authenticate(evidence)==evidence.context
    a._opener.open.side_effect=OSError()
    assert a.authenticate(evidence) is None

@pytest.mark.parametrize("change",[{"tenant_id":"43"},{"role":"user"},{"scope":"west"},{"groups":[]},{"user_id":"usr_other123"}])
def test_denies_mismatched_enterprise_identity(change):
    assert authority({**USER,**change}).request_evidence(request(("cookie",COOKIE+"="+TOKEN))) is None

@pytest.mark.parametrize("headers",[[],[("cookie",COOKIE+"=not-jwt")],[("cookie",COOKIE+"="+TOKEN+"; "+COOKIE+"="+TOKEN)],
    [("cookie",COOKIE+"="+TOKEN),("authorization","Bearer old")],[("cookie",COOKIE+"="+TOKEN),("x-delegation-token","old")]])
def test_denies_ambiguous_or_missing_credentials(headers):
    a=authority()
    assert a.request_evidence(request(*headers)) is None
    a._opener.open.assert_not_called()

def settings():
    return TrustedHostSettings("cognitive_platform.weknora_preprod_host:build_bindings","preprod",
        "authkit","p2","", "cognitive_platform_metadata","authkit-p2")

@pytest.mark.parametrize("change",[{"environment":"production"},{"mysql_database":"abc_issue_fix_meta"},{"adapter":"other:build"}])
def test_mode_only_allows_isolated_database(change):
    with pytest.raises(TrustedHostConfigurationError): replace(settings(),**change).validate()

def test_operator_routes_are_explicit_and_fail_closed(monkeypatch):
    monkeypatch.setenv("ABC_P2_MEMBER_FILE","/tmp/model.ttl")
    monkeypatch.setenv("ABC_P2_ENTERPRISE_SUBJECT",SUBJECT)
    monkeypatch.setattr(host.TrustedHostSettings,"from_env",settings)
    monkeypatch.setattr(host.WeKnoraPreprodConfig,"from_environment",lambda s: object())
    monkeypatch.setattr(host,"_readiness",lambda *a,**k:None)
    monkeypatch.setattr(host,"build_bindings",lambda s:SimpleNamespace(providers=object()))
    a=authority()
    monkeypatch.setattr(host,"EnterpriseAuthority",lambda subject:a)
    op=Mock(return_value={"status":"ok"})
    monkeypatch.setattr(host,"execute",op)
    c=TestClient(host.create_app())
    assert c.get("/p2-479/").status_code==401
    cookie={COOKIE:TOKEN}
    page=c.get("/p2-479/",cookies=cookie)
    assert page.status_code==200
    assert page.headers["referrer-policy"]=="same-origin"
    hdr={"Origin":ORIGIN,"Content-Type":"application/x-www-form-urlencoded"}
    assert c.post("/p2-479/import",content="confirm=import",headers={**hdr,"Origin":"https://other.invalid"},cookies=cookie).status_code==403
    assert c.post("/p2-479/import",content="confirm=import",headers={**hdr,"Origin":"null"},cookies=cookie).status_code==403
    assert c.post("/p2-479/import",content="confirm=import",headers={**hdr,"Sec-Fetch-Site":"cross-site"},cookies=cookie).status_code==403
    assert c.post("/p2-479/import",content="confirm=wrong",headers=hdr,cookies=cookie).status_code==400
    assert c.post("/p2-479/import",content="confirm=import",headers=hdr).status_code==401
    assert c.post("/p2-479/review",content="confirm=review",headers=hdr,cookies=cookie).status_code==404
    assert c.post("/p2-479/activate",content="confirm=activate",headers=hdr,cookies=cookie).status_code==404
    op.assert_not_called()
    assert c.post("/p2-479/import",content="confirm=import",headers=hdr,cookies=cookie).status_code==200
    assert op.call_args.args[2]=="import"


def test_review_phase_requires_exact_digest_and_blocks_other_writes(monkeypatch, tmp_path):
    monkeypatch.setenv("ABC_P2_PHASE","review")
    monkeypatch.setenv("ABC_P2_MEMBER_FILE","/tmp/model.ttl")
    monkeypatch.setenv("ABC_P2_ENTERPRISE_SUBJECT",SUBJECT)
    monkeypatch.setattr(host.TrustedHostSettings,"from_env",settings)
    approval=tmp_path/"approval.json"
    monkeypatch.setattr(host.WeKnoraPreprodConfig,"from_environment",lambda s:SimpleNamespace(approval_file=approval))
    monkeypatch.setattr(host,"_readiness",lambda *a,**k:None)
    monkeypatch.setattr(host,"build_bindings",lambda s:SimpleNamespace(providers=object()))
    a=authority()
    monkeypatch.setattr(host,"EnterpriseAuthority",lambda subject:a)
    op=Mock(return_value={"review_revision":1,"outcome":"APPROVED"})
    monkeypatch.setattr(host,"execute",op)
    c=TestClient(host.create_app())
    cookie={COOKIE:TOKEN}
    hdr={"Origin":ORIGIN,"Content-Type":"application/x-www-form-urlencoded"}
    body="confirm="+host.DIGEST
    assert c.get("/p2-479/").status_code==401
    page=c.get("/p2-479/",cookies=cookie)
    assert page.status_code==200 and "确认审核通过" in page.text
    assert f"value='{host.DIGEST}'" in page.text
    for action in ("import","register","activate"):
        assert c.post("/p2-479/"+action,content="confirm="+action,headers=hdr,cookies=cookie).status_code==404
    assert c.post("/p2-479/review",content="confirm=review",headers=hdr,cookies=cookie).status_code==400
    assert c.post("/p2-479/review",content=body,headers=hdr).status_code==401
    assert c.post("/p2-479/review",content=body,headers={**hdr,"Origin":"null"},cookies=cookie).status_code==403
    op.assert_not_called()
    a._opener.open.return_value=Response({**USER,"role":"user"})
    assert c.post("/p2-479/review",content=body,headers=hdr,cookies=cookie).status_code==401
    op.assert_not_called()
    a._opener.open.return_value=Response(USER)
    assert c.post("/p2-479/review",content=body,headers=hdr,cookies=cookie).json()["outcome"]=="APPROVED"
    assert op.call_args.args[2]=="review"
    assert op.call_args.kwargs=={"approval_path":approval,"approve_digest":host.DIGEST}


def test_activate_phase_requires_exact_digest_and_only_one_asset(monkeypatch):
    monkeypatch.setenv("ABC_P2_PHASE","activate")
    monkeypatch.setenv("ABC_P2_MEMBER_FILE","/tmp/model.ttl")
    monkeypatch.setenv("ABC_P2_ENTERPRISE_SUBJECT",SUBJECT)
    monkeypatch.setattr(host.TrustedHostSettings,"from_env",settings)
    monkeypatch.setattr(host.WeKnoraPreprodConfig,"from_environment",lambda s:object())
    monkeypatch.setattr(host,"_readiness",lambda *a,**k:None)
    a4=Mock()
    a4.discover.return_value={"items":[]}
    monkeypatch.setattr(host,"build_bindings",lambda s:SimpleNamespace(providers=SimpleNamespace(a4=a4)))
    a=authority()
    monkeypatch.setattr(host,"EnterpriseAuthority",lambda subject:a)
    op=Mock(return_value={"status":"EFFECTIVE","revision":1})
    monkeypatch.setattr(host,"execute",op)
    c=TestClient(host.create_app())
    cookie={COOKIE:TOKEN}
    hdr={"Origin":ORIGIN,"Content-Type":"application/x-www-form-urlencoded"}
    body="confirm="+host.DIGEST
    assert c.get("/p2-479/").status_code==401
    page=c.get("/p2-479/",cookies=cookie)
    assert page.status_code==200 and "确认发布生效" in page.text
    assert host.ASSET_ID in page.text and host.DIGEST in page.text
    assert c.get("/p2-479/status").status_code==401
    assert c.get("/p2-479/status",cookies=cookie).json()=={"visible":False,"assets":[]}
    for action in ("import","register","review"):
        assert c.post("/p2-479/"+action,content=body,headers=hdr,cookies=cookie).status_code==404
    assert c.post("/p2-479/activate",content="confirm=wrong",headers=hdr,cookies=cookie).status_code==400
    assert c.post("/p2-479/activate",content=body,headers=hdr).status_code==401
    assert c.post("/p2-479/activate",content=body,headers={**hdr,"Origin":"null"},cookies=cookie).status_code==403
    op.assert_not_called()
    assert c.post("/p2-479/activate",content=body,headers=hdr,cookies=cookie).json()["status"]=="EFFECTIVE"
    assert op.call_args.args[2]=="activate"
    assert op.call_args.kwargs=={"asset_id":host.ASSET_ID,"reason":host.ACTIVATE_REASON}
    a4.discover.return_value={"items":[{"asset_id":host.ASSET_ID,"status":"EFFECTIVE","lifecycle_revision":1}]}
    assert c.get("/p2-479/status",cookies=cookie).json()["visible"] is True
    a4.discover.return_value={"items":[{"asset_id":"b"*32}]}
    assert c.get("/p2-479/status",cookies=cookie).status_code==403


def test_p2_c1_phase_exact_confirm_and_no_prior_writes(monkeypatch):
    from cognitive_platform import p2_native_c1 as c1
    from cognitive_platform.domains.c_resources.c1_model import DataSource, DataResource, Relational
    monkeypatch.setenv("ABC_P2_PHASE","c1")
    monkeypatch.setenv("ABC_P2_MEMBER_FILE","/tmp/model.ttl")
    monkeypatch.setenv("ABC_P2_ENTERPRISE_SUBJECT",SUBJECT)
    monkeypatch.setenv("ABC_P2_C1_INPUTS","/tmp/inputs")
    monkeypatch.setattr(host.TrustedHostSettings,"from_env",settings)
    monkeypatch.setattr(host.WeKnoraPreprodConfig,"from_environment",lambda s:object())
    monkeypatch.setattr(host,"_readiness",lambda *a,**k:None)
    monkeypatch.setattr(host,"build_bindings",lambda s:SimpleNamespace(providers=object()))
    a=authority()
    monkeypatch.setattr(host,"EnterpriseAuthority",lambda subject:a)
    source=DataSource("t04-p2-erp","MYSQL","ERP","127.0.0.1",3306,"P2.ERP_RO")
    resource=DataResource("t04-erp-inventory",source.source_id,"inventory",
                          Relational("ontology_demo_database","inventory","TABLE","REFERENCED"))
    inputs={"c1-erp":(source,(resource,))}
    monkeypatch.setattr(c1,"load_inputs",lambda _:inputs)
    op=Mock(return_value={"source_id":source.source_id,"resources_verified":1})
    monkeypatch.setattr(c1,"register_group",op)
    c=TestClient(host.create_app())
    cookie={COOKIE:TOKEN}
    hdr={"Origin":ORIGIN,"Content-Type":"application/x-www-form-urlencoded"}
    body="confirm="+c1.PLAN_DIGEST
    assert c.get("/p2-479/").status_code==401
    assert "登记 ERP 业务源" in c.get("/p2-479/",cookies=cookie).text
    for action in ("review","activate","import","register","c1-graph"):
        assert c.post("/p2-479/"+action,content=body,headers=hdr,cookies=cookie).status_code==404
    assert c.post("/p2-479/c1-erp",content=body,headers=hdr).status_code==401
    assert c.post("/p2-479/c1-erp",content=body,headers={**hdr,"Origin":"null"},cookies=cookie).status_code==403
    assert c.post("/p2-479/c1-erp",content="confirm=wrong",headers=hdr,cookies=cookie).status_code==400
    op.assert_not_called()
    assert c.post("/p2-479/c1-erp",content=body,headers=hdr,cookies=cookie).status_code==200
    assert op.call_args.args[2:]==("c1-erp",inputs)


def test_p2_c1_exact_g1_scope_and_idempotent_registration():
    from cognitive_platform import p2_native_c1 as c1
    from cognitive_platform.domains.c_resources.c1_model import C1Error, DataSource, DataResource, Relational
    from cognitive_platform.domains.g_governance.access_control import AccessRequest
    from cognitive_platform.shared.security_context import Principal,PrincipalKind
    source=DataSource("t04-p2-erp","MYSQL","ERP","127.0.0.1",3306,"P2.ERP_RO")
    resource=DataResource("t04-erp-inventory",source.source_id,"inventory",
                          Relational("ontology_demo_database","inventory","TABLE","REFERENCED"))
    inputs={"c1-erp":(source,(resource,))}
    p=c1.ExactC1Policy(SUBJECT,inputs)
    scope=frozenset(("c1/source/"+source.source_id,"c1/resource/"+resource.resource_id))
    assert p.grant(Principal(PrincipalKind.USER,SUBJECT),AccessRequest("c1.register","c1.metadata",scope))
    for who,action,res,sc in ((Principal(PrincipalKind.USER,"43/foreign"),"c1.register","c1.metadata",scope),
                              (Principal(PrincipalKind.APPLICATION,SUBJECT),"c1.register","c1.metadata",scope),
                              (Principal(PrincipalKind.USER,SUBJECT),"c1.update","c1.metadata",scope),
                              (Principal(PrincipalKind.USER,SUBJECT),"c1.structure.read","c1.metadata",scope),
                              (Principal(PrincipalKind.USER,SUBJECT),"c1.register","c1.metadata",scope|{"c1/resource/foreign"})):
        assert p.grant(who,AccessRequest(action,res,sc)) is None
    s=Mock()
    source_row={"source_id":source.source_id,"kind":"MYSQL","title":"ERP","host":"127.0.0.1","port":3306,
                "credential_ref":"P2.ERP_RO","revision":1,"enabled":True}
    resource_row={"source_id":source.source_id,"resource_id":resource.resource_id,"kind":"RELATIONAL",
                  "title":"inventory","revision":1,"supply_mode":"REFERENCED","origins":[],
                  "location":{"database":"ontology_demo_database","object_name":"inventory","object_type":"TABLE"}}
    s.get_source.side_effect=[C1Error("NOT_FOUND"),source_row,source_row,source_row]
    s.get_resource.side_effect=[C1Error("NOT_FOUND"),resource_row,resource_row,resource_row]
    assert c1.register_group(s,object(),"c1-erp",inputs)["resources_created"]==1
    assert c1.register_group(s,object(),"c1-erp",inputs)["resources_created"]==0
    assert s.register_source.call_count==s.register_resource.call_count==1


def test_p2_baseline_terms_only_draft_policy():
    from pathlib import Path
    from cognitive_platform import p2_native_terms as t
    from cognitive_platform.domains.g_governance.access_control import AccessRequest
    from cognitive_platform.shared.security_context import Principal,PrincipalKind
    forms=t.load_inputs(Path(__file__).resolve().parents[3]/"scripts/initialization/supply_chain/package_v2/knowledge/workbench.json")
    assert len(forms)==11
    base=Mock();base.grant.return_value=None
    policy=t.ExactDraftPolicy(base,SUBJECT,forms)
    user=Principal(PrincipalKind.USER,SUBJECT)
    other=Principal(PrincipalKind.USER,"42/usr_other123")
    create=AccessRequest("draft.create","b.workbench",frozenset(("tenant/42","domain/supply-chain","kind/B2_TERM")))
    publish=AccessRequest("draft.publish","b.workbench",frozenset(("tenant/42","draft/"+"a"*32)))
    assert policy.grant(user,create) is None
    token=t._ACTIVE.set("terms-save")
    try:
        assert policy.grant(user,create)
        assert policy.grant(other,create) is None
        assert policy.grant(user,publish) is None
        ref=next(iter(forms.values())).subject.model_dump_json()
        good=AccessRequest("draft.reference","b.workbench",frozenset(("tenant/42","position/subject","target/"+ref)))
        assert policy.grant(user,good)
        assert policy.grant(user,AccessRequest("draft.reference","b.workbench",frozenset(("tenant/42","position/subject","target/unknown")))) is None
    finally:t._ACTIVE.reset(token)


def test_p2_terms_host_has_only_exact_draft_actions(monkeypatch):
    from cognitive_platform import p2_native_terms as t
    monkeypatch.setenv("ABC_P2_PHASE","terms")
    monkeypatch.setenv("ABC_P2_MEMBER_FILE","/tmp/model.ttl")
    monkeypatch.setenv("ABC_P2_TERMS_FILE","/tmp/workbench.json")
    monkeypatch.setenv("ABC_P2_ENTERPRISE_SUBJECT",SUBJECT)
    monkeypatch.setattr(host.TrustedHostSettings,"from_env",settings)
    monkeypatch.setattr(host.WeKnoraPreprodConfig,"from_environment",lambda s:object())
    monkeypatch.setattr(host,"_readiness",lambda *a,**k:None)
    monkeypatch.setattr(host,"build_bindings",lambda s:SimpleNamespace(providers=SimpleNamespace(term_workbench=object())))
    monkeypatch.setattr(host,"EnterpriseAuthority",lambda subject:authority())
    monkeypatch.setattr(t,"load_inputs",lambda _:{"fixture":object()})
    op=Mock(return_value={"status":"PENDING_NOT_PUBLISHED"})
    monkeypatch.setattr(t,"run",op)
    c=TestClient(host.create_app());cookie={COOKIE:TOKEN}
    headers={"Origin":ORIGIN,"Content-Type":"application/x-www-form-urlencoded"}
    body="confirm="+t.INPUT_DIGEST
    assert c.get("/p2-479/").status_code==401
    assert "保存 11 项原包术语草稿" in c.get("/p2-479/",cookies=cookie).text
    for action in ("publish","review","activate","c1-erp","import"):
        assert c.post("/p2-479/"+action,content=body,headers=headers,cookies=cookie).status_code==404
    assert c.post("/p2-479/terms-save",content=body,headers=headers).status_code==401
    assert c.post("/p2-479/terms-save",content="confirm=wrong",headers=headers,cookies=cookie).status_code==400
    assert c.post("/p2-479/terms-save",content=body,headers={**headers,"Origin":"null"},cookies=cookie).status_code==403
    op.assert_not_called()
    assert c.post("/p2-479/terms-save",content=body,headers=headers,cookies=cookie).json()["status"]=="PENDING_NOT_PUBLISHED"
