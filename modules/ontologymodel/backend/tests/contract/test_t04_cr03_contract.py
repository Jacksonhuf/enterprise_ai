"""v2 contract tests. Findings are isolated evidence, never a real D execution."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from backend.tests.contract.test_t04_metric_contract import MemoryRepository
from cognitive_platform.domains.b_cognition import b2_model as b, b2_rules as rules
from cognitive_platform.domains.b_cognition.b1_model import Limits, Member, package
from cognitive_platform.domains.b_cognition.b1_rdf import inspect_version
from cognitive_platform.domains.b_cognition.b2_mysql import _snapshot
from cognitive_platform.domains.b_cognition.b2_service import B2Service
from cognitive_platform.domains.g_governance.access_control import AccessControl
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.initialization.supply_chain import local_02_metrics as local
from scripts.initialization.supply_chain.initialize import MEMBER, ROOT


@pytest.fixture(scope="module")
def setup():
    _, data, old = local.inputs()
    values = local.rule_candidates(data, old)
    member = Member(MEMBER, (ROOT / "package/ontology" / MEMBER).read_bytes())
    packed, checksum, stage = package((member,), Limits())
    assert checksum == local.ap.DIGEST
    _, parsed = inspect_version(local.ap.VERSION, packed, stage, Limits())
    b1 = Mock()
    b1.read_search_index.return_value = parsed["entities"]
    return data, old, values, local.B1Search(b1)


@pytest.fixture
def env(setup):
    data, old, values, semantic = setup
    auth = local.DevelopmentAuthority("isolated", local.now() + timedelta(hours=1), lambda: False)
    repo = MemoryRepository()
    service = B2Service(repo, access=AccessControl(auth, auth), semantic=semantic, rule_identities=auth)
    refs = {}
    for name in local.RULE_ORDER:
        value = values[name]
        ref = refs[name] = local.reference(name, value)
        key = ref.key().scope()
        for action in ("create", "edit", "read"):
            auth.allow("b2." + action, "b2.definition", "b2/domain/" + value.domain, key, key + "/version/1",
                       key + "/version/2")
        row = service.create(auth.evidence, ref.key(), value)
        assert row.digest == ref.digest and row.readiness == "NOT_READY"
    contract = service.rule_contract(auth.evidence, refs["cr03"])
    return SimpleNamespace(service=service, auth=auth, evidence=auth.evidence, repo=repo, refs=refs, values=values,
                           contract=contract, old=old, oracle=data["scenarios/independent-oracle"]["SC-03"])


def test_exact_dag_mysql_codec_and_old_reader(env):
    assert set(env.contract.dependencies) == set(env.refs.values()) - {env.refs["cr03"]}
    for name in local.RULE_ORDER:
        ref, value = env.refs[name], env.values[name]
        assert _snapshot(dict(kind=ref.kind, object_id=name, revision=1, digest=ref.digest,
                              definition_json=value.model_dump_json())).definition == value
        assert env.service.create(env.evidence, ref.key(), value).revision == 1
        with pytest.raises(b.B2Error, match="WRITE_CONFLICT"):
            env.service.create(env.evidence, ref.key(), value.model_copy(update={"name": "different"}))
        if ref.kind == "RULE":
            with pytest.raises(ValidationError):
                b.RuleExpression.model_validate_json(value.expression.model_dump_json())
    expected = env.refs["cr03"]
    assert env.service.dependencies(env.evidence, expected.key(), 1).count(env.refs["alt-equivalent"]) == 1
    with pytest.raises(AuthorizationDenied):
        env.service.rule_contract(env.evidence, expected.model_copy(update={"digest": "0" * 64}))


def variant(env, **changes):
    expr = env.contract.expression.model_copy(update=changes)
    value = env.values["cr03"].model_copy(update={"expression": expr})
    ref = env.contract.reference
    row = env.service.edit(env.evidence, ref.key(), value, expected_revision=1)
    return env.service.rule_contract(env.evidence, ref.model_copy(update={"revision": 2, "digest": row.digest}))


def trace(contract, **changes):
    def findings(nodes):
        return tuple(rules.Finding(name=n.name, state=changes.get(n.name, "TRUE"), receipt="proof-" + n.name)
                     for n in nodes if not isinstance(n, b.Logic))
    return rules.EvidenceSummary(rule=contract.reference, scope_ref="checked-scope",
                                 applicability=findings(contract.expression.applies or ()),
                                 judgment=findings(contract.expression.decision))


def result(contract, **changes):
    return rules.summarize(contract, trace(contract, **changes))


@pytest.mark.parametrize("leaf", ["approved", "enough", "cert-validity", "contract-allows", "line-and-plant-match",
                                  "alternate-link", "alternative-from", "alternative-to-exclusive"])
def test_sc03_false_and_absence(env, leaf):
    base = result(env.contract)
    assert base.outcome == env.oracle["base"] and base.supports_hard_condition
    failed = result(env.contract, **{leaf: "FALSE"})
    assert failed.outcome == env.oracle["one_false"] and failed.counterevidence == (leaf,)
    empty = result(env.contract, **{leaf: "MISSING"})
    assert empty.outcome == env.oracle["one_missing"] and empty.missing == (leaf,)
    assert not failed.supports_hard_condition and not empty.supports_hard_condition


@pytest.mark.parametrize("name", ["cert-validity", "contract-allows"])
def test_sc03_each_child_required(env, name):
    contract = env.service.rule_contract(env.evidence, env.refs[name])
    assert contract.expression.applies is None
    for leaf in trace(contract).judgment:
        assert result(contract, **{leaf.name: "FALSE"}).outcome == "UNSATISFIED"
        assert result(contract, **{leaf.name: "MISSING"}).outcome == "UNKNOWN"


@pytest.mark.parametrize("state,key", [("FALSE", "not_applicable"), ("MISSING", "unknown_applicability")])
def test_only_applicable_branch_required(env, state, key):
    for contract in (env.contract, variant(env, policy="REQUIRE_COMPLETE")):
        summary = trace(contract, **{"substitution-applicable": state})
        with pytest.raises(b.B2Error, match="UNEXPECTED_JUDGMENT"):
            rules.summarize(contract, summary)
        conclusion = rules.summarize(contract, summary.model_copy(update={"judgment": ()}))
        assert conclusion.outcome == env.oracle[key]
        assert conclusion.supports_hard_condition == (state == "FALSE")


def test_policy_pinned_to_revision(env):
    strict = variant(env, policy="REQUIRE_COMPLETE")
    mixed = dict(approved="FALSE", enough="MISSING")
    for contract, key in ((env.contract, "mixed_kleene"), (strict, "mixed_require_complete")):
        conclusion = result(contract, **mixed)
        assert conclusion.outcome == env.oracle[key] and not conclusion.supports_hard_condition
        assert conclusion.missing == ("enough",) and conclusion.counterevidence == ("approved",)
    with pytest.raises(b.B2Error, match="EVIDENCE_VERSION"):
        rules.summarize(strict, trace(env.contract))
    assert env.service.rule_contract(env.evidence, env.refs["cr03"]) == env.contract
    with pytest.raises(ValidationError):
        rules.EvidenceSummary.model_validate(dict(trace(strict).model_dump(), policy="STRONG_KLEENE"))
    assert result(env.contract, approved="FALSE", enough="SKIPPED").outcome == "UNSATISFIED"
    for contract, status in ((strict, "FALSE"), (env.contract, "TRUE")):
        with pytest.raises(b.B2Error, match="INVALID_SHORT_CIRCUIT"):
            result(contract, approved=status, enough="SKIPPED")


def test_soft_pass_cannot_authorize_or_rescue_hard(env):
    soft = result(variant(env, constraint="SOFT"))
    assert soft.outcome == "SATISFIED" and not soft.supports_hard_condition
    assert not result(env.contract, enough="MISSING").supports_hard_condition


@pytest.mark.parametrize("failure", ["TIMEOUT", "CONFIG_ERROR", "INCOMPLETE_PAGE", "READ_ERROR"])
def test_sc08_errors_survive_decisive_false(env, failure):
    conclusion = result(env.contract, approved="FALSE", enough=failure)
    assert conclusion.outcome is None and not conclusion.supports_hard_condition
    assert conclusion.failures == (failure,) and conclusion.evidence is None
    with pytest.raises(AuthorizationDenied):
        result(env.contract, approved="DENIED", enough=failure)


def test_complete_empty_relation_only(env):
    assert result(env.contract, **{"alternate-link": "EMPTY"}).outcome == "UNSATISFIED"
    with pytest.raises(b.B2Error, match="EVIDENCE_SHAPE"):
        result(env.contract, **{"contract-allows": "EMPTY"})
    evidence = trace(env.contract)
    with pytest.raises(b.B2Error, match="EVIDENCE_SHAPE"):
        rules.summarize(env.contract, evidence.model_copy(update={"judgment": evidence.judgment[:-1]}))


def test_sc03_typed_parameters(env):
    args = {i.name: dict(datatype="string", value="key") for i in env.contract.expression.inputs}
    args.update(at=dict(datatype="date", value="2026-06-10"),
                need=dict(datatype="decimal", unit="EA", scale=4, value="20.0000"))
    assert env.contract.bind(args)["need"].value == "20.0000"
    for bad in (dict(args, policy="STRONG_KLEENE"), {}, dict(args, at=dict(datatype="date", value="2026-02-29")),
                dict(args, need=dict(args["need"], unit="kg")), dict(args, need=dict(args["need"], scale=2)),
                *(dict(args, need=dict(args["need"], value=x)) for x in (True, 20, 20.0, "20.0", "2e1", "20.00001"))):
        with pytest.raises(b.B2Error, match="INVALID_BINDING"):
            env.contract.bind(bad)


def test_sc06_room_date_occupancy_and_nested_logic():
    auth = local.DevelopmentAuthority("isolated", local.now() + timedelta(hours=1), lambda: False)
    semantic = Mock()
    service = B2Service(MemoryRepository(), access=AccessControl(auth, auth), semantic=semantic, rule_identities=auth)

    def field(name, kind="DATATYPE_PROPERTY"):
        return b.B1Reference(domain="facilities", model="facilities", version="1", digest="a" * 64,
                             iri="urn:facilities:" + name, kind=kind)

    subject = field("Room", "CLASS")
    semantic.unit.side_effect = lambda _, ref: SimpleNamespace(
        domains=(subject.iri,), ranges=("http://www.w3.org/2001/XMLSchema#" + (
            "date" if ref.iri.endswith("expires") else "integer"),))

    def save(name, value):
        ref = local.reference(name, value)
        key = ref.key().scope()
        for action in ("create", "read"):
            auth.allow("b2." + action, "b2.definition", "b2/domain/facilities", key, key + "/version/1")
        service.create(auth.evidence, ref.key(), value)
        return ref

    count = b.MetricExpression(grain=subject, inputs=(b.Input(name="max", datatype="integer"),),
                               numerator=b.Condition(left=b.FieldReference(field=field("people"), datatype="integer"),
                                                     operator="GT", right=b.Parameter(name="max")), aggregation="COUNT")
    metric = b.Metric(name="count", definition="crowded rooms", domain="facilities", population="rooms",
                      time_basis="today", conditions="occupied", unit="rooms", formula="count", expression=count)
    ref = save("crowded", metric)
    current = b.Comparison(name="valid", left=b.RuleAttribute(field=field("expires"), datatype="date"),
                           operator="GT", right=b.Parameter(name="day"))
    empty = b.Comparison(name="empty", left=b.RuleAttribute(field=field("people"), datatype="integer"),
                         operator="EQ", right=b.RuleLiteral(datatype="integer", value=0))
    crowded = b.Comparison(name="crowded", left=b.RuleMetric(reference=ref, datatype="integer", unit="rooms",
                                                            bindings=(("max", "limit"),)), operator="GT",
                            right=b.RuleLiteral(datatype="integer", unit="rooms", value=0))
    expr = b.EvidenceRule(schema_version=2, subject=subject, constraint="SOFT", applies=(current,),
                          inputs=(b.RuleInput(name="day", datatype="date"), b.RuleInput(name="limit", datatype="integer")),
                          decision=(empty, crowded, b.Logic(name="quiet", op="NOT", children=("crowded",)),
                                    b.Logic(name="ok", op="OR", children=("empty", "quiet"))))
    rule = b.Rule(name="usable", definition="room use", domain="facilities", applicability="current",
                  decision="empty or quiet", outcomes="advisory", expression=expr)
    contract = service.rule_contract(auth.evidence, save("room", rule))
    assert contract.dependencies == (ref,)
    for i, a in enumerate(("FALSE", "MISSING", "TRUE")):
        for j, c in enumerate(("FALSE", "MISSING", "TRUE")):
            assert result(contract, empty=a, crowded=c).outcome == ("UNSATISFIED", "UNKNOWN", "SATISFIED")[max(i, 2-j)]
    assert result(contract, empty="TRUE", crowded="SKIPPED").outcome == "SATISFIED"
    wrong = crowded.model_copy(update={"left": crowded.left.model_copy(update={"bindings": (("max", "day"),)})})
    with pytest.raises(b.B2Error, match="INVALID_BINDING"):
        save("wrong", rule.model_copy(update={"expression": expr.model_copy(update={"decision": (wrong,)})}))


@pytest.mark.parametrize("principal", ["user", "app"])
def test_sc08_dependency_access_and_revocation(env, principal):
    target = env.refs["cert-validity"].key().scope() + "/version/1"
    grants = env.auth.policy[getattr(env.auth, principal)]
    key = ("b2.read", "b2.definition")
    grants[key] -= {target}
    with pytest.raises(AuthorizationDenied):
        env.service.rule_contract(env.evidence, env.refs["cr03"])
    grants[key] |= {target}
    env.auth.revoked = lambda: True
    with pytest.raises(AuthorizationDenied):
        env.service.rule_contract(env.evidence, env.refs["cr03"])


def test_sc08_changed_identity_and_no_trusted_binding(env):
    env.service._rule_identities = None
    with pytest.raises(AuthorizationDenied):
        env.service.rule_contract(env.evidence, env.refs["cr03"])
    env.service._rule_identities = Mock()
    env.service._rule_identities.authenticate.side_effect = [env.auth.authenticate(env.evidence), None]
    with pytest.raises(AuthorizationDenied):
        env.service.rule_contract(env.evidence, env.refs["cr03"])


def test_static_misbindings(env):
    nodes = env.contract.expression.decision
    status, _, link, _, _, enough, cert = nodes[:7]
    for broken, code in (
        (status.model_copy(update={"left": status.left.model_copy(update={"datatype": "date"})}), "INVALID_FIELD_TYPE"),
        (link.model_copy(update={"target": env.contract.expression.subject}), "INVALID_RELATION"),
        (enough.model_copy(update={"left": enough.left.model_copy(update={"unit": "kg"})}), "INVALID_FIELD_TYPE"),
        (enough.model_copy(update={"right": b.Parameter(name="at")}), "INVALID_OPERAND"),
        (cert.model_copy(update={"bindings": ()}), "INVALID_BINDING"),
        (cert.model_copy(update={"reference": cert.reference.model_copy(update={"digest": "a"*64})}),
         "REFERENCE_UNAVAILABLE"),
        (b.Logic(name="cycle", op="NOT", children=("cycle",)), "INVALID_EXPRESSION"),
    ):
        with pytest.raises(b.B2Error, match=code):
            variant(env, decision=(broken,))
    with pytest.raises(AuthorizationDenied):
        variant(env, decision=(cert.model_copy(update={"reference": cert.reference.model_copy(update={"revision": 2})}),))
    for op in ("SQL", "SPARQL", "CYPHER", "PYTHON", "LLM", "SERVICE"):
        with pytest.raises(ValidationError):
            b.EvidenceRule.model_validate(dict(env.contract.expression.model_dump(), decision=({"op": op},)))
    assert env.repo.get(env.refs["cr03"].key()).revision == 1


def test_hard_cannot_embed_soft(env):
    cert = env.contract.expression.decision[-3]
    child = env.values["cert-validity"]
    soft = child.model_copy(update={"expression": child.expression.model_copy(update={"constraint": "SOFT"})})
    row = env.service.edit(env.evidence, cert.reference.key(), soft, expected_revision=1)
    ref = cert.reference.model_copy(update={"revision": 2, "digest": row.digest})
    with pytest.raises(b.B2Error, match="INVALID_REFERENCE"):
        variant(env, decision=(cert.model_copy(update={"reference": ref}),))


def test_exact_paths_repeat_budget_and_cycle(env, monkeypatch):
    rows = {}
    original = env.values["cert-validity"]

    def store(name, *refs, rev=1):
        value = original.model_copy(update={"references": refs})
        ref = local.reference(name, value).model_copy(update={"revision": rev})
        rows[ref] = b.Snapshot(ref.key(), rev, ref.digest, value)
        return ref

    def validate(ref):
        return rules.validate_rule(rows[ref].definition, lambda r: env.service._semantic.unit(env.evidence, r),
                                   rows.__getitem__)

    a = store("a")
    middle = store("b", a)
    assert validate(store("a", middle, rev=2)) == (middle, a)
    assert validate(store("reused", middle, middle)) == (middle, a)
    wide = store("shared", *(a,) * 16)
    with pytest.raises(b.B2Error, match="RULE_BUDGET"):
        validate(store("fanout", *(wide,) * 4))
    deep = a
    for i in range(9):
        deep = store("level" + str(i), deep)
    with pytest.raises(b.B2Error, match="RULE_BUDGET"):
        validate(deep)
    # Corrupt fixture with an exact back edge. Isolate the cycle check from the independent hash guard.
    cycle = rows[a].definition.model_copy(update={"references": (middle,)})
    rows[a] = b.Snapshot(a.key(), 1, a.digest, cycle)
    with pytest.raises(b.B2Error, match="REFERENCE_UNAVAILABLE"):
        validate(middle)
    monkeypatch.setattr(rules, "fingerprint", lambda d: a.digest if d is cycle else b.fingerprint(d))
    with pytest.raises(b.B2Error, match="INVALID_REFERENCE"):
        validate(middle)


def test_cleanup_separates_column_privilege_and_checks_actual_grants(monkeypatch):
    admin = Mock(side_effect=[None, ValueError(), None])
    monkeypatch.setattr(local, "admin", admin)
    monkeypatch.setattr(local.ap, "grants", Mock(side_effect=[{"original"}, {"residual"}]))
    rights = {"b2_object": "INSERT, UPDATE (object_id)", "b2_version": "INSERT"}
    local.restore_grants(None, {"original"}, local.TABLES, rights, "isolated")
    assert [call.args[0].split(" ON ")[0] for call in admin.call_args_list] == [
        "REVOKE INSERT", "REVOKE INSERT", "REVOKE UPDATE (object_id)"]
    admin.side_effect = None
    with pytest.raises(ValueError, match="permissions"):
        local.restore_grants(None, {"original"}, local.TABLES, rights, "isolated")


def test_and_all_truth_pairs(env):
    for i, left in enumerate(("FALSE", "MISSING", "TRUE")):
        for j, right in enumerate(("FALSE", "MISSING", "TRUE")):
            assert result(env.contract, approved=left, enough=right).outcome == (
                "UNSATISFIED", "UNKNOWN", "SATISFIED")[min(i, j)]


def test_v1_fixed_digest_and_v2_does_not_fit_old_projection(env):
    from cognitive_platform.domains.a_assets.a4_consumer import Parameter
    from scripts.initialization.supply_chain.knowledge.payloads import otd_expression

    old = env.old["cr03"].model_copy(update={"expression": otd_expression(local.ap.candidate().b1)[1]})
    digest = "73ddb7f14b94f45a1f22f5611a085646e7a9273e807cf6452ec35981f1a2b7ee"
    row = _snapshot(dict(object_id="legacy", kind="RULE", revision=1, digest=digest,
                         definition_json=old.model_dump_json()))
    assert row.definition == old and row.definition.expression.missing == "UNDETERMINED"
    assert row.definition.expression.abnormal_when == old.expression.abnormal_when
    with pytest.raises(b.B2Error, match="STORAGE_ERROR"):
        _snapshot(dict(object_id="legacy", kind="RULE", revision=1, digest=digest,
                       definition_json=env.values["cr03"].model_dump_json()))
    with pytest.raises(ValidationError):
        Parameter.model_validate(env.contract.expression.inputs[-1].model_dump(include={"name", "datatype"}))


def test_no_direct_or_unavailable_identity(env):
    from cognitive_platform.shared.security_context import CallMode, SecurityContext

    env.service._rule_identities = Mock()
    env.service._rule_identities.authenticate.side_effect = [
        SecurityContext(CallMode.DIRECT, env.auth.user, source="fixture"), TimeoutError()]
    for _ in range(2):
        with pytest.raises(AuthorizationDenied):
            env.service.rule_contract(env.evidence, env.refs["cr03"])


def test_sc08_mid_read_dependency_scope_revoked(env, monkeypatch):
    original = env.service.get

    def read(*args, **kwargs):
        row = original(*args, **kwargs)
        if row.key == env.refs["contract-allows"].key():
            env.auth.policy[env.auth.app]["b2.read", "b2.definition"] -= {env.refs["alt-equivalent"].key().scope()}
        return row

    monkeypatch.setattr(env.service, "get", read)
    with pytest.raises(AuthorizationDenied):
        env.service.rule_contract(env.evidence, env.refs["cr03"])


def test_expression_tree_budget_and_duplicate_children(env):
    leaf = env.contract.expression.decision[0]
    nodes = [leaf]
    for i in range(8):
        nodes.append(b.Logic(name=f"level{i}", op="NOT", children=(nodes[-1].name,)))
    with pytest.raises(b.B2Error, match="RULE_BUDGET"):
        variant(env, decision=tuple(nodes))
    with pytest.raises(b.B2Error, match="INVALID_EXPRESSION"):
        variant(env, decision=(leaf, b.Logic(name="both", op="AND", children=(leaf.name, leaf.name))))


@pytest.mark.parametrize("change,index,expected", [
    ({"bom_line_id": "other"}, 0, False), ({"effective_to": "2026-06-10"}, 0, False),
    ({"on_hand_qty": 39}, 1, False), ({"unit": "kg"}, 1, "INCOMPATIBLE_UNIT"),
    ({"purpose": "other"}, 2, False), ({"valid_to": "2026-06-10"}, 2, False),
    ({"qualification_id": "different"}, 2, None), ({"customer_id": "other"}, 3, None),
    ({"allows_substitution": 0}, 3, False), ({"valid_from": "2026-06-11"}, 3, None),
    ({"duplicate": True}, 3, None),
])
def test_sc03_independent_exceptions_in_memory_only(change, index, expected):
    manifest, data, _ = local.inputs()
    rows = local.build_rows(manifest["observation"])
    request = data["scenarios/scenarios"]
    table, key, identity = (
        ("bom_alternatives", "alternative_id", "ALT-01"), ("inventory", "inventory_id", "INV-07"),
        ("quality_certifications", "cert_id", "CERT-01"), ("customer_contracts", "contract_version_id", "CV-01")
    )[index]
    row, = (r for r in rows[table] if r[key] == identity)
    if "duplicate" in change:
        rows[table].append(dict(row, contract_version_id="second"))
    else:
        row.update(change)
    if expected == "INCOMPATIBLE_UNIT":
        with pytest.raises(ValueError, match=expected):
            local.scenarios.alternative_facts(rows, request["SC-03"], request["SC-02"])
    else:
        four, _ = local.scenarios.alternative_facts(rows, request["SC-03"], request["SC-02"])
        assert four[index] is expected
        oracle = data["scenarios/independent-oracle"]["SC-03"]
        assert local.scenarios.evaluate_alternative(four) == oracle["one_missing" if expected is None else "one_false"]
