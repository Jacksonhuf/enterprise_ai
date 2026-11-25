"""Boundaries for A4 requests, responses, and unconfigured read providers."""

from unittest.mock import Mock

import pytest

from cognitive_platform.domains.a_assets import a4_service
from cognitive_platform.domains.a_assets.a4_model import A4Error, DiscoverQuery, MAX_RESPONSE_BYTES
from cognitive_platform.domains.a_assets.a4_service import A4Service, _bound
from cognitive_platform.domains.g_governance.access_control import AccessControl
from cognitive_platform.shared.errors import AuthorizationDenied


@pytest.mark.parametrize("invalid", [
    {"limit": True}, {"limit": 0}, {"limit": 21}, {"after": "?"}, {"after": "A" * 32}, {"domain": "*"},
    {"tag": "1" * 65}, {"category": "B99"}, {"kind": "unknown"}, {"status": "EFFECTIVE"}, {"view": "GOVERNANCE"},
])
def test_invalid_filters_or_pagination(invalid):
    with pytest.raises(A4Error, match="^INVALID_REQUEST$"):
        DiscoverQuery(**invalid)


def test_encoded_response_is_bounded_in_bytes():
    near_limit = "数" * ((MAX_RESPONSE_BYTES - 2) // 3)
    assert _bound(near_limit) == near_limit
    with pytest.raises(A4Error, match="^RESPONSE_LIMIT$"):
        _bound(near_limit + "数")


@pytest.mark.parametrize("candidates", [("a" * 32,) * 33, ("incorrect",), ["a" * 32]])
def test_reject_invalid_scope_before_storage(candidates):
    assets, scope, access = Mock(), Mock(), Mock()
    scope.asset_ids.return_value = candidates
    service = A4Service(assets, Mock(), Mock(), Mock(), access=access, discovery_scope=scope)
    with pytest.raises(A4Error, match="^UNAVAILABLE$"):
        service.discover(object())
    assets.list_assets.assert_not_called()


def test_missing_scope_unavailable_and_default_authorizer_denied():
    assets = Mock()
    with pytest.raises(A4Error, match="^UNAVAILABLE$"):
        A4Service(assets, Mock(), Mock(), Mock(), access=Mock()).discover(object())
    with pytest.raises(AuthorizationDenied):
        A4Service(assets, Mock(), Mock(), Mock(), access=AccessControl()).discover(object())
    assets.list_assets.assert_not_called()


def test_expired_observation_stops_before_next_upstream_read(monkeypatch):
    assets, scope = Mock(), Mock()
    seconds = 0.0
    monkeypatch.setattr(a4_service, "monotonic", lambda: seconds)

    def delayed_scope(*args):
        nonlocal seconds
        seconds = 2.1
        return ("a" * 32,)

    scope.asset_ids.side_effect = delayed_scope
    service = A4Service(assets, Mock(), Mock(), Mock(), access=Mock(), discovery_scope=scope)
    with pytest.raises(A4Error, match="^UNAVAILABLE$"):
        service.discover(object())
    assets.list_assets.assert_not_called()
