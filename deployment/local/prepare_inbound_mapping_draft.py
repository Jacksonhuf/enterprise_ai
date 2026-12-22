"""Prepare (but never publish) one local PO-backed inbound A5 draft."""

import argparse
import json
from pathlib import Path

import mysql.connector

from cognitive_platform.domains.a_assets.a5_model import Anchor, Resource, candidate_digest
from cognitive_platform.domains.c_resources.c1_model import DataResource, Relational
from scripts.poc.abc_val.inbound_purchase_mapping import inbound_number_candidate
from scripts.seeds import c2_minimum as seed


DB = "Ontology_Demo_Database"
VIEW = "mcp_purchase_inbound"
RESOURCE = "abc-mcp-purchase-inbound"
MAPPING = "abc-val-purchase-inbound"
BASELINE = Path("/var/lib/abc-470/manifest.json")


def local_connect(database=None):
    if database not in (None, DB):
        raise ValueError("Local demo database only")
    return mysql.connector.connect(user="root", unix_socket="/var/run/mysqld/mysqld.sock",
                                   database=DB, connection_timeout=5, allow_local_infile=False)


def prepare(*, apply):
    seed.connect = local_connect
    manifest = json.loads(BASELINE.read_bytes())
    if manifest["mapping_id"] != "abc-val-replenishment" or manifest["scope"]["tenant_id"] != "42":
        raise ValueError("Unexpected local demo baseline")
    model = seed.REPLENISHMENT_MODEL
    asset, _, _, version, model_digest, _, review_ref = seed.prepared_inputs(model)
    if asset != manifest["asset_id"]:
        raise ValueError("No matching effective model on the demo baseline")
    model_version = seed.Version(model, version)
    security = seed.SeedSecurity(asset, DB, replenishment=True, model_version=model_version)
    security.scopes.update((f"c1/resource/{RESOURCE}", f"a5/mapping/{MAPPING}"))
    e = security.operator
    c1 = seed.C1Service(seed.c1_mysql.MySQLRepository(local_connect), identity_provider=security, policy_provider=security)
    source = c1.get_source(e, seed.SOURCE_ID)
    observed = c1.list_resources(e, (RESOURCE,), source_ids=(seed.SOURCE_ID,))
    if observed:
        current = c1.get_resource(e, RESOURCE, source_ids=(seed.SOURCE_ID,))
        location = current.get("location", {})
        if (current.get("supply_mode"), location.get("database"), location.get("object_name"),
                location.get("object_type"), location.get("schema")) != ("REFERENCED", DB, VIEW, "VIEW", None):
            raise ValueError("Existing C1 registration is not the reviewed filtered view")
    with local_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT SECURITY_TYPE FROM information_schema.views WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s", (DB, VIEW))
        if cur.fetchone() != ("INVOKER",):
            raise ValueError("Expected the invoker view")
        cur.execute("SELECT COUNT(*),COUNT(DISTINCT BINARY inbound_id) FROM mcp_purchase_inbound")
        rows, keys = cur.fetchone()
        if rows != keys or not 1 <= rows <= 100:
            raise ValueError("Unusable inbound identities")
    b1 = seed.B1Service(seed.b1_mysql.MySQLRepository(local_connect), identity_provider=security, policy_provider=security)
    if b1.read_package(e, model_version)["digest"] != model_digest:
        raise ValueError("Model package differs from effective A6 version")
    resource = Resource(resource_id=RESOURCE, source_id=seed.SOURCE_ID,
                        source_revision=source["revision"], revision=observed[0]["revision"] if observed else 1)
    mapping = inbound_number_candidate(Anchor(domain=model.domain, model=model.model,
                                               version=version, digest=model_digest), resource)
    result = {"applied": apply, "mapping_id": MAPPING, "rows": rows, "digest": candidate_digest(mapping)}
    if not apply:
        return result
    if not observed:
        c1.register_resource(e, DataResource(RESOURCE, seed.SOURCE_ID, "Purchase-backed inbound view",
                                            Relational(DB, VIEW, "VIEW", "REFERENCED")))
    a5 = seed.A5Service(seed.a5_mysql.MySQLRepository(local_connect), b1=b1, c1=c1,
                        structure=seed.StructureProofs(security, {VIEW: resource}, DB),
                        identity_provider=security, policy_provider=security)
    try:
        draft = a5.get(e, MAPPING)
    except seed.A5Error as exc:
        if exc.code != "NOT_FOUND":
            raise
        draft = a5.create(e, MAPPING, mapping)
    if draft.candidate != mapping or a5.get_formal_revision(e, MAPPING) is not None:
        raise ValueError("Unexpected existing mapping, refusing to overwrite or publish")
    return {**result, "revision": draft.revision, "published": False}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--apply-draft", action="store_true")
    print(json.dumps(prepare(apply=cli.parse_args().apply_draft)))
