"""Explicit local P7-1 test only. No schema changes, business writes or default pytest execution."""

from datetime import UTC, datetime, timedelta
import re
from secrets import token_hex
from types import SimpleNamespace

from fastapi.testclient import TestClient

from cognitive_platform import abc_provider as abc
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a4_model import ContextReference
from cognitive_platform.domains.b_cognition.knowledge_drafts import KINDS, POSITIONS
from cognitive_platform.domains.c_resources.c2_model import Limits
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied


def unused(*_):
    raise AuthorizationDenied()


class Host:
    def __init__(self, operator, tenant):
        self.operator, self.tenant = operator, tenant
        self.denied = set()
        self.traces = []
        self.scope = ()

    def asset_ids(self, evidence, view):
        return self.scope if self.authenticate(evidence) else ()

    def authenticate(self, evidence):
        return self.operator.authenticate(evidence)

    def eligible(self, evidence, subject):
        return self.operator.eligible(evidence, subject)

    def grant(self, principal, request):
        action, scope = request.action, request.scope
        if (principal not in (self.operator.user, self.operator.app)
                or action in self.denied or not self.authenticate(self.operator.evidence)):
            return None
        if action not in {
            "draft.read", "draft.formal.read", "draft.publish", "draft.save", "draft.create", "draft.revise",
            "draft.reference", "b3.read", "b3.create", "b3.edit", "b3.list", "b3.review", "b1.read",
            "a1.register", "a1.read", "a123.read", "a3.assign", "a6.activate", "a6.read", "a6.history",
            "a6.deactivate", "a4.context.summary", "a4.context.standard",
            "a4.associations.read", "a4.discover", "a4.projection.read",
        }:
            return None
        if action.startswith("draft.") and "tenant/" + self.tenant not in scope:
            return None
        if any(s.startswith("b3/domain/") and s != "b3/domain/" + self.tenant for s in scope):
            return None
        return Grant(principal, action, request.resource, scope)


def build(connect, host, verifier, *, methods=False, previous=None):
    null = SimpleNamespace(asset_ids=unused, read=unused, resource=unused, resolve=unused, verify=unused,
                           record=unused)
    if previous is None:
        previous = SimpleNamespace(read=lambda *_: None, read_approval=lambda *_: None)

    def drafts():
        return connect("b2")

    return abc.build_abc_providers(
        connections=abc.AbcConnections(lambda: connect("a123"), unused, unused, lambda: connect("a6"),
                                       lambda: connect("b1"), unused, unused),
        reviewer_verifier=verifier, identity_provider=host, policy_provider=host, responsibility_directory=host,
        b2=abc.B2Dependencies(drafts, previous),
        b3=abc.B3Dependencies(lambda: connect("b3"), previous, previous),
        model_workbench=abc.ModelWorkbenchDependencies(drafts, lambda _: host.tenant, lambda *_: "P7", host.traces.append),
        knowledge_workbench=True, method_workbench=methods, c2_limits=Limits(1, 1, 1024, 1, 1), discovery_scope=host,
        structure_reader=null, resource_readiness=null, deployment_resolver=null,
        confirmation_authority=null, scope_authority=null, audit_port=null)


