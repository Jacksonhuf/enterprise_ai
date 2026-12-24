"""Record operator approval for the exact synthetic qualification B1 package."""

import argparse
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path

from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.weknora_preprod_host import MySQLReviewEvidence
from prepare_inbound_mapping_draft import DB, local_connect
from prepare_qualification_model_package import MODEL, VERSION, review_status
from scripts.seeds import c2_minimum as seed


FILE = Path("/var/lib/abc-470/substitution-qualification-approval.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approve-digest", required=True)
    args = parser.parse_args()
    before = review_status()
    if (args.approve_digest != before["digest"] or os.geteuid() != 0
            or before["b1_reviews"] or before["a6_event"] or before["c2_slots"] or FILE.exists()):
        raise SystemExit("Exact unreviewed candidate, local operator and fresh state required")
    asset = before["asset_id"]

    class Reviewer(seed.SeedSecurity):
        ACTIONS = frozenset({"b1.read", "b1.review", "a123.read", "a6.read", "a6.activate"})

    auth = Reviewer(asset, DB, model_version=VERSION)
    auth.scopes = {VERSION.scope(), MODEL.scope(), f"a1/asset/{asset}"}
    e = auth.operator
    providers = dict(identity_provider=auth, policy_provider=auth)

    def utc_connect():
        connection = local_connect()
        with connection.cursor() as cur:
            cur.execute("SET SESSION time_zone = '+00:00'")
        return connection

    b1 = seed.B1Service(seed.b1_mysql.MySQLRepository(utc_connect), **providers)
    ref = ProfessionalRef(AssetKind.B1_MODEL, MODEL.model, MODEL.domain)
    key = ProfessionalVersion(ref, VERSION.version)
    assets = seed.AssetService(seed.a123_mysql.MySQLRepository(local_connect),
                               seed.ProfessionalSources(b1=b1, c1=None, a5=None), **providers)
    if assets.get_asset(e, asset).snapshot.ref != ref:
        raise ValueError("Unexpected candidate asset binding")
    now = datetime.now(UTC)
    proof = {"domain": MODEL.domain, "model": MODEL.model, "version": VERSION.version,
             "digest": before["digest"], "review_revision": 1,
             "reference": "local.synthetic-q13.operator-approval",
             "operator": auth.context.user.subject, "application": auth.context.client.subject,
             "actions": ["b1.review"], "valid_from": (now - timedelta(seconds=10)).isoformat(),
             "expires_at": (now + timedelta(days=7)).isoformat(), "revoked": False}
    with os.fdopen(os.open(FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as stream:
        json.dump(proof, stream)
    receipt = b1.record_review(e, VERSION, "APPROVED")
    if receipt != {"revision": 1, "outcome": "APPROVED"}:
        raise RuntimeError("Unexpected review receipt; stop before activation")
    verifier = seed.B1LifecycleAdapter(b1, reviewer_verifier=MySQLReviewEvidence(utc_connect, FILE))
    lifecycle = seed.LifecycleService(seed.a6_mysql.MySQLRepository(local_connect), assets, verifier, **providers)
    event = lifecycle.activate(e, asset, key, expected_revision=0,
                               reason="Operator approved synthetic-only substitution qualification facts")
    print(json.dumps({"asset_id": event.version.asset_id, "status": event.status.value,
                      "review_revision": event.version.review_revision, "activation_revision": event.revision}))


if __name__ == "__main__":
    main()
