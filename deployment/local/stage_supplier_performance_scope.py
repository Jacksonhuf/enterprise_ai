"""Prepare isolated supplier C2 selectors from independently approved identities."""

from copy import deepcopy
import re


MAPPING = "abc-val-supplier-performance"
KEY = re.compile(r"[A-Za-z0-9_-]{1,50}\Z")


def stage(manifest, application, approved_keys):
    if manifest.get("mapping_id") != MAPPING or manifest.get("config", {}).get("key", {}).get("mapping_id") != MAPPING:
        raise ValueError("Expected the isolated supplier mapping")
    result = deepcopy(manifest)
    scope = result["scope"]
    app = f"{scope['tenant_id']}/{application}"
    if (not isinstance(application, str) or not re.fullmatch(r"app_[a-f0-9]{24}", application)
            or app not in scope["applications"] or not scope["users"]):
        raise ValueError("Expected the reviewed caller scope")
    scoped = scope.setdefault("application_queries", {})
    if app in scoped:
        raise ValueError("Refusing to replace an existing query scope")
    if (not isinstance(approved_keys, (list, tuple)) or not 1 <= len(approved_keys) <= 100
            or any(not isinstance(k, str) or not KEY.fullmatch(k) for k in approved_keys)
            or len(set(approved_keys)) != len(approved_keys)):
        raise ValueError("Expected distinct, explicitly approved supplier keys")
    suppliers = [f"urn:abc-val:supplier/{k}" for k in sorted(approved_keys)]
    performance = [f"urn:abc-val:supplier-delivery-kpi/{k}" for k in sorted(approved_keys)]
    if not set(suppliers + performance) <= set(scope["subject_iris"]):
        raise ValueError("Suppliers and corresponding KPI records must both be approved")
    if result.get("count_object_item") not in (None, "supplier"):
        raise ValueError("Conflicting supplier count selector")
    result["count_object_item"] = "supplier"
    scoped[app] = [
        {"object_item": "supplier", "operation": "COUNT", "subjects": suppliers},
        {"object_item": "supplier", "operation": "LIST", "field_item": "supplier.name", "subjects": suppliers},
        {"object_item": "supplier", "operation": "LIST", "field_item": "supplier.delivery_performance",
         "subjects": suppliers, "objects": performance},
        {"object_item": "supplier-delivery-kpi", "operation": "LIST",
         "field_item": "supplier-delivery-kpi.on_time_rate", "subjects": performance},
    ]
    return result
