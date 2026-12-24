from rdflib import OWL, RDF, URIRef

from cognitive_platform.domains.a_assets.a5_model import Anchor, Resource
from scripts.poc.abc_val.atp_plan_acceptance_mapping import CLASS, OBJECT, SHAPE, candidate, proposed_graph


def test_atp_candidate_separates_plan_fields_from_historical_commitments():
    anchor = Anchor(domain="abc-val-atp-acceptance", model="atp-plan-acceptance", version="1.0.0", digest="c" * 64)
    source = Resource(resource_id="atp-source", source_id="demo", revision=1, source_revision=1)
    draft = candidate(anchor, source)
    root, *fields = draft.items
    assert root.item_id == OBJECT and root.keys == ("plan_id",)
    assert root.template == "urn:abc-val:atp-plan/{plan_id}"
    assert {field.column for field in fields} == set(SHAPE)
    assert {"available_on", "quantity", "incremental_cost", "currency", "evidence_ref"} <= {
        field.column for field in fields}
    assert (URIRef(root.iri), RDF.type, OWL.Class) in proposed_graph()
