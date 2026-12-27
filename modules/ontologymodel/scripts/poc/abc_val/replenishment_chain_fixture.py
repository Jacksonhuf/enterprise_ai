"""Deterministic SQL and A5 configuration for the isolated governed v1.2 trial."""

from hashlib import sha256

from cognitive_platform.domains.a_assets.a5_model import (
    Anchor, Association, Candidate, ClassItem, DataItem, DerivationInput, ObjectItem, RelationStructure, Resource, Snapshot,
)
from cognitive_platform.domains.a_assets.a5_validation import structure_digest
from cognitive_platform.domains.b_cognition.b1_model import Limits, Member, package
from cognitive_platform.domains.c_resources.c2_dependencies import ConnectionRef, Observation
from cognitive_platform.domains.c_resources.c2_model import Dependencies, Query, ResourceRef, RuntimeKey, digest

from .replenishment_mapping import extend_replenishment
from .scenario import SC, iri


SCHEMA = "ecp_replenishment_fixture"
ORDER = "FIXTURE-ORDER-01"
PRODUCT = "FIXTURE-FG"
COMPONENT = "FIXTURE-COMP"
SUBJECTS = {
    "customer-order": (iri("customer-order", ORDER),),
    "finished-item": (iri("finished-item", PRODUCT),),
    "bom-line": (iri("bom-line", "FIXTURE-BOM-01"),),
    "inventory": tuple(iri("inventory", i) for i in ("FIXTURE-FG-STOCK", "FIXTURE-COMP-STOCK")),
    "stock-quantity": tuple(iri("stock-quantity", i) for i in ("FIXTURE-FG-STOCK", "FIXTURE-COMP-STOCK")),
}
SELECTORS = (
    ("customer-order", "orders", "finished-item"), ("finished-item", "finished-item.bom", "bom-line"),
    ("bom-line", "bom-line.quantity_per", None), ("bom-line", "bom-line.scrap_factor", None),
    ("bom-line", "bom-line.bom_child_material_key", None), ("bom-line", "bom-line.bom_version", None),
    ("inventory", "inventory.quantity", "stock-quantity"), ("inventory", "inventory.last_updated", None),
    ("inventory", "inventory.inventory_plant_id", None), ("inventory", "inventory.inventory_material_key", None),
    ("stock-quantity", "stock-quantity.available_qty", None),
)
SQL = (
    f"CREATE DATABASE {SCHEMA}",
    f"CREATE TABLE {SCHEMA}.orders (order_id VARCHAR(64) PRIMARY KEY, item_id VARCHAR(64) NOT NULL)",
    f"CREATE TABLE {SCHEMA}.items (item_id VARCHAR(64) PRIMARY KEY)",
    f"CREATE TABLE {SCHEMA}.bom (bom_item_id VARCHAR(64) PRIMARY KEY, parent_item_id VARCHAR(64) NOT NULL, "
    "child_item_id VARCHAR(64) NOT NULL, bom_id VARCHAR(64), bom_version VARCHAR(64), level INT, "
    "quantity_per DECIMAL(10,2), scrap_factor DECIMAL(10,2), effective_from DATE, effective_to DATE)",
    f"CREATE TABLE {SCHEMA}.stock (inventory_id VARCHAR(64) PRIMARY KEY, item_id VARCHAR(64) NOT NULL, "
    "plant_id VARCHAR(64), storage_location VARCHAR(64), last_updated DATETIME, data_source VARCHAR(64), "
    "available_qty DECIMAL(10,2))",
    f"INSERT INTO {SCHEMA}.orders VALUES ('{ORDER}','{PRODUCT}')",
    f"INSERT INTO {SCHEMA}.items VALUES ('{PRODUCT}')",
    f"INSERT INTO {SCHEMA}.bom VALUES ('FIXTURE-BOM-01','{PRODUCT}','{COMPONENT}','FIXTURE-BOM','V1',1,2,1.10,'2030-01-01',NULL)",
    f"INSERT INTO {SCHEMA}.stock VALUES ('FIXTURE-FG-STOCK','{PRODUCT}','FIXTURE-PLANT','FG',"
    "'2030-01-02 08:00:00','SYNTHETIC',10),"
    f"('FIXTURE-COMP-STOCK','{COMPONENT}','FIXTURE-PLANT','RM','2030-01-02 08:00:00','SYNTHETIC',20)",
)
EXPECTED_SQL = (
    f"SELECT ((50-fg.available_qty)*b.quantity_per*b.scrap_factor)-rm.available_qty FROM {SCHEMA}.orders o "
    f"JOIN {SCHEMA}.bom b ON b.parent_item_id=o.item_id JOIN {SCHEMA}.stock fg ON fg.item_id=o.item_id "
    f"JOIN {SCHEMA}.stock rm ON rm.item_id=b.child_item_id WHERE o.order_id='{ORDER}'"
)


