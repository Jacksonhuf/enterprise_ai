"""FGX discovery requests follow the frozen request schemas and paging bounds."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from jsonschema import Draft202012Validator, FormatChecker, RefResolver
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_api
from app.errors import DeError
from app.fg_support import paginate


HEADERS = {
    "Authorization": "Bearer discovery-contract-token",
    "X-Delegation-Token": "fixture",
    "X-Invocation-Purpose": "application_configuration",
    "X-Request-ID": "discovery-request-1",
}
ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))


def _callback(calls):
    def callback(url, **kwargs):
        calls.append(url)
        if url.endswith("identity/introspect"):
            body = {
                "active": True,
                "principal_context": {
                    "tenant_id": "42",
                    "actor_user_id": "u1",
                    "application_id": "app1",
                },
            }
        else:
            body = {"decision": "ALLOW", "policy_revision": "p1"}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    return callback


class DiscoveryContractTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data = patch.object(config, "DATA_DIR", Path(self.temporary.name))
        self.data.start()
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "discovery-contract-token",
                "DE_FG_URL": "http://callback.invalid",
                "DE_FG_DOWNSTREAM": "rules",
                "DE_DATA_DIR": self.temporary.name,
            },
            clear=False,
        )
        self.env.start()
        self.flush = patch("app.fg_api.flush_event_outbox", return_value=None)
        self.flush.start()
        self.client = TestClient(fg_api.app)

    def tearDown(self):
        self.client.close()
        self.flush.stop()
        self.env.stop()
        self.data.stop()
        self.temporary.cleanup()

    def _assert_rejected_before_resource_check(self, path, body):
        calls = []
        with patch("app.fg_api.httpx.post", side_effect=_callback(calls)):
            response = self.client.post(path, headers=HEADERS, json=body)
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["error"]["code"], "INVALID_REQUEST")
        self.assertEqual(
            set(response.json()["error"]),
            {"code", "message", "retryable"},
        )
        self.assertTrue(any(url.endswith("identity/introspect") for url in calls))
        self.assertFalse(any(url.endswith("authorization/check") for url in calls))

    def test_asset_discovery_rejects_non_contract_fields_and_types(self):
        cases = (
            {"query": 1},
            {"query": "x" * 257},
            {"asset_types": "METRIC"},
            {"asset_types": ["UNSUPPORTED"]},
            {"domain_ref": ""},
            {"domain_ref": "x" * 129},
            {"limit": "10"},
            {"limit": True},
            {"limit": 0},
            {"limit": 101},
            {"cursor": ""},
            {"cursor": 1},
            {"cursor": "x" * 2049},
            {"unknown": True},
        )
        for body in cases:
            with self.subTest(body=body):
                self._assert_rejected_before_resource_check(
                    "/internal/v1/assets/discover", body
                )

    def test_service_discovery_requires_explicit_channel_and_rejects_extra_fields(self):
        cases = (
            {},
            {"query": ""},
            {"channel": "EXTERNAL"},
            {"channel": "INTERNAL_APPLICATION", "query": 1},
            {"channel": "INTERNAL_APPLICATION", "limit": False},
            {"channel": "INTERNAL_APPLICATION", "unknown": True},
        )
        for body in cases:
            with self.subTest(body=body):
                self._assert_rejected_before_resource_check(
                    "/internal/v1/services/discover", body
                )

    def test_discovery_request_body_is_required(self):
        calls = []
        with patch("app.fg_api.httpx.post", side_effect=_callback(calls)):
            response = self.client.post(
                "/internal/v1/assets/discover", headers=HEADERS
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["error"]["code"], "INVALID_REQUEST")

    def test_valid_discovery_requests_still_page(self):
        calls = []
        with patch("app.fg_api.httpx.post", side_effect=_callback(calls)):
            empty_assets = self.client.post(
                "/internal/v1/assets/discover", headers=HEADERS, json={}
            )
            assets = self.client.post(
                "/internal/v1/assets/discover",
                headers=HEADERS,
                json={"domain_ref": "supply", "asset_types": ["METRIC"], "limit": 1},
            )
            services = self.client.post(
                "/internal/v1/services/discover",
                headers=HEADERS,
                json={"channel": "INTERNAL_APPLICATION", "limit": 1},
            )
        self.assertEqual(empty_assets.status_code, 200, empty_assets.text)
        self.assertEqual(len(empty_assets.json()["items"]), 2)
        self.assertEqual(assets.status_code, 200, assets.text)
        self.assertEqual(
            [row["asset_id"] for row in assets.json()["items"]],
            ["chip-gap-metric"],
        )
        self.assertEqual(services.status_code, 200, services.text)
        self.assertEqual(len(services.json()["items"]), 1)
        for schema_name, response in (
            ("DiscoverAssetsResponse", empty_assets),
            ("DiscoverAssetsResponse", assets),
            ("DiscoverServicesResponse", services),
        ):
            errors = list(
                Draft202012Validator(
                    SPEC["components"]["schemas"][schema_name],
                    resolver=RefResolver.from_schema(SPEC),
                    format_checker=FormatChecker(),
                ).iter_errors(response.json())
            )
            self.assertEqual(
                errors,
                [],
                [error.message for error in errors],
            )

    def test_missing_request_id_uses_formal_error(self):
        headers = {
            key: value for key, value in HEADERS.items()
            if key != "X-Request-ID"
        }
        with patch("app.fg_api.httpx.post", side_effect=_callback([])):
            response = self.client.post(
                "/internal/v1/services/discover",
                headers=headers,
                json={
                    "channel": "INTERNAL_APPLICATION",
                },
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(
            set(response.json()["error"]),
            {"code", "message", "retryable"},
        )

    def test_unexpected_discovery_exception_uses_safe_internal_error(self):
        for path, body in (
            ("/internal/v1/assets/discover", {}),
            (
                "/internal/v1/services/discover",
                {"channel": "INTERNAL_APPLICATION"},
            ),
        ):
            with self.subTest(path=path), patch(
                "app.fg_api.httpx.post",
                side_effect=_callback([]),
            ), patch(
                "app.fg_api.paginate",
                side_effect=RuntimeError("private discovery failure"),
            ):
                response = self.client.post(
                    path,
                    headers={
                        **HEADERS,
                        "X-Request-ID": "discovery-unexpected-1",
                    },
                    json=body,
                )
            self.assertEqual(response.status_code, 500, response.text)
            self.assertEqual(
                response.json(),
                {
                    "request_id": "discovery-unexpected-1",
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": "执行服务发生未预期异常",
                        "retryable": True,
                    },
                },
            )

    def test_paginate_rejects_implicit_coercion(self):
        for body in (
            {"limit": "10"},
            {"limit": True},
            {"limit": 1.0},
            {"limit": None},
            {"cursor": 1},
            {"cursor": ""},
        ):
            with self.subTest(body=body), self.assertRaises(DeError) as result:
                paginate([1], body)
            self.assertEqual(result.exception.code, "INVALID_REQUEST")


if __name__ == "__main__":
    unittest.main()
