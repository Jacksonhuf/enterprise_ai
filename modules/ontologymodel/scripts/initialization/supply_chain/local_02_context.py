"""DEV_ONLY. Authorized A4 knowledge reads, no runtime requests or asset writes."""

import argparse
from datetime import datetime

from cognitive_platform.domains.a_assets.a4_model import ContextReference, ExactReference, KnowledgeQuery, View
from cognitive_platform.domains.a_assets.a4_bundle import project_rule
from cognitive_platform.domains.a_assets.a4_search import SearchSources
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.a_assets.be13_professional import FormalReferences, ReferenceReader
from cognitive_platform.domains.b_cognition.b1_search import B1Search
from cognitive_platform.domains.g_governance.access_control import AccessControl
from cognitive_platform.shared.errors import AuthorizationDenied

from . import local_02_daily as daily, local_02_metrics as mg
from .local_02_activation import ASSET, DIGEST, now, persist, read_record, sealed_bytes
from .local_02_result import Local, checksum, stamp
from .validation.checks import require


METRIC = "fd4cfb73eb684a2098de8ee6d37f53e1"
ACTIONS = ("a4.context.summary", "a4.context.standard", "a4.projection.read", "a4.associations.read")


class ContextScope:
    def __init__(self, local, approve):
        self.local = local
        auth = local.auth
        local.verify()
        refs = local.b2.dependencies(local.e, local.ref.key(), local.ref.revision)
        names = ("CustomerOrder", "generates", "order_plant_key", "order_customer_grade",
                 "commitment_committed_date", "commitment_version", "commitment_id", "actual_delivery_date")
        require(tuple(r.iri for r in refs) == tuple("urn:enterprise-cognitive-platform:supply-chain#" + n for n in names)
                and all(r.digest == DIGEST and r.version == "1.2.0" for r in refs)
                and local.state()[0] == METRIC, "Review changed A4 scope")
        self.units = refs
        self.path = daily.STORE / ("05k-read-" + auth.grant_id + ".dpapi")
        self.revoked = self.path.with_suffix(".revoked")
        body = dict(identity=local.base, asset=METRIC, metric=stamp(local.ref), model=ASSET,
                    units=[stamp(r) for r in refs], actions=["a4.discover", *ACTIONS], activation=[1, 1])
        require(not self.revoked.exists(), "Scope withdrawn")
        if approve:
            require(not self.path.exists(), "Inspect existing authorization")
            daily.confirm("05K · A4 只读",
                          f"B1 1.2.0 · {ASSET}\n{DIGEST}\notd@1 · {METRIC}\n{local.ref.digest}\n"
                          f'仅上述两项发现、单根与多根精确上下文及以下 8 项 otd → B1 专业引用。\n{", ".join(names)}\n'
                          f"不批准写库、执行、发布或续期。至 {auth.expiry.isoformat()} UTC，可撤销。\n"
                          f"SHA-256 {checksum(body)}")
            require(auth.authenticate(local.e) is not None and not self.revoked.exists(), "Grant withdrawn")
            persist(self.path, dict(scope=body, issued=now().isoformat(), expires=auth.expiry.isoformat()))
        self.seal = sealed_bytes(self.path)
        data = read_record(self.path)
        self.start = datetime.fromisoformat(data["issued"])
        require(data["scope"] == body and datetime.fromisoformat(data["expires"]) == auth.expiry
                and self.valid(), "Consent unavailable")
        print("A4 scope", checksum(body), data["issued"], data["expires"])
        scopes = ("a1/asset/" + ASSET, "a1/asset/" + METRIC)
        auth.allow("a4.discover", "a4.catalog", "a4/catalog/consumer", *scopes)
        for action in ACTIONS:
            local.policy.reads[action] = self.valid
            auth.allow(action, "a4.asset", *scopes)
        local.policy.reads["a4.discover"] = self.valid
        auth.allow("a4.associations.read", "a4.asset", *scopes,
                   f"a4/link/{METRIC}/PROFESSIONAL_REFERENCE/{ASSET}")

    def valid(self):
        return (not self.revoked.exists() and self.start <= now() and self.path.exists()
                and sealed_bytes(self.path) == self.seal and self.local.auth.authenticate(self.local.e) is not None)

    def asset_ids(self, evidence, view):
        if evidence is not self.local.e or not self.valid() or view is not View.CONSUMER:
            raise AuthorizationDenied()
        return ASSET, METRIC

    def reader(self):
        obj = self.local
        access = AccessControl(obj.auth, obj.policy)
        semantic = B1Search(obj.active.b1)
        targets = ReferenceReader(b1=obj.active.b1, semantic=semantic, b2=obj.b2, c1=None)
        formal = FormalReferences(obj.assets, obj.versions, targets)
        sources = SearchSources(b1=semantic, b2=obj.b2, effective_versions=obj.versions, access=access, formal=formal)
        return A4Service(obj.assets, obj.life, obj.active.b1, obj.approvals, access=access, b2=obj.b2,
                         identity_provider=obj.auth, discovery_scope=self, search_sources=sources,
                         formal_references=formal)


