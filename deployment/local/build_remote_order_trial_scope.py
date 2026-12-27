"""Build an isolated order-quantity manifest from an existing C2 boundary."""

import argparse
from copy import deepcopy
import json
from pathlib import Path

from cognitive_platform.preprod_c2 import PreprodC2Manifest, QueryScope, _unique_members


def build(raw, *, user, application, subject, audit_file):
    result = deepcopy(raw)
    scope = result["scope"]
    prefix = scope["tenant_id"] + "/"
    if (not user.startswith(prefix) or user not in scope["users"]
            or not application.startswith(prefix) or application not in scope["applications"]
            or subject not in scope["subject_iris"]):
        raise ValueError("Trial is outside the existing deployment identity or subject boundary")
    if not audit_file.is_absolute() or audit_file.resolve() == Path(raw["audit_file"]).resolve():
        raise ValueError("Trial requires its own absolute audit path")
    selector = {"object_item": "customer-order", "field_item": "customer-order.quantity",
                "operation": "LIST", "subjects": [subject]}
    QueryScope.load(selector)
    # This creates a new candidate selector, not proof that it was already granted.
    result["scope"] = {"tenant_id": scope["tenant_id"], "users": [user], "applications": [application],
                       "subject_iris": [subject], "queries": [], "application_queries": {application: [selector]}}
    result["audit_file"] = str(audit_file.resolve())
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--user", required=True)
    cli.add_argument("--application", required=True)
    cli.add_argument("--subject", required=True)
    cli.add_argument("--audit-file", type=Path, required=True)
    cli.add_argument("--acknowledge-candidate-selector", action="store_true", required=True)
    args = cli.parse_args()
    PreprodC2Manifest.load(args.manifest)
    raw = json.loads(args.manifest.read_text(encoding="utf-8"), object_pairs_hook=_unique_members)
    result = build(raw, user=args.user, application=args.application, subject=args.subject, audit_file=args.audit_file)
    # Exclusive create, private from the first byte; never replace a running manifest.
    import os
    with os.fdopen(os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    PreprodC2Manifest.load(args.output)
    print("Candidate manifest written; not deployed and not an authorization grant")


if __name__ == "__main__":
    main()
