"""Model-only builders and the ordered protocol for a separately approved LOCAL run."""

from base64 import b64encode
from dataclasses import asdict

from ..business_data.schema import TABLES
from ..graph_data.projection import LABELS, RELATIONS


def matches_initial_source(row, source):
    return row == {**asdict(source), "revision": 1, "enabled": True}


def matches_location(actual, expected):
    # Earlier registrations omitted only the optional description.
    return {"description": None, **actual} == {"description": None, **expected}


def authoring_request(manifest, member, content):
    from cognitive_platform.authoring_rest import ModelImport

    model = manifest["ontology"]
    return ModelImport(domain=model["domain"], model=model["model"], name="供应链业务语义候选",
                       version=model["version"], members=[{
                           "name": member, "content_base64": b64encode(content).decode("ascii"),
                       }])


def resource_catalog(manifest, *, tables=TABLES):
    raw, facts = (manifest["schemas"][name] for name in ("source", "facts"))
    source_resources = [f"erp.{table}" for table in tables]
    resources = []
    for table, spec in tables.items():
        for source, schema in (("erp", raw), ("facts", facts)):
            if source == "facts" and table not in manifest["facts"]:
                continue
            resources.append({
                "key": f"{source}.{table}", "source": source, "type": "RELATIONAL", "schema": schema,
                "table": table, "supply_mode": "REFERENCED" if source == "erp" else "HELD",
                "primary_key": [spec.key], "unique": spec.unique, "logical_foreign_keys": spec.foreign_keys,
                "table_comment": spec.comment,
                "columns": [{"name": column.name, "type": column.sql_type,
                             "nullable": column.nullable, "comment": column.comment} for column in spec.columns],
                "origins": [f"erp.{table}"] if source == "facts" else [], "structure": "DDL_DECLARATION",
                "observed_at": None, "actual_resource_id": None,
            })
    resources.append({
        "key": "graph.supply-chain", "source": "graph", "type": "GRAPH",
        "database": manifest["graph"]["database"], "scope": "T04SupplyChain", "origins": [
            key for key in source_resources if key.removeprefix("erp.") in LABELS
        ], "labels": LABELS, "declared_relationships": sorted({link[3] for link in RELATIONS}),
        "structure": "GRAPH_PROJECTION_DECLARATION", "observed_at": None, "actual_resource_id": None,
    })
    return {
        "status": "CANDIDATE", "observation_batch": manifest["observation"]["batch"],
        "sources": [
            {"key": "erp", "kind": "MYSQL", "role": "SOURCE_READ"},
            {"key": "facts", "kind": "MYSQL", "role": "FACTS_RUNTIME_READ"},
            {"key": "graph", "kind": "NEO4J", "role": "GRAPH_RUNTIME_READ"},
        ],
        "resources": resources,
    }


def c1_relational(record, *, resource_id, source_id, origins, observation=None):
    """Use returned IDs and current structure observations from the approved host."""
    from cognitive_platform.domains.c_resources.c1_model import ColumnComment, DataResource, Origin, Relational

    if set(origins) != set(record["origins"]):
        raise ValueError("Resolved origin resources must match the registered resource plan")
    comments = () if observation is None else tuple(
        ColumnComment(column, comment) for column, comment in observation["columns"].items()
    )
    location = Relational(database=record["schema"], object_name=record["table"], object_type="TABLE",
                          supply_mode=record["supply_mode"],
                          table_comment=None if observation is None else observation["table_comment"],
                          column_comments=comments,
                          comments_observed_at=None if observation is None else observation["observed_at"])
    resource = DataResource(resource_id=resource_id, source_id=source_id, title=record["table"], location=location,
                            origins=tuple(Origin(resolved, batch) for resolved, batch in origins.values()))
    resource.validate()
    return resource


def c1_graph(record, *, resource_id, source_id, database, batch, origins):
    from cognitive_platform.domains.c_resources.c1_model import DataResource, Graph, Origin

    if set(origins) != set(record["origins"]):
        raise ValueError("Resolved origin resources must match the registered source tables")
    resource = DataResource(resource_id=resource_id, source_id=source_id, title="供应链实例关系",
                            location=Graph(database=database, subgraph=record["scope"], load_batch_id=batch),
                            origins=tuple(Origin(resolved, batch) for resolved in origins.values()))
    resource.validate()
    return resource