def verify(scope):
    local, reader = scope.local, scope.reader()
    root = ContextReference(METRIC, ExactReference("1", local.ref.digest, 1))
    unit = scope.units[0]
    semantic = ContextReference(ASSET, ExactReference(unit.version, DIGEST, 1, unit.iri, unit.kind))
    single = reader.read_context(local.e, root)
    bundle = reader.get_context_bundle(local.e, KnowledgeQuery((semantic, root)))
    for result in (single, bundle):
        nodes = {item["reference"]["exact_reference"]["iri"]: item for item in result["contents"]}
        require(result["dependency_coverage"] == "COVERED" and result["execution_readiness"] == "UNKNOWN"
                and len(nodes) == len(result["contents"]) == len(scope.units) + 1
                and len(result["relations"]) == len(scope.units)
                and all(edge["included"] and edge["necessity"] == "REQUIRED"
                        and edge["source"]["asset_id"] == METRIC for edge in result["relations"])
                and all(nodes[r.iri]["professional"]["definition"]["unit"]["iri"] == r.iri
                        and nodes[r.iri]["reference"]["exact_reference"]["digest"] == DIGEST for r in scope.units)
                and nodes[None]["professional"]["definition"]["formula"]
                == local.b2.get(local.e, local.ref.key(), revision=1).definition.formula,
                "Context differs from approved sources")
        print("context", len(result["primary"]), len(nodes), len(result["relations"]), result["limits"],
              result["projection"], result["dependency_coverage"], result["execution_readiness"],
              checksum(nodes[None]["professional"]))
    require(next(i for i in bundle["contents"] if i["reference"]["exact_reference"]["iri"] == unit.iri)["roles"]
            == ["PRIMARY", "PROFESSIONAL_DEPENDENCY"], "Missing provenance")
    for subject in (local.auth.user, local.auth.app):
        policy = local.auth.policy[subject]
        key = ("a4.associations.read", "a4.asset")
        saved = policy.pop(key)
        try:
            reader.read_context(local.e, root)
        except AuthorizationDenied:
            pass
        else:
            raise AssertionError("Missing principal allowed")
        finally:
            policy[key] = saved
    print("both withheld grants denied")
    _, data, values = mg.inputs()
    rules = mg.rule_candidates(data, values)
    candidate_scope = mg.LocalScope(local.active, rules, False, rules=True)
    b2 = mg.service(local.active, local.db, candidate_scope)
    ref = mg.reference("cr03", rules["cr03"])
    contract = b2.rule_contract(local.e, ref)
    projected = project_rule(contract)
    asset = local.assets.find_by_professional_ref(local.e, mg.identity(ref))
    if asset is not None:
        # A1 binds the object. A later effective revision does not promote this candidate.
        from .local_02_supply import Supply

        current = Supply()
        current.setup()
        target = current.refs[ref.object_id]
        require(current.old.state(target)[0] == asset and target.revision == 2, "Unexpected rule binding")
        version = current.versions.get(current.e, asset)
        require(version.key == current.key(target) and version.digest == target.digest
                and version.review_revision == version.lifecycle_revision == 1, "Unexpected effective rule")
    require(b2.get(local.e, ref.key(), revision=1).readiness == "NOT_READY"
            and len(projected["dependencies"]) == 3, "Recheck rule candidate")
    print("candidate only", ref.digest, projected["expression"]["policy"], projected["inputs"][-1],
          checksum(projected))
    candidate_scope.check()
    require(scope.valid(), "Consent expired")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("approve", "inspect", "verify"))
    parser.add_argument("--confirm-local-development", action="store_true", required=True)
    args = parser.parse_args()
    with daily.serialized():
        scope = ContextScope(Local(), args.mode == "approve")
        page = scope.reader().discover(scope.local.e)
        require({item["asset_id"] for item in page["items"]} == {ASSET, METRIC}, "Unexpected catalog")
        print("authorized catalog", [(i["kind"], i["status"]) for i in page["items"]])
        if args.mode == "verify":
            verify(scope)


if __name__ == "__main__":
    main()
