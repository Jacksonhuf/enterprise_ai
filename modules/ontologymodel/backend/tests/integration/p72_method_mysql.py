"""Opt-in P7-2 authoring exercise. Each phase rebuilds the host. No DDL or business fact writes."""

from copy import deepcopy
import re
from secrets import token_hex
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.tests.fixtures import p72_methods as samples
from backend.tests.integration import p71_knowledge_mysql as p71
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a4_model import ContextReference, KnowledgeQuery
from cognitive_platform.domains.a_assets.be13_professional import binding
from cognitive_platform.domains.g_governance.access_control import Grant


def seed_proofs(host):
    """Use the original signed-off read scope and receipts without running the legacy installers."""
    from scripts.initialization.supply_chain import local_02_daily as daily, local_02_supply as sc

    class Receipts(sc.Consent):
        def __init__(self, auth, instance):
            self.auth, self.e, self.seals = auth, auth.evidence, {}
            self.subject = dict(reviewer=sc.r.fingerprint(auth.user.subject),
                                client=sc.r.fingerprint(auth.app.subject), client_kind=auth.app.kind.value)
            self.base = dict(instance=sc.r.fingerprint(instance), daily=auth.grant_id, **self.subject)

    class Knowledge(sc.k.Runner):
        def __init__(self, obj, seeds, data):
            self.auth, self.e, self.seals = obj.auth, obj.e, {}
            self.refs, self.values = sc.k.candidates(data)
            self.base = dict(identity=obj.base, b1=sc.k.DIGEST, seeds=seeds,
                             references=[sc.r.stamp(r) for r in self.refs.values()])

    class Supply(sc.Supply):
        def __init__(self):
            sid, config = daily.enrollment()
            self.auth = daily.DailyAuthority(sid, config)
            assert self.auth.user == host.operator.user and self.auth.app == host.operator.app
            self.e = self.auth.evidence
            self.obj = Receipts(self.auth, config["uuid"])
            manifest, data, values = sc.mg.inputs()
            seeds = manifest["files"]["knowledge/seeds.json"]
            self.old = Knowledge(self.obj, seeds, data)
            self.prior, self.refs, self.values = sc.definitions(data, values)
            self.b2refs = {n: v for n, v in self.refs.items() if isinstance(v, sc.b.B2Reference)}
            self.new = {n: self.refs[n] for n in sc.KNOWLEDGE}
            self.scope = dict(sc.READ, seeds=seeds, refs=[sc.r.stamp(v) for v in self.refs.values()])
            self.live()

    source = Supply()
    reviews = sc.r.ReviewAuthority(latest=source.latest, authorized=source.authorized,
                                   approval=sc.r.B2Approval, clock=sc.now)
    host.references = source.values["readiness-method"].references
    host.targets = tuple(r.target for r in host.references if r.target.source != "B1")
    host.read_scope = set()
    for target in host.targets:
        base = (target.key().scope() if target.source == "B2"
                else sc.k.professional_scope(target.kind, target.object_id))
        host.read_scope.update((base, base + "/version/" + str(target.revision),
                                target.source.lower() + "/domain/" + source.values[target.object_id].domain))

    def caller(evidence, ref):
        if ref not in host.targets or not host.authenticate(evidence) or not source.live():
            p71.unused()
        return source.e

    return SimpleNamespace(read=lambda e, ref: source.read(caller(e, ref), ref),
                           read_approval=lambda e, ref: reviews.read_approval(caller(e, ref), ref))


class Host(p71.Host):
    targets = ()
    read_scope = frozenset()

    def grant(self, principal, request):
        if (request.action in {"b2.read", "b3.read"} and request.scope
                and set(request.scope) <= self.read_scope and request.action not in self.denied
                and principal in (self.operator.user, self.operator.app) and self.authenticate(self.operator.evidence)):
            return Grant(principal, request.action, request.resource, request.scope)
        if request.action.startswith("b32."):
            scope = request.scope
            if (request.action in {"b32.read", "b32.list", "b32.create", "b32.edit", "b32.review"}
                    and principal in (self.operator.user, self.operator.app)
                    and request.action not in self.denied and self.authenticate(self.operator.evidence)
                    and all(s == "b32/domain/" + self.tenant for s in scope if s.startswith("b32/domain/"))):
                return Grant(principal, request.action, request.resource, scope)
            return None
        return super().grant(principal, request)


