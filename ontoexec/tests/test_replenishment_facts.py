from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.replenishment_facts import BomFact, StockFact, calculate_gaps


@pytest.fixture
def facts():
    as_of = datetime(2026, 4, 2, tzinfo=timezone.utc)
    finished = StockFact('finished', 'plant', as_of, Decimal('8'))
    component = StockFact('component', 'plant', as_of, Decimal('1'))
    bom = BomFact('component', Decimal('2'), Decimal('1.05'))
    return finished, component, bom


@pytest.mark.parametrize(('target', 'production', 'gap'), [(8, '0', '0'), (10, '2', '3.20'), (12, '4', '7.40')])
def test_calculation_uses_supplied_facts(facts, target, production, gap):
    finished, component, bom = facts
    produced, rows = calculate_gaps(target, finished, (bom,), (component,))
    assert produced == Decimal(production)
    assert rows[0].gap == Decimal(gap)


@pytest.mark.parametrize('problem', ['missing', 'duplicate', 'other_plant', 'other_snapshot', 'invalid_quantity'])
def test_calculation_rejects_unusable_stock(facts, problem):
    finished, component, bom = facts
    stocks = {
        'missing': (),
        'duplicate': (component, component),
        'other_plant': (replace(component, plant_id='other'),),
        'other_snapshot': (replace(component, as_of=component.as_of + timedelta(seconds=1)),),
        'invalid_quantity': (replace(component, available=Decimal('NaN')),),
    }
    with pytest.raises(ValueError):
        calculate_gaps(10, finished, (bom,), stocks[problem])
