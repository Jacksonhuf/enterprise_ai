"""Offline contracts and independent acceptance checks. No service or Windows login required."""

from types import SimpleNamespace as NS

import pytest

from cognitive_platform.domains.a_assets import a4_consumer
from cognitive_platform.domains.c_resources import c2_reviewed as projection
from scripts.initialization.supply_chain import local_02_supply as s, local_02_evidence as graph
from scripts.initialization.supply_chain import local_02_collections as stock


def test_versions_are_additive_and_local_requirements_are_preserved():
    _, data, values = s.mg.inputs()
    prior, refs, bodies = s.definitions(data, values)
    for name, old_digest in zip(s.REVISE, (
        "086e0d5bfc678dce6f6f805b3b7521c04f70c9cbccc54657856b4983c16e5c30",
        "3f948829eed8e48bb111bff709c582e603bda07a8706fd0b7caab4e34f2e5563",
        "aee3d57263c507b9bca7de013ceca3e4cdda196764d7416eb11e4513389cb9a9",
    ), strict=True):
        assert s.mg.reference(name, prior[name]).digest == old_digest
        assert '"calculation"' not in prior[name].model_dump_json()
        assert refs[name].revision == 2 and refs[name].digest != old_digest
        assert type(bodies[name]).model_validate_json(bodies[name].model_dump_json()) == bodies[name]
    assert all(refs[n].revision == 1 for n in (*s.NEW, *s.KNOWLEDGE))
    assert bodies["projected-availability"].calculation.operands == tuple(stock.FIELDS)
    assert next(n.left.reference for n in bodies["cr03"].expression.decision if n.name == "enough") == refs["alt-equivalent"]
    edge = bodies["select-alternative"].references[-1]
    assert (edge.position, edge.necessity, edge.target) == ("asset", "REQUIRED", refs["cr03"])
    method = bodies["readiness-method"].references
    assert [(e.position, e.necessity, e.target) for e in method[-4:]] == [
        ("S04", "CONDITIONAL", refs["cr03"]), ("S05", "CONDITIONAL", refs["select-alternative"]),
        ("S05", "OPTIONAL", refs["supply-risk"]), ("S06", "OPTIONAL", refs["follow-up"])]
    assert {e.target.object_id for e in method if e.position != "method" and e.necessity == "REQUIRED"} == {
        *s.NEW, "projected-availability"}


@pytest.mark.parametrize("op,slots,scale", [
    ("SUM_DIFFERENCE_PLUS_SUM", ("x", "x", "z"), 2), ("CONVERT_NET", ("a", "b", "c"), 4),
    ("CUSTOM", ("a", "b"), 4), ("POSITIVE_DIFFERENCE", ("a", "b"), 13)])
def test_reject_unbounded_or_ambiguous_calculations(op, slots, scale):
    with pytest.raises(ValueError):
        s.b.QuantityCalculation(operation=op, operands=slots, scale=scale)


def test_v1_cannot_silently_drop_quantity_requirements():
    _, data, values = s.mg.inputs()
    prior, _, bodies = s.definitions(data, values)
    name = "projected-availability"
    legacy = a4_consumer._professional("B2_METRIC", {"definition": prior[name].model_dump()})
    assert "calculation" not in legacy
    with pytest.raises(a4_consumer.A4Error) as exc:
        a4_consumer._professional("B2_METRIC", {"definition": bodies[name].model_dump()})
    assert exc.value.code == "UNAVAILABLE"


def test_fact_call_replay_is_refused_before_read(tmp_path):
    owner = stock.Collections.__new__(stock.Collections)
    owner.host = NS(file=lambda name: tmp_path / name)
    owner.permit = lambda *_: None
    owner.recorded = None
    request = NS(call_id="a" * 32)
    owner.request = lambda: NS(model_copy=lambda **kwargs: request)
    owner.host.file("facts-" + request.call_id).touch()
    with pytest.raises(stock.AuthorizationDenied):
        owner.resolve(None, None, request)
    with pytest.raises(stock.AuthorizationDenied):
        owner.resolve(None, None, NS(call_id="../other"))


