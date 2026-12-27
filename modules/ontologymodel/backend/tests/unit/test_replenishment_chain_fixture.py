from types import SimpleNamespace

from cognitive_platform.domains.c_resources.c2_obda import _assertion
from scripts.poc.abc_val.replenishment_chain_fixture import (
    COMPONENT, SELECTORS, SUBJECTS, mapping_fixture, query_fixture, relation_fixture,
)


def test_fixture_covers_all_governed_replenishment_reads():
    candidate = mapping_fixture()
    items = {item.item_id: item for item in candidate.items}
    assert len(SELECTORS) == 11
    for (root, field, target), (query, subjects, objects) in zip(SELECTORS, query_fixture(), strict=True):
        assert items[field].subject == query.object_item == root
        assert query.field_item == field and subjects == SUBJECTS[root]
        assert objects == (SUBJECTS[target] if target else ())
        if target:
            assert items[field].object == target
    assert COMPONENT.startswith("FIXTURE-")


def test_every_fixture_assertion_compiles_over_isolated_schema():
    candidate = mapping_fixture()
    classes = {x.item_id: x for x in candidate.items if x.kind == "CLASS"}
    tables = {x.resource_id: SimpleNamespace(database=x.database, table=x.table, columns=x.columns)
              for x in relation_fixture(candidate)}
    for item in candidate.items:
        assert "`ecp_replenishment_fixture`" in _assertion(item, classes, tables)
