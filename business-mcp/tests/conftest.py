import pytest


@pytest.fixture(autouse=True)
def isolate_runtime_configuration(monkeypatch):
    """The standalone suite must never read a runtime credential file."""
    for name in ("COGNARA_MCP_BROKER_CONFIG", "COGNARA_MCP_BROKER_URL",
                 "COGNARA_MCP_CLIENT_TOKEN", "COGNARA_MCP_CLIENT_TOKEN_FILE",
                 "COGNARA_MCP_HTTP_TOKEN_FILE"):
        monkeypatch.delenv(name, raising=False)
