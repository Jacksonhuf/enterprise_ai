"""Independent source fixtures for C2 fact-set verification."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from backend.tests.unit.test_t04_supply_facts import scenarios
from cognitive_platform.domains.b_cognition.b2_model import MetricResourceRef
from cognitive_platform.domains.c_resources import c2_fact_evidence as facts
from cognitive_platform.domains.c_resources.c2_model import C2Error, ConfigRef, Limits, digest
from scripts.poc.be10.run import KEY


NOW = datetime(2026, 4, 2, 12, tzinfo=UTC)
LIMITS = Limits(2, 3, 65_536, 10, 8)
DEMO_CONFIG = ConfigRef(key=KEY, revision=1, digest="a" * 64)


def make_pages(name, groups):
    pages = []
    for index, rows in enumerate(groups):
        page = facts.FactPage(
            page_ref=f"{name}-page-{index}", sequence=index, cursor=f"cursor-{index}" if index else None,
            next_cursor=f"cursor-{index+1}" if index + 1 < len(groups) else None,
            first_key=rows[0].key if rows else None, last_key=rows[-1].key if rows else None,
            truncated=False, rows=tuple(rows), page_digest="0" * 64,
        )
        pages.append(sign_page(page))
    return tuple(pages)


def sign_page(page, **changes):
    changed = page.model_copy(update=changes)
    return changed.model_copy(update={"page_digest": changed.content_digest})


def make_case(data, *, generic=False, config=DEMO_CONFIG, context_digest="b" * 64, deployment_digest="c" * 64):
    """Approve a fixed manifest separately from the page builder used for the read."""
    start = datetime.fromisoformat(data["scope"]["observed_at"])
    window = facts.FactWindow(start=start, end=start + timedelta(days=1))
    observation = facts.FactObservation(
        source_id="s", source_revision=1, observation_ref="observed-slice", snapshot_ref="custody-batch",
        proof_ref="owner-observation-proof", window=window, captured_at=NOW - timedelta(hours=1),
    )
    cohort = (("site", "NORTH"),) if generic else (("site", data["scope"]["plant"]), ("sku", data["scope"]["item"]))
    request = facts.FactRequest(config=config, call_id="facts-1", plan_ref="reviewed-slice", plan_revision=1,
                                window=window, dimensions=cohort)
    if generic:
        # Different resources and composite/audit keys. Local dimension names vary by set.
        sets = [
            ("ledger", ("document", "line"), (("region", "site"),), (("EX1", "1", 7), ("EX1", "2", 11))),
            ("inspection", ("audit",), (("facility", "site"),), (("AUD1", 3), ("AUD2", 17))),
        ]
    else:
        sets = [
            (name, (f"{name}_key",), (("plant", "site"), ("item", "sku")),
             tuple((row["key"], row["quantity"]) for row in data["facts"] if row["collection"] == name))
            for name in data["page_complete"]
        ]
    plans, reads = [], []
    for name, key_fields, dimensions, entries in sets:
        scope = f"authorized/{name}"
        grain, role, unit = ("site-day", "effective-date", "hours") if generic else (
            "inventory-observation", "snapshot-effective", data["scope"]["unit"],
        )
        resource = MetricResourceRef(
            source_id="s", source_revision=1, resource_id=f"res-{name}", resource_revision=1,
            mapping_id=config.key.mapping_id, mapping_revision=1,
        )
        rows = tuple(facts.FactRow(
            key=tuple(zip(key_fields, entry[:-1], strict=True)),
            dimensions=tuple((local, dict(cohort)[shared]) for local, shared in dimensions), scope=scope,
            unit=unit, grain=grain, time_role=role, effective_at=start, value=str(entry[-1]),
            business_date=date(2026, 4, 7) if name == "transit" else None,
        ) for entry in entries)
        sorted_rows = tuple(sorted(rows, key=lambda row: row.key))
        plan = facts.FactSetPlan(
            name=name, resource=resource, key_fields=key_fields, dimension_map=dimensions,
            unit=unit, grain=grain, time_role=role, scope_ref=f"scope-{name}", scopes=frozenset({scope}),
            coverage_ref=f"independent-manifest-{name}", expected_count=len(sorted_rows),
            expected_keys_digest=digest([row.key for row in sorted_rows]),
            expected_content_digest=digest([row.model_dump(mode="json") for row in sorted_rows]),
        )
        plans.append(plan)
        # Generate transport pages separately from the source-side manifest and replay a boundary in tests.
        reads.append(facts.FactSetRead(
            name=name, resource=resource, observation=observation, scope_ref=plan.scope_ref,
            coverage_ref=plan.coverage_ref, pages=make_pages(name, (sorted_rows[:2], sorted_rows[2:])
                                                            if len(sorted_rows) > 2 else (sorted_rows,)),
        ))
    return SimpleNamespace(
        request=request,
        approved=facts.FactApproval(
            request_digest=request.request_digest, context_digest=context_digest, review_ref="review-42",
            mapping_release_ref="approved-release-1", mapping_digest="e" * 64, observation=observation,
            collections=tuple(plans), valid_from=NOW - timedelta(days=1), valid_until=NOW + timedelta(days=1),
        ),
        read=facts.FactRead(request_digest=request.request_digest, context_digest=context_digest,
                            deployment_digest=deployment_digest, read_ref="receipt-of-read", read_at=NOW,
                            collections=tuple(reads)),
    )


@pytest.fixture
def a06(scenarios):
    return make_case(scenarios["A06"])


def _verified(case, read=None):
    facts.verify_fact_plan(case.request, case.approved)
    return facts.verify_fact_read(case.request, case.approved, read or case.read, limits=LIMITS)


def _replace_collection(read, edited):
    return read.model_copy(update={"collections": tuple(edited if item.name == edited.name else item
                                                        for item in read.collections)})


def test_a06_seven_keys_and_independent_expected_totals(a06, scenarios):
    totals = {proof.name: sum(Decimal(row.value) for row in rows) for rows, proof in _verified(a06)}
    assert totals == {"stock": 100, "reserved": 20, "transit": 60}
    available = totals["stock"] - totals["reserved"] + totals["transit"]
    assert available == 140 and scenarios["A06"]["demand"]["quantity"] - available == 20
    transit = _verified(a06)[2]
    assert transit[1].count == 3 and {row.value for row in transit[0]} == {"20"}
    assert transit[0][0].effective_at != a06.approved.observation.captured_at
    assert transit[0][0].business_date != a06.approved.observation.captured_at.date()


def test_same_verifier_accepts_different_sets_keys_resources_and_dimensions(scenarios):
    case = make_case(scenarios["A06"], generic=True)
    verified = _verified(case)
    assert [proof.name for _, proof in verified] == ["ledger", "inspection"]
    assert [proof.key_fields for _, proof in verified] == [("document", "line"), ("audit",)]
    assert [proof.resource.resource_id for _, proof in verified] == ["res-ledger", "res-inspection"]
    assert [sum(int(row.value) for row in rows) for rows, _ in verified] == [18, 20]
    assert all(row.dimensions in ((("region", "NORTH"),), (("facility", "NORTH"),)) for rows, _ in verified for row in rows)


def test_idempotent_repeat_on_page_boundary_does_not_drop_equal_values_on_distinct_keys(a06):
    transit = a06.read.collections[2]
    first, last = transit.pages
    rows = (*first.rows, *last.rows)
    replay = transit.model_copy(update={"pages": make_pages("transit", (first.rows, rows[1:]))})
    actual = _verified(a06, _replace_collection(a06.read, replay))[2]
    assert actual[0] == rows
    assert actual[1].count == 3


def test_a06_wrong_join_is_rejected_even_with_self_consistent_page_digests(a06, scenarios):
    sample = scenarios["A06"]
    by_key = {row["key"]: row["quantity"] for row in sample["facts"]}
    transit = [row["quantity"] for row in sample["facts"] if row["collection"] == "transit"]
    stock = a06.read.collections[0]
    groups = tuple(tuple(row.model_copy(update={"value": str(
        int(row.value) - by_key[reserved] + delta,
    )}) for delta in transit) for row, reserved in zip(
        stock.pages[0].rows, sample["rejected_join"]["stock_to_reserved"].values(), strict=True,
    ))
    assert sum(int(row.value) for group in groups for row in group) == 360
    wrong_read = stock.model_copy(update={"pages": make_pages("stock", groups)})
    with pytest.raises(C2Error, match="^FACT_INCOMPLETE$"):
        _verified(a06, _replace_collection(a06.read, wrong_read))


@pytest.mark.parametrize("fault", ["source", "source-version", "unit", "grain", "time-role", "window",
                                   "dimension-map", "multiple-names", "duplicate-key-field"])
def test_incompatible_plans_fail_before_any_page_can_be_verified(a06, fault):
    approval = a06.approved
    plan = approval.collections[0]
    changes = {
        "source": {"resource": plan.resource.model_copy(update={"source_id": "other"})},
        "source-version": {"resource": plan.resource.model_copy(update={"source_revision": 2})},
        "unit": {"unit": "KG"}, "grain": {"grain": "daily"}, "time-role": {"time_role": "arrival"},
        "dimension-map": {"dimension_map": (("plant", "site"), ("item", "site"))},
        "multiple-names": {"name": approval.collections[1].name},
        "duplicate-key-field": {"key_fields": (plan.key_fields[0],) * 2},
    }
    edited = ({"observation": approval.observation.model_copy(update={
        "window": a06.request.window.model_copy(update={"end": a06.request.window.end + timedelta(days=1)}),
    })} if fault == "window" else {
        "collections": (plan.model_copy(update=changes[fault]), *approval.collections[1:]),
    })
    with pytest.raises(C2Error, match="^FACT_MISMATCH$"):
        facts.verify_fact_plan(a06.request, approval.model_copy(update=edited))


@pytest.mark.parametrize(("fault", "reason"), [
    ("missing-key", "FACT_MISMATCH"), ("wrong-dimensions", "FACT_MISMATCH"), ("wrong-unit", "FACT_MISMATCH"),
    ("wrong-grain", "FACT_MISMATCH"), ("wrong-role", "FACT_MISMATCH"), ("wrong-scope", "FACT_MISMATCH"),
    ("outside-window", "FACT_MISMATCH"), ("conflicting-key", "FACT_MISMATCH"), ("missing-page", "FACT_INCOMPLETE"),
    ("duplicate-page", "FACT_INCOMPLETE"), ("out-of-order-page", "FACT_INCOMPLETE"),
    ("non-advancing-page", "FACT_INCOMPLETE"), ("no-terminal-page", "FACT_INCOMPLETE"),
    ("truncated", "FACT_INCOMPLETE"), ("wrong-page-digest", "FACT_INCOMPLETE"), ("boundary", "FACT_INCOMPLETE"),
    ("manufactured-terminal", "FACT_INCOMPLETE"), ("source", "FACT_MISMATCH"),
    ("source-version", "FACT_MISMATCH"), ("another-snapshot", "FACT_MISMATCH"),
    ("another-proof", "FACT_MISMATCH"), ("capture-time", "FACT_MISMATCH"),
    ("coverage", "FACT_MISMATCH"), ("wrong-value", "FACT_INCOMPLETE"),
    ("wrong-key", "FACT_INCOMPLETE"), ("empty-without-coverage", "FACT_INCOMPLETE"),
])
def test_verify_declared_facts_rejects_exhaustive_read_faults(a06, fault, reason):
    loaded = a06.read.collections[2]
    first, last = loaded.pages
    row = first.rows[0]
    row_changes = {
        "missing-key": {"key": ()}, "wrong-dimensions": {"dimensions": (("plant", "OTHER"), *row.dimensions[1:])},
        "wrong-unit": {"unit": "KG"}, "wrong-grain": {"grain": "daily"}, "wrong-role": {"time_role": "arrival"},
        "wrong-scope": {"scope": "another-grant"}, "outside-window": {"effective_at": a06.request.window.end},
        "wrong-value": {"value": "99"}, "wrong-key": {"key": ((row.key[0][0], "before-original"),)},
    }
    if fault in row_changes:
        changed = row.model_copy(update=row_changes[fault])
        pages = make_pages(loaded.name, ((changed, first.rows[1]), last.rows))
    elif fault == "conflicting-key":
        changed = row.model_copy(update={"value": "99"})
        pages = make_pages(loaded.name, ((row, changed, first.rows[1]), last.rows))
    elif fault in {"source", "source-version", "another-snapshot", "another-proof", "capture-time", "coverage"}:
        changes = {
            "source": {"source_id": "other"}, "source-version": {"source_revision": 2},
            "another-snapshot": {"snapshot_ref": "different-despite-same-time"},
            "another-proof": {"proof_ref": "different-despite-same-time"},
            "capture-time": {"captured_at": loaded.observation.captured_at + timedelta(seconds=1)},
        }
        loaded = loaded.model_copy(update=(
            {"coverage_ref": "another-manifest"} if fault == "coverage"
            else {"observation": loaded.observation.model_copy(update=changes[fault])}
        ))
        pages = loaded.pages
    else:
        pages = {
            "missing-page": (last,), "duplicate-page": (first, sign_page(last, page_ref=first.page_ref)),
            "out-of-order-page": (last, first), "non-advancing-page": make_pages(loaded.name, (first.rows, first.rows[-1:])),
            "no-terminal-page": (first,), "truncated": (first, sign_page(last, truncated=True)),
            "wrong-page-digest": (first, last.model_copy(update={"page_digest": "0" * 64})),
            "boundary": (first, sign_page(last, first_key=first.first_key)),
            "manufactured-terminal": (sign_page(first, next_cursor=None),),
            "empty-without-coverage": make_pages(loaded.name, ((),)),
        }[fault]
    read = _replace_collection(a06.read, loaded.model_copy(update={"pages": pages}))
    with pytest.raises(C2Error, match=f"^{reason}$"):
        _verified(a06, read)


def test_authorized_empty_requires_an_owner_manifest_of_empty_coverage(a06):
    plan = a06.approved.collections[2].model_copy(update={
        "expected_count": 0, "expected_keys_digest": digest([]), "expected_content_digest": digest([]),
    })
    a06.approved = a06.approved.model_copy(update={"collections": (*a06.approved.collections[:2], plan)})
    loaded = a06.read.collections[2].model_copy(update={"pages": make_pages(plan.name, ((),))})
    verified = _verified(a06, _replace_collection(a06.read, loaded))
    assert verified[2][0] == () and verified[2][1].count == 0
    assert verified[2][1].coverage_ref == plan.coverage_ref


@pytest.mark.parametrize("duplicate", [True, False])
def test_bundle_requires_exact_collection_set(a06, duplicate):
    loaded = a06.read.collections
    changed = (loaded[0], loaded[0], loaded[2]) if duplicate else loaded[:2]
    with pytest.raises(C2Error, match="^FACT_MISMATCH$"):
        _verified(a06, a06.read.model_copy(update={"collections": changed}))
