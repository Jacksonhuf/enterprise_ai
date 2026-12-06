"""进程内 C2 query_ir 规范化（count/subject/select）。"""
from __future__ import annotations

import pytest

from app.c2_inproc import query_spec
from app.errors import DeError


def test_count_and_subject_are_preserved():
    spec = query_spec({"object_item": "c1:Order", "operation": "COUNT",
                       "subject": "urn:order:1", "limit": 10})
    assert spec["operation"] == "COUNT"
    assert spec["subject"] == "urn:order:1"
    assert spec["limit"] == 10


def test_nested_query_ir_is_used():
    spec = query_spec({"query_ir": {"object_item": "c1:Order", "field_item": "c1:qty"}})
    assert spec["object_item"] == "c1:Order"
    assert spec["field_item"] == "c1:qty"


def test_multi_select_is_rejected():
    with pytest.raises(DeError) as err:
        query_spec({"object_item": "c1:Order", "select": ["a", "b"]})
    assert err.value.code == "INVALID_REQUEST"


def test_unsupported_operation_is_rejected():
    with pytest.raises(DeError) as err:
        query_spec({"object_item": "c1:Order", "operation": "JOIN"})
    assert err.value.code == "INVALID_REQUEST"
