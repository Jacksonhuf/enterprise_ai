"""Map stored work-center capacity, without claiming it measures occupied load."""

from cognitive_platform.domains.a_assets.a5_model import Anchor, Association, Candidate, ClassItem, DataItem, ObjectItem, Resource

from .scenario import SC


def candidate(anchor: Anchor, centers: Resource) -> Candidate:
    resource = centers.resource_id
    return Candidate(
        name="Work center standard capacity",
        description="Stored configured standard capacity in hours/day, not actual or scheduled load.",
        kind="RELATIONAL", b1=anchor, resources=(centers,),
        associations=(Association(kind="SOURCE", resource_id=resource),),
        items=(
            ClassItem(item_id="work-center", iri=SC + "WorkCenter", resource_id=resource,
                      keys=("wc_id",), template="urn:abc-val:work-center/{wc_id}"),
            ClassItem(item_id="work-center-capacity", iri=SC + "CapacityModel", resource_id=resource,
                      keys=("wc_id",), template="urn:abc-val:work-center-capacity/{wc_id}"),
            DataItem(item_id="work-center.name", iri=SC + "wc_name", subject="work-center",
                     column="wc_name", datatype="string"),
            ObjectItem(item_id="work-center.capacity", iri=SC + "capacity_model", subject="work-center",
                       object="work-center-capacity", via=resource, subject_columns=("wc_id",), object_columns=("wc_id",)),
            DataItem(item_id="work-center-capacity.standard_hours", iri=SC + "standard_capacity",
                     subject="work-center-capacity", column="standard_capacity_per_day", datatype="decimal",
                     source_note="Source column is configured standard hours per day; not calendar availability or occupied load."),
        ),
    )
