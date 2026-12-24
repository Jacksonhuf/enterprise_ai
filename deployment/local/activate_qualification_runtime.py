"""Reconcile the synthetic qualification selectors, activate C2 and export its manifest."""

from decimal import Decimal
import json

from cognitive_platform.domains.c_resources.c2_model import digest
from cognitive_platform.preprod_c2 import PreprodC2Manifest
from cognitive_platform.weknora_preprod_host import MySQLReviewEvidence
from prepare_inbound_mapping_draft import DB, local_connect
from prepare_planning_fact_runtime import write_exact
from prepare_qualification_mapping import ASSET, DIGEST, MAPPING, RESOURCE, TABLE
from prepare_qualification_model_package import MODEL, VERSION
from prepare_qualification_runtime import APP, ENDPOINT, FIELDS, OUT, ROOT, SUBJECT
from scripts.seeds import c2_minimum as seed


EXPECTED_CONFIG = {"key": {"asset_id": ASSET, "mapping_id": MAPPING},
                   "revision": 1, "digest": "f1b32b9b1ad58b7cdc923f7943a9643319e86f2c319e4227929ce039c606db07"}
CLASS_IRI = "urn:abc-val:substitution-qualification-model:Qualification"


def build_scope():
    item = "substitution-qualification"
    selectors = [{"object_item": item, "operation": "COUNT", "subjects": [SUBJECT]}]
    selectors.extend({"object_item": item, "operation": "LIST",
                      "field_item": f"{item}.{field}", "subjects": [SUBJECT]} for field in FIELDS)
    return {"tenant_id": "42", "users": ["42/demo-user"], "applications": [APP],
            "subject_iris": [SUBJECT], "application_queries": {APP: selectors}}


def source_row():
    with local_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT " + ",".join(FIELDS) + f" FROM `{TABLE}`")
        rows = cur.fetchall()
    if len(rows) != 1:
        raise ValueError("Expected exactly one synthetic qualification row")
    return dict(zip(FIELDS, rows[0]))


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
    approval = MySQLReviewEvidence(local_connect, ROOT / "substitution-qualification-approval.json")
    verifier = seed.B1LifecycleAdapter(b1, reviewer_verifier=approval)
    deployments = seed.Deployments(ENDPOINT, None)
    _, _, a5, _, life, c2 = seed.build_services(
        auth, seed.StructureProofs(auth, {TABLE: resource}, DB), verifier,
        deployments, seed.Audit(OUT / "audit.jsonl"))
    prepared = json.loads((OUT / "prepared.json").read_bytes())
    if prepared["config"] != EXPECTED_CONFIG or prepared["endpoint"] != ENDPOINT or prepared["subject"] != SUBJECT:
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
    binding = seed.Binding(config=ref, validation_ref="local-substitution-qualification-validation",
                           instance_ref="ontop-18736", ontop_version="5.5.0",
                           readonly_identity_ref=connection.credential_ref, scope_proof_ref="preprod-c2-scope-v1")
    deployments.binding = binding
    deployments.bind(ref, connection)
    scope = build_scope()
    authority = auth
    authority.query_scopes = {p.key: p for p in map(seed.QueryScope.load, scope["application_queries"][APP])}
    row = source_row()
    for index, shape in enumerate(scope["application_queries"][APP]):
        query = seed.Query(**{k: v for k, v in shape.items() if k not in {"subjects", "objects"}})
        request = seed.QueryRequest(config=ref, call_id=f"qualification-proof-{index}", query=query)
        scope_resolved = authority.resolve(e, authority.context, request)
        matched = seed.probe_ontop_scope(compiled, scope_resolved, ENDPOINT)
        if query.operation == "COUNT":
            ok = len(matched) == 1 and matched[0]["count"].value == "1"
        else:
            field = query.field_item.rsplit(".", 1)[-1]
            wanted = row[field]
            convert = Decimal if isinstance(wanted, Decimal) else str
            ok = len(matched) == 1 and convert(matched[0]["value"].value) == convert(wanted)
        if not ok:
            raise ValueError(f"Reconciliation failed for {query.field_item or query.operation}")
    if state.status == "PREPARED":
        state = c2.validate_runtime_config(e, ref)
    if state.status == "VALIDATED":
        state = c2.activate_runtime_config(e, ref, expected_current=None, confirmation="preprod-c2-activate")
    if state.status != "ACTIVE" or state.binding != binding:
        raise ValueError("Activation or binding mismatch")
    query = seed.Query(object_item="substitution-qualification", operation="COUNT")
    live = c2.execute_semantic_query(e, seed.QueryRequest(config=ref, call_id="qualification-active-count", query=query))
    if len(live.rows) != 1 or live.rows[0]["count"].value != "1":
        raise ValueError("Active C2 count mismatch")

    class Provider:
        def get_runtime_status(self, evidence, runtime_key):
            return c2.get_runtime_status(evidence, runtime_key)

    query_id = "abc-val-substitution-qualification-count"
    fixed = seed.FixedQuery(query_id, digest(query.model_dump(mode="json")), (1,))
    context = seed.C2CountQueries(Provider(), key, fixed, query).describe_context_snapshot(
        e, life.get_lifecycle(e, ASSET).version)
    manifest = {"asset_id": ASSET, "mapping_id": MAPPING, "query_id": query_id,
                "config": ref.model_dump(mode="json"), "binding": binding.model_dump(mode="json"),
                "endpoint": ENDPOINT, "class_iri": CLASS_IRI, "scope": scope,
                "count_object_item": "substitution-qualification",
                "dependency_revision": context.dependency().revision,
                "audit_file": str(OUT / "audit.jsonl"),
                "connection": {"source_id": connection.source_id, "source_revision": source_revision,
                               "host": "127.0.0.1", "port": 3306, "credential_ref": connection.credential_ref}}
    dest = OUT / "manifest.json"
    write_exact(dest, json.dumps(manifest, indent=2).encode())
    PreprodC2Manifest.load(dest)
    print("substitution-qualification: C2 ACTIVE, 1 row reconciled across 15 selectors; application publication still separate")


if __name__ == "__main__":
    activate()
