"""Stateless Streamable HTTP transport, served behind an HTTPS reverse proxy."""

import hmac
import os
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from .mcp_server import MAX_LINE, PROTOCOLS, call_tool, handle_message, json_text, rpc_error, strict_json
from .release_info import HTTP_PATH


def create_app(token, *, invoke=call_tool):
    if not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", token):
        raise ValueError("A high-entropy client token is required")
    broker_token = os.getenv("COGNARA_MCP_CLIENT_TOKEN", "").strip()
    broker_file = os.getenv("COGNARA_MCP_CLIENT_TOKEN_FILE", "").strip()
    if broker_file:
        broker_token = Path(broker_file).read_text(encoding="ascii").strip()
    if broker_token and hmac.compare_digest(token, broker_token):
        raise ValueError("Client and broker tokens must differ")
    expected = ("Bearer " + token).encode("ascii")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.post(HTTP_PATH)
    async def dispatch(request: Request):
        # This deployment supports desktop/server clients, not browser origins.
        if "origin" in request.headers:
            raise HTTPException(403, "Browser origins are not allowed")
        auth = request.headers.getlist("authorization")
        if len(auth) != 1 or not hmac.compare_digest(auth[0].encode("latin-1"), expected):
            raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
        if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise HTTPException(415, "Expected application/json")
        protocol = request.headers.get("mcp-protocol-version", "2025-03-26")
        if protocol not in PROTOCOLS:
            raise HTTPException(400, "Unsupported MCP protocol version")
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_LINE:
                raise HTTPException(413, "Request too large")
            body.extend(chunk)
        try:
            message = strict_json(body.decode("utf-8"))
        except (ValueError, RecursionError):
            return Response(json_text(rpc_error(None, -32700, "Parse error")), status_code=400,
                            media_type="application/json")
        result = await run_in_threadpool(handle_message, message, protocol, invoke=invoke)
        if result is None:
            return Response(status_code=202)
        return Response(json_text(result), media_type="application/json", headers={"Cache-Control": "no-store"})

    return app


def app_from_env():
    path = Path(os.environ["COGNARA_MCP_HTTP_TOKEN_FILE"])
    with path.open(encoding="ascii") as stream:
        if os.fstat(stream.fileno()).st_mode & 0o077:
            raise ValueError("Client token file must be private")
        return create_app(stream.read(129).strip())
