"""Explicit #479 native B1 bootstrap; never installs schemas or changes routing.

Only the isolated P2 database is accepted. An actual user access token is
required, and normal G1/A1/B1/A6 services decide each operation. No reviews
are created here: activation still requires verified independent review evidence.
Run with the isolated host's explicit environment, not the live service env.
"""
import argparse
from base64 import b64encode
from getpass import getpass
import json
from pathlib import Path
import sys

from .authoring_rest import AuthoringRequest, ModelImport, import_model
from .domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility, SubjectRef
from .domains.a_assets.a6_model import ProfessionalVersion
from .domains.b_cognition.b1_model import Limits, Member, Model, Version, package
from .shared.errors import AuthorizationDenied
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


def execute(providers, evidence, operation, *, member=None, asset_id=None, reason=None):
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
    if operation == "activate":
        if not asset_id or not reason:
            raise ValueError("Exact asset and reason required")
        if providers.assets.find_by_professional_ref(evidence, REF) != asset_id:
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
    parser.add_argument("operation", choices=("import", "register", "activate"))
    parser.add_argument("--member", type=Path)
    parser.add_argument("--asset-id")
    parser.add_argument("--reason")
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
                          asset_id=args.asset_id, reason=args.reason)
    except Exception as error:
        # Do not print DB connection exceptions, inputs or opaque evidence.
        code = getattr(error, "code", type(error).__name__)
        raise SystemExit("P2 operation stopped: " + str(code)) from None
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == "__main__":
    main()
