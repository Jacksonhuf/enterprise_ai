from __future__ import annotations

import sqlite3
import unittest
from unittest.mock import patch

from app import e as e_mod
from app import llm_chat
from app.adapters import DocAdapter


class LLMIntentRecoveryTests(unittest.TestCase):
    def test_refuse_intent_stays_strict_and_business_readable(self):
        intent = llm_chat._intent(
            '{"kind":"REFUSE","reason":"无法预测未来销量",'
            '"suggest":"可以问当前订单的库存和交期"}'
        )
        self.assertEqual(intent["kind"], "REFUSE")

        for raw in (
            '{"kind":"REFUSE","reason":"","suggest":"可以问库存"}',
            '{"kind":"REFUSE","reason":"无法预测","suggest":[]}',
            '{"kind":"REFUSE","reason":"' + "x" * 301 + '","suggest":"可以问库存"}',
        ):
            with self.subTest(raw=raw), self.assertRaises(llm_chat.LLMConfigError):
                llm_chat._intent(raw)

    def test_refuse_returns_without_calling_d_or_e(self):
        with (
            patch.object(llm_chat, "_catalog", return_value={}),
            patch.object(
                llm_chat,
                "_chat",
                return_value=(
                    '{"kind":"REFUSE","reason":"无法预测未来销量",'
                    '"suggest":"可以问当前订单的库存和交期"}'
                ),
            ),
        ):
            result = llm_chat.ask_llm("预测下个月销量")
        self.assertEqual(result["path"], "REFUSE")
        self.assertEqual(result["result"]["status"], "REFUSED")
        self.assertEqual(result["execution_ids"], [])
        self.assertEqual(result["evidence_refs"], [])

    def test_task_fields_are_normalized_after_shape_validation(self):
        intent = llm_chat._intent(
            '{"kind":"TASK","capability_type":"RELATIONAL_SEMANTIC_QUERY",'
            '"payload":{"entity_type":"inventory","filters":{'
            '"item":"FG_A100","plantId":"PLANT1"}}}'
        )
        normalized = llm_chat._normalize_task(intent, "FG_A100 还有多少库存")
        self.assertEqual(normalized["asset_id"], "asset:supplychain.inventory")
        self.assertEqual(
            normalized["payload"]["filters"],
            [
                {"property": "itemId", "operator": "eq", "value": "FG_A100"},
                {"property": "plantId", "operator": "eq", "value": "PLANT1"},
            ],
        )

    def test_malformed_filters_remain_fail_closed(self):
        intent = llm_chat._intent(
            '{"kind":"TASK","capability_type":"RELATIONAL_SEMANTIC_QUERY",'
            '"payload":{"entity_type":"CustomerOrder","filters":"SO1001"}}'
        )
        with self.assertRaises(llm_chat.LLMConfigError):
            llm_chat._normalize_task(intent, "SO1001")


class DocumentCorpusRecoveryTests(unittest.TestCase):
    def test_missing_document_table_is_empty_not_execution_error(self):
        error = sqlite3.OperationalError("no such table: document")
        with patch("app.adapters.scenario.transaction", side_effect=error):
            result = DocAdapter().execute({"query": "工艺", "top_k": 3}, {})
        self.assertEqual(result["reason"], "NO_CORPUS")
        self.assertEqual(result["row_count"], 0)

    def test_other_business_database_errors_still_propagate(self):
        error = sqlite3.OperationalError("database disk image is malformed")
        with patch("app.adapters.scenario.transaction", side_effect=error):
            with self.assertRaises(sqlite3.OperationalError):
                DocAdapter().execute({"query": "工艺", "top_k": 3}, {})


class CommitmentBasisRecoveryTests(unittest.TestCase):
    def test_base_quantity_deducts_finished_goods_before_bom_expansion(self):
        scope = {
            "order": {
                "itemId": "FG_A100",
                "quantity": "180",
                "requestedDate": "2026-04-10",
            }
        }
        data = {"overtime_cost": 1200}
        gap = {"item": "COMP_CHIP_X1", "required": 210.0, "available": 200.0, "gap": 10.0}
        with (
            patch.object(e_mod, "_inv_available", return_value=50.0),
            patch.object(e_mod, "_bom_gaps", return_value=[gap]) as bom,
            patch.object(e_mod, "_inbound_eta", return_value="2026-04-12"),
        ):
            e_mod._synthesize_commitment(scope, {"new_qty": "250"}, data)

        bom.assert_called_once_with("FG_A100", 200.0)
        self.assertEqual(
            data["gaps_basis"],
            {
                "base_qty": 250.0,
                "fg_available": 50.0,
                "produce_qty": 200.0,
                "total_gap": 10.0,
                "earliest_arrival": "2026-04-12",
            },
        )
        self.assertEqual(data["commitment"]["date"], "2026-04-12")
        self.assertEqual(data["commitment"]["type"], "等料")


if __name__ == "__main__":
    unittest.main()
