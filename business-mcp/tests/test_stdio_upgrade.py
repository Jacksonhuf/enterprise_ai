"""Prove that an unchanged stdio launch can use a rotated backend token."""

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


def test_same_running_stdio_client_after_broker_credential_rotation(tmp_path):
    token_file = tmp_path / "client-token"
    state = {"token": "a" * 43, "revision": 1}

    def write_token():
        temporary = token_file.with_suffix(".new")
        fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            stream.write(state["token"])
        temporary.replace(token_file)

    class Broker(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            length = int(self.headers["Content-Length"])
            body = json.loads(self.rfile.read(length))
            if (self.path != "/call" or body["name"] != "list_business_capabilities"
                    or self.headers.get("Authorization") != "Bearer " + state["token"]):
                self.send_error(403)
                return
            result = json.dumps({"revision": state["revision"]}).encode("ascii")
            self.send_response(200)
            self.send_header("Content-Length", str(len(result)))
            self.end_headers()
            self.wfile.write(result)

    write_token()
    with HTTPServer(("127.0.0.1", 0), Broker) as broker:
        thread = threading.Thread(target=broker.serve_forever, daemon=True)
        thread.start()
        env = {**os.environ, "COGNARA_MCP_CLIENT_TOKEN_FILE": str(token_file),
               "COGNARA_MCP_BROKER_URL": f"http://127.0.0.1:{broker.server_port}"}
        try:
            with subprocess.Popen([sys.executable, "-m", "business_mcp.mcp_server"],
                                  cwd=Path(__file__).resolve().parents[1], env=env, text=True,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE) as client:
                def call(number):
                    body = {"jsonrpc": "2.0", "id": number, "method": "tools/call", "params": {
                        "name": "list_business_capabilities", "arguments": {}}}
                    client.stdin.write(json.dumps(body) + "\n")
                    client.stdin.flush()
                    result = json.loads(client.stdout.readline())["result"]
                    assert not result["isError"]
                    return result["structuredContent"]["revision"]

                try:
                    assert call(1) == 1
                    state.update(token="b" * 43, revision=2)
                    write_token()
                    assert call(2) == 2
                finally:
                    client.stdin.close()
        finally:
            broker.shutdown()
            thread.join()