def mapping_fixture():
    order, item, stock, bom = (Resource(resource_id=name, source_id="fixture", revision=1, source_revision=1)
                              for name in ("orders", "items", "stock", "bom"))
    anchor = Anchor(domain="fixture", model="orders", version="1.0.0", digest="0" * 64)
    base = Candidate(name="Synthetic order chain", kind="RELATIONAL", b1=anchor, resources=(order, item),
                     associations=tuple(Association(kind="SOURCE", resource_id=r.resource_id) for r in (order, item)),
                     items=(ClassItem(item_id="customer-order", iri=SC + "CustomerOrder", resource_id="orders",
                                      keys=("order_id",), template=iri("customer-order", "{order_id}")),
                            ClassItem(item_id="finished-item", iri=SC + "FinishedItem", resource_id="items",
                                      keys=("item_id",), template=iri("finished-item", "{item_id}")),
                            ObjectItem(item_id="orders", iri=SC + "orders", subject="customer-order", object="finished-item",
                                       via="orders", subject_columns=("order_id",), object_columns=("item_id",))))
    return extend_replenishment(base, stock, bom, identity_anchor=Anchor(
        domain="fixture", model="replenishment", version="1.0.0", digest="1" * 64))


def relation_fixture(candidate=None):
    candidate = candidate or mapping_fixture()
    by_class = {x.item_id: x.resource_id for x in candidate.items if isinstance(x, ClassItem)}
    columns = {r.resource_id: {} for r in candidate.resources}
    for x in candidate.items:
        if isinstance(x, ClassItem):
            for key in x.keys:
                columns[x.resource_id].setdefault(key, "string")
        elif isinstance(x, DataItem):
            columns[by_class[x.subject]][x.column] = x.datatype
        elif isinstance(x, ObjectItem):
            for key in x.subject_columns + x.object_columns:
                columns[x.via].setdefault(key, "string")
    return tuple(RelationStructure("fixture", 1, name, 1, SCHEMA, name, tuple(fields.items()))
                 for name, fields in columns.items())


def query_fixture():
    for root, field, target in SELECTORS:
        yield Query(object_item=root, field_item=field, operation="LIST", limit=10), SUBJECTS[root], (
            SUBJECTS[target] if target else ())


def observation(port, reader):
    candidate = mapping_fixture()
    types = {"CLASS": "Class", "OBJECT_PROPERTY": "ObjectProperty", "DATA_PROPERTY": "DatatypeProperty"}
    owl = "http://www.w3.org/2002/07/owl#"
    rdfs = "http://www.w3.org/2000/01/rdf-schema#"
    classes = {item.item_id: item.iri for item in candidate.items if isinstance(item, ClassItem)}
    triples = []
    for item in candidate.items:
        triples.append(f"<{item.iri}> a <{owl}{types[item.kind]}> .")
        if not isinstance(item, ClassItem):
            target = classes[item.object] if isinstance(item, ObjectItem) else "http://www.w3.org/2001/XMLSchema#" + item.datatype
            triples.append(f"<{item.iri}> <{rdfs}domain> <{classes[item.subject]}> ; <{rdfs}range> <{target}> .")
    ttl = "\n".join(triples).encode()
    member = Member("replenishment-fixture.ttl", ttl)
    _, model_digest, _ = package([member], Limits())
    candidate = candidate.model_copy(update={"b1": candidate.b1.model_copy(update={"digest": model_digest})})
    relations = relation_fixture(candidate)
    checksum = sha256(ttl).hexdigest()
    structure = structure_digest({r.resource_id: r for r in relations})
    key = RuntimeKey(asset_id="a" * 32, mapping_id="abc-val-replenishment")
    connection = ConnectionRef("fixture", 1, "127.0.0.1", port, reader)
    snapshot = Snapshot(mapping_id=key.mapping_id, revision=1, candidate=candidate,
                        members=((member.name, checksum),), user="fixture", client="fixture",
                        recorded_at="synthetic", structure_digest=structure, diagnostics=())
    dependencies = Dependencies(
        key=key, lifecycle_revision=1, review_revision=1, review_ref="fixture-review",
        model_domain=candidate.b1.domain, model_id=candidate.b1.model, model_version=candidate.b1.version,
        model_digest=model_digest, mapping_revision=1, mapping_digest=digest(candidate.model_dump(mode="json")),
        mapping_approval_ref="fixture-mapping", structure_digest=structure, source_id="fixture", source_revision=1,
        resources=tuple(ResourceRef(resource_id=r.resource_id, revision=1, availability_ref="fixture-ready")
                        for r in sorted(relations, key=lambda row: row.resource_id)),
        connection_digest=digest((connection.host, port, reader)),
    )
    return Observation(dependencies, DerivationInput(snapshot, relations, ((member.name, ttl, checksum),)), connection)
