"""Read complete, bounded C2 facts for a single replenishment execution."""
from dataclasses import dataclass, field
from typing import Any

from .adapters_http import HttpC2Adapter
from .errors import DeError


@dataclass
class ReplenishmentQueries:
    adapter: HttpC2Adapter
    context: dict[str, Any] = field(repr=False)
    receipts: list[dict[str, Any]] = field(default_factory=list, init=False)

    def read(self, object_item: str, field_item: str, *, subject: str | None = None) -> dict[str, str]:
        """Read one mapped field. Reject partial results or ambiguous values."""
        config = (self.context.get('asset') or {}).get('config_ref')
        call_id = self.context.get('call_id')
        if (not isinstance(config, dict) or not config.get('key')
                or not isinstance(call_id, str) or not call_id
                or not isinstance(self.adapter, HttpC2Adapter)):
            raise DeError('CAPABILITY_UNAVAILABLE', '补货计算缺少正式 C2 执行上下文', stage='D2')
        query = {'object_item': object_item, 'field_item': field_item, 'operation': 'LIST'}
        if subject is not None:
            query['subject'] = subject
        result = self.adapter.execute({'query_ir': {'query': query}}, {
            **self.context, 'call_id': f'{call_id}-replenishment-{len(self.receipts) + 1}',
        })
        receipt = result.get('c2')
        if (not isinstance(receipt, dict) or receipt.get('config') != config
                or receipt.get('has_more') is not False or not receipt.get('scope_ref')):
            raise DeError('EXECUTION_ERROR', '补货查询结果不完整或回执不匹配', stage='D2')
        values = {}
        for row in result['rows']:
            key, value = row.get('subject'), row.get('value')
            if (set(row) != {'subject', 'value'} or not isinstance(key, str) or not key
                    or not isinstance(value, str) or not value or key in values
                    or (subject is not None and key != subject)):
                raise DeError('EXECUTION_ERROR', '补货查询返回了无效或不唯一的记录', stage='D2')
            values[key] = value
        self.receipts.append({'object_item': object_item, 'field_item': field_item, **receipt})
        return values
