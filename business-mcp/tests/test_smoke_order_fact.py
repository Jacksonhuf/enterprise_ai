from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest


spec = spec_from_file_location("smoke_http", Path(__file__).parents[1] / "deploy" / "smoke_http.py")
smoke = module_from_spec(spec)
spec.loader.exec_module(smoke)

ASSET = "a" * 32
SUBJECT = "urn:test:order/1"


@pytest.mark.parametrize("returned_asset,rows,has_more,passes", [
    (ASSET, [{"subject": SUBJECT, "value": "250"}], False, True),
    (ASSET, [{"subject": SUBJECT, "value": "250.0000"}], False, True),
    (ASSET, [{"subject": SUBJECT, "value": "250.0001"}], False, False),
    (ASSET, [{"subject": SUBJECT, "value": "NaN"}], False, False),
    (ASSET, [{"subject": "urn:test:order/other", "value": "250"}], False, False),
    (ASSET, [{"subject": SUBJECT, "value": "250"}] * 2, False, False),
    (ASSET, [{"subject": SUBJECT, "value": "251"}], False, False),
    (ASSET, [{"subject": SUBJECT, "value": "250"}], True, False),
    ("b" * 32, [], False, False),
])
def test_scoped_order_smoke(returned_asset, rows, has_more, passes, capsys):
    def call(name, params):
        if name == "describe_relational_queries":
            assert params == {"asset_id": ASSET}
            return {"relational_query_catalog": {"config": {"key": {"asset_id": returned_asset}}}}
        assert name == "query_relational_facts"
        assert params["query"]["subject"] == SUBJECT
        return {"rows": rows, "meta": {"has_more": has_more}}

    if passes:
        smoke.check_order_fact(call, ASSET, SUBJECT, "250")
        assert "no service executed" in capsys.readouterr().out
    else:
        with pytest.raises(SystemExit):
            smoke.check_order_fact(call, ASSET, SUBJECT, "250")


def test_invalid_independent_quantity_stops_before_any_request():
    with pytest.raises(SystemExit, match="decimal"):
        smoke.check_order_fact(lambda *_: pytest.fail("unexpected request"), ASSET, SUBJECT, "Infinity")
