"""Guard published entry points and tool inputs against accidental breakage."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from business_mcp.mcp_http import create_app
from business_mcp.mcp_server import tool_definitions
from business_mcp.release_info import SERVER_NAME, SERVER_VERSION


ROOT = Path(__file__).resolve().parents[1]
INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}
LIST = {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}


def compatible_input(old, new):
    # Conservatively keep existing constraints verbatim. Optional properties
    # can be added recursively; descriptions may change without changing shape.
    if not isinstance(old, dict) or not isinstance(new, dict):
        return old == new
    special = {"properties", "required", "description", "title"}
    if {k: v for k, v in old.items() if k not in special} != {k: v for k, v in new.items() if k not in special}:
        return False
    if not set(new.get("required", [])) <= set(old.get("required", [])):
        return False
    old_props, new_props = old.get("properties", {}), new.get("properties", {})
    if old.get("additionalProperties", True) is not False and old_props.keys() != new_props.keys():
        # Previously accepted arbitrary values at these keys must stay valid.
        return False
    return all(k in new_props and compatible_input(v, new_props[k]) for k, v in old_props.items())


def test_keep_published_tools_and_existing_inputs():
    published = json.loads(Path(__file__).with_name("public-tool-contract.json").read_text(encoding="utf-8"))
    tools = {tool["name"]: tool["inputSchema"] for tool in tool_definitions()}
    for name, schema in published.items():
        assert name in tools, f"Published tool removed: {name}"
        assert compatible_input(schema, tools[name]), f"Incompatible public input for {name}"


def test_input_guard_accepts_optional_addition_and_rejects_breaks():
    old = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"], "additionalProperties": False}
    added = {**old, "properties": {**old["properties"], "limit": {"type": "integer"}}}
    assert compatible_input(old, added)
    assert not compatible_input(old, {**added, "required": ["id", "limit"]})
    assert not compatible_input(old, {**old, "properties": {"id": {"type": "string", "maxLength": 8}}})


def test_existing_stdio_launch_and_legacy_protocol(monkeypatch):
    monkeypatch.delenv("PYTHONPATH", raising=False)
    result = subprocess.run([sys.executable, "-m", "business_mcp.mcp_server"], cwd=ROOT,
                            env=os.environ.copy(), input=json.dumps(INIT) + "\n" + json.dumps(LIST) + "\n",
                            text=True, capture_output=True, check=True, timeout=10)
    init, listed = [json.loads(line)["result"] for line in result.stdout.splitlines()]
    assert init["protocolVersion"] == "2024-11-05"
    assert init["serverInfo"] == {"name": SERVER_NAME, "version": SERVER_VERSION}
    assert init["capabilities"]["tools"].get("listChanged", False) is False
    assert all("outputSchema" not in tool for tool in listed["tools"])


def test_existing_http_path_auth_scheme_and_release_metadata():
    token = "x" * 43
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^version = "([^"\n]+)"$', project, re.MULTILINE).group(1) == SERVER_VERSION
    client = TestClient(create_app(token))
    assert client.post("/mcp", json=INIT).status_code == 401
    response = client.post("/mcp", json=INIT, headers={"Authorization": f"Bearer {token}"})
    assert response.json()["result"]["serverInfo"]["version"] == SERVER_VERSION
