"""Prepare and publish the exact synthetic qualification A5 mapping."""

import argparse
import json
from pathlib import Path

from cognitive_platform.domains.a_assets.a5_model import Anchor, Resource, candidate_digest
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.be11_professional import EffectiveVersions
from cognitive_platform.domains.c_resources.c1_model import DataResource, Relational
from cognitive_platform.weknora_preprod_host import MySQLReviewEvidence
from prepare_inbound_mapping_draft import DB, local_connect
from prepare_qualification_model_package import MODEL, VERSION
from scripts.poc.abc_val.substitution_qualification_mapping import candidate
from scripts.seeds import c2_minimum as seed


ASSET = "c305d7944bdb4d3ba56918206449755f"
DIGEST = "13c93780f9902dafb79e6d25c55a736b183ccaa493a550378f3253bb6d945edd"
MAPPING = "abc-val-substitution-qualification"
RESOURCE = "abc-mcp-substitution-qualification"
TABLE = "mcp_substitution_qualification"


def prepare(write=False, publish=False):
    seed.connect = local_connect
    if publish and not write:
        raise ValueError("Publication requires write readback")
    ref_model = MODEL

    class Authority(seed.SeedSecurity):
        ACTIONS = frozenset({"a5.read", "a5.create", "b1.read", "c1.read", "c1.register",
                             "a1.read", "a123.read", "a6.read"} | ({"a5.publish"} if publish else set()))

    auth = Authority(ASSET, DB, model_version=VERSION)
    auth.scopes = {MODEL.scope(), VERSION.scope(), f"a1/asset/{ASSET}",
                   ProfessionalRef(AssetKind.B1_MODEL, MODEL.model, MODEL.domain).scope(), f"a5/mapping/{MAPPING}",
                   f"c1/source/{seed.SOURCE_ID}", f"c1/resource/{RESOURCE}"}
    e = auth.operator
    providers = dict(identity_provider=auth, policy_provider=auth)
    with local_connect() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) FROM `{TABLE}` WHERE source_ref LIKE 'SYNTHETIC_LOCAL_TEST_ONLY:%'")
        if cur.fetchone()[0] != 1:
            raise ValueError("Expected exactly one marked synthetic qualification")
    b1 = seed.B1Service(seed.b1_mysql.MySQLRepository(local_connect), **providers)
    package = b1.read_package(e, VERSION)
    if package["digest"] != DIGEST or not package["reviews"]:
        raise ValueError("B1 package is not the reviewed candidate")
    c1 = seed.C1Service(seed.c1_mysql.MySQLRepository(local_connect), **providers)
    source_revision = c1.get_source(e, seed.SOURCE_ID)["revision"]
    found = c1.list_resources(e, (RESOURCE,), source_ids=(seed.SOURCE_ID,))
    if found:
        current = c1.get_resource(e, RESOURCE, source_ids=(seed.SOURCE_ID,))
        loc = current["location"]
        if (current["supply_mode"], loc["database"], loc["object_name"], loc["object_type"]) != (
                "REFERENCED", DB, TABLE, "TABLE"):
            raise ValueError("Existing resource differs from the reviewed source table")
        revision = current["revision"]
    else:
        revision = 1
        if write:
            revision = c1.register_resource(e, DataResource(RESOURCE, seed.SOURCE_ID,
                                              "Synthetic substitution qualification acceptance table",
                                              Relational(DB, TABLE, "TABLE", "REFERENCED")))
    resource = Resource(resource_id=RESOURCE, source_id=seed.SOURCE_ID, source_revision=source_revision,
                        revision=revision)
    mapping = candidate(Anchor(domain=MODEL.domain, model=MODEL.model, version=VERSION.version, digest=DIGEST),
                        resource)
    result = {"asset_id": ASSET, "mapping_id": MAPPING, "digest": candidate_digest(mapping)}
    if not write:
        return {**result, "published": False}
    approval = MySQLReviewEvidence(local_connect, Path("/var/lib/abc-470/substitution-qualification-approval.json"))
    assets = seed.AssetService(seed.a123_mysql.MySQLRepository(local_connect),
                               seed.ProfessionalSources(b1=b1, c1=c1, a5=None), **providers)
    verifier = seed.B1LifecycleAdapter(b1, reviewer_verifier=approval)
    life = seed.LifecycleService(seed.a6_mysql.MySQLRepository(local_connect), assets, verifier, **providers)
    a5 = seed.A5Service(seed.a5_mysql.MySQLRepository(local_connect), b1=b1, c1=c1,
                        structure=seed.StructureProofs(auth, {TABLE: resource}, DB),
                        publication_version=EffectiveVersions(assets, life, verifier).resolve, **providers)
    try:
        existing = a5.get(e, MAPPING)
    except seed.A5Error as exc:
        if exc.code != "NOT_FOUND":
            raise
        existing = a5.create(e, MAPPING, mapping)
    if existing.candidate != mapping or existing.revision != 1:
        raise ValueError("Unexpected existing A5 draft")
    formal = a5.get_formal_revision(e, MAPPING)
    if formal is None:
        if not publish:
            return {**result, "revision": 1, "published": False}
        formal = a5.publish(e, MAPPING, 1, expected_generation=0,
                            expected_candidate_digest=result["digest"], expected_asset_id=ASSET)
    if (formal.revision, formal.status) != (1, "PUBLISHED"):
        raise ValueError("Unexpected A5 publication")
    return {**result, "revision": 1, "published": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--register-draft", action="store_true")
    mode.add_argument("--publish-approved", action="store_true")
    args = parser.parse_args()
    print(json.dumps(prepare(args.register_draft or args.publish_approved, args.publish_approved)))
