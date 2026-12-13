"""A5 candidate extension for shortage facts; publication is a separate step."""
from cognitive_platform.domains.a_assets.a5_model import (
    Anchor, Association, Candidate, ClassItem, DataItem, ObjectItem, Resource, candidate_digest,
)

from cognitive_platform.domains.c_resources.c1_model import DataResource, Relational

from .scenario import MAPPING_ID, SC, iri

REPLENISHMENT_MAPPING_ID = "abc-val-replenishment"


def prepare_replenishment_mapping(a5, evidence, inventory: Resource, bom_lines: Resource,
                                  *, expected_revision: int | None, identity_anchor: Anchor | None = None):
    """Stage a separate mapping from the published order semantics without replacing it."""
    base_release = a5.get_effective_revision(evidence, MAPPING_ID)
    base = a5.get(evidence, MAPPING_ID, revision=base_release.revision)
    candidate = extend_replenishment(base.candidate, inventory, bom_lines, identity_anchor=identity_anchor)
    if expected_revision is None:
        return a5.create(evidence, REPLENISHMENT_MAPPING_ID, candidate)
    return a5.revise(evidence, REPLENISHMENT_MAPPING_ID, candidate,
                     expected_revision=expected_revision)


def publish_replenishment_mapping(a5, evidence, *, revision: int, expected_digest: str,
                                  expected_generation: int):
    """Publish the reviewed candidate; the caller must separately activate C2."""
    snapshot = a5.get(evidence, REPLENISHMENT_MAPPING_ID, revision=revision)
    if candidate_digest(snapshot.candidate) != expected_digest:
        raise ValueError("reviewed replenishment mapping digest does not match")
    return a5.publish(evidence, REPLENISHMENT_MAPPING_ID, revision,
                      expected_generation=expected_generation)


def register_replenishment_resources(c1, evidence, *, source_id: str, database: str) -> tuple[Resource, Resource]:
    """Register or reconcile the two exact locators using the caller's C1 authority."""
    source = c1.get_source(evidence, source_id)
    if source["kind"] != "MYSQL":
        raise ValueError("replenishment resources require a MySQL source")
    bindings = []
    for resource_id, object_name, object_type in (
        ("abc-replenishment-inventory", "inventory", "TABLE"),
        ("abc-replenishment-bom-lines", "replenishment_bom_lines", "VIEW"),
    ):
        existing = c1.list_resources(evidence, (resource_id,), source_ids=(source_id,),
                                     kind="RELATIONAL")
        if existing:
            row = existing[0]
            location = row["location"]
            if (len(existing) != 1 or row["resource_id"] != resource_id or row["source_id"] != source_id
                    or row["kind"] != "RELATIONAL" or row["supply_mode"] != "REFERENCED"
                    or (location["database"], location["object_name"], location["object_type"])
                    != (database, object_name, object_type)
                    or location.get("schema") not in (None, database)):
                raise ValueError("existing replenishment resource has a different binding")
            revision = row["revision"]
        else:
            revision = c1.register_resource(evidence, DataResource(
                resource_id, source_id, object_name,
                Relational(database, object_name, object_type, "REFERENCED"),
            ))
        bindings.append(Resource(resource_id=resource_id, source_id=source_id,
                                 source_revision=source["revision"], revision=revision))
    return bindings[0], bindings[1]


def extend_replenishment(base: Candidate, inventory: Resource, bom_lines: Resource,
                         *, identity_anchor: Anchor | None = None) -> Candidate:
    """Use a reviewed BOM header/line view with one row per bom_item_id.

    The extension describes stock and BOM parameters. Item identity and complete
    row authorization must be resolved separately before shortage execution.
    """
    stock, bom = inventory.resource_id, bom_lines.resource_id
    if stock == bom or {stock, bom} & {resource.resource_id for resource in base.resources}:
        raise ValueError("stock and BOM must be distinct, additional resources")
    classes = (
        ClassItem(item_id="inventory", iri=SC + "Inventory", resource_id=stock,
                  keys=("inventory_id",), template=iri("inventory", "{inventory_id}")),
        ClassItem(item_id="stock-quantity", iri=SC + "QuantityModel", resource_id=stock,
                  keys=("inventory_id",), template=iri("stock-quantity", "{inventory_id}")),
        ClassItem(item_id="bom-line", iri=SC + "BOMLevel", resource_id=bom,
                  keys=("bom_item_id",), template=iri("bom-line", "{bom_item_id}")),
    )
    fields = (
        ("inventory", "inventory_plant_id", "plant_id", "string"),
        ("inventory", "storage_location", "storage_location", "string"),
        ("inventory", "last_updated", "last_updated", "dateTime"),
        ("inventory", "data_source", "data_source", "string"),
        ("stock-quantity", "available_qty", "available_qty", "decimal"),
        ("bom-line", "bom_id", "bom_id", "string"),
        ("bom-line", "bom_version", "bom_version", "string"),
        ("bom-line", "bom_level", "level", "integer"),
        ("bom-line", "quantity_per", "quantity_per", "decimal"),
        ("bom-line", "scrap_factor", "scrap_factor", "decimal"),
        ("bom-line", "effective_from", "effective_from", "date"),
        ("bom-line", "effective_to", "effective_to", "date"),
    )
    if identity_anchor is not None:
        if ((identity_anchor.domain, identity_anchor.model) != (base.b1.domain, base.b1.model)
                or identity_anchor.version == base.b1.version
                or identity_anchor.digest == base.b1.digest):
            raise ValueError("material identity requires a distinct approved version of the same model")
        fields += (
            ("inventory", "inventory_material_key", "item_id", "string"),
            ("bom-line", "bom_child_material_key", "child_item_id", "string"),
        )
    scalars = tuple(DataItem(item_id=f"{subject}.{term}", iri=SC + term, subject=subject,
                             column=column, datatype=datatype)
                    for subject, term, column, datatype in fields)
    edges = (
        ObjectItem(item_id="inventory.quantity", iri=SC + "quantity_model", subject="inventory",
                   object="stock-quantity", via=stock, subject_columns=("inventory_id",),
                   object_columns=("inventory_id",)),
        ObjectItem(item_id="finished-item.bom", iri=SC + "bom_ref", subject="finished-item",
                   object="bom-line", via=bom, subject_columns=("parent_item_id",),
                   object_columns=("bom_item_id",)),
    )
    return Candidate.model_validate(base.model_dump() | {
        "b1": identity_anchor or base.b1,
        "resources": (*base.resources, inventory, bom_lines),
        "associations": (*base.associations, Association(kind="SOURCE", resource_id=stock),
                         Association(kind="SOURCE", resource_id=bom)),
        "items": (*base.items, *classes, *scalars, *edges),
    })
