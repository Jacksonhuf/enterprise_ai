"""Import and register the exact synthetic substitution-qualification B1 draft."""

import argparse
import json

from rdflib import Graph

from cognitive_platform.domains.b_cognition.b1_model import Member, Model, Version
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility
from prepare_inbound_mapping_draft import DB, local_connect
from scripts.poc.abc_val.substitution_qualification_mapping import proposed_graph
from scripts.seeds import c2_minimum as seed


MODEL = Model("abc-val-qualification", "substitution-qualification")
VERSION = Version(MODEL, "1.0.0")
MEMBER = "substitution-qualification.ttl"
LABEL = "Acceptance substitution qualification facts"


def candidate_bytes():
    graph: Graph = proposed_graph()
    # N-Triples is deterministic Turtle; keep identical retries byte-for-byte.
    return "\n".join(sorted(graph.serialize(format="nt").splitlines())).encode() + b"\n", len(graph)


def review_status():
    with local_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT v.id,v.digest FROM b1_version v JOIN b1_model m ON m.model_key=v.model_key
                        WHERE m.domain_key=%s AND v.model_key=%s AND v.version_key=%s""",
                    (MODEL.domain, MODEL.model, VERSION.version))
        row = cur.fetchone()
        if not row:
            raise ValueError("Candidate B1 version not imported")
        cur.execute("""SELECT asset_id FROM a1_asset WHERE domain_key=%s AND object_id=%s
                        AND object_type='MODEL'""", (MODEL.domain, MODEL.model))
        assets = cur.fetchall()
        if len(assets) != 1:
            raise ValueError("Expected exactly one registered A1 candidate")
        asset = assets[0][0]
        cur.execute("SELECT revision,outcome FROM b1_review WHERE version_id=%s ORDER BY revision", (row[0],))
        reviews = cur.fetchall()
        cur.execute("""SELECT asset_status,version_digest,review_revision FROM a6_asset_lifecycle_event
                        WHERE asset_id=%s ORDER BY revision DESC LIMIT 1""", (asset,))
        event = cur.fetchone()
        cur.execute("SELECT COUNT(*) FROM c2_runtime_slot WHERE asset_id=%s", (asset,))
        slots = cur.fetchone()[0]
    return {"model": f"{MODEL.domain}/{MODEL.model}@{VERSION.version}", "asset_id": asset,
            "digest": row[1], "b1_reviews": reviews, "a6_event": event, "c2_slots": slots}


def import_draft(apply):
    content, axioms = candidate_bytes()
    result = {"model": f"{MODEL.domain}/{MODEL.model}@{VERSION.version}", "axiom_count": axioms,
              "applied": apply, "reviewed": False, "activated": False}
    if not apply:
        return result
    seed.connect = local_connect
    prepared = seed.prepared_inputs(seed.VERSION.model)
    base_asset, base_version = prepared[0], prepared[3]
    base = Version(seed.VERSION.model, base_version)
    ref = ProfessionalRef(AssetKind.B1_MODEL, MODEL.model, MODEL.domain)

    class DraftAuthority(seed.SeedSecurity):
        ACTIONS = frozenset({"b1.read", "b1.register", "b1.import", "a1.read", "a1.register", "a3.assign"})

        def eligible(self, evidence, subject):
            return evidence is self.operator and subject == seed.OWNER

    auth = DraftAuthority(base_asset, DB, model_version=base)
    auth.scopes.update({MODEL.scope(), VERSION.scope(), ref.scope()})
    b1 = seed.B1Service(seed.b1_mysql.MySQLRepository(local_connect),
                        identity_provider=auth, policy_provider=auth)
    if not b1.catalog(auth.operator, (MODEL,)):
        b1.register(auth.operator, MODEL, LABEL)
    stored = b1.import_package(auth.operator, VERSION, (Member(MEMBER, content),))
    package = b1.read_package(auth.operator, VERSION)
    if package["reviews"] or package["digest"] != stored["digest"] or package["members"][0][:2] != (MEMBER, content):
        raise ValueError("Existing candidate is not byte-identical to the reviewed package")
    assets = seed.AssetService(seed.a123_mysql.MySQLRepository(local_connect),
                               seed.ProfessionalSources(b1=b1, c1=None, a5=None), directory=auth,
                               identity_provider=auth, policy_provider=auth)
    if assets.find_by_professional_ref(auth.operator, ref) is not None:
        raise ValueError("Professional reference already registered")
    asset_id = assets.register_asset(auth.operator, ref, responsibility=Responsibility(seed.OWNER))
    if assets.find_by_professional_ref(auth.operator, ref) != asset_id:
        raise ValueError("Asset registration readback differs")
    result.update(asset_id=asset_id, digest=stored["digest"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--import-draft", action="store_true")
    group.add_argument("--review-status", action="store_true")
    args = parser.parse_args()
    print(json.dumps(review_status() if args.review_status else import_draft(args.import_draft)))
