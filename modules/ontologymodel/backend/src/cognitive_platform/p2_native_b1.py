"""Explicit #479 native B1 bootstrap; never installs schemas or changes routing.

Only the isolated P2 database is accepted. An actual user access token is
required, and normal G1/A1/B1/A6 services decide each operation. No reviews
are auto-created: a named reviewer must explicitly execute the review with a valid authority record.
Run with the isolated host's explicit environment, not the live service env.
"""
import argparse
from base64 import b64encode
from getpass import getpass
from datetime import UTC, datetime
import re
import json
from pathlib import Path
import sys

from .authoring_rest import AuthoringRequest, ModelImport, import_model
from .domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility, SubjectRef
from .domains.a_assets.a6_model import ProfessionalVersion
from .domains.b_cognition.b1_model import Limits, Member, Model, Version, package
from .shared.errors import AuthorizationDenied
from .shared.security_context import CallMode
from .trusted_host import TrustedHostSettings
from .weknora_preprod_host import (
    WeKnoraAuthority, WeKnoraPreprodConfig, _connect, _readiness, build_bindings,
)

MODEL = Model("supply-chain", "supply-chain")
VERSION = Version(MODEL, "1.3.0")
REF = ProfessionalRef(AssetKind.B1_MODEL, MODEL.model, MODEL.domain)
MEMBER = "B1_supply_chain_ontology_v1.3.0.ttl"
DIGEST = "0de51b2b82e1882ee44ef6cf4954d559ce7facea4f7f96803529f3006c99624d"
DATABASE = "cognitive_platform_metadata"


def _verified_package(providers, evidence):
    if providers.models.verify_package(evidence, VERSION) != DIGEST:
        raise ValueError("P2 model digest differs")
    result = providers.models.read_package(evidence, VERSION)
    if result["digest"] != DIGEST:
        raise ValueError("P2 model digest differs")
    return result


def _review_authority(path, evidence):
    """Check the existing operator authorization record; never write or mint it."""
    try:
        approval = json.loads(path.read_text(encoding="utf-8"))
        now = datetime.now(UTC)
        if (evidence.context.mode is not CallMode.DIRECT or evidence.context.client is not None
                or approval.get("identity_mode") != "direct" or "application" in approval
                or approval["operator"] != evidence.context.user.subject
                or approval["domain"] != MODEL.domain or approval["model"] != MODEL.model
                or approval["version"] != VERSION.version or approval["digest"] != DIGEST
                or type(approval["review_revision"]) is not int or approval["review_revision"] != 1
                or approval["revoked"] is not False or approval["actions"] != ["b1.review"]
                or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", approval["reference"])
                or not datetime.fromisoformat(approval["valid_from"]) <= now < datetime.fromisoformat(approval["expires_at"])):
            raise ValueError
    except (AttributeError, KeyError, OSError, TypeError, ValueError):
        raise AuthorizationDenied() from None


def execute(providers, evidence, operation, *, member=None, asset_id=None, reason=None,
            approval_path=None, approve_digest=None):
    """Use the existing public domain operations, with the immutable P2 selector."""
    if operation == "import":
        if member is None or member.name != MEMBER or member.stat().st_size > Limits().member_bytes:
            raise ValueError("Exact P2 member required")
        raw = member.read_bytes()
        if package((Member(MEMBER, raw),), Limits())[1] != DIGEST:
            raise ValueError("P2 input digest differs")
        data = ModelImport(domain=MODEL.domain, model=MODEL.model, version=VERSION.version,
                           name="供应链业务语义模型", members=[{"name": MEMBER,
                           "content_base64": b64encode(raw).decode("ascii")}])
        receipt = import_model(AuthoringRequest(providers.assets, providers.models, evidence), data)
        _verified_package(providers, evidence)
        return receipt
    _verified_package(providers, evidence)
    if operation == "register":
        owner = SubjectRef("USER", evidence.context.user.subject)
        result = providers.assets.register_asset(evidence, REF, responsibility=Responsibility(owner))
        if providers.assets.find_by_professional_ref(evidence, REF) != result:
            raise ValueError("P2 registration readback differs")
        return {"asset_id": result, "package_digest": DIGEST, "status": "REGISTERED"}
    if operation == "review":
        if approve_digest != DIGEST or approval_path is None:
            raise AuthorizationDenied()
        _review_authority(approval_path, evidence)
        result = providers.models.record_review(evidence, VERSION, "APPROVED",
                                               expected_revision=0, expected_digest=DIGEST)
        return {"review_revision": result["revision"], "outcome": result["outcome"],
                "package_digest": DIGEST}
    if operation == "activate":
        if not asset_id or not reason:
            raise ValueError("Exact asset and reason required")
        asset = providers.assets.get_asset(evidence, asset_id)
        if asset.asset_id != asset_id or asset.snapshot.ref != REF:
            raise AuthorizationDenied()
        # Initial publication only. Subsequent changes use the workbench.
        event = providers.activate_version(
            evidence, asset_id, ProfessionalVersion(REF, VERSION.version),
            expected_revision=0, expected_digest=DIGEST, reason=reason,
        )
        return {"asset_id": event.version.asset_id, "revision": event.revision,
                "status": event.status.value, "package_digest": event.version.digest,
                "review_revision": event.version.review_revision}
    raise ValueError("Unknown operation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("import", "register", "review", "activate"))
    parser.add_argument("--member", type=Path)
    parser.add_argument("--asset-id")
    parser.add_argument("--reason")
    parser.add_argument("--approve-digest", help="Reviewer must explicitly confirm the exact P2 digest")
    args = parser.parse_args()
    settings = TrustedHostSettings.from_env()
    if (settings.environment != "preprod" or settings.mysql_database != DATABASE
            or settings.adapter != "cognitive_platform.weknora_preprod_host:build_bindings"):
        raise SystemExit("P2 isolated preprod configuration required")
    config = WeKnoraPreprodConfig.from_environment(settings)
    if config.mysql_database != DATABASE:
        raise SystemExit("P2 isolated database required")
    # All schema/evidence checks still run, without the existing-asset
    # requirement which would make the very first A1 registration impossible.
    _readiness(config, lambda: _connect(config), require_assets=False)
    authority = WeKnoraAuthority(config)
    token = getpass("WeKnora access token: ") if sys.stdin.isatty() else sys.stdin.readline(8194).strip()
    try:
        evidence = authority.verify_bearer(token)
    except AuthorizationDenied:
        raise SystemExit("Authentication denied") from None
    del token
    bindings = build_bindings(settings)
    try:
        receipt = execute(bindings.providers, evidence, args.operation, member=args.member,
                          asset_id=args.asset_id, reason=args.reason,
                          approval_path=config.approval_file, approve_digest=args.approve_digest)
    except Exception as error:
        # Do not print DB connection exceptions, inputs or opaque evidence.
        code = getattr(error, "code", type(error).__name__)
        raise SystemExit("P2 operation stopped: " + str(code)) from None
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == "__main__":
    main()
