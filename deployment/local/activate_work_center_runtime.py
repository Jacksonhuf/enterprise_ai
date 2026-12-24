"""Reconcile the synthetic work-center selectors, activate C2 and export its manifest."""

from datetime import date, datetime, timezone
from decimal import Decimal
import json

from cognitive_platform.domains.c_resources.c2_model import digest
from cognitive_platform.preprod_c2 import PreprodC2Manifest
from cognitive_platform.weknora_preprod_host import MySQLReviewEvidence
from prepare_inbound_mapping_draft import DB, local_connect
from prepare_planning_fact_runtime import write_exact
from prepare_work_center_mapping import ASSET, DIGEST, MAPPING, RESOURCE, TABLE
from prepare_work_center_model_package import MODEL, VERSION
from prepare_work_center_runtime import APP, ENDPOINT, FIELDS, OUT, ROOT, SUBJECT
from scripts.seeds import c2_minimum as seed


EXPECTED_CONFIG = {"key": {"asset_id": ASSET, "mapping_id": MAPPING},
                   "revision": 1, "digest": "d8863a3381337dd8b48729496cd464ad9db4feccac6723620a3a31756a385ae3"}
CLASS_IRI = "urn:abc-val:work-center-load-model:WorkCenterDayLoad"
OBJECT = "work-center-day-load"


def source_rows():
    with local_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT " + ",".join(FIELDS) + f" FROM `{TABLE}` ORDER BY BINARY allocation_id")
        return [dict(zip(FIELDS, row)) for row in cur.fetchall()]


def build_scope(subjects):
    selectors = [{"object_item": OBJECT, "operation": "COUNT", "subjects": subjects}]
    selectors.extend({"object_item": OBJECT, "operation": "LIST",
                      "field_item": f"{OBJECT}.{field}", "subjects": subjects} for field in FIELDS)
    return {"tenant_id": "42", "users": ["42/demo-user"], "applications": [APP],
            "subject_iris": subjects, "application_queries": {APP: selectors}}


def normalized(field, value):
    if field == "observed_at_utc":
        def dt(v):
            text = v.isoformat() if isinstance(v, datetime) else str(v).replace("Z", "+00:00")
            parsed = datetime.fromisoformat(text)
            return parsed.astimezone(timezone.utc).replace(tzinfo=None) if parsed.tzinfo else parsed
        return dt(value)
    if field == "business_date":
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        return str(value)[:10]
    if field.endswith("_hours") or field == "resource_hours":
        return Decimal(str(value))
    return str(value)


