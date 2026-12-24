"""Export immutable local C2 bundles for the exact published planning mappings."""

import argparse
import json
import os
from pathlib import Path

from cognitive_platform.weknora_preprod_host import MySQLReviewEvidence
from prepare_inbound_mapping_draft import DB, local_connect
from prepare_planning_fact_mappings import CANDIDATES
from scripts.seeds import c2_minimum as seed


PORTS = {"supplier-performance": 18734, "commitment-history": 18735, "substitution-qualification": 18736,
         "work-center-acceptance": 18737, "atp-plan-acceptance": 18738}
ROOT = Path("/var/lib/abc-470")


def write_exact(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Existing {path.name} differs from the reviewed candidate")
    else:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            stream.write(data)


def assemble(kind):
    seed.connect = local_connect
    asset, digest, source = CANDIDATES[kind]
    mapping = f"abc-val-{kind}"
    model = seed.Model(f"abc-val-{kind}", kind)
    version = seed.Version(model, "1.0.0")
    endpoint = f"http://127.0.0.1:{PORTS[kind]}/sparql"
    specs = [source] + ([("abc-customer-orders", "customer_orders", "TABLE")] if kind == "commitment-history" else [])

    class Authority(seed.SeedSecurity):
        ACTIONS = seed.SeedSecurity.ACTIONS | {"a1.read"}

    auth = Authority(asset, DB, model_version=version)
    auth.scopes.update([f"a5/mapping/{mapping}", *(f"c1/resource/{rid}" for rid, _, _ in specs)])
    e = auth.operator
    providers = dict(identity_provider=auth, policy_provider=auth)
    c1 = seed.C1Service(seed.c1_mysql.MySQLRepository(local_connect), **providers)
    revision = c1.get_source(e, seed.SOURCE_ID)["revision"]
    resources = {}
    for rid, table, _ in specs:
        row = c1.get_resource(e, rid, source_ids=(seed.SOURCE_ID,))
        if (row["location"]["database"], row["location"]["object_name"]) != (DB, table):
            raise ValueError("Candidate resource metadata changed")
        resources[table] = seed.Resource(resource_id=rid, source_id=seed.SOURCE_ID,
                                         revision=row["revision"], source_revision=revision)
    b1 = seed.B1Service(seed.b1_mysql.MySQLRepository(local_connect), **providers)
    verifier = seed.B1LifecycleAdapter(b1, reviewer_verifier=MySQLReviewEvidence(local_connect, ROOT / f"{kind}-approval.json"))
    out = ROOT / f"{kind}-preview"
    out.mkdir(mode=0o700, exist_ok=True)
    deployments = seed.Deployments(endpoint, None)
    _, _, a5, _, life, c2 = seed.build_services(auth, seed.StructureProofs(auth, resources, DB), verifier,
                                                  deployments, seed.Audit(out / "audit.jsonl"))
    formal = a5.get_formal_revision(e, mapping)
    active = life.get_lifecycle(e, asset)
    if (formal is None or (formal.revision, formal.status) != (1, "PUBLISHED") or active is None
            or active.status.value != "EFFECTIVE" or active.version.digest != digest
            or verifier.read_approval(e, active.version.key)[0] != digest):
        raise ValueError("Expected the exact approved and published local candidate")
    key = seed.RuntimeKey(asset_id=asset, mapping_id=mapping)
    return key, e, auth, life, c2, deployments, revision, out, endpoint


def prepare(kind):
    key, e, _, _, c2, _, _, out, endpoint = assemble(kind)
    status = c2.prepare_runtime_config(e, key)
    config = c2.export_candidate(e, status.ref)
    write_exact(out / "mapping.obda", config.obda.encode())
    write_exact(out / "ontology.ttl", config.ontology)
    with local_connect() as conn, conn.cursor() as cur:
        if kind == "supplier-performance":
            cur.execute("SELECT supplier_id FROM suppliers ORDER BY BINARY supplier_id")
            identities = [row[0] for row in cur.fetchall()]
            if len(identities) != 5:
                raise ValueError("Expected exactly the five approved supplier identities")
        else:
            cur.execute("SELECT commitment_id,order_id FROM mcp_atp_commitment_history ORDER BY BINARY commitment_id")
            identities = [list(row) for row in cur.fetchall()]
            if len(identities) != 2:
                raise ValueError("Expected exactly the two approved history records")
    manifest = {"config": status.ref.model_dump(mode="json"), "endpoint": endpoint, "identities": identities}
    write_exact(out / "prepared.json", json.dumps(manifest, sort_keys=True).encode())
    return {"kind": kind, "config": manifest["config"], "status": status.status, "scope_count": len(identities)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kind", choices=CANDIDATES)
    print(json.dumps(prepare(cli.parse_args().kind)))
