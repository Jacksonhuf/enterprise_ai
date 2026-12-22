"""Reject the existing site's HTML fallback before sending any credential."""

import importlib.util
from pathlib import Path

import httpx
import pytest


spec = importlib.util.spec_from_file_location(
    "remote_smoke", Path(__file__).resolve().parents[1] / "deploy" / "smoke_http.py"
)
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


@pytest.mark.parametrize(("status", "media", "challenge", "failure"), [
    (200, "text/html; charset=UTF-8", "", "POST returned HTML"),
    (404, "application/json", "", "got 404"),
    (302, "text/html", "", "got 302"),
    (401, "text/html", "", "lacks the MCP Bearer challenge"),
    (401, "application/json", "Bearer", None),
])
def test_anonymous_route_gate(status, media, challenge, failure):
    def respond(request):
        assert request.method == "POST"
        assert request.url.path == "/mcp"
        assert "authorization" not in request.headers
        return httpx.Response(status, headers={"content-type": media, "www-authenticate": challenge})

    with httpx.Client(transport=httpx.MockTransport(respond), follow_redirects=False) as client:
        if failure:
            with pytest.raises(SystemExit, match=failure):
                smoke.check_anonymous_route(client, "https://example.invalid/mcp", {}, {})
        else:
            smoke.check_anonymous_route(client, "https://example.invalid/mcp", {}, {})
