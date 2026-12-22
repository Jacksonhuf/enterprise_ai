"""Project executable selectors from an operator-approved C2 binding, not ontology labels."""


def aggregate_query_catalog(manifests, *, tenant, user, application, assets):
    """Each manifest must independently pass the same grant and release checks."""
    if not isinstance(manifests, list) or not 1 <= len(manifests) <= 8:
        raise ValueError("Expected 1–8 reviewed query manifests")
    result = {}
    seen = set()
    for manifest in manifests:
        asset = manifest["config"]["key"]["asset_id"]
        if asset in seen:
            raise ValueError("Duplicate query manifest asset")
        seen.add(asset)
        result.update(query_catalog(manifest, tenant=tenant, user=user, application=application, assets=assets))
    return result


def query_catalog(manifest, *, tenant, user, application, assets):
    scope = manifest["scope"]
    config = manifest["config"]
    asset = config["key"]["asset_id"]
    if (scope["tenant_id"] != tenant or f"{tenant}/{user}" not in scope["users"]
            or f"{tenant}/{application}" not in scope["applications"] or asset not in assets):
        return {}
    scoped = scope.get("application_queries", {}).get(f"{tenant}/{application}", scope.get("queries", []))
    selectors = [{key: item[key] for key in ("object_item", "field_item", "operation", "subjects", "objects")
                  if key in item} for item in scoped]
    return {asset: {"config": config, "selectors": selectors}}


def active_query_catalog(context, catalog):
    ref = (context.get("execution") or {}).get("references", {}).get("config_ref")
    if not isinstance(ref, dict):
        return None
    key = ref.get("key", ref)
    if not isinstance(key, dict):
        return None
    active = {"key": {k: key.get(k) for k in ("asset_id", "mapping_id")},
              "revision": ref.get("revision"), "digest": ref.get("digest")}
    selected = catalog.get(key.get("asset_id"))
    return selected if selected and selected["config"] == active else None
