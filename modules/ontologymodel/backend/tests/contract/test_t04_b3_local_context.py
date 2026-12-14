"""B3 owner/reader boundaries. All cross-method versions below belong to the isolated gallery fixture."""

from dataclasses import replace
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from backend.tests.contract.test_a4_consumer_bundle import (
    ACTION, DECISION, EXPERIENCE, JUDGMENT, METHOD, TERM, add_asset, host, request,
)
from backend.tests.contract.test_t04_cr03_contract import env, setup
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.a4_bundle import _coverage
from cognitive_platform.domains.a_assets.a4_model import A4Error, ContextBudget, ContextReference, KnowledgeQuery
from cognitive_platform.domains.a_assets.be13_professional import ReferenceReader
from cognitive_platform.domains.b_cognition import b3_model as b3, b32_model as m
from cognitive_platform.domains.b_cognition.b32_mysql import _snapshot
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.initialization.supply_chain import local_02_knowledge as local


@pytest.mark.parametrize("asset", [EXPERIENCE, METHOD, JUDGMENT, DECISION, ACTION])
def test_five_unchanged_legacy_documents(host, asset):
    service, evidence = host.providers.a4._service, host.scene.security.first
    version = host.scene.lifecycle.latest(asset).version
    row = service._knowledge(SimpleNamespace(need=lambda f, *a: f(evidence, *a)), version)
    kind = getattr(row, "kind", "B3.2")
    payload = row.definition.model_dump_json()
    assert '"basis":' not in payload and '"local":' not in payload
    assert _snapshot(kind, (row.object_id, 1, row.digest, payload)) == row
    with pytest.raises(m.B32Error, match="STORAGE_ERROR"):
        _snapshot(kind, (row.object_id, 1, "0" * 64, payload))
    assert request(host, asset).status_code == 200


def target(row, field="S1", kind="STEP"):
    return m.B3Reference(kind="B3.2", object_id=row.object_id, revision=row.revision,
                         digest=row.digest, local=m.LocalUnit(kind=kind, local_id=field))


def use(row, field="S1", kind="STEP", **kwargs):
    return m.ReferenceUse(target=target(row, field, kind), position="asset", purpose="Review the gallery",
                          mode="EXACT", **kwargs)


@pytest.fixture
def gallery(host, monkeypatch):
    scene, service = host.scene, host.providers.a4._service
    evidence = scene.security.first
    methods = service._b3.for_kind("B3.2")
    method = methods.get(evidence, scene.lifecycle.latest(METHOD).version.key.ref.object_id, revision=1)
    example = service._b3.for_kind("B3.1").get(evidence, scene.lifecycle.latest(EXPERIENCE).version.key.ref.object_id, revision=1)
    rows = {}

    def add(kind, identity, value):
        category = service._b3.for_kind(kind)
        if kind not in rows:
            rows[kind] = {}
            with category._repository.transaction(readonly=True) as store:
                previous = store.get
                monkeypatch.setattr(store, "get", lambda key, rev: rows[kind].get((key, rev)) or previous(key, rev))
        asset_id = f"{identity:032x}"
        key = f"gallery-{identity}"
        digest = b3.fingerprint(kind, value)
        row = b3.snapshot(kind, key, 1, digest, value)
        rows[kind][key, 1] = row
        ref = ProfessionalRef(AssetKind.B32_METHOD if kind == "B3.2" else AssetKind.B31_EXPERIENCE, key)
        add_asset(scene, asset_id, ref, digest, value.name)
        return asset_id, row

    def source(*uses):
        value = example.definition.model_copy(update={"references": uses})
        return add("B3.1", 201, value)

    def read(*roots, **options):
        return service.get_context_bundle(evidence, KnowledgeQuery(tuple(
            ContextReference(key) if isinstance(key, str) else key for key in roots), **options))

    return SimpleNamespace(method=method, service=service, evidence=evidence, add=add, source=source, read=read)


def body(result, asset):
    return next(i["professional"]["definition"] for i in result["contents"] if i["reference"]["asset_id"] == asset)


@pytest.mark.parametrize("field,kind,expected", [
    ("S1", "STEP", ["S1"]), ("P1", "PERSPECTIVE", ["S1"]), ("S2", "STEP", ["S1", "S2"]),
])
def test_cross_category_exact_local_read(gallery, host, field, kind, expected):
    g = gallery
    root, row = g.source(use(g.method, field, kind))
    assert _snapshot("B3.1", (row.object_id, 1, row.digest, row.definition.model_dump_json())) == row
    result = g.read(root, TERM, depth=2)
    method = body(result, METHOD)
    assert [s["id"] for s in method["steps"]] == expected and method["limitations"]
    assert any(i["reference"]["asset_id"] == TERM for i in result["contents"])
    assert result["relations"][0]["target_local"] == {"schema_version": 1, "kind": kind, "local_id": field}
    assert result["relations"][0]["target"]["exact_reference"]["digest"] == g.method.digest
    assert "METHOD_SCOPE" in result["limits"] and result["execution_readiness"] == "UNKNOWN"
    if field == "S2":
        assert result["dependency_coverage"] == "PENDING"
    else:
        assert "S2" not in json.dumps(result)
    old = request(host, root)
    assert old.status_code == 503 and old.headers["cache-control"] == "no-store" and field not in old.text


