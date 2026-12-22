"""Stage exact selectors for an already reviewed inbound-only C2 manifest.

Never changes the replenishment manifest or the live scope. This is not an
A5 publication or a C2 activation command.
"""

import argparse
import copy
import json
from pathlib import Path
import re
import subprocess


MAPPING = "abc-val-purchase-inbound"
FIELDS = ("inbound.po_id", "inbound.expected_arrival", "inbound.quantity")


def stage(manifest, application, source_keys):
    if (manifest.get("mapping_id") != MAPPING
            or manifest.get("config", {}).get("key", {}).get("mapping_id") != MAPPING):
        raise ValueError("An isolated inbound-only mapping is required")
    cfg = copy.deepcopy(manifest)
    if cfg.get("count_object_item") not in (None, "inbound"):
        raise ValueError("Inbound manifest has a conflicting count object selector")
    cfg["count_object_item"] = "inbound"
    scope = cfg["scope"]
    allowed_app = f"{scope['tenant_id']}/{application}"
    if (not re.fullmatch(r"app_[0-9a-f]{24}", application)
            or allowed_app not in scope["applications"] or not scope["users"]):
        raise ValueError("Use the previously reviewed application and user scope")
    existing = scope.get("application_queries", {}).get(allowed_app)
    if existing is not None:
        raise ValueError("Application already has a reviewed query scope")
    if (not 1 <= len(source_keys) <= 100 or len(set(source_keys)) != len(source_keys)
            or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,50}", k) for k in source_keys)):
        raise ValueError("Source identities are missing, ambiguous or invalid")
    subjects = [f"urn:abc-val:inbound/{key}" for key in sorted(source_keys)]
    if not set(subjects) <= set(scope.get("subject_iris", [])):
        raise ValueError("Source rows are not all included in the reviewed subject identities")
    scope.setdefault("application_queries", {})[allowed_app] = [
        {"object_item": "inbound", "operation": "COUNT", "subjects": subjects},
        *({"object_item": "inbound", "field_item": field, "operation": "LIST", "subjects": subjects}
          for field in FIELDS),
    ]
    return cfg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--application", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raw = json.loads(args.candidate.read_text(encoding="utf-8"))
    keys = subprocess.check_output([
        "mysql", "--protocol=socket", "-NB", "-D", "Ontology_Demo_Database", "-e",
        "SELECT inbound_id FROM mcp_purchase_inbound ORDER BY BINARY inbound_id",
    ], text=True).splitlines()
    result = stage(raw, args.application, keys)
    args.output.mkdir(mode=0o700, exist_ok=False)
    out = args.output / "manifest.json"
    out.touch(mode=0o600, exist_ok=False)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Staged {len(keys)} previously approved row identities and 4 selectors; no live changes")


if __name__ == "__main__":
    main()
