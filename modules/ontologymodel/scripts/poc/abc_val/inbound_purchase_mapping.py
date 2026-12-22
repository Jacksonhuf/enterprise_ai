"""Build an isolated, unpublished A5 mapping for purchase-backed inbound facts."""

from cognitive_platform.domains.a_assets.a5_model import (
    Anchor, Association, Candidate, ClassItem, DataItem, ObjectItem, Resource,
)

from .scenario import SC


def inbound_number_candidate(anchor: Anchor, purchase_inbound: Resource) -> Candidate:
    """A narrower release using the existing scalar PO number, not a graph edge."""
    inbound = purchase_inbound.resource_id
    return Candidate(
        name="Purchase-backed inbound details",
        kind="RELATIONAL", b1=anchor, resources=(purchase_inbound,),
        associations=(Association(kind="SOURCE", resource_id=inbound),),
        items=(
            ClassItem(item_id="inbound", iri=SC + "InTransitItem", resource_id=inbound,
                      keys=("inbound_id",), template="urn:abc-val:inbound/{inbound_id}"),
            DataItem(item_id="inbound.po_id", iri=SC + "po_id", subject="inbound",
                     column="source_id", datatype="string"),
            DataItem(item_id="inbound.expected_arrival", iri=SC + "expected_arrival", subject="inbound",
                     column="expected_arrival_date", datatype="date"),
            DataItem(item_id="inbound.quantity", iri=SC + "in_transit_detail_quantity", subject="inbound",
                     column="quantity", datatype="decimal"),
        ),
    )


def candidate(anchor: Anchor, purchase_inbound: Resource, purchase_orders: Resource) -> Candidate:
    """Use a reviewed PO-only inbound view; never join polymorphic source IDs directly."""
    inbound, purchase = purchase_inbound.resource_id, purchase_orders.resource_id
    if inbound == purchase:
        raise ValueError("Purchase and inbound resources must be distinct")
    return Candidate(
        name="Purchase-backed inbound facts",
        kind="RELATIONAL", b1=anchor, resources=(purchase_inbound, purchase_orders),
        associations=(Association(kind="SOURCE", resource_id=inbound),
                      Association(kind="SOURCE", resource_id=purchase)),
        items=(
            ClassItem(item_id="inbound", iri=SC + "InTransitItem", resource_id=inbound,
                      keys=("inbound_id",), template="urn:abc-val:inbound/{inbound_id}"),
            ClassItem(item_id="purchase-order", iri=SC + "PurchaseOrder", resource_id=purchase,
                      keys=("po_id",), template="urn:abc-val:purchase-order/{po_id}"),
            DataItem(item_id="inbound.expected_arrival", iri=SC + "expected_arrival", subject="inbound",
                     column="expected_arrival_date", datatype="date"),
            DataItem(item_id="inbound.quantity", iri=SC + "in_transit_detail_quantity", subject="inbound",
                     column="quantity", datatype="decimal"),
            ObjectItem(item_id="inbound.purchase_reference", iri=SC + "purchase_reference", subject="inbound",
                       object="purchase-order", via=inbound, subject_columns=("inbound_id",),
                       object_columns=("source_id",)),
        ),
    )
