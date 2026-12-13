from pathlib import Path
from unittest.mock import Mock

import pytest
from rdflib import Graph

from cognitive_platform.domains.a_assets.a5_model import RelationStructure, Resource
from cognitive_platform.domains.a_assets.a5_validation import inspect
from cognitive_platform.domains.b_cognition.b1_worker import extract
from scripts.poc.abc_val.replenishment_mapping import (
    extend_replenishment, prepare_replenishment_mapping, publish_replenishment_mapping,
    register_replenishment_resources,
)
from cognitive_platform.domains.a_assets.a5_model import candidate_digest
from scripts.poc.abc_val.scenario import COLUMNS, TTL, mapping


def test_replenishment_candidate_uses_declared_b1_terms_and_c1_columns():
    columns = COLUMNS | {
        'inventory': (('inventory_id', 'string'), ('plant_id', 'string'), ('item_id', 'string'),
                      ('storage_location', 'string'), ('last_updated', 'dateTime'),
                      ('data_source', 'string'), ('available_qty', 'decimal')),
        'bom_lines': (('bom_item_id', 'string'), ('parent_item_id', 'string'), ('child_item_id', 'string'),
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
    identity_anchor = base.b1.model_copy(update={'version': '1.1.1', 'digest': 'b' * 64})
    identity_candidate = extend_replenishment(base, resources['inventory'], resources['bom_lines'],
                                               identity_anchor=identity_anchor)
    assert {d.item_id for d in inspect(identity_candidate, entities, relations) if d.code == 'INVALID_TERM'} == {
        'inventory.inventory_material_key', 'bom-line.bom_child_material_key',
    }
    graph = Graph().parse(TTL, format='turtle')
    graph.parse(Path(TTL).with_name('replenishment-material-identity.ttl'), format='turtle')
    assert inspect(identity_candidate, extract(graph, '1.1.1')['entities'], relations) == ()
    isolated = identity_anchor.model_copy(update={'domain': 'abc-val-replenishment',
                                                   'model': 'supply-chain-replenishment'})
    assert extend_replenishment(base, resources['inventory'], resources['bom_lines'],
                                identity_anchor=isolated).b1 == isolated
    with pytest.raises(ValueError, match='distinct approved version'):
        extend_replenishment(base, resources['inventory'], resources['bom_lines'], identity_anchor=base.b1)


def test_register_replenishment_resources_uses_caller_authority_and_reconciles():
    c1 = Mock()
    evidence = object()
    c1.get_source.return_value = {'kind': 'MYSQL', 'revision': 3}
    c1.list_resources.side_effect = [[], [{
        'resource_id': 'abc-replenishment-bom-lines', 'source_id': 'local',
        'kind': 'RELATIONAL', 'supply_mode': 'REFERENCED', 'revision': 2,
        'location': {'database': 'local_db', 'object_name': 'replenishment_bom_lines',
                     'object_type': 'VIEW'},
    }]]
    c1.register_resource.return_value = 1
    inventory, bom = register_replenishment_resources(c1, evidence, source_id='local', database='local_db')
    c1.get_source.assert_called_once_with(evidence, 'local')
    assert c1.register_resource.call_count == 1
    principal, new = c1.register_resource.call_args.args
    assert principal is evidence
    assert new.location.object_name == 'inventory'
    assert new.location.object_type == 'TABLE'
    assert inventory.source_revision == bom.source_revision == 3
    assert inventory.revision == 1 and bom.revision == 2


def test_register_replenishment_resources_refuses_a_different_existing_locator():
    c1 = Mock()
    c1.get_source.return_value = {'kind': 'MYSQL', 'revision': 3}
    c1.list_resources.return_value = [{
        'resource_id': 'abc-replenishment-inventory', 'source_id': 'local',
        'kind': 'RELATIONAL', 'supply_mode': 'REFERENCED', 'revision': 1,
        'location': {'database': 'other_db', 'object_name': 'inventory', 'object_type': 'TABLE'},
    }]
    with pytest.raises(ValueError, match='different binding'):
        register_replenishment_resources(c1, object(), source_id='local', database='local_db')
    c1.register_resource.assert_not_called()
    c1.update_resource.assert_not_called()


def test_prepare_stages_separate_mapping_from_exact_published_revision():
    a5 = Mock()
    evidence = object()
    ref = lambda name: Resource(resource_id=name, source_id='local', revision=1, source_revision=1)
    base = mapping({'digest': 'a' * 64}, {name: ref(name) for name in COLUMNS})
    a5.get_effective_revision.return_value.revision = 4
    a5.get.return_value.candidate = base
    result = prepare_replenishment_mapping(a5, evidence, ref('inventory'), ref('bom_lines'),
                                           expected_revision=None)
    assert result is a5.create.return_value
    a5.get.assert_called_once_with(evidence, 'abc-val-chain', revision=4)
    principal, mapping_id, candidate = a5.create.call_args.args
    assert principal is evidence and mapping_id == 'abc-val-replenishment'
    assert candidate.b1 == base.b1
    assert candidate.items[:len(base.items)] == base.items
    prepare_replenishment_mapping(a5, evidence, ref('inventory'), ref('bom_lines'), expected_revision=2)
    a5.revise.assert_called_once_with(evidence, mapping_id, candidate, expected_revision=2)
    a5.publish.assert_not_called()


def test_publish_requires_reviewed_digest_and_expected_generation():
    a5 = Mock()
    evidence = object()
    candidate = mapping({'digest': 'a' * 64}, {
        name: Resource(resource_id=name, source_id='local', revision=1, source_revision=1)
        for name in COLUMNS
    })
    a5.get.return_value.candidate = candidate
    with pytest.raises(ValueError, match='digest does not match'):
        publish_replenishment_mapping(a5, evidence, revision=2, expected_digest='b' * 64,
                                      expected_generation=1)
    a5.publish.assert_not_called()
    assert publish_replenishment_mapping(a5, evidence, revision=2,
                                         expected_digest=candidate_digest(candidate),
                                         expected_generation=1) is a5.publish.return_value
    a5.publish.assert_called_once_with(evidence, 'abc-val-replenishment', 2, expected_generation=1)
