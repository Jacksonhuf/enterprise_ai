"""Reusable business fixtures and public-service registration for ABC-VAL."""

from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from cognitive_platform.a5_publish_enable import PublishRequest
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility, SubjectRef
from cognitive_platform.domains.a_assets.a5_model import (
    Anchor, Association, Candidate, ClassItem, DataItem, ObjectItem, Resource, candidate_digest,
)
from cognitive_platform.domains.b_cognition.b1_model import Member, Model, Version
from cognitive_platform.domains.c_resources.c1_model import DataResource, DataSource, Relational


ROOT = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).with_name("fixture.sql")
SEED = ROOT / "scripts/data_setup/mysql/create-database.sql"
TTL = ROOT / "backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl"
SEED_DIGEST = "8cc1c199aa6c6bd6662d68dd9183df96ce79bc75d2ca83a01a5cd403e5888c7e"
TTL_DIGEST = "e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3"
SC = "urn:enterprise-cognitive-platform:supply-chain#"
MODEL = Model("abc-val", "supply-chain")
VERSION = Version(MODEL, "1.1.0")
ASSET = ProfessionalRef(AssetKind.B1_MODEL, MODEL.model, MODEL.domain)
OWNER = SubjectRef("USER", "abc-val-steward")
MAPPING_ID = "abc-val-chain"
SOURCE_ID = "abc-val-source"
COLUMNS = {
    "customers": (("customer_id", "string"), ("customer_name", "string")),
    "customer_orders": (("order_id", "string"), ("customer_id", "string"), ("item_id", "string"),
                        ("quantity", "decimal"), ("requested_date", "date"), ("committed_date", "date"),
                        ("status", "string")),
    "finished_items": (("item_id", "string"), ("item_description", "string")),
}


def iri(item, identity):
    return f"urn:abc-val:{item}/{identity}"


def register_model(b1, assets, evidence, *, reconcile=False):
    raw = TTL.read_bytes()
    if sha256(raw).hexdigest() != TTL_DIGEST:
        raise ValueError("ABC-VAL TTL SHA-256 mismatch")
    label = "ABC-VAL supply chain"
    models = b1.catalog(evidence, (MODEL,)) if reconcile else []
    if not models:
        b1.register(evidence, MODEL, label)
    elif models != [{"key": MODEL, "label": label}]:
        raise ValueError("ABC-VAL model does not match the run checkpoint")
    imported = b1.import_package(evidence, VERSION, (Member(TTL.name, raw),))
    reviews = b1.read_package(evidence, VERSION)["reviews"] if reconcile else ()
    if not reviews:
        b1.record_review(evidence, VERSION, "APPROVED")
    elif len(reviews) != 1 or (reviews[0]["revision"], reviews[0]["outcome"]) != (1, "APPROVED"):
        raise ValueError("ABC-VAL review does not match the run checkpoint")
    package = b1.read_package(evidence, VERSION)
    if package["digest"] != imported["digest"] or tuple(package["members"]) != ((TTL.name, raw, TTL_DIGEST),):
        raise ValueError("ABC-VAL package readback mismatch")
    asset = assets.register_asset(evidence, ASSET, responsibility=Responsibility(OWNER))
    return package, asset


def register_resources(c1, evidence, *, database, host, port, credential_ref, reconcile=False, existing_only=False):
    reconcile = reconcile or existing_only
    source = DataSource(SOURCE_ID, "MYSQL", "ABC-VAL", host, port, credential_ref)
    current = c1.list_sources(evidence, (SOURCE_ID,)) if reconcile else ()
    if current:
        expected = (SOURCE_ID, "MYSQL", "ABC-VAL", host, port, credential_ref, 1)
        if tuple(current[0][key] for key in ("source_id", "kind", "title", "host", "port", "credential_ref",
                                             "revision")) != expected:
            raise ValueError("ABC-VAL source does not match the run checkpoint")
        revision = current[0]["revision"]
    else:
        if existing_only:
            raise ValueError("ABC-VAL source is missing")
        revision = c1.register_source(evidence, source)
    resources = {}
    for table in COLUMNS:
        resource_id = "abc-" + table.replace("_", "-")
        location = Relational(database, table, "TABLE", "REFERENCED")
        current = c1.list_resources(evidence, (resource_id,), source_ids=(SOURCE_ID,)) if reconcile else ()
        if current:
            row = current[0]
            physical = asdict(location)
            supply_mode = physical.pop("supply_mode")
            physical["column_comments"] = []
            if (row["resource_id"], row["source_id"], row["title"], row["kind"], row["revision"],
                    row["supply_mode"], row["location"], row["origins"]) != (
                resource_id, SOURCE_ID, table, "RELATIONAL", 1, supply_mode, physical, [],
            ):
                raise ValueError("ABC-VAL resource does not match the run checkpoint")
            resource_revision = row["revision"]
        else:
            if existing_only:
                raise ValueError("ABC-VAL resource is missing")
            resource_revision = c1.register_resource(evidence, DataResource(resource_id, SOURCE_ID, table, location))
        resources[table] = Resource(resource_id=resource_id, source_id=SOURCE_ID,
                                    revision=resource_revision, source_revision=revision)
    return resources


def mapping(package, resources):
    items = []
    for item, term, table in (("customer", "Customer", "customers"),
                              ("customer-order", "CustomerOrder", "customer_orders"),
                              ("finished-item", "FinishedItem", "finished_items")):
        key = COLUMNS[table][0][0]
        items.append(ClassItem(item_id=item, iri=SC + term, resource_id=resources[table].resource_id,
                               keys=(key,), template=iri(item, "{" + key + "}")))
        for column, datatype in COLUMNS[table]:
            if column in ("customer_id", "item_id") and column != key:
                continue
            predicate = "order_status" if column == "status" else column
            items.append(DataItem(item_id=f"{item}.{column}", iri=SC + predicate, subject=item,
                                  column=column, datatype=datatype))
    via = resources["customer_orders"].resource_id
    items.extend((
        ObjectItem(item_id="places", iri=SC + "places", subject="customer", object="customer-order",
                   via=via, subject_columns=("customer_id",), object_columns=("order_id",)),
        ObjectItem(item_id="orders", iri=SC + "orders", subject="customer-order", object="finished-item",
                   via=via, subject_columns=("order_id",), object_columns=("item_id",)),
    ))
    return Candidate(name="ABC-VAL customer order chain", kind="RELATIONAL",
                     b1=Anchor(domain=MODEL.domain, model=MODEL.model, version=VERSION.version,
                               digest=package["digest"]), resources=tuple(resources.values()), items=tuple(items),
                     associations=tuple(Association(kind="SOURCE", resource_id=ref.resource_id)
                                        for ref in resources.values()))


def publish_request(c2, evidence, key, draft, generation, expires_at):
    return PublishRequest(operation_id=uuid4().hex, key=key, revision=draft.revision,
                          mapping_digest=candidate_digest(draft.candidate), expected_generation=generation,
                          before=c2.get_runtime_pointer(evidence, key), expires_at=expires_at)