def service_plan():
    return {
        "authorization": "LOCAL_ONLY", "status": "NOT_RUN",
        "steps": [
            ["B1", "POST /api/b1/model-imports or B1Service.import_package", "import exact candidate member; record digest"],
            ["C1", "C1Service.register_source/register_resource/describe_resource",
             "reserve logical IDs through approved host, record successful real IDs/revisions and structure proofs"],
            ["A1-A3", "AssetService.register_asset/update_metadata/update_responsibility",
             "register B1, selected C1 resources, mappings and published knowledge by professional references; bind actual owner"],
            ["A6", "LifecycleService.activate/resolve_effective", "check professional review, version and dependency compatibility"],
            ["A5", "A5Service.validate/create/revise/publish/derivation_input",
             "resolve exact C1 structures, graph manifest and B1 digest; review three SQL and three graph mappings"],
            ["C2", "C2Service.prepare_runtime_config/validate_runtime_config/activate_runtime_config",
             "derive from effective A5/B1/C1; provision approved endpoint; check deployment and last-good"],
            ["B2", "B2Service.create/edit/get/content/plan_metric_acquisition",
             "reuse formal versions where applicable; attach approved exact source; B2.4/2.5 blocked"],
            ["B3", "B3Service.for_kind(...).create/edit/exact/dependencies",
             "resolve professional references in topological order; record real digests and A6 status"],
            ["A4", "GET /api/a4/assets; GET /api/a4/assets/{asset_id}/context; POST /api/a4/context-bundle",
             "test allowed and denied consumers, exact local version and reference integrity"],
        ],
    }


def asset_catalog(manifest, mappings, knowledge):
    """Registration inventory. IDs/revisions/owners are resolved by the authorized host."""
    def asset(key, kind, title, description, category, owner, state="CANDIDATE"):
        return {"logical_key": key, "asset_kind": kind, "title": title, "description": description,
                "business_domain": manifest["ontology"]["domain"], "category": category,
                "owner_role": owner, "asset_id": None, "effective_version": None, "state": state}

    model = asset("b1-model", "B1_MODEL", "供应链语义模型", "包含物料共用身份和独立结构版次。",
                  "业务语义", "B1 语义所有者")
    records = [model]
    for key in [*(f"facts.{table}" for table in manifest["facts"]), "graph.supply-chain"]:
        records.append(asset(key, "C1_RESOURCE", key, "具名、受控、版本化的业务事实资源。", "资源", "C1 数据所有者"))
    for name, mapping in mappings.items():
        records.append(asset(name, "A5_MAPPING", name, f"按 {mapping['kind']} 与 B1/C1 精确版本绑定。",
                             "Mapping", "A5 映射所有者"))
    kinds = {"B2.1": "B2_TERM", "B2.2": "B2_METRIC", "B2.3": "B2_RULE", "B3.1": "B31_EXPERIENCE",
             "B3.2": "B32_METHOD", "B3.3": "B33_JUDGMENT", "B3.4": "B34_DECISION", "B3.5": "B35_ACTION"}
    for row in knowledge["assets"]:
        kind = kinds.get(row["category"])
        records.append(asset(row["id"], kind, row["name"], row["definition"], row["category"], row["owner"],
                             "CANDIDATE" if kind else "BLOCKED_WRITE_TYPE"))
    return records


def a4_requests(asset_id, *, version, digest, activation_revision):
    """Build actual consumer contract inputs once A6 supplies an exact effective version."""
    from cognitive_platform.domains.a_assets.a4_consumer import BundleRequest

    exact = {"version": version, "digest": digest, "activation_revision": activation_revision}
    body = BundleRequest.model_validate({
        "references": [{"asset_id": asset_id, "exact": exact, "steps": ["S04"]}],
        "depth": 1, "include_related": False,
        "budget": {"units": 12, "relations": 24, "response_bytes": 65536, "seconds": 8},
    })
    return [
        {"method": "GET", "path": "/api/a4/assets", "params": {"query": "物料齐套", "limit": 12}},
        {"method": "GET", "path": f"/api/a4/assets/{asset_id}/context",
         "params": {**exact, "level": "STANDARD", "view": "CONSUMER"}},
        {"method": "POST", "path": "/api/a4/context-bundle", "json": body.model_dump(exclude_none=True)},
    ]
