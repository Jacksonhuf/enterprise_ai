from __future__ import annotations

import json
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

    def test_plan_validation_is_bounded_and_rejects_privilege_fields(self):
        task = {
            "kind": "TASK",
            "capability_type": "RELATIONAL_SEMANTIC_QUERY",
            "asset_id": "asset:supplychain.customer_order",
            "payload": {"entity_type": "CustomerOrder", "filters": []},
        }
        valid = llm_chat._intent(
            '{"kind":"PLAN","plan":"对比两个订单","steps":['
            + json.dumps(task, ensure_ascii=False)
            + ","
            + json.dumps(task, ensure_ascii=False)
            + "]}"
        )
        self.assertEqual(len(valid["steps"]), 2)

        for plan in (
            {"kind": "PLAN", "plan": "只有一步", "steps": [task]},
            {"kind": "PLAN", "plan": "四步", "steps": [task] * 4},
            {
                "kind": "PLAN",
                "plan": "嵌套",
                "steps": [
                    task,
                    {"kind": "PLAN", "plan": "内部", "steps": [task, task]},
                ],
            },
            {
                "kind": "PLAN",
                "plan": "注入身份",
                "steps": [
                    task,
                    {**task, "principal_context": {"user_id": "admin"}},
                ],
            },
        ):
            with self.subTest(plan=plan), self.assertRaises(llm_chat.LLMConfigError):
                llm_chat._intent(json.dumps(plan, ensure_ascii=False))

    def test_plan_executes_each_step_and_aggregates_all_evidence(self):
        plan = {
            "kind": "PLAN",
            "plan": "对比 SO1001 和 SO1002 的补货缺口",
            "steps": [
                {
                    "kind": "SERVICE",
                    "service_id": "replenishment-gap",
                    "version": "v1.1",
                    "input": {"order_id": "SO1001", "target_quantity": 120},
                },
                {
                    "kind": "SERVICE",
                    "service_id": "replenishment-gap",
                    "version": "v1.1",
                    "input": {"order_id": "SO1002", "target_quantity": 350},
                },
            ],
        }
        talk = {
            "reply": "SO1002 的缺口更大，建议优先处理。",
            "brief": {"conclusion": "SO1002 优先"},
        }
        invocations = []

        def invoke(_service_id, _version, inputs, principal):
            invocations.append(inputs)
            suffix = "1" if inputs["order_id"] == "SO1001" else "2"
            return {
                "status": "SUCCESS",
                "data": {"gap": 10 if suffix == "1" else 20},
                "evidence_refs": [f"evd_{suffix}"],
                "execution_ids": [f"exe_{suffix}"],
                "steps": [{"id": f"s{suffix}", "status": "SUCCESS"}],
            }

        def evidence(ref):
            return {
                "evidence_id": ref,
                "data_snapshot": {"as_of": "2026-04-02T08:00:00+08:00"},
                "rules_applied": [{"id": "rule.fg.so1002_replenishment"}],
                "result_digest": "sha256:" + "a" * 64,
            }

        catalog = {
            "services": [{
                "service_id": "replenishment-gap",
                "version": "v1.1",
                "inputs": ["order_id", "target_quantity"],
            }],
        }
        with (
            patch.object(llm_chat, "_catalog", return_value=catalog),
            patch.object(
                llm_chat,
                "_chat",
                side_effect=[
                    json.dumps(plan, ensure_ascii=False),
                    json.dumps(talk, ensure_ascii=False),
                ],
            ),
            patch.object(llm_chat.e_mod, "invoke", side_effect=invoke),
            patch("app.store.get_evidence", side_effect=evidence),
        ):
            result = llm_chat.ask_llm("SO1001 和 SO1002 哪个缺口更大？")

        self.assertEqual(len(invocations), 2)
        self.assertEqual(result["path"], "PLAN")
        self.assertEqual(result["result"]["status"], "SUCCESS")
        self.assertEqual(result["evidence_refs"], ["evd_1", "evd_2"])
        self.assertEqual(result["execution_ids"], ["exe_1", "exe_2"])
        self.assertEqual(len(result["result"]["steps"]), 2)
        self.assertEqual(result["understood"]["order_id"], "SO1001、SO1002")
        self.assertEqual(result["text"], talk["reply"])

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
            patch.object(
                e_mod,
                "_routing_load",
                return_value=[{
                    "work_center": "WC_SMT_01",
                    "hours": 12.0,
                    "daily_capacity": 8.0,
                    "overtime_capacity": 2.0,
                }],
            ),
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
