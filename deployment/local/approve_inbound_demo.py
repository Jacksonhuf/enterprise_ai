"""Record explicit operator approval for the exact local inbound demo package."""

import argparse
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path

from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.weknora_preprod_host import MySQLReviewEvidence
from prepare_inbound_mapping_draft import DB, local_connect
from prepare_inbound_model_package import EXPECTED_ASSET, EXPECTED_DIGEST, MODEL, VERSION, review_status
from scripts.seeds import c2_minimum as seed


FILE = Path("/var/lib/abc-470/purchase-inbound-approval.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approve-digest", required=True)
    parser.add_argument("--repair-clock-review", action="store_true")
    args = parser.parse_args()
    if args.approve_digest != EXPECTED_DIGEST or os.geteuid() != 0:
        parser.error("Approval requires the local operator and exact digest")
    before = review_status()
    repair = args.repair_clock_review
    if before["a6_event"] or before["c2_slots"] or (
            (before["b1_reviews"] != [(1, "APPROVED")] or not FILE.is_file()) if repair
            else (before["b1_reviews"] or FILE.exists())):
        raise SystemExit("Approval state already exists; inspect it before any further write")

    class LocalAuthority(seed.SeedSecurity):
        ACTIONS = frozenset({"b1.read", "b1.review", "a123.read", "a6.read", "a6.activate"})

    authority = LocalAuthority(EXPECTED_ASSET, DB, model_version=VERSION)
    authority.scopes = {VERSION.scope(), MODEL.scope(), f"a1/asset/{EXPECTED_ASSET}"}
    e = authority.operator
    providers = dict(identity_provider=authority, policy_provider=authority)
    def utc_connect():
        connection = local_connect()
        with connection.cursor() as cur:
            cur.execute("SET SESSION time_zone = '+00:00'")
        return connection

    packages = seed.B1Service(seed.b1_mysql.MySQLRepository(utc_connect), **providers)
    ref = ProfessionalRef(AssetKind.B1_MODEL, MODEL.model, MODEL.domain)
    key = ProfessionalVersion(ref, VERSION.version)
    assets = seed.AssetService(seed.a123_mysql.MySQLRepository(local_connect),
                               seed.ProfessionalSources(b1=packages, c1=None, a5=None), **providers)
    if assets.get_asset(e, EXPECTED_ASSET).snapshot.ref != ref:
        raise ValueError("Unexpected asset binding")
    now = datetime.now(UTC)
    revision = 2 if repair else 1
    proof = {"domain": MODEL.domain, "model": MODEL.model, "version": VERSION.version,
             "digest": EXPECTED_DIGEST, "review_revision": revision,
             "reference": "local.mcp-inbound.20261222.operator-approval",
             "operator": authority.context.user.subject, "application": authority.context.client.subject,
             "actions": ["b1.review"], "valid_from": (now - timedelta(seconds=10)).isoformat(),
             "expires_at": (now + timedelta(days=7)).isoformat(), "revoked": False}
    path = FILE.with_suffix(".json.next") if repair else FILE
    if repair:
        prior = json.loads(FILE.read_bytes())
        if {k: prior[k] for k in ("digest", "operator", "application", "reference", "review_revision")} != {
                **{k: proof[k] for k in ("digest", "operator", "application", "reference")}, "review_revision": 1}:
            raise ValueError("Previous approval does not match the known clock failure")
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(proof, stream)
    receipt = packages.record_review(e, VERSION, "APPROVED")
    if receipt != {"revision": revision, "outcome": "APPROVED"}:
        raise RuntimeError("Unexpected B1 review receipt; stop before activation")
    if repair:
        path.replace(FILE)
    verifier = seed.B1LifecycleAdapter(packages, reviewer_verifier=MySQLReviewEvidence(local_connect, FILE))
    lifecycle = seed.LifecycleService(seed.a6_mysql.MySQLRepository(local_connect), assets, verifier, **providers)
    event = lifecycle.activate(e, EXPECTED_ASSET, key, expected_revision=0,
                               reason="Operator approved local demo PO inbound read-only facts")
    print(json.dumps({"asset_id": event.version.asset_id, "status": event.status.value,
                      "review_revision": event.version.review_revision, "activation_revision": event.revision}))


if __name__ == "__main__":
    main()
