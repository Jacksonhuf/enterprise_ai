"""Publish display metadata only for the reviewed identities in this local deployment."""
import argparse
from dataclasses import replace
import json

from cognitive_platform.domains.a_assets.a4_model import DiscoverQuery, View

from .local_v2_assets import WorkbenchHost, ac, init, DOMAIN, KEY, DIGEST
from .validation.checks import require

TAG = "supply-chain-p2"
INDEX = init.MODULE / "docs/07-optimization/workbench-v0.14/supply-chain-P2-catalog.json"


def display(row, forms):
    if row["kind"] == "MODEL":
        return "供应链演示业务语义模型。覆盖库存、履约、生产、采购、产品结构和供应关系。"
    form = forms[row["code"]]
    if "form" in form:
        form = form["form"]
    if "content" in form:
        return form["content"]["definition"]
    return form["definition"]


def catalog(write):
    host = WorkbenchHost(write)
    host.model()
    index = json.loads(INDEX.read_bytes())
    require(ac.fingerprint(json.dumps(index, sort_keys=True)) == "77cba80ead86917371300eeee96c954ceb6affb2bf1966f779c6569dc2338a1a",
            "Review local deployment inventory")
    e = host.evidence
    assets = ac.AssetService(ac.a123_mysql.MySQLRepository(lambda: host.connect("a123")),
                             ac.ProfessionalSources(b1=host.b1, c1=None, a5=None),
                             business_domains=(DOMAIN,), tags=(TAG,), identity_provider=host, policy_provider=host)
    forms = {}
    for name in ("workbench", "metrics", "rules"):
        forms.update(init.load("package_v2/knowledge/" + name + ".json"))
    host.ids = {row["asset_id"] for row in index}
    require(len(host.ids) == 32 and ac.ASSET in host.ids, "Missing assets")
    scopes = tuple("a1/asset/" + uid for uid in host.ids)
    host.allow("a4.discover.governance", "a4.catalog", "a4/catalog/governance", *scopes)
    updates = {}
    for row in index:
        uid = row["asset_id"]
        asset = assets.get_asset(e, uid)
        state = host.lifecycle.get_lifecycle(e, uid)
        require(state.status == ac.LifecycleStatus.EFFECTIVE and state.version.key.ref == asset.snapshot.ref
                and state.version.key.version == row["version"] and asset.snapshot.ref.kind.value[1] == row["kind"]
                and (state.version.key == KEY and state.version.digest == DIGEST if uid == ac.ASSET
                     else asset.snapshot.title == row["name"]), "Different release")
        meta = asset.metadata
        expected = replace(meta, name=row["name"], description=display(row, forms),
                           business_domains=(DOMAIN,), tags=(TAG,))
        if meta != expected:
            require(asset.metadata_revision == 1 and meta.name == asset.snapshot.title and not meta.tags
                    and not meta.description and meta.business_domains == ((DOMAIN,) if uid == ac.ASSET else ()),
                    "Preserve user metadata")
            updates[uid] = expected
    print("Verified release", len(index), "A2 pending", len(updates), flush=True)
    if updates and write:
        host.allow("a2.update", "a123.asset", *scopes)
        original = ac.grants(host.roles, "a123")
        target = "cognitive_platform_metadata.a2_asset_metadata"
        principal = "'t04r1_a123'@'127.0.0.1'"
        require(not any("UPDATE" in g and target in g for g in original), "Review current grant")
        ac.check_serial(host.instance)
        try:
            ac.admin(f"GRANT UPDATE(metadata_json,revision) ON {target} TO {principal}", "Temporary A2 update")
            for uid, metadata in updates.items():
                assets.update_metadata(e, uid, metadata, expected_revision=1)
        finally:
            ac.admin(f"REVOKE UPDATE(metadata_json,revision) ON {target} FROM {principal}", "Restore A2")
            require(ac.grants(host.roles, "a123") == original, "Review A2 grant cleanup")
    records = assets.list_assets(e, sorted(host.ids), business_domain=DOMAIN, tag=TAG)
    require(len(records) == 32 and all(a.metadata.description and a.metadata_revision == 2 for a in records),
            "Incomplete A2 catalog")
    provider = host.providers()
    found, after = [], None
    while True:
        query = DiscoverQuery(view=View.GOVERNANCE, domain=DOMAIN, tag=TAG, after=after, limit=10)
        page = provider.a4.discover(e, query)
        found.extend((r["asset_id"], r["name"], r["status"]) for r in page["items"])
        after = page["next_after"]
        if not after:
            break
    require(sorted(found) == sorted((r["asset_id"], r["name"], "EFFECTIVE") for r in index),
            "A4 discovery mismatch")
    print("A4 governance", DOMAIN, TAG, len(found), "EFFECTIVE")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("publish", "verify"))
    catalog(parser.parse_args().mode == "publish")