def test_same_local_id_different_owners_and_merged_roots(gallery):
    g = gallery
    second, method = g.add("B3.2", 202, g.method.definition.model_copy(update={"name": "Annex"}))
    source, _ = g.source(use(g.method), use(method))
    result = g.read(source, ContextReference(METHOD, steps=("S1",)), METHOD, second, depth=2)
    assert body(result, METHOD)["name"] != body(result, second)["name"]
    assert len(result["primary"]) == 3 and len(body(result, METHOD)["steps"]) == 2
    assert len([i for i in result["contents"] if i["reference"]["asset_id"] == METHOD]) == 1
    assert len(body(g.read(source, depth=2), second)["steps"]) == 1
    partial = g.read(source, ContextReference(METHOD, steps=("S1",)), depth=0)
    assert partial["dependency_coverage"] == "INCOMPLETE"


def test_local_ref_never_broadens_to_another_step(gallery):
    g = gallery
    source, _ = g.source(use(g.method, "S2"))
    result = g.read(source, ContextReference(METHOD, steps=("S1",)), depth=0)
    assert result["dependency_coverage"] == "INCOMPLETE"
    assert not result["relations"][0]["included"] and len(body(result, METHOD)["steps"]) == 1


@pytest.mark.parametrize("changes", [dict(revision=9), dict(digest="9" * 64), dict(object_id="other"),
                                    dict(local=m.LocalUnit(kind="PERSPECTIVE", local_id="S1")),
                                    dict(local=m.LocalUnit(kind="STEP", local_id="deleted"))])
def test_no_local_rebinding_or_hidden_identity(gallery, host, changes):
    g = gallery
    selector = target(g.method).model_copy(update=changes)
    root, _ = g.source(use(g.method).model_copy(update={"target": selector}))
    with pytest.raises((AuthorizationDenied, A4Error)) as error:
        g.read(root)
    assert selector.local.local_id not in str(error.value)
    assert "deleted" not in request(host, root).text


def test_local_requires_exact_and_structured_owner(gallery):
    selector = target(gallery.method)
    with pytest.raises(ValidationError):
        m.ReferenceUse(target=selector, purpose="unproven switch")
    with pytest.raises(ValidationError):
        m.B3Reference.model_validate(dict(selector.model_dump(), kind="B3.1"))
    with pytest.raises(ValidationError):
        m.LocalUnit(kind="STEP", local_id=0)
    with pytest.raises(ValidationError):
        m.ReferenceUse(target=dict(source="E", object_id="action"), purpose="service")


def test_conditions_bind_formal_rule_inputs_and_evidence(env, gallery):
    rule = env.contract
    basis = m.ConditionBasis(rule=rule.reference, inputs=tuple(i.name for i in rule.expression.inputs),
                             evidence=(rule.expression.decision[0].name,))
    authority = ReferenceReader(b1=None, semantic=None, b2=env.service, c1=None)
    authority.check_condition(env.evidence, basis)
    for update in (dict(inputs=("other",)), dict(evidence=("fabricated",))):
        with pytest.raises(m.B32Error):
            authority.check_condition(env.evidence, basis.model_copy(update=update))
    linked = use(gallery.method, necessity="CONDITIONAL", condition="Eligibility confirmed", basis=basis)
    assert linked.criterion().target == rule.reference and linked.criterion().necessity == "REQUIRED"
    root, _ = gallery.source(linked)
    with pytest.raises((AuthorizationDenied, A4Error)):
        gallery.read(root)  # Candidate CR-03 has no formal gallery binding.


def test_authorization_before_disclosure_and_budgets(gallery, host):
    root, _ = gallery.source(use(gallery.method))
    for limits in [dict(units=1), dict(relations=1), dict(response_bytes=64)]:
        with pytest.raises(A4Error, match="RESPONSE_LIMIT"):
            gallery.read(root, depth=2, budget=ContextBudget(**limits))
    for principal in ("first", "offline-app"):
        host.scene.security.denied.add((principal, "a4.associations.read"))
        with pytest.raises(AuthorizationDenied):
            gallery.read(root)
        host.scene.security.denied.clear()


