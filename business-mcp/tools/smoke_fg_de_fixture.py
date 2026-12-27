"""Private test driver for Go's isolated F/G + live D/E fixture (not for production)."""

import json
import os
import subprocess
import sys
from pathlib import Path
from threading import Thread

from business_mcp.mcp_broker import Broker, serve
from smoke_shared_demo import envelopes


def main():
    case = json.load(sys.stdin)
    broker = Broker(case["broker"])
    args = {"service_id": "replenishment-gap", "version": "v1.1",
            "arguments": {"order_id": "SO1002", "target_quantity": 350}}
    with serve(broker, 0) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        try:
            env = {**os.environ, "COGNARA_MCP_CLIENT_TOKEN": broker.client_token,
                   "COGNARA_MCP_CLIENT_TOKEN_FILE": "", "COGNARA_MCP_BROKER_URL": f"http://127.0.0.1:{server.server_port}"}
            with subprocess.Popen([sys.executable, "-m", "business_mcp.mcp_server"], env=env,
                                  cwd=Path(__file__).resolve().parents[1], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True) as proc:
                try:
                    call = envelopes(proc)
                    if case["mode"] == "positive":
                        assert any(r["service_id"] == args["service_id"] and r["service_version"] == args["version"]
                                   for r in call("list_business_capabilities", {})["items"])
                        output = call("invoke_business_service", args)
                        assert output["status"] == "SUCCESS" and len(output["execution_ids"]) == 1
                        eid = output["execution_ids"][0]
                        proof = call("get_execution_trace", {"execution_id": eid})
                        assert proof["execution_id"] == eid and proof["answer"]["rows"] == output["result"]["rows"]
                        assert ["芯片", "336.6", "60", "276.6"] in proof["answer"]["rows"]
                        print("fixture execution: " + eid)
                    else:
                        call("get_execution_trace", {"execution_id": case["execution_id"]}, error_code="SCOPE_DENIED")
                        if case["mode"] == "revoked":
                            call("invoke_business_service", args, error_code="SCOPE_DENIED")
                        print("fixture denial: " + case["mode"])
                finally:
                    proc.stdin.close()
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Isolated MCP fixture failed (credentials omitted)") from None
