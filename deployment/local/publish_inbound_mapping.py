"""Publish the exact operator-approved local inbound A5 revision, not C2."""

import json

from cognitive_platform.domains.a_assets.a5_model import Anchor, Resource, candidate_digest
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.be11_professional import EffectiveVersions
from cognitive_platform.weknora_preprod_host import MySQLReviewEvidence
from approve_inbound_demo import FILE
from prepare_inbound_mapping_draft import DB, MAPPING, RESOURCE, VIEW, local_connect
from prepare_inbound_model_package import EXPECTED_ASSET, EXPECTED_DIGEST, MODEL, VERSION, review_status
from scripts.poc.abc_val.inbound_purchase_mapping import inbound_number_candidate
from scripts.seeds import c2_minimum as seed


def main():
    seed.connect = local_connect
    state = review_status()
    if (state["a6_event"] != ("EFFECTIVE", EXPECTED_DIGEST, 2) or state["c2_slots"]):
        raise ValueError("Expected the exact inbound asset activated under review 2, without a C2 slot")

    class Authority(seed.SeedSecurity):
        ACTIONS = seed.SeedSecurity.ACTIONS | {"a1.read"}

    acl = Authority(EXPECTED_ASSET, DB, model_version=VERSION)
    acl.scopes.update((f"a5/mapping/{MAPPING}", f"c1/resource/{RESOURCE}"))
    acl.scopes.add(ProfessionalRef(AssetKind.B1_MODEL, MODEL.model, MODEL.domain).scope())
    # Read the original draft's dependency once in order to replace its anchor.
    _, _, _, legacy_version, _, _, _ = seed.prepared_inputs(seed.REPLENISHMENT_MODEL)
    acl.scopes.add(seed.Version(seed.REPLENISHMENT_MODEL, legacy_version).scope())
    e = acl.operator
    providers = dict(identity_provider=acl, policy_provider=acl)
    c1 = seed.C1Service(seed.c1_mysql.MySQLRepository(local_connect), **providers)
    record = c1.get_resource(e, RESOURCE, source_ids=(seed.SOURCE_ID,))
    if record["location"]["object_name"] != VIEW or record["location"]["database"] != DB:
        raise ValueError("Unexpected C1 location")
    resource = Resource(resource_id=RESOURCE, source_id=seed.SOURCE_ID, revision=record["revision"],
                        source_revision=c1.get_source(e, seed.SOURCE_ID)["revision"])
    b1 = seed.B1Service(seed.b1_mysql.MySQLRepository(local_connect), **providers)
    assets = seed.AssetService(seed.a123_mysql.MySQLRepository(local_connect),
                               seed.ProfessionalSources(b1=b1, c1=c1, a5=None), **providers)
    verifier = seed.B1LifecycleAdapter(b1, reviewer_verifier=MySQLReviewEvidence(local_connect, FILE))
    lifecycle = seed.LifecycleService(seed.a6_mysql.MySQLRepository(local_connect), assets, verifier, **providers)
    effectiveness = EffectiveVersions(assets, lifecycle, verifier)
    a5 = seed.A5Service(seed.a5_mysql.MySQLRepository(local_connect), b1=b1, c1=c1,
                        structure=seed.StructureProofs(acl, {VIEW: resource}, DB),
                        publication_version=effectiveness.resolve, **providers)
    candidate = inbound_number_candidate(Anchor(domain=MODEL.domain, model=MODEL.model,
                                                 version=VERSION.version, digest=EXPECTED_DIGEST), resource)
    draft = a5.get(e, MAPPING)
    if draft.revision == 1:
        if a5.get_formal_revision(e, MAPPING) is not None:
            raise ValueError("Refusing to alter an already published mapping")
        draft = a5.revise(e, MAPPING, candidate, expected_revision=1)
    if draft.revision != 2 or draft.candidate != candidate:
        raise ValueError("Unexpected inbound draft revision or contents")
    digest = candidate_digest(candidate)
    release = a5.get_formal_revision(e, MAPPING)
    if release is None:
        release = a5.publish(e, MAPPING, 2, expected_generation=0,
                             expected_candidate_digest=digest, expected_asset_id=EXPECTED_ASSET)
    if release.revision != 2 or release.status != "PUBLISHED":
        raise RuntimeError("Unexpected A5 release")
    print(json.dumps({"mapping_id": MAPPING, "revision": release.revision, "status": release.status,
                      "candidate_digest": digest, "c2_activated": False}))


if __name__ == "__main__":
    main()
