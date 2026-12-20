# Enterprise Business MCP

This standalone Python 3.10+ package exposes eight MCP tools for authorized
business asset discovery, context, bounded relation/graph queries, published
service invocation and execution evidence. It does not own business data, issue
platform identities, or import code from D/E (`ontoexec`) or the platform backend.

```text
MCP client -> stdio or authenticated HTTPS /mcp -> loopback broker -> business HTTP APIs
```

The listener's bearer token, the broker client token, and the upstream service
and delegation credentials serve different roles. Neither the MCP client nor its
launch configuration needs the upstream credentials. The broker uses a scoped,
short-lived operator grant. A4/C1/C2/D/E still enforce their own role, identity,
data-scope and version checks.

## Install and test

From this directory, in a dedicated approved virtual environment:

```sh
python -m pip install '.[test]'
python -m pytest -q
```

If the interpreter already has the declared dependencies, run `python -m pytest
-q` from this directory without installing the package. Unit/contract tests use
synthetic credentials and do not access running services.

## Entry points and runbooks

- `python -m business_mcp.mcp_server`: stdio transport for the MCP client. The
  client needs `COGNARA_MCP_CLIENT_TOKEN_FILE` and, for a nondefault loopback
  port, `COGNARA_MCP_BROKER_URL`.
- `python -m business_mcp.mcp_broker`: loopback broker using the private JSON file
  at `COGNARA_MCP_BROKER_CONFIG`. See the [remote runbook](runbooks/remote-deployment.md).
- `python -m uvicorn business_mcp.mcp_http:app_from_env --factory …`: Streamable
  HTTP transport; use the [systemd template](deploy/enterprise-business-mcp-http.service)
  behind HTTPS. Run `python deploy/smoke_http.py --help` for the remote smoke test.
- `python -m business_mcp.mcp_local_demo`: WSL-only operator helper for a
  previously authorized local demo. See the [local runbook](runbooks/business-mcp.md)
  for provisioning and Harness setup.

The upstream contracts are A4 `GET /api/a4/assets` and
`GET /api/a4/assets/{asset_id}/context`, C2 `POST /c2/v1/semantic-query`,
C1 `POST /c1/v1/graph-query`, and D/E `POST /internal/v1/services/discover`,
`POST /internal/v1/service-executions`, and
`GET /internal/v1/executions/{execution_id}/evidence`. The local operator helper
also reads the published F/G app snapshot via `GET /api/v1/cognitive/apps/{app_id}`.
