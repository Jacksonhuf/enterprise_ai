"""Prepare supplier and historical commitment A5 drafts without granting access."""

import argparse
import json

from cognitive_platform.domains.a_assets.a5_model import Anchor, Resource, candidate_digest
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.be11_professional import EffectiveVersions
from cognitive_platform.domains.c_resources.c1_model import DataResource, Relational
from cognitive_platform.weknora_preprod_host import MySQLReviewEvidence
from pathlib import Path
from prepare_inbound_mapping_draft import DB, local_connect
from scripts.poc.abc_val import commitment_history_mapping, supplier_performance_mapping
from scripts.seeds import c2_minimum as seed


CANDIDATES = {
    "supplier-performance": ("e6fef189117f4e9985d15d066d84b3db",
                            "99ee88069b37611df3113b660f3bbd3ee1fb0edf170e37df024f8a3e75c84fea",
                            ("abc-mcp-supplier-performance", "suppliers", "TABLE")),
    "commitment-history": ("2b783c735856419d98b9efbc2190c2c2",
                           "d85c2be4ca42df972c79ef695a65399081219142c6b35626fe827aa88c94bcb9",
                           ("abc-mcp-atp-commitment-history", "mcp_atp_commitment_history", "VIEW")),
}


def prepare(kind, write=False, publish=False):
    seed.connect = local_connect
    asset, digest, source_spec = CANDIDATES[kind]
    model = seed.Model(f"abc-val-{kind}", kind)
    version = seed.Version(model, "1.0.0")
    mapping_id = f"abc-val-{kind}"
    specs = [source_spec]
    if kind == "commitment-history":
        specs.append(("abc-customer-orders", "customer_orders", "TABLE"))

    class DraftAuthority(seed.SeedSecurity):
        ACTIONS = frozenset({"a5.read", "a5.create", "b1.read", "c1.read", "c1.register"}) | (
            {"a5.publish", "a1.read", "a123.read", "a6.read"} if publish else set())

    auth = DraftAuthority(asset, DB, model_version=version)
    auth.scopes = {version.scope(), f"a5/mapping/{mapping_id}", f"c1/source/{seed.SOURCE_ID}",
                   *(f"c1/resource/{rid}" for rid, _, _ in specs)}
    auth.scopes.update((f"a1/asset/{asset}", ProfessionalRef(AssetKind.B1_MODEL, model.model, model.domain).scope()))
    e = auth.operator
    providers = dict(identity_provider=auth, policy_provider=auth)
    b1 = seed.B1Service(seed.b1_mysql.MySQLRepository(local_connect), **providers)
    package = b1.read_package(e, version)
    if package["digest"] != digest or (not publish and package["reviews"]):
        raise ValueError("Unexpected B1 package state")
    c1 = seed.C1Service(seed.c1_mysql.MySQLRepository(local_connect), **providers)
    source_revision = c1.get_source(e, seed.SOURCE_ID)["revision"]
    resources = {}
    for rid, name, kind_in_db in specs:
        if kind_in_db == "VIEW":
            with local_connect() as conn, conn.cursor() as cur:
                cur.execute("SELECT SECURITY_TYPE FROM information_schema.views WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s",
                            (DB, name))
                if cur.fetchone() != ("INVOKER",):
                    raise ValueError("Expected reviewed SQL SECURITY INVOKER history view")
        rows = c1.list_resources(e, (rid,), source_ids=(seed.SOURCE_ID,))
        if rows:
            current = c1.get_resource(e, rid, source_ids=(seed.SOURCE_ID,))
            location = current["location"]
            if (current["supply_mode"], location["database"], location["object_name"], location["object_type"]) != (
                    "REFERENCED", DB, name, kind_in_db):
                raise ValueError("Registered C1 resource differs from the candidate")
            revision = current["revision"]
        else:
            if rid == "abc-customer-orders":
                raise ValueError("Existing orders metadata is missing; refusing to replace it")
            revision = 1
            if write:
                revision = c1.register_resource(e, DataResource(rid, seed.SOURCE_ID, name,
                                                Relational(DB, name, kind_in_db, "REFERENCED")))
        resources[name] = Resource(resource_id=rid, source_id=seed.SOURCE_ID, revision=revision,
                                   source_revision=source_revision)
    anchor = Anchor(domain=model.domain, model=model.model, version=version.version, digest=digest)
    mapping = (supplier_performance_mapping.candidate(anchor, resources["suppliers"]) if kind == "supplier-performance"
               else commitment_history_mapping.candidate(anchor, resources["mcp_atp_commitment_history"], resources["customer_orders"]))
    result = {"asset_id": asset, "mapping_id": mapping_id, "digest": candidate_digest(mapping), "published": False}
    if write:
        approval = MySQLReviewEvidence(local_connect, Path(f"/var/lib/abc-470/{kind}-approval.json"))
        assets = seed.AssetService(seed.a123_mysql.MySQLRepository(local_connect),
                                   seed.ProfessionalSources(b1=b1, c1=c1, a5=None), **providers)
        verifier = seed.B1LifecycleAdapter(b1, reviewer_verifier=approval)
        life = seed.LifecycleService(seed.a6_mysql.MySQLRepository(local_connect), assets, verifier, **providers)
        a5 = seed.A5Service(seed.a5_mysql.MySQLRepository(local_connect), b1=b1, c1=c1,
                            structure=seed.StructureProofs(auth, resources, DB),
                            publication_version=EffectiveVersions(assets, life, verifier).resolve, **providers)
        try:
            existing = a5.get(e, mapping_id)
        except seed.A5Error as exc:
            if exc.code != "NOT_FOUND" or publish:
                raise
            existing = a5.create(e, mapping_id, mapping)
        formal = a5.get_formal_revision(e, mapping_id)
        if existing.candidate != mapping or existing.revision != 1 or (formal is not None and not publish):
            raise ValueError("Unexpected A5 state; refusing to revise or publish")
        if publish:
            if formal is None:
                formal = a5.publish(e, mapping_id, 1, expected_generation=0,
                                    expected_candidate_digest=result["digest"], expected_asset_id=asset)
            if (formal.revision, formal.status) != (1, "PUBLISHED"):
                raise ValueError("Unexpected A5 publication")
            result["published"] = True
        result["revision"] = existing.revision
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kind", choices=tuple(CANDIDATES))
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--register-draft", action="store_true")
    mode.add_argument("--publish-approved", action="store_true")
    args = cli.parse_args()
    print(json.dumps(prepare(args.kind, args.register_draft or args.publish_approved, args.publish_approved)))
