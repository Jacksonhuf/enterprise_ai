from __future__ import annotations

import copy
import unittest
from unittest.mock import patch

from app import bootstrap
from app import e as e_mod
from app.errors import DeError


def _definition(service_id: str) -> dict:
    return {
        "service_id": service_id,
        "version": "1.0.0",
        "kind": "SCENARIO",
        "purpose": "contract fixture",
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
        "output_schema": {"type": "object"},
        "output_mapping": {
            "can_commit": "$verdict.value",
            "gap": "$verdict.detail.gap",
        },
        "steps": [],
        "dependencies": {"assets": [], "capabilities": []},
    }


class CommitmentOutputContractTests(unittest.TestCase):
    def test_scenario_upgrade_declares_and_preserves_commitment_outputs(self):
        ids = [
            "svc.scenario.rush-insert",
            "svc.scenario.qty-increase",
            "svc.scenario.material-delay",
            "svc.scenario.capacity-bottleneck",
        ]
        definitions = {service_id: _definition(service_id) for service_id in ids}
        records = {
            service_id: (definitions[service_id], "PUBLISHED")
            for service_id in ids
        }

        with (
            patch.object(
                bootstrap.store,
                "get_service_record",
                side_effect=lambda service_id, _version=None: records.get(service_id),
            ),
            patch.object(bootstrap.store, "save_service") as save,
            patch.object(bootstrap.store, "set_service_status") as set_status,
        ):
            bootstrap._upgrade_scenario_defs()

        self.assertEqual(save.call_count, 4)
        self.assertEqual(set_status.call_count, 4)
        for defn in definitions.values():
            self.assertEqual(
                set(defn["output_mapping"]),
                {"can_commit", "gap", "commitment", "gaps", "options", "gaps_basis"},
            )
            schema = defn["output_schema"]
            self.assertTrue(
                {"commitment", "gaps", "options", "gaps_basis"}.issubset(
                    schema["required"]
                )
            )
            self.assertTrue(defn["output_commitment"])
            self.assertEqual(defn["input_schema"]["properties"]["order_id"]["type"], "string")

    def test_commitment_contract_rejects_missing_calculation_basis(self):
        ids = [
            "svc.scenario.rush-insert",
            "svc.scenario.qty-increase",
            "svc.scenario.material-delay",
            "svc.scenario.capacity-bottleneck",
        ]
        definitions = {service_id: _definition(service_id) for service_id in ids}
        records = {
            service_id: (definitions[service_id], "PUBLISHED")
            for service_id in ids
        }
        with (
            patch.object(
                bootstrap.store,
                "get_service_record",
                side_effect=lambda service_id, _version=None: records.get(service_id),
            ),
            patch.object(bootstrap.store, "save_service"),
            patch.object(bootstrap.store, "set_service_status"),
        ):
            bootstrap._upgrade_scenario_defs()

        defn = copy.deepcopy(definitions["svc.scenario.rush-insert"])
        complete = {
            "can_commit": False,
            "gap": 1,
            "commitment": {
                "date": "2026-04-12",
                "type": "等料",
                "confidence": 60,
                "risk": "高",
            },
            "gaps": [{
                "item": "COMP_CHIP_X1",
                "required": 10,
                "available": 9,
                "gap": 1,
            }],
            "options": [{"name": "标准", "date": "2026-04-12", "cost": None}],
            "gaps_basis": {
                "base_qty": 10,
                "fg_available": 0,
                "produce_qty": 10,
                "total_gap": 1,
                "earliest_arrival": None,
            },
        }
        e_mod.validate_service_output(defn, complete)
        incomplete = copy.deepcopy(complete)
        incomplete.pop("gaps_basis")
        with self.assertRaises(DeError) as raised:
            e_mod.validate_service_output(defn, incomplete)
        self.assertEqual(raised.exception.code, "EXECUTION_ERROR")


if __name__ == "__main__":
    unittest.main()
