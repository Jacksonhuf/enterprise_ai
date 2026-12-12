"""A5 candidate extension for shortage facts; publication is a separate step."""
from cognitive_platform.domains.a_assets.a5_model import (
    Association, Candidate, ClassItem, DataItem, ObjectItem, Resource,
)

from .scenario import SC, iri


def extend_replenishment(base: Candidate, inventory: Resource, bom_lines: Resource) -> Candidate:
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
        "resources": (*base.resources, inventory, bom_lines),
        "associations": (*base.associations, Association(kind="SOURCE", resource_id=stock),
                         Association(kind="SOURCE", resource_id=bom)),
        "items": (*base.items, *classes, *scalars, *edges),
    })