def test_condition_cycle_only_when_triggered(gallery):
    local_unit = target(gallery.method).local.model_dump()
    edges = [dict(source=dict(asset_id=a), target=dict(asset_id=b), role="PROFESSIONAL_DEPENDENCY",
                  position="S1", necessity="CONDITIONAL", condition_state="REQUIRED", included=True,
                  target_local=local_unit) for a, b in (("a", "b"), ("b", "a"))]
    document = dict(contents=[], relations=edges, limits=[])
    methods = {name: (gallery.method.definition, {"P1", "S1"}) for name in ("a", "b")}
    with pytest.raises(A4Error, match="UNAVAILABLE"):
        _coverage(document, methods)
    edges[1]["condition_state"] = "PENDING"
    _coverage(document, methods)
    assert document["dependency_coverage"] == "PENDING"
    edges[1].update(condition_state="REQUIRED", position="S2")
    _coverage(document, methods)
    assert document["dependency_coverage"] == "COVERED"


def test_real_seed_inventory_and_independent_oracle():
    _, data, _ = local.mg.inputs()
    seeds = data["knowledge/seeds"]
    assert len(set(data["knowledge/order"])) == 41
    assert set(local.candidates(data)[0]) == {"supply-risk", "follow-up"}
    expected = data["scenarios/independent-oracle"]["SC-05"]
    method = next(i for i in seeds["assets"] if i["id"] == data["scenarios/scenarios"]["SC-05"]["method"])
    steps = tuple(m.Step.model_validate_json(json.dumps(i)) for i in method["steps"])
    assert [i.id for i in steps] == expected["local_steps"]
    definition = SimpleNamespace(steps=steps, perspectives=[SimpleNamespace(id="supply")])
    _, positions = m.method_scope(definition, ("S04",))
    assert positions == {"supply", "S01", "S02", "S03", "S04"}
    links = [i for i in seeds["dependencies"] if i["from"] == method["id"] and i["position"] in positions]
    assert set(expected["public"]) <= {i["to"] for i in links if i["necessity"] == "REQUIRED"}
    assert [i["to"] for i in links if i["necessity"] == "CONDITIONAL"] == [expected["conditional"]]


def test_precise_local_activation_checks_only_applicable_positions(gallery):
    g = gallery
    methods = g.service._b3.for_kind("B3.2")
    dependencies = methods.dependencies(g.evidence, g.method.object_id, 1, g.method.digest,
                                        local=target(g.method).local)
    assert [(u.position, u.necessity) for u in dependencies] == [("method", "REQUIRED")]
    uses = methods.dependencies(g.evidence, g.method.object_id, 1, g.method.digest,
                                local=target(g.method, "S2").local)
    assert {u.position for u in uses} == {"method", "S2"}
    with pytest.raises(ValidationError):
        use(g.method, necessity="CONDITIONAL", condition="unverified")


def test_old_selector_cannot_follow_changed_meaning(gallery, host):
    g = gallery
    root, _ = g.source(use(g.method))
    g.read(root)
    prior = host.scene.lifecycle.latest(METHOD)
    changed = g.method.definition.model_copy(update={"definition": "A different procedure"})
    version = replace(prior.version, key=replace(prior.version.key, version="2"),
                      lifecycle_revision=2, digest=b3.fingerprint("B3.2", changed))
    host.scene.lifecycle.append(replace(prior, revision=2, version=version))
    with pytest.raises(AuthorizationDenied):
        g.read(root)


def test_b3_review_revoked_while_reading(gallery, monkeypatch):
    g = gallery
    root, _ = g.source(use(g.method))
    source = g.service._approvals._b3_reviews
    review = source.read
    calls = []

    def revoke(evidence, reference):
        calls.append(reference)
        return review(evidence, reference) if len(calls) == 1 else None

    monkeypatch.setattr(source, "read", revoke)
    with pytest.raises(AuthorizationDenied):
        g.read(root)


def test_bounded_repeated_expansions(gallery):
    g = gallery
    roots = []
    for key in range(210, 213):
        uses = tuple(use(g.method).model_copy(update={"purpose": f"reference {i}"}) for i in range(24))
        row = g.service._b3.for_kind("B3.1").get(g.evidence, "museum-b31_experience", revision=1)
        asset, _ = g.add("B3.1", key, row.definition.model_copy(update={"references": uses}))
        roots.append(asset)
    with pytest.raises(A4Error, match="RESPONSE_LIMIT"):
        g.read(*roots)


def test_old_reader_denies_new_target_even_if_nested_in_optional(gallery, host):
    g = gallery
    root, _ = g.source(use(g.method, necessity="OPTIONAL"))
    assert METHOD not in json.dumps(g.read(root))
    assert request(host, root).status_code == 503
    result = g.read(root, include_optional=True)
    assert body(result, METHOD)["steps"][0]["id"] == "S1"
