"""Isolated contracts only. Real executions use the opt-in Windows runner."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from cognitive_platform.domains.a_assets.be11_professional import B2Approval
from cognitive_platform.domains.b_cognition import b2_model as b
from cognitive_platform.domains.b_cognition.b2_reviews import ReviewAuthority, ReviewDecision, ReviewGrant
from cognitive_platform.domains.c_resources import c2_reviewed as adapter
from cognitive_platform.domains.c_resources.c2_model import C2Error, QueryTerm
from scripts.initialization.supply_chain import local_02_result as local


@pytest.mark.parametrize("kind", ["RULE", "METRIC"])
@pytest.mark.parametrize("fault", [None, "wrong-id", "revision", "digest", "rejected", "revoked", "expired",
                                    "late", "future", "head", "forged", "missing", "storage", "reviewer", "app"])
def test_common_latest_decision(kind, fault):
    now = local.now()
    at = now - timedelta(minutes=1)
    ref = b.B2Reference(kind=kind, object_id="example", revision=1, digest="1" * 64)
    grant = ReviewGrant(reference=ref, reviewer="2" * 64, client="3" * 64, client_kind="application",
                        issued=at, deadline=at + timedelta(seconds=30), expires=now + timedelta(minutes=1),
                        scope="4" * 64)
    decision = ReviewDecision(grant_digest=b.fingerprint(grant), revision=2, decided=at,
                              outcome="REJECTED" if fault == "rejected" else "APPROVED", evidence_ref="demo")
    if fault == "late":
        decision = decision.model_copy(update={"decided": grant.deadline})
    if fault in ("reviewer", "app"):
        grant = grant.model_copy(update={"reviewer" if fault == "reviewer" else "client": "5" * 64})
    if fault == "forged":
        decision = decision.model_copy(update={"grant_digest": "9" * 64})
    head = "0" * 64 if fault == "head" else b.fingerprint(decision)
    latest = Mock(return_value=None if fault == "missing" else (grant, decision, head))
    if fault == "storage":
        latest.side_effect = TimeoutError()
    clock = {"expired": grant.expires, "future": at - timedelta(seconds=1)}.get(fault, now)
    reader = ReviewAuthority(latest=latest, authorized=lambda *_: fault != "revoked", clock=lambda: clock,
                             approval=B2Approval)
    changes = {"wrong-id": {"object_id": "other"}, "revision": {"revision": 2}, "digest": {"digest": "0"*64}}
    proof = reader.read_approval(object(), ref.model_copy(update=changes.get(fault, {})))
    assert proof == (None if fault else B2Approval(ref, 2, "demo"))


@pytest.fixture
def alternate():
    root = local.ap.ClassItem(item_id="root", resource_id="room", keys=("room_key",), iri="urn:test:Room",
                              template="https://example.invalid/room/{room_key}")
    items = (root, *(local.ap.DataItem(item_id=k, subject="root", iri="urn:test:" + k, column=k, datatype=t)
                    for k, t in (("energy", "decimal"), ("cycle", "string"), ("measure", "string"),
                                 ("seen", "dateTime"))))
    mapping = SimpleNamespace(items=items)
    config = SimpleNamespace(terms=tuple(QueryTerm(item=i.item_id, iri=i.iri, predicate_kind=i.kind, subject="root")
                                         for i in items))
    iri, query = adapter.projection(config, mapping, "A17", "cycle", "batch-2")
    expected = dict(room_key="A17", energy="16.100", measure="kWh", cycle="batch-2", seen="2026-04-02 01:00:00")
    values = {i.column: dict(type="literal", value=expected[i.column],
                             datatype="http://www.w3.org/2001/XMLSchema#" + i.datatype) for i in items[1:]}
    values["energy"]["value"] = "16.1000"
    values["subject"] = dict(type="uri", value=iri)
    payload = dict(head={"vars": list(values)}, results={"bindings": [values]})
    return config, mapping, iri, query, expected, payload


@pytest.mark.parametrize("fault", [None, "empty", "duplicate", "hidden", "datatype", "unit", "batch",
                                    "instant", "precision", "null", "key", "unknown", "truncated"])
def test_other_metric_exact_projection(alternate, fault):
    config, mapping, iri, query, expected, payload = alternate
    assert "LIMIT 2" in query and "<https://example.invalid/room/A17>" in query and '?cycle = "batch-2"' in query
    assert "SUM" not in query and "COUNT" not in query
    rows = payload["results"]["bindings"]
    row = rows[0]
    if fault == "empty":
        rows.clear()
    elif fault == "duplicate":
        rows.append(row)
    elif fault == "hidden":
        row.pop("cycle")
    elif fault == "datatype":
        row["energy"]["datatype"] = "urn:wrong"
    elif fault == "truncated":
        payload["next"] = True
    elif fault:
        column, value = {"unit": ("measure", "Wh"), "batch": ("cycle", "batch-3"),
                         "instant": ("seen", "2026-04-01T01:00:00"), "precision": ("energy", "16.10001"),
                         "null": ("energy", ""), "key": ("subject", iri + "0"), "unknown": ("measure", "")}[fault]
        row[column]["value"] = value

    def read():
        values = adapter.row_values(payload, mapping, iri)
        return adapter.verify_row(values, expected, amount="energy", instant="seen", scale=3)

    if fault:
        with pytest.raises(C2Error):
            read()
    else:
        assert read() == expected["energy"]


@pytest.mark.parametrize("key,batch", [("A17>", "batch-2"), ("A17", 'x"'), ("", "batch-2")])
def test_no_free_query(alternate, key, batch):
    config, mapping, *_ = alternate
    with pytest.raises(C2Error):
        adapter.projection(config, mapping, key, "cycle", batch)


def test_session_and_sql_cannot_cross_slots():
    config = SimpleNamespace(ref=SimpleNamespace(key=SimpleNamespace(mapping_id=local.TARGET),
                                                 revision=1, digest="a" * 64),
                             dependencies=SimpleNamespace(source_id=local.SOURCES["facts"]))
    assert local.host.artifact(local.host.SESSION, config) != local.host.SESSION
    assert local.host.reader(config) == "facts_result_ro"
    config.dependencies.source_id = local.ap.RESOURCE.source_id
    with pytest.raises(ValueError):
        local.host.reader(config)
    sql = ("NATIVE\nSELECT v1.value AS amount\nFROM metric_results v1\n"
           "WHERE ('row' = v1.result_id AND 'batch' = v1.observation_batch)\nLIMIT 2")
    local.sql_bounds(sql, "row", "batch")
    for change in (sql.replace("batch", "other"), sql.replace(" AND ", " OR "), sql.replace("row", "other"),
                   sql.replace("LIMIT 2", "LIMIT 3"), sql.replace("metric_results", "unrelated")):
        with pytest.raises(ValueError):
            local.sql_bounds(change, "row", "batch")


def test_actual_execution_counter_catches_offline_oracle():
    import sys

    counters = local.ExecutionCounts()
    previous = sys.getprofile()
    try:
        sys.setprofile(counters.observe)
        local.mg.scenarios.delivered_otd({"atp_commitments": [], "customer_orders": []}, {})
    finally:
        sys.setprofile(previous)
    assert counters.recalculations == 1 and counters.ontop == 0


@pytest.mark.parametrize("kind", ["METRIC", "RULE"])
def test_authority_commits_only_with_trusted_permission_and_head(kind):
    now = local.now()
    ref = b.B2Reference(kind=kind, object_id="example", revision=9, digest="1" * 64)
    grant = ReviewGrant(reference=ref, reviewer="2" * 64, client="3" * 64, client_kind="agent",
                        issued=now, deadline=now + timedelta(minutes=1), expires=now + timedelta(days=1),
                        scope="4" * 64)
    ledger = {}
    proof = object()

    def save(evidence, approved, decision):
        assert evidence is proof
        if approved.reference in ledger:
            raise ValueError("existing decision")
        ledger[approved.reference] = (approved, decision, b.fingerprint(decision))

    authority = ReviewAuthority(latest=lambda _, key: ledger.get(key), clock=lambda: now, approval=B2Approval,
                                authorized=lambda e, g, d: e is proof and g == grant, commit=save)
    with pytest.raises(local.AuthorizationDenied):
        authority.issue_first(object(), grant, "review")
    assert not ledger
    assert authority.issue_first(proof, grant, "review") == B2Approval(ref, 1, "review")
    with pytest.raises(ValueError, match="existing decision"):
        authority.issue_first(proof, grant, "another")
    assert authority.read_approval(proof, ref) == B2Approval(ref, 1, "review")
    authority.authorized = lambda *_: False
    assert authority.read_approval(proof, ref) is None