def local(tenant, scenario, phase):
    if not __debug__ or not re.fullmatch(r"p72-test-[0-9a-f]{12}", tenant) or scenario not in ("budget", "supply"):
        raise ValueError("Use a new independent P7-2 test tenant with assertions enabled")
    connect, host, verifier, _ = p71.environment(tenant, phase, Host)
    evidence = host.operator.evidence
    session = token_hex(24)
    runtime = TrustedHttpRuntime(p71.unused, lambda s: evidence if s == session else None)
    previous = seed_proofs(host) if scenario == "supply" else None
    providers = p71.build(connect, host, verifier, methods=True, previous=previous)
    query = dict(kind="B32_METHOD", domain=tenant, query=tenant + "-" + scenario)

    with TestClient(compose_api(providers, runtime)) as client:
        def post(op, data, key=None, status=200):
            headers = {"Authorization": "Bearer " + session}
            if key:
                headers["Idempotency-Key"] = scenario + "-" + key
            r = client.post("/api/b3/workbench/methods/" + op, json=data, headers=headers)
            assert r.status_code == status, (op, r.status_code, r.json().get("error"))
            return r.json()

        def check(data):
            return post("check", data)

        def publish(doc, version):
            key = "release" + str(version)
            body = dict(kind="B32_METHOD", draft_id=doc["draft_id"], expected_draft_revision=doc["draft_revision"])
            if version == 1:
                host.denied.add("b32.review")
                post("publish", body, "reject", 403)
                host.denied.clear()
                assert not post("search", query)["items"]
            receipt = post("publish", body, key)
            assert receipt == post("publish", body, key)
            assert receipt["base"]["revision"] == version
            return receipt["base"]

        drafts = post("drafts", query)["items"]
        active = post("search", query)["items"]
        if phase == "verify":
            assert not drafts and not active
        elif phase == "stop":
            for item in active:
                assert item["name"] == query["query"]
                base = item["base"]
                providers.method_workbench.lifecycle.deactivate(
                    evidence, base["asset_id"], expected_revision=base["lifecycle_revision"],
                    reason="P7-2 isolated method test completed")
                history = post("versions", dict(asset_id=base["asset_id"]))["items"]
                assert history and all(v["display_status"] == "INACTIVE" for v in history)
            assert not post("search", query)["items"]
        elif phase == "history":
            latest, = active
            assert not drafts
            base = latest["base"]
            history = post("versions", dict(asset_id=base["asset_id"]))["items"]
            assert [v["display_status"] for v in history] == ["INACTIVE", "EFFECTIVE"]
            old, new = [post("read", v["base"]) for v in history]
            assert not old["issues"] and not new["issues"] and new["content"]["summary"] == "第二版"
            assert old["content"]["summary"] == "" and old["steps"] == new["steps"]
            uid = base["asset_id"]
            host.scope = (uid, host.model_asset, *(providers.assets.find_by_professional_ref(
                evidence, binding(r)) for r in host.targets))

            def context(steps):
                doc = providers.a4.get_context_bundle(evidence, KnowledgeQuery(
                    (ContextReference(uid, steps=steps),), depth=0, include_optional=True))
                return next(i["professional"]["definition"] for i in doc["contents"]
                            if i["reference"]["asset_id"] == uid)

            body = context(())
            assert body["summary"] == "第二版" and len(body["steps"]) == (2 if scenario == "budget" else 6)
            selected = context(("evaluate",) if scenario == "budget" else ("S06",))
            expected = ["balance", "evaluate"] if scenario == "budget" else ["S01", "S02", "S03", "S06"]
            assert [s["id"] for s in selected["steps"]] == expected
            if scenario == "supply":
                assert len(new["references"]) == 10 and all("target" in r for r in new["references"])
                assert [r["target"] for r in new["references"]] == [
                    r.target.model_dump(mode="json", exclude_none=True) for r in host.references]
                assert [(link["step_id"], link["result_id"]) for link in new["steps"][2]["bindings"]] == [
                    ("S01", "demand"), ("S02", "available")]
                assert new["steps"][-1]["optional"] == ["S04", "S05"]
                assert body["steps"][3]["necessity"] == "CONDITIONAL" and body["steps"][3]["condition"]
                assert body["steps"][4]["prerequisites"] == ["S04"]
                assert [s["id"] for s in context(("S05",))["steps"]] == ["S01", "S02", "S03", "S04", "S05"]
        elif phase == "edit":
            first, = active
            assert first["base"]["revision"] == 1 and len(drafts) <= 1
            view = post("read", first["base"])
            edit = {k: view[k] for k in ("name", "domain", "kind", "content", "references", "base")}
            edit["content"]["summary"] = "第二版"
            saved = post("save", edit, "edit")
            assert not saved["issues"]
            assert post("search", query)["items"] == active
            assert publish(saved, 2)["asset_id"] == first["base"]["asset_id"]
        elif phase == "publish":
            draft, = drafts
            view = post("read", dict(draft_id=draft["draft_id"]))
            assert not active and not view["issues"]
            assert post("read", publish(draft, 1))["content"] == view["content"]
        elif phase in ("preflight", "save"):
            assert not active and not drafts
            body = samples.budget(tenant) if scenario == "budget" else samples.supply(tenant, host.references)
            ready = samples.confirm(body, check)
            issues = check(ready)["issues"]
            assert not issues, issues
            broken = deepcopy(ready)
            del broken["content"]["steps"][0]
            broken["references"] = [r for r in broken.get("references", ()) if r["position"] != "S01"]
            assert "NOT_PREVIOUS" in {i["code"] for i in check(broken)["issues"]}
            if phase == "save":
                initial = post("save", dict(kind="B32_METHOD", name=ready["name"], domain=tenant), "start")
                request = dict(ready, draft_id=initial["draft_id"], expected_draft_revision=1)
                receipt = post("save", request, "complete")
                assert receipt == post("save", request, "complete") and receipt["draft_revision"] == 2
        else:
            raise ValueError("Unexpected phase")
    return scenario, phase, len(host.traces)
