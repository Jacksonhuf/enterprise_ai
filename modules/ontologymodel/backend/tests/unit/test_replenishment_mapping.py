from rdflib import Graph

from cognitive_platform.domains.a_assets.a5_model import RelationStructure, Resource
from cognitive_platform.domains.a_assets.a5_validation import inspect
from cognitive_platform.domains.b_cognition.b1_worker import extract
from scripts.poc.abc_val.replenishment_mapping import extend_replenishment
from scripts.poc.abc_val.scenario import COLUMNS, TTL, mapping


def test_replenishment_candidate_uses_declared_b1_terms_and_c1_columns():
    columns = COLUMNS | {
        'inventory': (('inventory_id', 'string'), ('plant_id', 'string'),
                      ('storage_location', 'string'), ('last_updated', 'dateTime'),
                      ('data_source', 'string'), ('available_qty', 'decimal')),
        'bom_lines': (('bom_item_id', 'string'), ('parent_item_id', 'string'),
                      ('bom_id', 'string'), ('bom_version', 'string'), ('level', 'integer'),
                      ('quantity_per', 'decimal'), ('scrap_factor', 'decimal'),
                      ('effective_from', 'date'), ('effective_to', 'date')),
    }
    resources = {name: Resource(resource_id=name, source_id='local', revision=1, source_revision=1)
                 for name in columns}
    relations = {name: RelationStructure(source_id='local', source_revision=1, resource_id=name,
                                         revision=1, database='local_db', table=name, columns=value)
                 for name, value in columns.items()}
    entities = extract(Graph().parse(TTL, format='turtle'), '1.1.0')['entities']
    base = mapping({'digest': 'a' * 64}, {name: resources[name] for name in COLUMNS})
    candidate = extend_replenishment(base, resources['inventory'], resources['bom_lines'])
    assert inspect(candidate, entities, relations) == ()
    assert len(candidate.resources) == len(base.resources) + 2
    assert {item.item_id for item in candidate.items} >= {
        'orders', 'inventory.quantity', 'stock-quantity.available_qty', 'finished-item.bom',
        'bom-line.quantity_per', 'bom-line.scrap_factor',
    }
