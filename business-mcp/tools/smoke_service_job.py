"""Opt-in real smoke: one async calculation, duplicate submission and polling."""

import argparse
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

from smoke_shared_demo import envelopes, verify_service_evidence


def verify_job(call):
    args = {"service_id": "replenishment-gap", "version": "v1.2", "request_key": "demo-" + uuid.uuid4().hex,
            "arguments": {"order_id": "SO1001", "target_quantity": 300}}
    started = time.monotonic()
    admitted = call("submit_service_execution", args)
    assert time.monotonic() - started < 10 and admitted["status"] in {"QUEUED", "RUNNING"}, admitted
    handle = admitted["execution_handle"]
    assert call("submit_service_execution", args)["execution_handle"] == handle
    call("submit_service_execution", {**args, "arguments": {**args["arguments"], "target_quantity": 301}},
         error_code="REQUEST_KEY_CONFLICT")
    print("ADMISSION AND DEDUPLICATION PASS", flush=True)
    deadline = time.monotonic() + 170
    while time.monotonic() < deadline:
        begin = time.monotonic()
        status = call("get_service_execution_status", {"execution_handle": handle})
        assert time.monotonic() - begin < 10 and status["execution_handle"] == handle
        if status["status"] == "SUCCEEDED":
            result = status["execution"]
            eid = result["execution_ids"][0]
            verify_service_evidence(result, call("get_execution_trace", {"execution_id": eid}), "SO1001")
            assert call("get_service_execution_status", {"execution_handle": handle}) == status
            print("ASYNC CALCULATION AND EVIDENCE PASS", eid, flush=True)
            return
        assert status["status"] in {"QUEUED", "RUNNING"}, status
        time.sleep(3)
    raise RuntimeError("Original execution has not completed; no redispatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--execute-demo", action="store_true", required=True, help="Run one actual local demo calculation")
    args = parser.parse_args()
    with subprocess.Popen([sys.executable, "-m", "business_mcp.mcp_server"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True, encoding="utf-8",
                          env={**os.environ, "COGNARA_MCP_CLIENT_TOKEN_FILE": str(args.token_file)}) as process:
        try:
            verify_job(envelopes(process))
        finally:
            process.stdin.close()
