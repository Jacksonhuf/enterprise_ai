from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from demo import app as demo  # noqa: E402


class _Response:
    def __init__(self, status_code: int, payload=None, *, json_error: bool = False):
        self.status_code = status_code
        self._payload = payload
        self._json_error = json_error

    def json(self):
        if self._json_error:
            raise ValueError("not json")
        return self._payload


def test_fastapi_error_envelope_is_normalized():
    response = _Response(
        404,
        {
            "detail": {
                "error": {
                    "code": "ASSET_UNAVAILABLE",
                    "message": "资产不存在",
                }
            }
        },
    )
    with patch.object(demo.client, "post", return_value=response):
        result = demo._post("/d/v1/tasks", {})
    assert result["status"] == "FAILED"
    assert result["error"]["code"] == "ASSET_UNAVAILABLE"
    assert result["error"]["message"] == "资产不存在"


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (_Response(500, json_error=True), "无法解析"),
        (_Response(500, []), "非对象"),
        (_Response(503, {"message": ""}), "HTTP 503"),
    ],
)
def test_malformed_or_empty_upstream_response_has_nonempty_error(response, expected):
    with patch.object(demo.client, "post", return_value=response):
        result = demo._post("/d/v1/tasks", {})
    assert result["status"] == "FAILED"
    assert expected in result["error"]["message"]
    assert result["error"]["message"].strip()


def test_connection_failure_has_explicit_feedback():
    with patch.object(demo.client, "post", side_effect=demo.httpx.ConnectError("offline")):
        result = demo._post("/e/v1/invoke", {})
    assert result["status"] == "FAILED"
    assert result["error"]["code"] == "INTERNAL_ERROR"
    assert "无法连接执行服务" in result["error"]["message"]


def test_failed_delivery_with_blank_message_never_renders_empty_reason():
    failed = demo._failure("")
    with patch.object(demo, "_post", return_value=failed):
        result = demo.answer_delivery(
            {"order_id": "SO1001", "plant_id": "PLANT1"},
            "u_manager",
        )
    assert result["text"].startswith("执行失败：INTERNAL_ERROR")
    assert "未返回具体原因" in result["text"]
