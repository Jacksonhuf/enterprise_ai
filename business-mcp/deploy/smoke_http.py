"""Verify HTTPS MCP from a client machine without printing credentials or facts."""

import argparse
from pathlib import Path
from urllib.parse import urlsplit

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Verified HTTPS /mcp URL")
    parser.add_argument("--token-file", type=Path, required=True)
    args = parser.parse_args()
    url = urlsplit(args.url)
    if (url.scheme != "https" or url.path != "/mcp" or not url.hostname
            or url.username is not None or url.password is not None or url.query or url.fragment):
        parser.error("Expected an HTTPS /mcp URL without embedded credentials")
    token = args.token_file.read_text(encoding="ascii").strip()
    if not token:
        parser.error("An authorized client token is required")
    headers = {"Accept": "application/json, text/event-stream"}
    with httpx.Client(timeout=175, follow_redirects=False, trust_env=False) as client:
        init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "enterprise-mcp-remote-smoke", "version": "1"}}}
        if client.post(args.url, headers=headers, json=init).status_code != 401:
            raise SystemExit("Anonymous initialization was not rejected with 401")
        headers["Authorization"] = "Bearer " + token
        response = client.post(args.url, headers=headers, json=init)
        response.raise_for_status()
        protocol = response.json()["result"]["protocolVersion"]
        headers["MCP-Protocol-Version"] = protocol
        response = client.post(args.url, headers=headers,
                               json={"jsonrpc": "2.0", "method": "notifications/initialized"})
        if response.status_code != 202:
            raise SystemExit("Initialization notification did not return 202")
        response = client.post(args.url, headers=headers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        response.raise_for_status()
        tools = {item["name"] for item in response.json()["result"]["tools"]}
        if "discover_business_assets" not in tools:
            raise SystemExit("Authorized asset discovery is missing")
        response = client.post(args.url, headers=headers, json={"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                               "params": {"name": "discover_business_assets", "arguments": {}}})
        response.raise_for_status()
        result = response.json()["result"]
        if result.get("isError") is not False or not result.get("structuredContent", {}).get("items"):
            raise SystemExit("Asset discovery returned no authorized assets")
        print(f"PASS: TLS, anonymous denial, MCP {protocol}, {len(tools)} tools, authorized asset discovery")


if __name__ == "__main__":
    main()