def activate():
    seed.connect = local_connect

    class Authority(seed.SeedSecurity):
        ACTIONS = seed.SeedSecurity.ACTIONS | {"a1.read"}

    auth = Authority(ASSET, DB, model_version=VERSION)
    auth.scopes.update((f"a5/mapping/{MAPPING}", f"c1/resource/{RESOURCE}"))
    e = auth.operator
    providers = dict(identity_provider=auth, policy_provider=auth)
    c1 = seed.C1Service(seed.c1_mysql.MySQLRepository(local_connect), **providers)
    source_revision = c1.get_source(e, seed.SOURCE_ID)["revision"]
    metadata = c1.get_resource(e, RESOURCE, source_ids=(seed.SOURCE_ID,))
    resource = seed.Resource(resource_id=RESOURCE, source_id=seed.SOURCE_ID,
                             revision=metadata["revision"], source_revision=source_revision)
    b1 = seed.B1Service(seed.b1_mysql.MySQLRepository(local_connect), **providers)
    approval = MySQLReviewEvidence(local_connect, ROOT / "work-center-acceptance-approval.json")
    verifier = seed.B1LifecycleAdapter(b1, reviewer_verifier=approval)
    deployments = seed.Deployments(ENDPOINT, None)
    _, _, a5, _, life, c2 = seed.build_services(
        auth, seed.StructureProofs(auth, {TABLE: resource}, DB), verifier,
        deployments, seed.Audit(OUT / "audit.jsonl"))
    prepared = json.loads((OUT / "prepared.json").read_bytes())
    if prepared["config"] != EXPECTED_CONFIG or prepared["endpoint"] != ENDPOINT:
        raise ValueError("Prepared C2 artifacts differ from the reviewed candidate")
    key = seed.RuntimeKey(asset_id=ASSET, mapping_id=MAPPING)
    ref = seed.ConfigRef(key=key, revision=1, digest=EXPECTED_CONFIG["digest"])
    state = c2.get_runtime_status(e, key, ref=ref)
    compiled = seed.compile_config(c2._observe(e, key), ref.revision) if state.status == "ACTIVE" else c2.export_candidate(e, ref)
    if compiled.ref != ref:
        raise ValueError("C2 dependency changed")
    write_exact(OUT / "mapping.obda", compiled.obda.encode())
    write_exact(OUT / "ontology.ttl", compiled.ontology)
    connection = seed.ConnectionRef(seed.SOURCE_ID, source_revision, "127.0.0.1", 3306, "ABC_ONTOP_READONLY")
    binding = seed.Binding(config=ref, validation_ref="local-work-center-acceptance-validation",
                           instance_ref="ontop-18737", ontop_version="5.5.0",
                           readonly_identity_ref=connection.credential_ref, scope_proof_ref="preprod-c2-scope-v1")
    deployments.binding = binding
    deployments.bind(ref, connection)
    subjects = sorted(SUBJECT + row["allocation_id"] for row in source_rows())
    scope = build_scope(subjects)
    auth.query_scopes = {p.key: p for p in map(seed.QueryScope.load, scope["application_queries"][APP])}
    rows = {SUBJECT + row["allocation_id"]: row for row in source_rows()}
    for index, shape in enumerate(scope["application_queries"][APP]):
        query = seed.Query(**{k: v for k, v in shape.items() if k not in {"subjects", "objects"}})
        request = seed.QueryRequest(config=ref, call_id=f"workcenter-proof-{index}", query=query)
        resolved = auth.resolve(e, auth.context, request)
        matched = seed.probe_ontop_scope(compiled, resolved, ENDPOINT)
        if query.operation == "COUNT":
            ok = len(matched) == 1 and matched[0]["count"].value == "4"
        else:
            field = query.field_item.rsplit(".", 1)[-1]
            got = {item["subject"].value: item["value"].value for item in matched}
            ok = set(got) == set(subjects) and all(
                normalized(field, got[s]) == normalized(field, rows[s][field]) for s in subjects)
        if not ok:
            raise ValueError(f"Reconciliation failed for {query.field_item or query.operation}")
    if state.status == "PREPARED":
        state = c2.validate_runtime_config(e, ref)
    if state.status == "VALIDATED":
        state = c2.activate_runtime_config(e, ref, expected_current=None, confirmation="preprod-c2-activate")
    if state.status != "ACTIVE" or state.binding != binding:
        raise ValueError("Activation or binding mismatch")
    query = seed.Query(object_item=OBJECT, operation="COUNT")
    live = c2.execute_semantic_query(e, seed.QueryRequest(config=ref, call_id="workcenter-active-count", query=query))
    if len(live.rows) != 1 or live.rows[0]["count"].value != "4":
        raise ValueError("Active C2 count mismatch")

    class Provider:
        def get_runtime_status(self, evidence, runtime_key):
            return c2.get_runtime_status(evidence, runtime_key)

    query_id = "abc-val-work-center-acceptance-count"
    fixed = seed.FixedQuery(query_id, digest(query.model_dump(mode="json")), (4,))
    context = seed.C2CountQueries(Provider(), key, fixed, query).describe_context_snapshot(
        e, life.get_lifecycle(e, ASSET).version)
    manifest = {"asset_id": ASSET, "mapping_id": MAPPING, "query_id": query_id,
                "config": ref.model_dump(mode="json"), "binding": binding.model_dump(mode="json"),
                "endpoint": ENDPOINT, "class_iri": CLASS_IRI, "scope": scope,
                "count_object_item": OBJECT, "subjects": subjects,
                "dependency_revision": context.dependency().revision,
                "audit_file": str(OUT / "audit.jsonl"),
                "connection": {"source_id": connection.source_id, "source_revision": source_revision,
                               "host": "127.0.0.1", "port": 3306, "credential_ref": connection.credential_ref}}
    dest = OUT / "manifest.json"
    write_exact(dest, json.dumps(manifest, indent=2).encode())
    PreprodC2Manifest.load(dest)
    print("work-center-acceptance: C2 ACTIVE, 4 rows reconciled across 15 selectors; application publication still separate")


if __name__ == "__main__":
    activate()
