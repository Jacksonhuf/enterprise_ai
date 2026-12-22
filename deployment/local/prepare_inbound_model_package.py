"""Stage an independent inbound B1 package, never review or activate it."""

import argparse
import json

from rdflib import Graph

from cognitive_platform.domains.b_cognition.b1_model import Member, Model, Version
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility
from prepare_inbound_mapping_draft import DB, local_connect
from scripts.poc.abc_val.inbound_model_package import inbound_model_graph
from scripts.seeds import c2_minimum as seed


MODEL = Model("abc-val-inbound", "purchase-inbound")
VERSION = Version(MODEL, "1.0.0")
MEMBER = "purchase-inbound.ttl"
LABEL = "Purchase-backed inbound facts"
EXPECTED_DIGEST = "b60f78715e789fda2cf30ba423272f12a7ffab88258aab55bf21889b61767ef5"
EXPECTED_ASSET = "c9f09c8bd98341afbc1502a12a07d480"


def review_status():
    """Bind operator handoff to an exact candidate and inspect it without edits."""
    with local_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT v.id, v.digest FROM b1_version v JOIN b1_model m ON m.model_key=v.model_key
                           WHERE m.domain_key=%s AND v.model_key=%s AND v.version_key=%s""",
                    (MODEL.domain, MODEL.model, VERSION.version))
        row = cur.fetchone()
        if row is None or row[1] != EXPECTED_DIGEST:
            raise ValueError("The exact candidate package is unavailable")
        cur.execute("""SELECT asset_id FROM a1_asset WHERE domain_key=%s AND object_id=%s
                           AND object_type='MODEL'""", (MODEL.domain, MODEL.model))
        if cur.fetchall() != [(EXPECTED_ASSET,)]:
            raise ValueError("The exact candidate asset is unavailable")
        cur.execute("SELECT revision,outcome FROM b1_review WHERE version_id=%s ORDER BY revision", (row[0],))
        reviews = cur.fetchall()
        cur.execute("""SELECT asset_status,version_digest,review_revision FROM a6_asset_lifecycle_event
                           WHERE asset_id=%s ORDER BY revision DESC LIMIT 1""", (EXPECTED_ASSET,))
        effective = cur.fetchone()
        cur.execute("SELECT COUNT(*) FROM c2_runtime_slot WHERE asset_id=%s", (EXPECTED_ASSET,))
        count = cur.fetchone()[0]
    return {"model": f"{MODEL.domain}/{MODEL.model}@{VERSION.version}", "asset_id": EXPECTED_ASSET,
            "digest": EXPECTED_DIGEST, "b1_reviews": reviews, "a6_event": effective, "c2_slots": count}


def prepare(*, apply, register=False):
    if register and not apply:
        raise ValueError("Asset registration must read back the imported candidate")
    seed.connect = local_connect
    original = seed.REPLENISHMENT_MODEL
    asset, _, _, version, digest, _, _ = seed.prepared_inputs(original)
    original_version = Version(original, version)

    class DraftAuthority(seed.SeedSecurity):
        ACTIONS = frozenset({"b1.read", "b1.register", "b1.import", "a1.read", "a1.register", "a3.assign"})

        def eligible(self, evidence, subject):
            return evidence is self.operator and subject == seed.OWNER

    acl = DraftAuthority(asset, DB, model_version=original_version)
    ref = ProfessionalRef(AssetKind.B1_MODEL, MODEL.model, MODEL.domain)
    acl.scopes.update({MODEL.scope(), VERSION.scope(), ref.scope()})
    b1 = seed.B1Service(seed.b1_mysql.MySQLRepository(local_connect), identity_provider=acl, policy_provider=acl)
    source = b1.read_package(acl.operator, original_version)
    if source["digest"] != digest:
        raise ValueError("Effective source package has changed")
    graph = Graph()
    for name, content, _ in source["members"]:
        if name.lower().endswith(".ttl"):
            graph.parse(data=content, format="turtle")
    selected = inbound_model_graph(graph)
    # N-Triples is a subset of Turtle. Sorting keeps retries byte-identical.
    raw = ("\n".join(sorted(selected.serialize(format="nt").splitlines())) + "\n").encode()
    result = {"applied": apply, "model": MODEL.model, "version": VERSION.version,
              "axiom_count": len(selected), "reviewed": False, "activated": False}
    if not apply:
        return result
    if not b1.catalog(acl.operator, (MODEL,)):
        b1.register(acl.operator, MODEL, LABEL)
    b1.import_package(acl.operator, VERSION, (Member(MEMBER, raw),))
    stored = b1.read_package(acl.operator, VERSION)
    if stored["reviews"] or len(stored["members"]) != 1 or stored["members"][0][:2] != (MEMBER, raw):
        raise ValueError("Existing model is not the unreviewed package")
    if stored["digest"] != EXPECTED_DIGEST:
        raise ValueError("Unreviewed package digest differs from the recorded candidate")
    result["digest"] = stored["digest"]
    if register:
        assets = seed.AssetService(seed.a123_mysql.MySQLRepository(local_connect),
                                   seed.ProfessionalSources(b1=b1, c1=None, a5=None), directory=acl,
                                   identity_provider=acl, policy_provider=acl)
        result["asset_id"] = assets.register_asset(acl.operator, ref, responsibility=Responsibility(seed.OWNER))
        if assets.find_by_professional_ref(acl.operator, ref) != result["asset_id"]:
            raise RuntimeError("Asset registration readback differs")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--import-draft", action="store_true")
    mode.add_argument("--register-asset", action="store_true", help="Register the candidate in A1 without activating it")
    mode.add_argument("--review-status", action="store_true", help="Read exact candidate review and activation status")
    args = cli.parse_args()
    print(json.dumps(review_status() if args.review_status else
                     prepare(apply=args.import_draft or args.register_asset, register=args.register_asset)))
