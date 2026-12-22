"""Prepare an isolated inbound C2 candidate and export its Ontop artifacts."""

import argparse
from decimal import Decimal
import json
from pathlib import Path

from cognitive_platform.weknora_preprod_host import MySQLReviewEvidence
from approve_inbound_demo import FILE
from prepare_inbound_mapping_draft import DB, MAPPING, RESOURCE, VIEW, local_connect
from prepare_inbound_model_package import EXPECTED_ASSET, EXPECTED_DIGEST, VERSION, review_status
from scripts.seeds import c2_minimum as seed
from stage_inbound_query_scope import stage


OUT = Path("/var/lib/abc-470/purchase-inbound-preview")
ENDPOINT = "http://127.0.0.1:18733/sparql"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--activate", action="store_true")
    args = cli.parse_args()
    seed.connect = local_connect
    review = review_status()
    if review["a6_event"] != ("EFFECTIVE", EXPECTED_DIGEST, 2):
        raise ValueError("The exact inbound asset must be approved and effective")

    class Authority(seed.SeedSecurity):
        ACTIONS = seed.SeedSecurity.ACTIONS | {"a1.read"}

    authority = Authority(EXPECTED_ASSET, DB, model_version=VERSION)
    authority.scopes.update((f"c1/resource/{RESOURCE}", f"a5/mapping/{MAPPING}"))
    e = authority.operator
    providers = dict(identity_provider=authority, policy_provider=authority)
    b1 = seed.B1Service(seed.b1_mysql.MySQLRepository(local_connect), **providers)
    c1 = seed.C1Service(seed.c1_mysql.MySQLRepository(local_connect), **providers)
    source = c1.get_source(e, seed.SOURCE_ID)
    metadata = c1.get_resource(e, RESOURCE, source_ids=(seed.SOURCE_ID,))
    if metadata["location"]["object_name"] != VIEW or metadata["location"]["database"] != DB:
        raise ValueError("Unexpected local resource")
    resource = seed.Resource(resource_id=RESOURCE, source_id=seed.SOURCE_ID,
                             revision=metadata["revision"], source_revision=source["revision"])
    verifier = seed.B1LifecycleAdapter(b1, reviewer_verifier=MySQLReviewEvidence(local_connect, FILE))
    proofs = seed.StructureProofs(authority, {VIEW: resource}, DB)
    OUT.mkdir(mode=0o700, exist_ok=True)
    deployments = seed.Deployments(ENDPOINT, None)
    _, _, a5, assets, lifecycle, c2 = seed.build_services(
        authority, proofs, verifier, deployments, seed.Audit(OUT / "audit.jsonl"))
    formal = a5.get_formal_revision(e, MAPPING)
    if formal is None or (formal.revision, formal.status) != (2, "PUBLISHED"):
        raise ValueError("Expected exact reviewed A5 revision 2")
    key = seed.RuntimeKey(asset_id=EXPECTED_ASSET, mapping_id=MAPPING)
    if args.activate:
        activate(authority, e, c2, key, deployments, lifecycle, resource)
        return
    candidate = c2.prepare_runtime_config(e, key)
    config = c2.export_candidate(e, candidate.ref)
    for name, raw in (("mapping.obda", config.obda.encode()), ("ontology.ttl", config.ontology)):
        p = OUT / name
        if p.exists():
            if p.read_bytes() != raw:
                raise ValueError(f"Different artifact at {name}; refusing replacement")
        else:
            p.write_bytes(raw)
    print(json.dumps({"config": candidate.ref.model_dump(mode="json"), "status": candidate.status,
                      "bundle": str(OUT), "ontop_endpoint": ENDPOINT}))


