"""Accept Q13 net gap through the unchanged local MCP configuration."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid


ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "business-mcp/tools"), str(ROOT / "business-mcp")]
from smoke_shared_demo import envelopes  # noqa: E402


RAW_ROWS = [
    ["芯片", "234.6", "60", "174.6"], ["电路板", "232.3", "320", "0"],
    ["外壳", "230", "260", "0"], ["测试套件", "230", "220", "10"],
]
NET_ROWS = [
    ["芯片", "234.6", "60", "174.6", "174.6", "0"], ["电路板", "232.3", "320", "0", "0", "0"],
    ["外壳", "230", "260", "0", "0", "0"], ["测试套件", "230", "220", "10", "0", "10"],
]
LOAD_ROWS = [
    ["2026-04-03", "16.00", "4.5000", "4.2000", "0.281250", "0.262500"],
    ["2026-04-04", "16.00", "5.5000", "5.0000", "0.343750", "0.312500"],
]
ATP_ROWS = [
    ["SYN-LATE", "未入选", "2026-04-05", "否", "800.0000", "CNY", "synthetic://atp/late"],
    ["SYN-LOW-ONTIME", "1", "2026-04-02", "是", "1250.0000", "CNY", "synthetic://atp/low-ontime"],
    ["SYN-MID-ONTIME", "2", "2026-04-01", "是", "1400.0000", "CNY", "synthetic://atp/mid-ontime"],
    ["SYN-PARTIAL", "未入选", "不适用", "否", "300.0000", "CNY", "synthetic://atp/partial"],
]


def verify(call):
    services = call("list_business_capabilities", {})["items"]
    service = next(s for s in services if s["service_id"] == "replenishment-gap" and s["service_version"] == "v1.5")
    assert "合成" in service.get("name", "") or "v1.3" in service.get("name", "")
    args = {"service_id": "replenishment-gap", "version": "v1.5",
            "request_key": "q13-net-accept-" + uuid.uuid4().hex,
            "arguments": {"order_id": "SO1002", "target_quantity": 250, "required_date": "2026-04-02"}}
    started = time.monotonic()
    admitted = call("submit_service_execution", args)
    assert time.monotonic() - started < 10 and admitted["status"] in {"QUEUED", "RUNNING"}, admitted
    handle = admitted["execution_handle"]
    assert call("submit_service_execution", args)["execution_handle"] == handle
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        status = call("get_service_execution_status", {"execution_handle": handle})
        if status["status"] == "SUCCEEDED":
            break
        assert status["status"] in {"QUEUED", "RUNNING"}, status
        time.sleep(2)
    else:
        raise RuntimeError("Q13 net-gap job has not completed; do not resubmit blindly")
    execution = status["execution"]
    result = execution["result"]
    assert execution["status"] == "SUCCESS" and result["type"] == "TABLE"
    assert result["rows"] == RAW_ROWS, result.get("rows")
    assert result["net_rows"] == NET_ROWS, result.get("net_rows")
    assert [c["name"] for c in result["net_columns"]] == ["物料", "需求量", "当前可用", "原始缺口", "替代抵扣", "净缺口"]
    assert result["net_status"] == "COMPLETE" and result["provenance"] == "SYNTHETIC_LOCAL_TEST_ONLY"
    assert result["required_date"] == "2026-04-02" and result["snapshot_date"] == "2026-04-02"
    assert result["line_outcomes"][0]["approval_id"] == "SYNTHETIC-Q13-ALT-A100-1"
    assert result["line_outcomes"][0]["reason"] == "applied" and result["line_outcomes"][0]["alternate_used"] == "174.6"
    assert result["line_outcomes"][3]["reason"] == "no_applicable_approval"
    assert result["load_columns"][0]["name"] == "日期" and len(result["load_columns"]) == 6
    assert result["load_rows"] == LOAD_ROWS, result.get("load_rows")
    assert result["load_status"] == "COMPLETE" and result["work_center_id"] == "WC_SMT_01"
    assert result["load_plant_id"] == "PLANT1" and result["load_policy"] == "include_approved_overtime=false"
    assert result["work_center_provenance"] == "SYNTHETIC_LOCAL_TEST_ONLY:work-center-2026-04"
    assert result["atp_status"] == "EVALUATED" and result["atp_rows"] == ATP_ROWS, result.get("atp_rows")
    assert result["atp_ranked_plan_ids"] == ["SYN-LOW-ONTIME", "SYN-MID-ONTIME"]
    assert result["atp_confidence_score"] is None
    assert result["atp_currency"] == "CNY" and result["atp_as_of"] == "2026-04-01"
    assert result["atp_requested_on"] == "2026-04-02" and result["atp_quantity"] == "250"
    assert result["atp_provenance"] == "SYNTHETIC_LOCAL_TEST_ONLY:atp-plan-2026-04"
    eid = execution["execution_ids"][0]
    evidence = call("get_execution_trace", {"execution_id": eid})
    assert evidence["contract"] == "de.business-evidence/1.0" and evidence["status"] == "SUCCESS"
    assert evidence["answer"]["type"] == "table" and evidence["answer"]["rows"] == RAW_ROWS
    assert evidence["net_gap"]["type"] == "table" and evidence["net_gap"]["rows"] == NET_ROWS
    assert evidence["net_gap"]["provenance"] == "SYNTHETIC_LOCAL_TEST_ONLY"
    assert evidence["work_center_load"]["rows"] == LOAD_ROWS
    assert evidence["work_center_load"]["work_center_id"] == "WC_SMT_01"
    assert evidence["work_center_load"]["policy"] == "include_approved_overtime=false"
    atp = evidence["atp_plan_comparison"]
    assert atp["status"] == "EVALUATED" and atp["rows"] == ATP_ROWS
    assert atp["ranked_on_time_plan_ids"] == ["SYN-LOW-ONTIME", "SYN-MID-ONTIME"]
    assert atp["confidence_score"] is None and atp["currency"] == "CNY"
    assert atp["provenance"] == "SYNTHETIC_LOCAL_TEST_ONLY:atp-plan-2026-04"
    assert [step["order"] for step in evidence["flow"]] == [1, 2, 3, 4]
    assert any("SYNTHETIC_LOCAL_TEST_ONLY" in limit for limit in evidence["basis"]["limits"])
    assert evidence["verification"]["result_digest"].startswith("sha256:")
    print(f"Q13 + WORK-CENTER LOAD + ATP MCP PASS: {eid}; chip net 0, testkit net 10; load ratios {LOAD_ROWS[0][4]}/{LOAD_ROWS[0][5]} and {LOAD_ROWS[1][4]}/{LOAD_ROWS[1][5]}; ATP ranked {result['atp_ranked_plan_ids']}")
    print(f"Handle {handle}; raw={result['rows']}; net={result['net_rows']}; load={result['load_rows']}; atp={result['atp_rows']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--token-file", type=Path, required=True)
    args = parser.parse_args()
    with subprocess.Popen([sys.executable, "-m", "business_mcp.mcp_server"], cwd=ROOT / "business-mcp",
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
                          env={**os.environ, "COGNARA_MCP_CLIENT_TOKEN_FILE": str(args.token_file)}) as proc:
        try:
            verify(envelopes(proc))
        finally:
            proc.stdin.close()