def exercise(connect, host, verifier, subject, *, phase):
    tenant = host.tenant
    if not __debug__ or not re.fullmatch(r"p71-test-[0-9a-f]{12}", tenant):
        raise ValueError("A fresh independent P7-1 test tenant and assertions are required")
    session = token_hex(24)
    evidence = host.operator.evidence
    runtime = TrustedHttpRuntime(unused, lambda s: evidence if s == session else None)
    providers = build(connect, host, verifier)
    with TestClient(compose_api(providers, runtime)) as client:
        def post(op, body, key=None, status=200):
            headers = {"Authorization": "Bearer " + session}
            if key:
                headers["Idempotency-Key"] = key
            r = client.post("/api/b3/workbench/knowledge/" + op, json=body, headers=headers)
            assert r.status_code == status, (op, r.status_code, r.json().get("error"))
            return r.json()

        if phase == "preflight":
            target = post("reference-candidates", dict(kind="B31_EXPERIENCE", position="insights",
                          selection=dict(domain=subject["domain"], model=subject["model"], version=subject["version"],
                                         digest=subject["digest"], position="reference", limit=100)))
            assert any(item["target"]["iri"] == subject["iri"] for item in target["items"])
        for kind in KINDS:
            scope = dict(domain=tenant, kind=kind)
            query = dict(scope, query=tenant)
            saved = post("drafts", query)["items"]
            active = post("search", query)["items"]
            if phase == "stop":
                for item in active:
                    assert item["name"] == tenant + "-" + kind and item["base"]["revision"] in (1, 2)
                    base = item["base"]
                    providers.knowledge_workbench.lifecycle.deactivate(
                        evidence, base["asset_id"], expected_revision=base["lifecycle_revision"],
                        reason="P7-1 local verification completed")
                    history = post("versions", dict(asset_id=base["asset_id"]))["items"]
                    assert history and all(v["display_status"] == "INACTIVE" for v in history)
                assert not post("search", query)["items"]
                continue
            if phase == "verify":
                assert not saved and not active
                continue
            field = next(p for p in POSITIONS[kind] if p not in ("sources", "limitations"))
            sections = {k: [dict(segments=[dict(text="独立样本 " + k)])] for k in POSITIONS[kind]}
            sections[field][0]["segments"].append(dict(ref_id="subject"))
            sections[field].append(dict(segments=[dict(text="复核依据")]))
            content = dict(sections=sections, definition="以正式模型为依据记录知识", aliases=["验证用"])
            refs = [dict(ref_id="subject", position=field, target=subject, purpose="业务对象")]
            name = tenant + "-" + kind
            form = dict(scope, name=name, content=content, references=refs)
            if phase in ("save", "preflight"):
                assert not saved and not active
                checks = post("check", form)
                assert not checks["issues"], checks["issues"]
                if phase == "save":
                    receipt = post("save", form, "save-" + kind)
                    assert receipt == post("save", form, "save-" + kind)
                continue
            if phase == "publish":
                doc, = saved
                assert not active and post("read", dict(draft_id=doc["draft_id"]))["content"]["sections"] == sections
                body = dict(kind=kind, draft_id=doc["draft_id"], expected_draft_revision=1)
                host.denied.add("b3.review")
                post("publish", body, "deny-" + kind, 403)
                host.denied.clear()
            elif phase == "edit":
                first, = active
                assert first["base"]["revision"] == 1 and not saved
                content["summary"] = "第二版"
                receipt = post("save", dict(form, base=first["base"]), "edit-" + kind)
                assert post("search", query)["items"] == active
                body = dict(kind=kind, draft_id=receipt["draft_id"], expected_draft_revision=1)
            elif phase == "history":
                latest, = active
                base = latest["base"]
                assert base["revision"] == 2 and not saved
                history = post("versions", dict(asset_id=base["asset_id"]))["items"]
                assert [v["display_status"] for v in history] == ["INACTIVE", "EFFECTIVE"]
                assert post("read", history[0]["base"])["content"]["summary"] == ""
                assert post("read", base)["content"]["summary"] == "第二版"
                host.scope = (base["asset_id"], host.model_asset)
                context = providers.a4.get_context_bundle(evidence, abc.ContextQuery((ContextReference(base["asset_id"]),)))
                assert name in str(context) and "第二版" in str(context) and subject["iri"] in str(context)
                if kind == "B35_ACTION":
                    source, = post("dependencies", dict(scope, position="sources", source="B3",
                                                        category="B31_EXPERIENCE"))["items"]
                    assert source["target"]["revision"] == 2
                    refs.append(dict(ref_id="risk", position="sources", purpose="参考经验",
                                     target=source["target"], necessity="OPTIONAL"))
                    sections["sources"][0]["segments"].append(dict(ref_id="risk"))
                    assert not post("check", form)["issues"]
                continue
            else:
                raise ValueError("Unknown phase")
            receipt = post("publish", body, phase + "-" + kind)
            assert post("publish", body, phase + "-" + kind) == receipt
            detail = post("read", receipt["base"])
            assert detail["content"]["sections"] == sections and detail["references"][0]["target"] == subject
        assert not any(subject["iri"] in str(e) for e in host.traces)
    return phase, len(host.traces)


def environment(tenant, phase, host_type=Host):
    from scripts.initialization.supply_chain import local_02_activation as ac, local_02_daily as daily
    from scripts.initialization.supply_chain import local_02_metrics as mg
    from scripts.initialization.supply_chain.local_02_dev import Connections, DevelopmentAuthority

    sid, config = daily.enrollment()
    operator = DevelopmentAuthority(sid, datetime.now(UTC) + timedelta(minutes=10),
                                    lambda: (daily.STORE / "revoked").exists())
    instance = config["uuid"]
    verifier = ac.LocalReviewer(operator, instance)
    channels = Connections(config, readonly=False)
    append = ("SELECT", "INSERT")
    both = (*append, "UPDATE")
    tables = {"b3": {"b3_version": append, "b3_review_event": append},
              "b2": {"b2_version": append, "b2_object": both, "b2_term_guard": ("SELECT", "UPDATE"),
                     "b_workbench_draft": both, "b_workbench_operation": append,
                     "b2_term_review_event": append, "b2_metric_review_event": append, "b2_rule_review_event": append}}
    roles = {}
    for role, prefix in (("b2", "05g-"), ("b3", "05l-")):
        class Channel(Connections):
            domains = {role: (mg.METADATA, tables[role])}

        verified = mg.readonly_channels(SimpleNamespace(instance=instance), False, Channel, prefix)
        roles[role] = Channel(verified.config, readonly=phase in ("preflight", "verify", "history"))

    def connect(role):
        return roles.get(role, channels)(role)

    subject = dict(source="B1", domain=ac.VERSION.model.domain, model=ac.VERSION.model.model,
                   version=ac.VERSION.version, digest=ac.DIGEST, kind="CLASS",
                   iri="urn:enterprise-cognitive-platform:supply-chain#Inventory")
    host = host_type(operator, tenant)
    host.model_asset = ac.ASSET
    return connect, host, verifier, subject


def local(tenant, phase):
    return exercise(*environment(tenant, phase), phase=phase)
