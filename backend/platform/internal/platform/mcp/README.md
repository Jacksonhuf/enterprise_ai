# Cognara MCP client

This package owns the Cognara transport-neutral MCP client derived from the
pinned WeKnora MCP client revision.

It retains:

- Streamable HTTP and SSE transports
- initialize handshake and protocol negotiation
- bounded, cursor-safe `tools/list` discovery with raw JSON Schema preservation
- `tools/call`, structured content and text/image/audio projection
- static API-key and bearer headers
- operation deadlines, pagination/tool/schema limits and MCP tool annotations

It deliberately excludes WeKnora service repositories, GORM approval tables,
the global host manager, host DI and the OAuth authorization flow. Tenant,
application, release and G1 policy checks stay in the F/G host adapter.

The source is used under the WeKnora MIT license retained under
`backend/platform/LICENSE`.
