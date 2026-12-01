"""Verify the INT-02 assembly in-process with synthetic inputs only."""

from contextlib import ExitStack, contextmanager
import os
import socket
import sys
from threading import local
from unittest.mock import patch


@contextmanager
def offline_only():
    # On Windows asyncio implements its private wake-up pipe with socketpair().
    ipc = local()
    socketpair = socket.socketpair

    def wakeup_pair(*args, **kwargs):
        ipc.active = True
        try:
            return socketpair(*args, **kwargs)
        finally:
            ipc.active = False

    def guard_socket(name):
        original = getattr(socket.socket, name)

        def checked(sock, *args, **kwargs):
            if not getattr(ipc, "active", False):
                raise AssertionError(f"Offline operation blocked: socket.socket.{name}")
            return original(sock, *args, **kwargs)

        return checked

    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, {"PYTHON_DOTENV_DISABLED": "1"}))
        stack.enter_context(patch.object(socket, "socketpair", wakeup_pair))
        for name in ("connect", "connect_ex", "bind", "listen"):
            stack.enter_context(patch.object(socket.socket, name, guard_socket(name)))
        for target in (
            "socket.create_connection", "socket.getaddrinfo",
            "mysql.connector.connect", "dotenv.main.find_dotenv", "dotenv.main.DotEnv.dict",
        ):
            stack.enter_context(patch(target, side_effect=AssertionError(f"Offline operation blocked: {target}")))
        yield


def offline_host(providers, trusted_evidence):
    """Simulate server-side evidence handed to an isolated ASGI host."""
    from fastapi import FastAPI
    from cognitive_platform.domains.a_assets.a4_rest import A4Request, a4_request, router

    app = FastAPI()
    app.include_router(router)

    def trusted_request() -> A4Request:
        return A4Request(providers.a4, trusted_evidence())

    app.dependency_overrides[a4_request] = trusted_request
    return app


def main():
    from fastapi.testclient import TestClient
    from backend.tests.fixtures.int02_provider import KEY, OfflineScene

    scene = OfflineScene()
    providers = scene.build()
    assert "cognitive_platform.config" not in sys.modules
    evidence = scene.security.first
    with TestClient(offline_host(providers, lambda: evidence)) as client:
        search = client.get("/api/a4/assets")
        assert search.status_code == 200 and [row["asset_id"] for row in search.json()["items"]] == [KEY.asset_id]
        path = f"/api/a4/assets/{KEY.asset_id}/context"
        params = dict(version=scene.exact.version, digest=scene.exact.digest,
                      activation_revision=scene.exact.activation_revision)
        exact = client.get(path, params=params)
        assert exact.status_code == 200 and exact.json()["asset"]["asset_id"] == KEY.asset_id
        assert all(exact.json()["exact_reference"][key] == value for key, value in params.items())
        evidence = scene.security.hidden
        assert client.get(path, params=params).status_code == 404
        assert client.get("/api/a4/assets").json()["items"] == []
    scene.check_queries(providers)
    print("PASS: offline factory, trusted A4 exact SUMMARY/404 and C2 scoped one-hop/empty/deny")


if __name__ == "__main__":
    with offline_only():
        main()
