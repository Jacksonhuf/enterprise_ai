"""Unpublished A5 candidate for stored supplier delivery performance facts."""

from cognitive_platform.domains.a_assets.a5_model import Anchor, Association, Candidate, ClassItem, DataItem, ObjectItem, Resource

from .scenario import SC


def candidate(anchor: Anchor, suppliers: Resource) -> Candidate:
    """Treat the persisted decimal as a fact, not a recalculated KPI."""
    source = suppliers.resource_id
    return Candidate(
        name="Stored supplier delivery performance",
        kind="RELATIONAL", b1=anchor, resources=(suppliers,),
        associations=(Association(kind="SOURCE", resource_id=source),),
        items=(
            ClassItem(item_id="supplier", iri=SC + "Supplier", resource_id=source,
                      keys=("supplier_id",), template="urn:abc-val:supplier/{supplier_id}"),
            ClassItem(item_id="supplier-delivery-kpi", iri=SC + "DeliveryKPI", resource_id=source,
                      keys=("supplier_id",), template="urn:abc-val:supplier-delivery-kpi/{supplier_id}"),
            DataItem(item_id="supplier.name", iri=SC + "supplier_name", subject="supplier",
                     column="supplier_name", datatype="string"),
            ObjectItem(item_id="supplier.delivery_performance", iri=SC + "delivery_performance",
                       subject="supplier", object="supplier-delivery-kpi", via=source,
                       subject_columns=("supplier_id",), object_columns=("supplier_id",)),
            DataItem(item_id="supplier-delivery-kpi.on_time_rate", iri=SC + "on_time_rate",
                     subject="supplier-delivery-kpi", column="on_time_rate", datatype="decimal"),
        ),
    )
