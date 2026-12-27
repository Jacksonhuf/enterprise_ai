"""Read complete, bounded C2 facts for a single replenishment execution."""
import re
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any

from .adapters_http import HttpC2Adapter
from .errors import DeError


@dataclass
class ReplenishmentQueries:
    adapter: HttpC2Adapter
    context: dict[str, Any] = field(repr=False)
    strict_receipts: bool = False
    receipts: list[dict[str, Any]] = field(default_factory=list, init=False)

    def read(self, object_item: str, field_item: str, *, subject: str | None = None) -> dict[str, str]:
        """Read one mapped field. Reject partial results or ambiguous values."""
        values = self._read(object_item, field_item, subject=subject, relationship=False)
        return {key: rows[0] for key, rows in values.items()}

    def read_relationship(self, object_item: str, field_item: str, *, subject: str) -> tuple[str, ...]:
        """Read all distinct targets for one source, without collapsing BOM lines."""
        if not isinstance(subject, str) or not subject:
            raise DeError('INVALID_REQUEST', '关系查询必须指定源记录', stage='D2')
        return self._read(object_item, field_item, subject=subject, relationship=True).get(subject, ())

    def read_relationships(self, object_item: str, field_item: str) -> dict[str, tuple[str, ...]]:
        return self._read(object_item, field_item, subject=None, relationship=True)

    def _read(self, object_item: str, field_item: str, *, subject: str | None,
              relationship: bool) -> dict[str, tuple[str, ...]]:
        config = (self.context.get('asset') or {}).get('config_ref')
        call_id = self.context.get('call_id')
        if (not isinstance(config, dict) or not config.get('key')
                or not isinstance(call_id, str) or not call_id
                or not isinstance(self.adapter, HttpC2Adapter)):
            raise DeError('CAPABILITY_UNAVAILABLE', '补货计算缺少正式 C2 执行上下文', stage='D2')
        query = {'object_item': object_item, 'field_item': field_item, 'operation': 'LIST'}
        if subject is not None:
            query['subject'] = subject
        from .module_trace import record, timed

        clock = timed()
        suffix = f'-replenishment-{len(self.receipts) + 1}'
        prefix = re.sub(r'[^A-Za-z0-9._-]', '-', call_id)
        budget = 128 - len(suffix)
        if len(prefix) > budget:
            marker = sha256(call_id.encode()).hexdigest()[:24]
            prefix = prefix[:budget - len(marker) - 1] + '-' + marker
        request_call_id = prefix + suffix
        try:
            result = self.adapter.execute({'query_ir': {'query': query}}, {
                **self.context, 'call_id': request_call_id,
            })
        except DeError as error:
            record("C2", "semantic_query", input={"query": query, "call_id": request_call_id},
                   result="ERROR", error={"code": error.code}, duration_ms=clock.elapsed_ms)
            raise
        receipt = result.get('c2')
        if (not isinstance(receipt, dict) or receipt.get('config') != config
                or receipt.get('has_more') is not False or not receipt.get('scope_ref')
                or (self.strict_receipts and (receipt.get('call_id') != request_call_id
                    or type(receipt.get('mapping_revision')) is not int or receipt['mapping_revision'] < 1
                    or (self.receipts and any(receipt.get(key) != self.receipts[0].get(key)
                                               for key in ('scope_ref', 'mapping_revision')))))):
            record("C2", "semantic_query", input={"query": query, "call_id": request_call_id},
                   result="ERROR", error={"code": "RECEIPT_MISMATCH"}, duration_ms=clock.elapsed_ms)
            raise DeError('EXECUTION_ERROR', '补货查询结果不完整或回执不匹配', stage='D2')
        values: dict[str, list[str]] = {}
        for row in result['rows']:
            key, value = row.get('subject'), row.get('value')
            if (set(row) != {'subject', 'value'} or not isinstance(key, str) or not key
                    or not isinstance(value, str) or not value
                    or (subject is not None and key != subject)):
                raise DeError('EXECUTION_ERROR', '补货查询返回了无效记录', stage='D2')
            targets = values.setdefault(key, [])
            if (targets and not relationship) or value in targets:
                raise DeError('EXECUTION_ERROR', '补货查询返回了不唯一的记录', stage='D2')
            targets.append(value)
        self.receipts.append({'object_item': object_item, 'field_item': field_item, **receipt})
        record("C2", "semantic_query", input={"query": query, "call_id": request_call_id},
               output={"row_count": result.get("row_count"), "has_more": receipt.get("has_more"),
                       "scope_ref": receipt.get("scope_ref")},
               result="OK", duration_ms=clock.elapsed_ms)
        return {key: tuple(targets) for key, targets in values.items()}
