"""Reconcile each approved planning selector, activate C2 and export private manifest."""

import argparse
from decimal import Decimal
import json

from cognitive_platform.domains.c_resources.c2_model import digest
from cognitive_platform.preprod_c2 import PreprodC2Manifest
from prepare_inbound_mapping_draft import local_connect
from prepare_planning_fact_runtime import PORTS, assemble, write_exact
from scripts.poc.abc_val.scenario import SC
from scripts.seeds import c2_minimum as seed
from stage_commitment_history_scope import stage as stage_history
from stage_supplier_performance_scope import stage as stage_supplier


APP = "app_9fdb954ba1f799914d0ec004"
TENANT = "42"
USER = "42/demo-user"
EXPECTED = {"supplier-performance": "d4ccb5e13b5cb56a7738554636ef6d1c0bd459b414dc4dcc5f43006644f8a528",
            "commitment-history": "6b8c764a21e08c87437f00bf560ba65da25467c7f3ecda3bbb18bfa2a59ca6bb"}


def source(kind):
    with local_connect() as conn, conn.cursor() as cur:
        if kind == "supplier-performance":
            cur.execute("SELECT supplier_id,supplier_name,on_time_rate FROM suppliers ORDER BY BINARY supplier_id")
        else:
            cur.execute("SELECT commitment_id,order_id,commitment_version,committed_date,confidence_score,commitment_type,cost_impact "
                        "FROM mcp_atp_commitment_history ORDER BY BINARY commitment_id")
        return cur.fetchall()


def stage(kind, data, raw):
    if len(data) != (5 if kind == "supplier-performance" else 2) or any(None in row for row in data):
        raise ValueError("Unexpected local source row count or field completeness")
    scope = {"tenant_id": TENANT, "users": [USER], "applications": [f"{TENANT}/{APP}"]}
    if kind == "supplier-performance":
        keys = [row[0] for row in data]
        prefix = "urn:abc-val:supplier/"
        kpi = "urn:abc-val:supplier-delivery-kpi/"
        scope["subject_iris"] = [f"{p}{key}" for p in (prefix, kpi) for key in keys]
        expected = {"supplier.name": {prefix + key: name for key, name, _ in data},
                    "supplier.delivery_performance": {prefix + key: kpi + key for key in keys},
                    "supplier-delivery-kpi.on_time_rate": {kpi + key: rate for key, _, rate in data}}
        return stage_supplier({**raw, "scope": scope}, APP, keys), expected, SC + "Supplier", keys
    pairs = [[row[0], row[1]] for row in data]
    prefix = "urn:abc-val:atp-commitment/"
    scope.update(subject_iris=[prefix + key for key, _ in pairs],
                 reviewed_order_iris=sorted({"urn:abc-val:customer-order/" + order for _, order in pairs}))
    expected = {"atp-commitment." + col: {prefix + row[0]: row[index] for row in data}
                for index, col in [(2, "commitment_version"), (3, "commitment_committed_date"), (4, "confidence_score"),
                                   (5, "commitment_type"), (6, "cost_impact")]}
    expected["atp-commitment.order"] = {prefix + key: "urn:abc-val:customer-order/" + order for key, order in pairs}
    return stage_history({**raw, "scope": scope}, APP, pairs), expected, SC + "ATPCommitment", pairs


