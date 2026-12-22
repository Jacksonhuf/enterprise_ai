import pytest

from profile_business_fact_sources import PROFILES, profile


def test_profile_preserves_missing_field_count():
    by_table = {table: fields for table, _, fields in PROFILES.values()}

    def run(sql):
        table = sql.rsplit("`", 2)[1]
        fields = by_table[table]
        return "\t".join(["2", "2", *("0" if f == "supplier_id" else "2" for f in fields)]) + "\n"

    assert profile(run)["purchase_orders"]["present_by_field"]["supplier_id"] == 0


@pytest.mark.parametrize("raw", ["2\t1\t2", "2\t2\t99", "2\t2\tx", "2\t2"])
def test_profile_denies_unusable_sources(raw):
    with pytest.raises(ValueError):
        profile(lambda _: raw)
