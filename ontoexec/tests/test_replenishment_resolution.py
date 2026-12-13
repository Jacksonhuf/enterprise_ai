from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.replenishment_facts import StockFact
from app.replenishment_resolution import BomIdentity, resolve_gaps


@pytest.fixture
def inputs():
    snapshot = datetime(2026, 4, 2, tzinfo=timezone.utc)
    lines = {
        'b': BomIdentity('fg', 'board', 'v1', Decimal('1'), Decimal('1.01')),
        'a': BomIdentity('fg', 'chip', 'v1', Decimal('1'), Decimal('1.02')),
    }
    return dict(
        finished_item_id='fg', plant_id='plant', snapshot=snapshot, bom_version='v1',
        expected_line_ids=frozenset(lines), lines=lines,
        stock=tuple(StockFact(item, 'plant', snapshot, Decimal(qty))
                    for item, qty in [('board', '320'), ('fg', '20'), ('chip', '60')]),
    )


@pytest.mark.parametrize('target,production,chip,board', [
    (350, 330, '276.6', '13.3'), (400, 380, '327.6', '63.8'),
])
def test_reconciles_unordered_records_by_item_identity(inputs, target, production, chip, board):
    make, materials = resolve_gaps(target, **inputs)
    assert make == production
    assert {row.item_id: row.gap for row in materials} == {
        'chip': Decimal(chip), 'board': Decimal(board),
    }


@pytest.mark.parametrize('problem', ['missing_line', 'wrong_parent', 'wrong_version',
                                     'missing_stock', 'duplicate_stock', 'other_snapshot'])
def test_rejects_unreconciled_facts(inputs, problem):
    lines, stock = inputs['lines'], inputs['stock']
    if problem == 'missing_line':
        inputs['lines'] = {'a': lines['a']}
    elif problem == 'wrong_parent':
        inputs['lines'] = lines | {'a': replace(lines['a'], parent_item_id='other')}
    elif problem == 'wrong_version':
        inputs['lines'] = lines | {'a': replace(lines['a'], version='v2')}
    elif problem == 'missing_stock':
        inputs['stock'] = stock[1:]
    elif problem == 'duplicate_stock':
        inputs['stock'] = stock + (stock[0],)
    else:
        inputs['stock'] = (replace(stock[0], as_of=stock[0].as_of + timedelta(seconds=1)), *stock[1:])
    with pytest.raises(ValueError):
        resolve_gaps(350, **inputs)