def test_one_bounded_root_and_no_unreviewed_projection():
    m = s.mg.ap.candidate()
    root, field = m.items
    x = root.model_copy(update=dict(item_id="x", iri="urn:x", resource_id="lab",
                                   keys=("sample",), template="https://example.invalid/lab/{sample}"))
    y = field.model_copy(update=dict(item_id="y", iri="urn:y", subject="x", column="zone"))
    mapping = m.model_copy(update={"items": (*m.items, x, y)})
    config = NS(terms=[NS(item=i.item_id, iri=i.iri, predicate_kind=i.kind) for i in mapping.items])
    part, iri, query = projection.fact_projection(config, mapping, "lab", "sample-3", "zone", "west")
    assert part.items == (x, y) and iri.endswith("/sample-3") and root.iri not in query
    assert 'FILTER (?zone = "west")' in query and query.endswith("LIMIT 2")
    for params in (("lab", "sample-3", "zone", '"'), ("lab", "*", "zone", "west"),
                   ("lab", "sample-3", "unknown", "west"), ("missing", "a", "zone", "west")):
        with pytest.raises(projection.C2Error):
            projection.fact_projection(config, mapping, *params)
    config.terms.pop()
    with pytest.raises(projection.C2Error):
        projection.fact_projection(config, mapping, "lab", "sample-3", "zone", "west")


def test_key_pages_do_not_collapse_equal_values_and_attest_empty():
    m = stock.Collections.__new__(stock.Collections)
    m.item = "lab"
    m.dims = (("zone", "west"),)
    m.requested = NS(unit="kg", grain="sample", date_role="OBSERVATION", observed_at=s.now())
    rows = [m.row("inbound", name, "2.50") for name in ("x", "y")]
    pages = stock.pages("inbound", rows, "test")
    assert pages[0].next_cursor == pages[1].cursor and pages[1].next_cursor is None
    assert pages[0].first_key != pages[1].first_key
    assert all(p.content_digest == p.page_digest for p in pages)
    empty, = stock.pages("inbound", [], "test")
    assert empty.next_cursor is empty.first_key is empty.last_key is None and empty.rows == ()
    with pytest.raises(ValueError):
        m.row("inbound", "z", "1.00001")


@pytest.fixture
def sample():
    _, proj, _, _, data = graph.graph.inputs()
    prior, _ = graph.graph.selection(proj, dict(relation="has_line_alternative", keys=["BL-02", "ALT-01", "ALT-02"],
        directions=["OUT", "IN"], depth=1, bytes=8192, seconds=15), data)
    grants = graph.slices(data, proj, prior)
    assert len(grants) == 6 and all(g.key.mapping_id == graph.TARGET and g.directions == ("OUT",) for g in grants)
    properties = {node["iri"]: node["properties"] for node in proj["nodes"]}
    values = {}
    for grant in grants:
        for iri, label, pk, key in grant.nodes:
            for owner, field, kind in grant.fields:
                if owner == label:
                    assert field != pk
                    values.setdefault(key, {})[field] = properties[iri][field]
    before = {"order": ["SO-001", "C01", "P001", "P-N", "60", "EA"]}
    for node in proj["nodes"]:
        if node["source"]["key"] in values:
            before[node["source"]["table"]] = [{k: str(v) for k, v in node["properties"].items()}]
    dims = (("item", "M005"), ("plant", "P-N"), ("need-date", s.READ["demand"]))
    rows = [NS(name=n, rows=[NS(value=v, key=(("inventory_id", "INV-07"),), unit="EA", dimensions=dims)])
            for n, v in (("on_hand", "48"), ("reserved", "0"))]
    parts = [*rows, NS(name="inbound", rows=[])]
    for part in parts:
        part.evidence_ref = "verified." + part.name
    return values, before, NS(collections=parts, evidence_ref="verified"), data["scenarios/scenarios"]["SC-03"]


def test_four_way_with_separate_graph_keys(sample):
    graph.acceptance(*sample)


def test_empty_inbound_needs_its_own_receipt(sample):
    sample[2].collections[-1].evidence_ref = ""
    with pytest.raises(ValueError, match="Missing stock coverage"):
        graph.acceptance(*sample)


@pytest.mark.parametrize("change", ["contract", "unit", "day", "association", "purpose", "supplier", "approval"])
def test_four_way_mismatch_fails_closed(sample, change):
    values, before, facts, scenario = sample
    if change == "contract":
        rows = before["customer_contracts"]
        rows.append(dict(rows[0], contract_version_id="other"))
    elif change == "unit":
        facts.collections[0].rows[0].unit = "kg"
    else:
        name, field, value = {
            "day": ("ALT-01", "effective_to", scenario["at"]), "association": ("ALT-01", "bom_line_id", "other"),
            "purpose": ("CERT-01", "purpose", "other"), "supplier": ("QUAL-01", "supplier_id", "other"),
            "approval": ("CV-01", "allows_substitution", 0)}[change]
        values[name][field] = value
        for table in s.mg.ERP:
            if field in before[table][0]:
                before[table][0][field] = str(value)
    with pytest.raises(ValueError, match="Wrong stock|Independent evidence mismatch"):
        graph.acceptance(*sample)
