"""Single-plant proofs and live grants, using the real ABC publication and window reader."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.tests.contract.test_metric_sources import (
    api, engine, metrics, orders, published, release, storage, supply, support,
)
from backend.tests.contract.test_p52_metric_publication import post, selector
from cognitive_platform.domains.b_cognition.b2_model import fingerprint
from cognitive_platform.domains.b_cognition.b2_reviews import ReviewDecision
from cognitive_platform.domains.c_resources.c2_model import C2Error, digest
from cognitive_platform.professional_sources import (
    OwnerReviewFiles, PlantWindow, PlantWindows, ProfessionalReviews, ReviewExport,
)
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.initialization.supply_chain.validation.test_v2 import bundle

pytestmark = pytest.mark.parametrize("published", [support], indirect=True)


@pytest.fixture
def north(orders, engine):
    p = orders
    p.wb.program_support = engine
    ledger = p.wb.ledger
    p.plants = {"alice": frozenset({"P-N", "P-S"}), "workbench": frozenset({"P-N"})}
    p.north = PlantWindow(**p.window.model_dump(), plant="P-N", plant_field="plant_id")
    south = p.north.model_copy(update=dict(plant="P-S", scopes=("south",)))
    p.catalog = [p.north, south]
    p.reader = Mock(side_effect=lambda e, r, w: p.authority.read(e, r))
    p.recorder = Mock(side_effect=p.authority.record)
    source = SimpleNamespace(catalog=lambda _: p.catalog, plants_for=lambda who: p.plants[who.subject],
                             read=p.reader, record=p.recorder)
    p.wb.window_ports = PlantWindows(source, ledger.identity, ledger.access)
    p.wb.sources.catalog = p.wb.window_ports.catalog
    return p


def execute(p, engine, base, filters):
    task = p.wb.metric_task("m:alice", base, "run")
    bound = engine.bind(task, dict(parameters={}, filters=filters))
    rows, receipt = p.wb.read_window("m:alice", base, bound["request"], bound["query_digest"])
    assert receipt
    return engine.evaluate(bound, rows)["value"]


@pytest.fixture
def june(north, bundle):
    """Prepare two independent offline windows before any runtime request."""
    p = north
    # Match the preprod host's C2 scope_iris limit instead of the tiny unit fixture.
    p.wb.ledger.scope_limit = 100
    windows, rows = [], {}
    for plant, count in (("P-N", 13), ("P-S", 1)):
        rows[plant] = [
            {key: str(row[key]) for key in p.rows[0]}
            for row in bundle[2]["purchase_orders"]
            if row["observed_at"] == "2026-06-01 00:00:00" and row["plant_id"] == plant
        ]
        assert len(rows[plant]) == len({r["po_id"] for r in rows[plant]}) == count
        windows.append(p.north.model_copy(update=dict(
            plant=plant, count=count, content_digest=digest(rows[plant]),
            scopes=tuple("purchase_orders/" + r["po_id"] for r in rows[plant]))))
    p.catalog = windows
    p.reader.side_effect = lambda e, r, w: dict(request_digest=r.request_digest, batch=r.batch,
        observation=r.observation, complete=True, collections={"purchase": rows[w.plant]})
    return p


def test_separate_june_plant_publications(june, engine):
    p = june
    north = release(p, p.form, "june-north")
    assert execute(p, engine, north, []) == "619.0000"
    p.plants["workbench"] = frozenset({"P-S"})
    with pytest.raises(AuthorizationDenied):
        execute(p, engine, north, [])
    assert p.reader.call_count == 1
    south = release(p, dict(p.form, name="南厂独立对照"), "june-south")
    assert execute(p, engine, south, []) == "305.0000"
    p.plants["alice"] = frozenset({"P-N"})
    with pytest.raises(AuthorizationDenied):
        execute(p, engine, south, [])
    assert p.reader.call_count == 2


def test_wait_for_independent_definition_and_source_without_scope_drift(north, engine, tmp_path):
    p = north
    heads, requested = {}, {}

    def lookup(evidence, ref, purpose, scope):
        assert evidence == "m:alice"
        requested[purpose] = (ref, scope)
        return heads.get((ref, purpose, scope))

    def approve(purpose):
        ref, scope = requested[purpose]
        grant = p.authority.grant_for("m:alice", ref, purpose, scope)
        decision = ReviewDecision(grant_digest=fingerprint(grant), revision=1, decided=grant.issued,
                                  outcome="APPROVED", evidence_ref="fixture")
        event = ReviewExport(purpose=purpose, grant=grant, decision=decision)
        head = fingerprint(decision)
        (tmp_path / (head + ".json")).write_text(event.model_dump_json(), encoding="utf-8")
        heads[ref, purpose, scope] = head

    reviews = ProfessionalReviews(OwnerReviewFiles(tmp_path, lookup, lambda *_: True, Mock()))
    p.wb.sources.grant_for = reviews.grant_for
    p.wb.sources.authorized = reviews.authorized
    draft = selector(post(p, "save", p.form, "save"))
    post(p, "publish", draft, "pending-definition", 403)
    assert set(requested) == {"DEFINITION"}
    approve("DEFINITION")
    post(p, "publish", draft, "pending-source", 403)
    assert set(requested) == {"DEFINITION", "FACTS"}
    before = requested["FACTS"]
    post(p, "publish", draft, "still-pending", 403)
    assert before == requested["FACTS"]
    approve("FACTS")
    base = post(p, "publish", draft, "approved")["base"]
    assert execute(p, engine, base, []) == "85.0000"
    ref, scope = requested["FACTS"]
    heads[ref, "FACTS", scope] = heads[ref, "DEFINITION", requested["DEFINITION"][1]]
    with pytest.raises(AuthorizationDenied):
        execute(p, engine, base, [])
    heads.clear()
    with pytest.raises(AuthorizationDenied):
        execute(p, engine, base, [])
    assert p.reader.call_count == 1


def test_complete_north_proof_and_revocation(north, engine):
    p = north
    assert p.wb.sources.catalog("m:alice") == (p.north,)
    base = release(p, p.form, "north")
    assert execute(p, engine, base, []) == "85.0000"
    assert execute(p, engine, base, [dict(property="d0", operator="eq", value="P-N")]) == "85.0000"
    for op, value in (("eq", "P-S"), ("in", ["P-N", "P-S"])):
        with pytest.raises(engine.DeError) as denied:
            execute(p, engine, base, [dict(property="d0", operator=op, value=value)])
        assert denied.value.code == "AUTHORIZATION_DENIED"
    assert all(call.args[2] == p.north for call in p.reader.call_args_list)
    assert p.reader.call_count == p.recorder.call_count == 2
    p.plants["alice"] = frozenset({"P-S"})
    with pytest.raises(AuthorizationDenied):
        execute(p, engine, base, [dict(property="d0", operator="eq", value="P-N")])
    assert p.reader.call_count == 2


def test_mixed_plant_is_refused_even_with_matching_content_digest(north, engine):
    p = north
    p.rows[-1]["plant_id"] = "P-S"
    p.catalog = [p.north.model_copy(update=dict(content_digest=digest(p.rows)))]
    base = release(p, p.form, "mixed")
    with pytest.raises(C2Error, match="FACT_MISMATCH"):
        execute(p, engine, base, [dict(property="d0", operator="eq", value="P-N")])
    p.recorder.assert_not_called()


def test_relabelling_the_same_rows_invalidates_the_proof(north, engine):
    p = north
    base = release(p, p.form, "label")
    p.catalog = [p.north.model_copy(update=dict(plant="P-S"))]
    p.plants["workbench"] = frozenset({"P-S"})
    with pytest.raises(AuthorizationDenied):
        execute(p, engine, base, [])
    p.reader.assert_not_called()


def test_grant_lost_during_read_produces_no_receipt(north, engine):
    p = north
    base = release(p, p.form, "north")

    def revoke(evidence, request, window):
        p.plants["workbench"] = frozenset()
        return p.authority.read(evidence, request)

    p.reader.side_effect = revoke
    with pytest.raises(AuthorizationDenied):
        execute(p, engine, base, [])
    p.recorder.assert_not_called()
