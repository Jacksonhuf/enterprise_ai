"""#479 baseline-only B2.1 draft authoring. No review, activation or general API."""
from contextvars import ContextVar
from hashlib import sha256
import json
from pathlib import Path
import re
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.b_cognition.term_drafts import TermSave
from cognitive_platform.domains.b_cognition.workbench_input import DraftKey
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.security_context import PrincipalKind
from cognitive_platform.term_workbench import TermWorkbenchDependencies

INPUT_DIGEST = "21d286d381e0058455c1c7359f40322377119d76ad224f94ccadb42baced538e"
MODEL_DIGEST = "0de51b2b82e1882ee44ef6cf4954d559ce7facea4f7f96803529f3006c99624d"
OPERATIONS = ("terms-check", "terms-save")
_ACTIVE = ContextVar("p2_term_operation", default=None)
_ID = re.compile(r"[a-f0-9]{32}")

def load_inputs(path):
    raw=Path(path).read_bytes()
    if sha256(raw).hexdigest()!=INPUT_DIGEST:
        raise ValueError("P2 term input digest mismatch")
    rows=json.loads(raw)
    forms={k:TermSave.model_validate(v) for k,v in rows.items() if v["kind"]=="B2_TERM"}
    if len(rows)!=16 or len(forms)!=11 or any(f.domain!="supply-chain" or f.subject.digest!=MODEL_DIGEST
            or f.subject.domain!="supply-chain" or f.subject.model!="supply-chain" or f.subject.version!="1.3.0"
            or f.name_source.kind!="OBJECT" or f.draft_id or f.base for f in forms.values()):
        raise ValueError("Unexpected exact P2 baseline terms")
    return forms

class ExactDraftPolicy:
    """Only allow the named authenticated user inside an exact, active baseline action."""
    def __init__(self, base, subject, forms):
        self.base,self.subject=base,subject
        self.references={f"target/{f.subject.model_dump_json()}" for f in forms.values()}
        self.binding=ProfessionalRef(AssetKind.B1_MODEL,"supply-chain","supply-chain").scope()
    def consumer_asset_ids(self, context):
        return self.base.consumer_asset_ids(context)
    def model_candidates(self, context):
        return self.base.model_candidates(context)
    def grant(self, principal, request):
        if principal.kind is not PrincipalKind.USER or principal.subject!=self.subject:
            return None
        action,resource,scope=request.action,request.resource,request.scope
        mode=_ACTIVE.get()
        allowed=False
        if mode in OPERATIONS:
            if (action,resource)==("a1.read","a1.binding"):
                allowed=scope=={self.binding}
            elif (action,resource)==("b2.check_conflicts","b2.definition"):
                other=scope-{"b2/domain/supply-chain"}
                allowed=("b2/domain/supply-chain" in scope and len(other)==1 and
                         (other=={"b2/list/term"} or mode=="terms-save" and
                          re.fullmatch(r"b2/term/[a-f0-9]{32}",next(iter(other)))))
            elif resource=="b.workbench" and "tenant/42" in scope:
                additional=scope-{"tenant/42"}
                if action=="draft.reference":
                    allowed="position/subject" in additional and len(additional)==2 and bool(additional & self.references)
                elif action=="draft.create":
                    allowed=mode=="terms-save" and additional=={"domain/supply-chain","kind/B2_TERM"}
                elif action=="draft.read":
                    allowed=mode=="terms-save" and len(additional)==1 and re.fullmatch(r"draft/[a-f0-9]{32}",next(iter(additional)))
        if allowed:
            return Grant(principal,action,resource,scope)
        # Never inherit any write/approval capability.
        if action.startswith(("draft.","b2.")) or action in {"a1.register","a3.assign","a6.activate","b1.review","b1.import","b1.register"}:
            return None
        return self.base.grant(principal,request)

def dependencies(connect):
    # Draft writes are independently recorded by DraftService's MySQL operation ledger.
    # No review grant is configured. Generic workbench routes are not exposed.
    return TermWorkbenchDependencies(connect,lambda _: "42",lambda *_: "Admin Tenant42",lambda _: None)

def run(workbench,evidence,operation,forms):
    if operation not in OPERATIONS or workbench is None:
        raise ValueError("P2 terms unavailable")
    token=_ACTIVE.set(operation)
    try:
        for form in forms.values():
            check=workbench.conflicts(evidence,form)
            if check.get("check_status")!="CHECKED" or check.get("conflicts"):
                raise ValueError("P2 term preflight conflict")
        if operation=="terms-check":
            return {"terms_checked":len(forms),"status":"CHECKED_NOT_SAVED"}
        matches=[]
        for code,form in forms.items():
            key="p2-479-base-term-"+code
            receipt=workbench.save(evidence,form,key=key,rid=sha256(key.encode()).hexdigest()[:32])
            if receipt.get("display_status")!="PENDING" or receipt.get("check_status")!="CHECKED" or receipt.get("issues") or receipt.get("conflicts"):
                raise ValueError("P2 saved term needs attention")
            row=workbench.read(evidence,DraftKey(draft_id=receipt["draft_id"]))
            if (row.get("display_status")!="PENDING" or row.get("draft_revision")!=1 or row.get("issues")
                    or row.get("definition")!=form.definition or row.get("aliases")!=form.aliases
                    or row.get("subject")!=form.subject.model_dump() or row.get("name_source")!=form.name_source.model_dump()
                    or "publish" in row.get("allowed_actions",())):
                raise ValueError("P2 term draft readback mismatch")
            matches.append({"code":code,"draft_id":receipt["draft_id"],"revision":1})
        return {"terms_checked":len(forms),"drafts_verified":len(matches),"status":"PENDING_NOT_PUBLISHED","drafts":matches}
    finally:
        _ACTIVE.reset(token)
