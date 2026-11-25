from dataclasses import FrozenInstanceError

import pytest

from cognitive_platform.shared.errors import InternalCallError, InvalidSecurityContext
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


@pytest.mark.parametrize("kind", [PrincipalKind.APPLICATION, PrincipalKind.AGENT])
def test_direct_and_delegated_are_distinct_immutable_values(kind):
    user = Principal(PrincipalKind.USER, "test-user")
    direct = SecurityContext(CallMode.DIRECT, user, source="test-only")
    delegated = SecurityContext(CallMode.DELEGATED, user, Principal(kind, "test-client"), "test-only")
    assert direct.client is None
    assert delegated.user == user
    assert delegated.client.kind is kind
    assert delegated.mode is not direct.mode
    with pytest.raises(FrozenInstanceError):
        direct.source = "changed"


@pytest.mark.parametrize("kind,subject", [("user", "id"), (None, "id"), (PrincipalKind.USER, ""), (PrincipalKind.USER, " "), (PrincipalKind.USER, None)])
def test_invalid_principal(kind, subject):
    with pytest.raises(InvalidSecurityContext, match="^Invalid security context$"):
        Principal(kind, subject)


@pytest.mark.parametrize("mode,user_kind,client_kind,source", [
    (CallMode.DIRECT, None, None, "test"),
    (CallMode.DIRECT, PrincipalKind.SERVICE, None, "test"),
    (CallMode.DIRECT, PrincipalKind.APPLICATION, None, "test"),
    (CallMode.DIRECT, PrincipalKind.USER, PrincipalKind.AGENT, "test"),
    (CallMode.DELEGATED, PrincipalKind.USER, None, "test"),
    (CallMode.DELEGATED, None, PrincipalKind.AGENT, "test"),
    (CallMode.DELEGATED, PrincipalKind.USER, PrincipalKind.SERVICE, "test"),
    (CallMode.DELEGATED, PrincipalKind.USER, PrincipalKind.USER, "test"),
    (CallMode.DIRECT, PrincipalKind.USER, None, ""),
    (CallMode.DIRECT, PrincipalKind.USER, None, None),
    ("direct", PrincipalKind.USER, None, "test"),
])
def test_missing_user_background_agent_service_substitution_and_unknown_source_denied(mode, user_kind, client_kind, source):
    user = Principal(user_kind, "test-user") if user_kind else None
    client = Principal(client_kind, "test-client") if client_kind else None
    with pytest.raises(InvalidSecurityContext):
        SecurityContext(mode, user, client, source)


def test_context_does_not_carry_or_display_credentials():
    user = Principal(PrincipalKind.USER, "sensitive-subject")
    context = SecurityContext(CallMode.DIRECT, user, source="sensitive-source")
    assert "sensitive" not in repr(user) + repr(context)
    assert set(vars(context)) == {"mode", "user", "client", "source"}
    assert isinstance(InvalidSecurityContext(), InternalCallError)
