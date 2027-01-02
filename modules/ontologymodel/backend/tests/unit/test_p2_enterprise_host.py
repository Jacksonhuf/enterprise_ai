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
