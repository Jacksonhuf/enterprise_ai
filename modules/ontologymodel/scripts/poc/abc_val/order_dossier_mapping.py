"""Stage two order dossier fields against the initialized ABC-VAL source."""

from cognitive_platform.domains.a_assets.a5_model import (
    Candidate,
    ClassItem,
    DataItem,
    ObjectItem,
)

from .scenario import MAPPING_ID, SC

ORDER_DOSSIER_MAPPING_ID = "abc-val-order-dossier"
CREATED_AT_ITEM = "customer-order.created_at"
CUSTOMER_REF_ITEM = "customer_ref"


def extend_order_dossier(base: Candidate) -> Candidate:
    """Preserve the base's B1 anchor, resources and instance identities."""
    by_id = {item.item_id: item for item in base.items}
    order = by_id.get("customer-order")
    customer = by_id.get("customer")
    if (
        base.kind != "RELATIONAL"
        or not isinstance(order, ClassItem)
        or (order.iri, order.keys) != (SC + "CustomerOrder", ("order_id",))
        or not isinstance(customer, ClassItem)
        or (customer.iri, customer.keys) != (SC + "Customer", ("customer_id",))
        or by_id.get("places") != ObjectItem(
            item_id="places", iri=SC + "places", subject="customer",
            object="customer-order", via=order.resource_id,
            subject_columns=("customer_id",), object_columns=("order_id",),
        )
    ):
        raise ValueError("unexpected ABC-VAL order/customer binding")
    if {CREATED_AT_ITEM, CUSTOMER_REF_ITEM} & by_id.keys():
        raise ValueError("order dossier items already mapped")

    additions = (
        DataItem(
            item_id=CREATED_AT_ITEM, iri=SC + "created_at", subject="customer-order",
            column="created_at", datatype="dateTime",
        ),
        ObjectItem(
            item_id=CUSTOMER_REF_ITEM, iri=SC + "customer_ref", subject="customer-order",
            object="customer", via=order.resource_id,
            subject_columns=("order_id",), object_columns=("customer_id",),
        ),
    )
    return Candidate.model_validate(base.model_dump() | {"items": (*base.items, *additions)})


def prepare_order_dossier_mapping(a5, evidence, *, expected_revision: int | None):
    """Stage a separate A5 draft from the effective base using caller authority."""
    release = a5.get_effective_revision(evidence, MAPPING_ID)
    base = a5.get(evidence, MAPPING_ID, revision=release.revision)
    candidate = extend_order_dossier(base.candidate)
    if expected_revision is None:
        return a5.create(evidence, ORDER_DOSSIER_MAPPING_ID, candidate)
    return a5.revise(
        evidence, ORDER_DOSSIER_MAPPING_ID, candidate, expected_revision=expected_revision,
    )
