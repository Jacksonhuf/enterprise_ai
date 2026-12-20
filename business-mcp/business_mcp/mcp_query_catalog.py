"""Project executable selectors from an operator-approved C2 binding, not ontology labels."""


def query_catalog(manifest, *, tenant, user, application, assets):
    scope = manifest["scope"]
    config = manifest["config"]
    asset = config["key"]["asset_id"]
    if (scope["tenant_id"] != tenant or f"{tenant}/{user}" not in scope["users"]
            or f"{tenant}/{application}" not in scope["applications"] or asset not in assets):
        return {}
    selectors = [{key: item[key] for key in ("object_item", "field_item", "operation", "subjects", "objects")
                  if key in item} for item in scope["queries"]]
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
