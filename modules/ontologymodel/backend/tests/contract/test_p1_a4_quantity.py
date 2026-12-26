"""Old reviewed quantity definitions remain readable without changing v1 or source assets."""

import pytest

from backend.tests.contract.test_p52_metric_publication import api, metrics, post, published, selector, storage, supply
from backend.tests.contract.test_p53_metric_facts import facts
from cognitive_platform.domains.a_assets.a4_consumer_v2 import BundleRequest, REVISION
from cognitive_platform.domains.a_assets.a4_model import A4Error, ConsumerContextQuery, ContextReference


def test_quantity_v2_only(facts):
    p = facts
    saved = post(p, "save", p.form, "save")
    base = post(p, "publish", selector(saved), "publish")["base"]
    a4 = p.providers.a4
    ref = ContextReference(base["asset_id"])
    with pytest.raises(A4Error, match="UNAVAILABLE"):
        a4.get_context_bundle("m:alice", ConsumerContextQuery((ref,), depth=0))
    query = BundleRequest(contract_revision=REVISION, references=[dict(asset_id=base["asset_id"])], depth=0)
    bundle = a4.get_context_bundle("m:alice", query.query())
    metric = bundle["contents"][0]["content"]
    assert metric["calculation"]["operation"] == "SUM_DIFFERENCE_PLUS_SUM"
    assert metric["calculation"]["missing"] == "UNKNOWN"
    assert metric["window"]["period"] == "FIXED"
    assert all(set(item) == {"name", "datatype"} for item in metric["window"]["fixed_parameters"])
    assert metric["input_status"] == "DESCRIBED"
    assert not any(word in str(bundle) for word in ("coverage_digest", "scopes", "source_id", "collection_id"))
