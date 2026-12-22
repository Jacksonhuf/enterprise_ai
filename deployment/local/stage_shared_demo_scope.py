"""Stage a broader local C2 app scope from the authoritative demo MySQL rows."""

import argparse
import copy
import json
import re
import subprocess
from pathlib import Path


TABLES = {
    "customer-order": ("customer_orders", "order_id"),
    "customer": ("customers", "customer_id"),
    "finished-item": ("finished_items", "item_id"),
    "inventory": ("inventory", "inventory_id"),
    "stock-quantity": ("inventory", "inventory_id"),
    "bom-line": ("replenishment_bom_lines", "bom_item_id"),
}
RELATION_TARGETS = {("customer-order", "orders"): "finished-item", ("customer-order", "customer_ref"): "customer",
                    ("finished-item", "finished-item.bom"): "bom-line", ("inventory", "inventory.quantity"): "stock-quantity"}


def iris(kind):
    table, key = TABLES[kind]
    rows = subprocess.check_output(["mysql", "-NB", "-D", "Ontology_Demo_Database", "-e",
                                    f"SELECT {key} FROM {table} ORDER BY BINARY {key}"], text=True).splitlines()
    if not 1 <= len(rows) <= 100 or len(rows) != len(set(rows)) or not all(re.fullmatch(r"[A-Za-z0-9_-]+", v) for v in rows):
        raise ValueError(f"Unusable demo keys: {kind}")
    return [f"urn:abc-val:{kind}/{value}" for value in rows]


def expand(manifest, policy, baseline_app, shared_app, read=iris):
    scope = manifest["scope"]
    tenant = scope["tenant_id"]
    base, app = f"{tenant}/{baseline_app}", f"{tenant}/{shared_app}"
    if base not in scope["applications"] or app in scope["applications"] or app in policy["principals"]:
        raise ValueError("Expected an existing baseline and a new distinct app")
    queries = copy.deepcopy(scope["queries"])
    keys = {kind: read(kind) for kind in TABLES}
    for query in queries:
        kind = query["object_item"]
        query["subjects"] = keys[kind]
        target = RELATION_TARGETS.get((kind, query.get("field_item")))
        if target is not None:
            query["objects"] = keys[target]
        elif query.get("objects"):
            raise ValueError("Unclassified relationship; review before publication")
    if not any(q["object_item"] == "customer-order" and q["operation"] == "LIST" and not q.get("field_item") for q in queries):
        queries.append({"object_item": "customer-order", "operation": "LIST", "subjects": keys["customer-order"]})
    if len(queries) > 32:
        raise ValueError("Shared queries exceed the host limit")
    scope["applications"].append(app)
    scope.setdefault("application_queries", {})[app] = queries
    policy["principals"][app] = copy.deepcopy(policy["principals"][base])
    return {kind: len(values) for kind, values in keys.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="New, operator-only staging directory")
    parser.add_argument("--baseline-app", required=True)
    parser.add_argument("--shared-app", required=True)
    args = parser.parse_args()
    if not all(re.fullmatch(r"app_[0-9a-f]{24}", a) for a in (args.baseline_app, args.shared_app)):
        parser.error("Use exact generated demo app IDs")
    manifest, policy = (json.loads((args.state / n).read_text(encoding="utf-8")) for n in ("manifest.json", "policy.json"))
    counts = expand(manifest, policy, args.baseline_app, args.shared_app)
    args.output.mkdir(mode=0o700, exist_ok=False)
    for name, data in (("manifest.json", manifest), ("policy.json", policy)):
        path = args.output / name
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        path.chmod(0o600)
    print("Staged only; live files unchanged", counts)


if __name__ == "__main__":
    main()
