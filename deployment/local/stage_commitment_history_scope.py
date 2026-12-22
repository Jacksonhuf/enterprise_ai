"""Build exact C2 selectors for a pre-approved history mapping and order refs."""

from copy import deepcopy
import re


MAPPING = "abc-val-commitment-history"
FIELDS = ("commitment_version", "commitment_committed_date", "confidence_score", "commitment_type", "cost_impact")


def stage(manifest, application, approved_pairs):
    if manifest.get("mapping_id") != MAPPING or manifest.get("config", {}).get("key", {}).get("mapping_id") != MAPPING:
        raise ValueError("Expected a separate history mapping")
    cfg = deepcopy(manifest)
    scope = cfg["scope"]
    app = f"{scope['tenant_id']}/{application}"
    if (not isinstance(application, str) or not re.fullmatch(r"app_[a-f0-9]{24}", application)
            or app not in scope["applications"] or not scope["users"]):
        raise ValueError("Expected reviewed history caller scope")
    scopes = scope.setdefault("application_queries", {})
    if app in scopes or cfg.get("count_object_item") not in (None, "atp-commitment"):
        raise ValueError("Existing scope or count selector must not be replaced")
    if (not isinstance(approved_pairs, (tuple, list)) or not 1 <= len(approved_pairs) <= 100
            or any(not isinstance(pair, (list, tuple)) or len(pair) != 2
                   or any(not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,50}", key) for key in pair)
                   for pair in approved_pairs)
            or len({cid for cid, _ in approved_pairs}) != len(approved_pairs)):
        raise ValueError("Expected distinct, explicitly approved history facts")
    subjects = sorted(f"urn:abc-val:atp-commitment/{cid}" for cid, _ in approved_pairs)
    orders = sorted({f"urn:abc-val:customer-order/{oid}" for _, oid in approved_pairs})
    if not set(subjects) <= set(scope["subject_iris"]) or not set(orders) <= set(scope.get("reviewed_order_iris", [])):
        raise ValueError("History and linked order identities must each be reviewed")
    cfg["count_object_item"] = "atp-commitment"
    scopes[app] = [
        {"object_item": "atp-commitment", "operation": "COUNT", "subjects": subjects},
        *({"object_item": "atp-commitment", "operation": "LIST", "field_item": f"atp-commitment.{field}",
           "subjects": subjects} for field in FIELDS),
        {"object_item": "atp-commitment", "operation": "LIST", "field_item": "atp-commitment.order",
         "subjects": subjects, "objects": orders},
    ]
    return cfg
