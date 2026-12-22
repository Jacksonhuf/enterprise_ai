"""Unpublished mapping of recorded ATP facts, not an ATP calculation service."""

from cognitive_platform.domains.a_assets.a5_model import Anchor, Association, Candidate, ClassItem, DataItem, ObjectItem, Resource

from .scenario import SC


def candidate(anchor: Anchor, history_view: Resource, orders: Resource) -> Candidate:
    history, order = history_view.resource_id, orders.resource_id
    if history == order:
        raise ValueError("Recorded commitments and customer orders are distinct resources")
    fields = (
        ("commitment_version", "commitment_version", "integer"),
        ("commitment_committed_date", "committed_date", "date"),
        ("confidence_score", "confidence_score", "decimal"),
        ("commitment_type", "commitment_type", "string"),
        ("cost_impact", "cost_impact", "decimal"),
    )
    return Candidate(
        name="Recorded ATP commitments",
        description="Historical source records, not planning, a fresh ATP calculation or cost ranking.",
        kind="RELATIONAL", b1=anchor, resources=(history_view, orders),
        associations=(Association(kind="SOURCE", resource_id=history), Association(kind="SOURCE", resource_id=order)),
        items=(
            ClassItem(item_id="atp-commitment", iri=SC + "ATPCommitment", resource_id=history,
                      keys=("commitment_id",), template="urn:abc-val:atp-commitment/{commitment_id}"),
            ClassItem(item_id="customer-order", iri=SC + "CustomerOrder", resource_id=order,
                      keys=("order_id",), template="urn:abc-val:customer-order/{order_id}"),
            ObjectItem(item_id="atp-commitment.order", iri=SC + "atp_commitment_order_ref", subject="atp-commitment",
                       object="customer-order", via=history, subject_columns=("commitment_id",), object_columns=("order_id",)),
            *(DataItem(item_id=f"atp-commitment.{term}", iri=SC + term, subject="atp-commitment",
                       column=column, datatype=datatype) for term, column, datatype in fields),
        ),
    )
