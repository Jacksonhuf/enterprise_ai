from dataclasses import replace
from hashlib import sha256
from unittest.mock import Mock

import pytest
from rdflib import Graph, OWL, URIRef

from cognitive_platform.domains.a_assets.a5_model import RelationStructure, Resource
from cognitive_platform.domains.a_assets.a5_validation import inspect
from cognitive_platform.domains.b_cognition.b1_worker import extract
from cognitive_platform.domains.c_resources.c2_model import C2Error, Query
from cognitive_platform.domains.c_resources.c2_obda import compile_config
from cognitive_platform.domains.c_resources.c2_query import compile_query
from scripts.poc.abc_val.order_dossier_mapping import (
    CREATED_AT_ITEM,
    CUSTOMER_REF_ITEM,
    ORDER_DOSSIER_MAPPING_ID,
    extend_order_dossier,
    prepare_order_dossier_mapping,
)
from scripts.poc.abc_val.scenario import COLUMNS, MAPPING_ID, ROOT, SC, TTL, iri, mapping
from scripts.poc.be10.run import LIMITS, specimen


@pytest.fixture
def base():
    return mapping({'digest': 'a' * 64}, {
        table: Resource(resource_id=table, source_id='local', revision=1, source_revision=1)
        for table in COLUMNS
    })


@pytest.fixture
def relations():
    schema_path = ROOT / 'scripts/initialization/supply_chain/package/business_data/01-source-schema.sql'
    schema = schema_path.read_text(encoding='utf-8').split('CREATE TABLE `customer_orders` (')[1]
    assert '`created_at` DATETIME NOT NULL' in schema.split(') ENGINE=')[0]
    return {
        table: RelationStructure('local', 1, table, 1, 'facts', table, columns)
        for table, columns in (COLUMNS | {
            'customer_orders': (*COLUMNS['customer_orders'], ('created_at', 'dateTime')),
        }).items()
    }


def test_extension_uses_approved_b1_and_initialized_source(base, relations):
    graph = Graph().parse(TTL, format='turtle')
    assert (URIRef(SC + 'customer_ref'), OWL.inverseOf, URIRef(SC + 'places')) in graph
    entities = extract(graph, '1.1.0')['entities']
    candidate = extend_order_dossier(base)
    assert inspect(candidate, entities, relations) == ()
    assert candidate.b1 == base.b1
    assert candidate.resources == base.resources and candidate.associations == base.associations
    assert candidate.items[:-2] == base.items
    assert {item.item_id for item in candidate.items[-2:]} == {CREATED_AT_ITEM, CUSTOMER_REF_ITEM}

    # The small legacy ABC source must not silently acquire a made-up timestamp.
    orders = relations['customer_orders']
    for columns, error in (
        (COLUMNS['customer_orders'], 'MISSING_COLUMN'),
        ((*COLUMNS['customer_orders'], ('created_at', 'date')), 'TYPE_MISMATCH'),
    ):
        wrong = relations | {'customer_orders': replace(orders, columns=columns)}
        assert {(d.item_id, d.code) for d in inspect(candidate, entities, wrong)} == {(CREATED_AT_ITEM, error)}


def test_c2_compiles_typed_timestamp_and_scoped_forward_customer_edge(base, relations):
    original = specimen()
    candidate = extend_order_dossier(base)
    raw = TTL.read_bytes()
    observation = replace(original, derivation=replace(
        original.derivation,
        snapshot=original.derivation.snapshot.model_copy(update={'candidate': candidate}),
        relations=tuple(relations.values()),
        members=((TTL.name, raw, sha256(raw).hexdigest()),),
    ))
    config = compile_config(observation, 1)
    obda = config.obda
    timestamp = obda.split('mappingId\t' + CREATED_AT_ITEM + '\n')[1].split('\n\n')[0]
    assert f'<{SC}created_at> {{scalar_value}}^^xsd:dateTime' in timestamp
    assert 'src.`created_at` AS scalar_value' in timestamp
    edge = obda.split('mappingId\t' + CUSTOMER_REF_ITEM + '\n')[1].split('\n\n')[0]
    assert f'<{iri("customer-order", "{skey0}")}> <{SC}customer_ref> <{iri("customer", "{okey0}")}>' in edge
    assert 'src.`order_id` AS skey0, rhs.`customer_id` AS okey0' in edge
    assert 'CAST(src.`customer_id` AS BINARY) = CAST(rhs.`customer_id` AS BINARY)' in edge

    for field in (CREATED_AT_ITEM, CUSTOMER_REF_ITEM):
        query = Query(object_item='customer-order', field_item=field)
        order, customer = iri('customer-order', 'SO1002'), iri('customer', 'CUSTOMER-A')
        scope = Mock(subjects=(order,), objects=())
        if field == CUSTOMER_REF_ITEM:
            with pytest.raises(C2Error, match='SCOPE_UNENFORCEABLE'):
                compile_query(config, query, scope, LIMITS)
            scope.objects = (customer,)
        compiled = compile_query(config, query, scope, LIMITS)
        assert f'VALUES ?subject {{ <{order}> }}' in compiled.sparql
        if field == CUSTOMER_REF_ITEM:
            assert f'VALUES ?value {{ <{customer}> }}' in compiled.sparql
        else:
            assert 'ASC(?value)' not in compiled.sparql


def test_stage_reads_effective_base_and_only_writes_separate_draft(base):
    a5, evidence = Mock(), object()
    a5.get_effective_revision.return_value.revision = 3
    a5.get.return_value.candidate = base
    candidate = extend_order_dossier(base)

    assert prepare_order_dossier_mapping(a5, evidence, expected_revision=None) is a5.create.return_value
    a5.get_effective_revision.assert_called_once_with(evidence, MAPPING_ID)
    a5.get.assert_called_once_with(evidence, MAPPING_ID, revision=3)
    a5.create.assert_called_once_with(evidence, ORDER_DOSSIER_MAPPING_ID, candidate)

    assert prepare_order_dossier_mapping(a5, evidence, expected_revision=2) is a5.revise.return_value
    a5.revise.assert_called_once_with(evidence, ORDER_DOSSIER_MAPPING_ID, candidate, expected_revision=2)
    a5.publish.assert_not_called()


def test_extension_rejects_conflicting_binding_and_duplicate_fields(base):
    wrong = tuple(item.model_copy(update={'object_columns': ('item_id',)})
                  if item.item_id == 'places' else item for item in base.items)
    with pytest.raises(ValueError, match='unexpected ABC-VAL order/customer binding'):
        extend_order_dossier(base.model_copy(update={'items': wrong}))
    with pytest.raises(ValueError, match='already mapped'):
        extend_order_dossier(extend_order_dossier(base))