def activate(authority, e, c2, key, deployments, lifecycle, resource):
    from cognitive_platform.domains.c_resources.c2_model import digest
    from cognitive_platform.preprod_c2 import PreprodC2Manifest
    ref = seed.ConfigRef(key=key, revision=1,
                         digest="394119b90675892d952d8e42a72046657c7a3ea6b91afa0e7b54210904cfb9f8")
    status = c2.get_runtime_status(e, key, ref=ref)
    compiled = (seed.compile_config(c2._observe(e, key), ref.revision) if status.status == "ACTIVE"
                else c2.export_candidate(e, ref))
    if compiled.ref != ref or (OUT / "mapping.obda").read_bytes() != compiled.obda.encode() or (
            OUT / "ontology.ttl").read_bytes() != compiled.ontology:
        raise ValueError("Live dependencies differ from the reviewed bundle")
    connection = seed.ConnectionRef(seed.SOURCE_ID, resource.source_revision, "127.0.0.1", 3306, "ABC_ONTOP_READONLY")
    binding = seed.Binding(config=ref, validation_ref="local-inbound-readonly-validation",
                           instance_ref="ontop-18733", ontop_version="5.5.0",
                           readonly_identity_ref=connection.credential_ref, scope_proof_ref="preprod-c2-scope-v1")
    deployments.binding = binding
    deployments.bind(ref, connection)
    with local_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT inbound_id, source_id, expected_arrival_date, quantity FROM mcp_purchase_inbound ORDER BY BINARY inbound_id")
        source = cur.fetchall()
    if len(source) != 2 or len(set(row[0] for row in source)) != 2 or any(None in r for r in source):
        raise ValueError("The approved two-row scope changed")
    subjects = [f"urn:abc-val:inbound/{row[0]}" for row in source]
    expected = {
        "inbound.po_id": {s: str(row[1]) for s, row in zip(subjects, source, strict=True)},
        "inbound.expected_arrival": {s: row[2].isoformat() for s, row in zip(subjects, source, strict=True)},
        "inbound.quantity": {s: row[3] for s, row in zip(subjects, source, strict=True)},
    }
    shapes = [dict(object_item="inbound", operation="COUNT", subjects=subjects)] + [
        dict(object_item="inbound", operation="LIST", field_item=field, subjects=subjects) for field in expected]
    authority.query_scopes = {profile.key: profile for profile in map(seed.QueryScope.load, shapes)}
    for index, shape in enumerate(shapes):
        query = seed.Query(**{k: v for k, v in shape.items() if k != "subjects"})
        request = seed.QueryRequest(config=ref, call_id=f"inbound-proof-{index}", query=query)
        scope = authority.resolve(e, authority.context, request)
        rows = seed.probe_ontop_scope(compiled, scope, ENDPOINT)
        if index == 0:
            assert len(rows) == 1 and rows[0]["count"].value == "2"
        else:
            convert = Decimal if query.field_item == "inbound.quantity" else str
            assert len(rows) == 2 and {r["subject"].value: convert(r["value"].value) for r in rows} == expected[query.field_item]
    if status.status == "PREPARED":
        status = c2.validate_runtime_config(e, ref)
    if status.status == "VALIDATED":
        status = c2.activate_runtime_config(e, ref, expected_current=None, confirmation="preprod-c2-activate")
    if status.status != "ACTIVE" or status.binding != binding:
        raise ValueError("Unexpected runtime state")
    query = seed.Query(object_item="inbound", operation="COUNT")
    result = c2.execute_semantic_query(e, seed.QueryRequest(config=ref, call_id="inbound-active-count", query=query))
    assert len(result.rows) == 1 and result.rows[0]["count"].value == "2"

    class Provider:
        def get_runtime_status(self, evidence, runtime_key):
            return c2.get_runtime_status(evidence, runtime_key)

    name = "abc-val-inbound-count"
    fixed = seed.FixedQuery(name, digest(query.model_dump(mode="json")), (2,))
    snapshot = seed.C2CountQueries(Provider(), key, fixed, query).describe_context_snapshot(
        e, lifecycle.get_lifecycle(e, EXPECTED_ASSET).version)
    current = json.loads(Path("/var/lib/abc-470/manifest.json").read_bytes())
    app = "app_9fdb954ba1f799914d0ec004"
    assert f"42/{app}" in current["scope"]["applications"] and "42/demo-user" in current["scope"]["users"]
    manifest = stage(dict(asset_id=EXPECTED_ASSET, mapping_id=MAPPING, query_id=name,
                          config=ref.model_dump(mode="json"), binding=binding.model_dump(mode="json"),
                          endpoint=ENDPOINT, connection=current["connection"], class_iri="urn:enterprise-cognitive-platform:supply-chain#InTransitItem",
                          dependency_revision=snapshot.dependency().revision, audit_file=str(OUT / "audit.jsonl"),
                          scope={"tenant_id": "42", "users": ["42/demo-user"], "applications": [f"42/{app}"], "subject_iris": subjects}),
                     app, [row[0] for row in source])
    dest = OUT / "manifest.json"
    if not dest.exists():
        dest.touch(mode=0o600, exist_ok=False)
        dest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    elif json.loads(dest.read_bytes()) != manifest:
        raise ValueError("Existing manifest differs")
    PreprodC2Manifest.load(dest)
    print("C2 ACTIVE: 2 rows and all 4 query shapes reconciled with MySQL; private manifest prepared")


if __name__ == "__main__":
    main()
