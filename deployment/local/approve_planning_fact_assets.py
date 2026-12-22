"""Review and activate exactly the two approved local read-only fact packages."""

import argparse
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path

from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.weknora_preprod_host import MySQLReviewEvidence
from prepare_inbound_mapping_draft import DB, local_connect
from prepare_planning_fact_mappings import CANDIDATES
from scripts.seeds import c2_minimum as seed


def activate(kind, approved_digest):
    asset, digest, _ = CANDIDATES[kind]
    if os.geteuid() != 0 or digest != approved_digest:
        raise ValueError("Local operator and exact approved digest required")
    model = seed.Model(f"abc-val-{kind}", kind)
    version = seed.Version(model, "1.0.0")
    ref = ProfessionalRef(AssetKind.B1_MODEL, model.model, model.domain)
    key = ProfessionalVersion(ref, version.version)
    proof_path = Path(f"/var/lib/abc-470/{kind}-approval.json")

    class Reviewer(seed.SeedSecurity):
        ACTIONS = frozenset({"b1.read", "b1.review", "a123.read", "a6.read", "a6.activate"})

    auth = Reviewer(asset, DB, model_version=version)
    auth.scopes = {version.scope(), f"a1/asset/{asset}"}
    e = auth.operator
    providers = dict(identity_provider=auth, policy_provider=auth)

    def utc_connect():
        connection = local_connect()
        with connection.cursor() as cursor:
            cursor.execute("SET SESSION time_zone = '+00:00'")
        return connection

    b1 = seed.B1Service(seed.b1_mysql.MySQLRepository(utc_connect), **providers)
    assets = seed.AssetService(seed.a123_mysql.MySQLRepository(local_connect),
                               seed.ProfessionalSources(b1=b1, c1=None, a5=None), **providers)
    adapter = seed.B1LifecycleAdapter(b1, reviewer_verifier=MySQLReviewEvidence(utc_connect, proof_path))
    lifecycle = seed.LifecycleService(seed.a6_mysql.MySQLRepository(local_connect), assets, adapter, **providers)
    package = b1.read_package(e, version)
    if package["digest"] != digest or assets.get_asset(e, asset).snapshot.ref != ref:
        raise ValueError("Unexpected package or asset binding")
    event = lifecycle.get_lifecycle(e, asset)
    if event is None and not package["reviews"]:
        now = datetime.now(UTC)
        proof = {"domain": model.domain, "model": model.model, "version": version.version, "digest": digest,
                 "review_revision": 1, "reference": f"local.{kind}.operator-approval",
                 "operator": auth.context.user.subject, "application": auth.context.client.subject,
                 "actions": ["b1.review"], "revoked": False, "valid_from": now.isoformat(),
                 "expires_at": (now + timedelta(days=7)).isoformat()}
        with os.fdopen(os.open(proof_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as stream:
            json.dump(proof, stream)
        receipt = b1.record_review(e, version, "APPROVED")
        if receipt != {"revision": 1, "outcome": "APPROVED"}:
            raise RuntimeError("Unexpected review receipt; stop before activation")
    verified = adapter.read_approval(e, key)
    if verified != (digest, 1, f"local.{kind}.operator-approval"):
        raise ValueError("Approval readback mismatch")
    if event is None:
        event = lifecycle.activate(e, asset, key, expected_revision=0,
                                   reason="Approved local trial: exact read-only source fields only")
    if (event.status.value, event.version.key, event.version.digest, event.version.review_revision) != (
            "EFFECTIVE", key, digest, 1):
        raise ValueError("Unexpected active asset; refusing changes")
    return {"asset_id": asset, "status": event.status.value, "review_revision": 1,
            "activation_revision": event.revision, "consumer_grant_changed": False}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kind", choices=CANDIDATES)
    cli.add_argument("--approve-digest", required=True)
    args = cli.parse_args()
    print(json.dumps(activate(args.kind, args.approve_digest)))