def activate(kind):
    key, e, authority, life, c2, deployments, source_revision, out, endpoint = assemble(kind)
    ref = seed.ConfigRef(key=key, revision=1, digest=EXPECTED[kind])
    prepared = json.loads((out / "prepared.json").read_bytes())
    if prepared["config"] != ref.model_dump(mode="json") or prepared["endpoint"] != endpoint:
        raise ValueError("Review binding differs from prepared artifacts")
    manifest, expected, class_iri, keys = stage(kind, data := source(kind), {"asset_id": key.asset_id,
                    "mapping_id": key.mapping_id, "config": ref.model_dump(mode="json")})
    if keys != prepared["identities"]:
        raise ValueError("Source identities changed after the reviewed preparation")
    state = c2.get_runtime_status(e, key, ref=ref)
    compiled = seed.compile_config(c2._observe(e, key), ref.revision) if state.status == "ACTIVE" else c2.export_candidate(e, ref)
    if compiled.ref != ref:
        raise ValueError("C2 dependencies changed")
    write_exact(out / "mapping.obda", compiled.obda.encode())
    write_exact(out / "ontology.ttl", compiled.ontology)
    connection = seed.ConnectionRef(seed.SOURCE_ID, source_revision, "127.0.0.1", 3306, "ABC_ONTOP_READONLY")
    binding = seed.Binding(config=ref, validation_ref=f"local-{kind}-validation", instance_ref=f"ontop-{PORTS[kind]}",
                           ontop_version="5.5.0", readonly_identity_ref=connection.credential_ref,
                           scope_proof_ref="preprod-c2-scope-v1")
    deployments.binding = binding
    deployments.bind(ref, connection)
    shapes = manifest["scope"]["application_queries"][f"{TENANT}/{APP}"]
    authority.query_scopes = {p.key: p for p in map(seed.QueryScope.load, shapes)}
    for index, shape in enumerate(shapes):
        query = seed.Query(**{k: v for k, v in shape.items() if k not in {"subjects", "objects"}})
        request = seed.QueryRequest(config=ref, call_id=f"planning-proof-{index}", query=query)
        scope = authority.resolve(e, authority.context, request)
        matched = seed.probe_ontop_scope(compiled, scope, endpoint)
        if query.operation == "COUNT":
            ok = len(matched) == 1 and matched[0]["count"].value == str(len(data))
        else:
            wanted = expected[query.field_item]
            sample = next(iter(wanted.values()))
            convert = Decimal if isinstance(sample, Decimal) else int if isinstance(sample, int) else str
            ok = len(matched) == len(wanted) and {r["subject"].value: convert(r["value"].value) for r in matched} == {
                s: convert(value) for s, value in wanted.items()}
        if not ok:
            raise ValueError(f"Source reconciliation failed for {query.field_item or query.operation}")
    if state.status == "PREPARED":
        state = c2.validate_runtime_config(e, ref)
    if state.status == "VALIDATED":
        state = c2.activate_runtime_config(e, ref, expected_current=None, confirmation="preprod-c2-activate")
    if state.status != "ACTIVE" or state.binding != binding:
        raise ValueError("Activation or binding mismatch")
    query = seed.Query(object_item=manifest["count_object_item"], operation="COUNT")
    live = c2.execute_semantic_query(e, seed.QueryRequest(config=ref, call_id="planning-active-count", query=query))
    if len(live.rows) != 1 or live.rows[0]["count"].value != str(len(data)):
        raise ValueError("Active C2 count does not match the source")

    class Provider:
        def get_runtime_status(self, evidence, runtime_key):
            return c2.get_runtime_status(evidence, runtime_key)

    query_id = f"abc-val-{kind}-count"
    fixed = seed.FixedQuery(query_id, digest(query.model_dump(mode="json")), (len(data),))
    context = seed.C2CountQueries(Provider(), key, fixed, query).describe_context_snapshot(e, life.get_lifecycle(e, key.asset_id).version)
    manifest.update(query_id=query_id, binding=binding.model_dump(mode="json"), endpoint=endpoint, class_iri=class_iri,
                    dependency_revision=context.dependency().revision, audit_file=str(out / "audit.jsonl"),
                    connection=dict(source_id=connection.source_id, source_revision=source_revision, host="127.0.0.1",
                                    port=3306, credential_ref=connection.credential_ref))
    dest = out / "manifest.json"
    write_exact(dest, json.dumps(manifest, indent=2).encode())
    PreprodC2Manifest.load(dest)
    print(f"{kind}: C2 ACTIVE, {len(data)} rows reconciled across {len(shapes)} selectors; application publication still separate")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kind", choices=PORTS)
    activate(cli.parse_args().kind)
