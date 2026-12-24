"""Export an isolated C2 runtime bundle for the synthetic work-center asset."""

import json
import os
from pathlib import Path

from cognitive_platform.weknora_preprod_host import MySQLReviewEvidence
from prepare_inbound_mapping_draft import DB, local_connect
from prepare_work_center_mapping import ASSET, DIGEST, MAPPING, RESOURCE, TABLE
from prepare_work_center_model_package import VERSION
from scripts.seeds import c2_minimum as seed


ROOT = Path("/var/lib/abc-470")
OUT = ROOT / "work-center-acceptance-preview"
ENDPOINT = "http://127.0.0.1:18737/sparql"
APP = "42/app_9fdb954ba1f799914d0ec004"
FIELDS = ("allocation_id", "operation_id", "work_center_id", "plant_id", "business_date",
          "business_timezone", "observed_at_utc", "allocation_kind", "resource_hours",
          "capacity_available_hours", "capacity_maintenance_hours", "capacity_overtime_hours",
          "source_ref", "source_revision")
SUBJECT = "urn:abc-val:work-center-day-load/"


def write_exact(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Existing {path.name} differs from the candidate")
    else:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(data)


def prepare():
    seed.connect = local_connect

    class Authority(seed.SeedSecurity):
        ACTIONS = seed.SeedSecurity.ACTIONS | {"a1.read"}

    auth = Authority(ASSET, DB, model_version=VERSION)
    auth.scopes.update((f"a5/mapping/{MAPPING}", f"c1/resource/{RESOURCE}"))
    e = auth.operator
    providers = dict(identity_provider=auth, policy_provider=auth)
    c1 = seed.C1Service(seed.c1_mysql.MySQLRepository(local_connect), **providers)
    source = c1.get_source(e, seed.SOURCE_ID)["revision"]
    row = c1.get_resource(e, RESOURCE, source_ids=(seed.SOURCE_ID,))
    if (row["location"]["database"], row["location"]["object_name"]) != (DB, TABLE):
        raise ValueError("Unexpected work-center resource metadata")
    resource = seed.Resource(resource_id=RESOURCE, source_id=seed.SOURCE_ID,
                             revision=row["revision"], source_revision=source)
    b1 = seed.B1Service(seed.b1_mysql.MySQLRepository(local_connect), **providers)
    approval = MySQLReviewEvidence(local_connect, ROOT / "work-center-acceptance-approval.json")
    verifier = seed.B1LifecycleAdapter(b1, reviewer_verifier=approval)
    OUT.mkdir(mode=0o700, exist_ok=True)
    deployments = seed.Deployments(ENDPOINT, None)
    _, _, a5, _, life, c2 = seed.build_services(auth, seed.StructureProofs(auth, {TABLE: resource}, DB),
                                                 verifier, deployments, seed.Audit(OUT / "audit.jsonl"))
    formal = a5.get_formal_revision(e, MAPPING)
    active = life.get_lifecycle(e, ASSET)
    if (formal is None or (formal.revision, formal.status) != (1, "PUBLISHED") or active is None
            or active.status.value != "EFFECTIVE" or active.version.digest != DIGEST
            or verifier.read_approval(e, active.version.key)[0] != DIGEST):
        raise ValueError("Work-center model is not the exact active publication")
    key = seed.RuntimeKey(asset_id=ASSET, mapping_id=MAPPING)
    status = c2.prepare_runtime_config(e, key)
    config = c2.export_candidate(e, status.ref)
    write_exact(OUT / "mapping.obda", config.obda.encode())
    write_exact(OUT / "ontology.ttl", config.ontology)
    with local_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT allocation_id FROM mcp_work_center_load_acceptance ORDER BY BINARY allocation_id")
        identities = [SUBJECT + r[0] for r in cur.fetchall()]
    if len(identities) != 4:
        raise ValueError("Expected exactly four marked synthetic allocation subjects")
    prepared = {"config": status.ref.model_dump(mode="json"), "endpoint": ENDPOINT, "subjects": identities}
    write_exact(OUT / "prepared.json", json.dumps(prepared, sort_keys=True).encode())
    return {"config": prepared, "status": status.status}


if __name__ == "__main__":
    print(json.dumps(prepare()))
