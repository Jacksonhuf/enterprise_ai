"""Consumer tests of the real public G1 boundary, not an A/B/C mock chain.

Identity and policy doubles below are test-only; no production authentication
or actual database scope enforcement is verified.
"""

import pytest

from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest, Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


@pytest.mark.parametrize("scenario", ["allowed", "no-policy", "client-denied", "user-denied", "wrong-resource", "scope-exceeded", "provider-failure", "untrusted"])
def test_public_g1_consumer_contract_with_explicit_test_doubles(scenario):
    evidence = object()
    user = Principal(PrincipalKind.USER, "test-user")
    agent = Principal(PrincipalKind.AGENT, "test-agent")
    context = SecurityContext(CallMode.DELEGATED, user, agent, "controlled-test-only")

    class TestIdentity:
        def authenticate(self, supplied):
            return context if supplied is evidence else None

    class TestPolicy:
        def grant(self, principal, request):
            if scenario == "provider-failure":
                raise TimeoutError("test-only failure")
            if (scenario == "client-denied" and principal == agent) or (scenario == "user-denied" and principal == user):
                return None
            return Grant(principal, "read", "different" if scenario == "wrong-resource" else "resource", frozenset({"scope-a"}))

    control = AccessControl(TestIdentity(), None if scenario == "no-policy" else TestPolicy())
    request = AccessRequest("read", "resource", frozenset({"scope-b" if scenario == "scope-exceeded" else "scope-a"}))
    supplied = context if scenario == "untrusted" else evidence
    if scenario == "allowed":
        constraints = control.authorize(supplied, request)
        assert constraints is request
        assert constraints.resource == "resource"
        assert constraints.scope == frozenset({"scope-a"})
    else:
        with pytest.raises(AuthorizationDenied, match="^Authorization denied$"):
            control.authorize(supplied, request)


def test_public_boundary_without_any_providers_denies_constructed_context():
    context = SecurityContext(CallMode.DIRECT, Principal(PrincipalKind.USER, "claimed-user"), source="claimed-source")
    with pytest.raises(AuthorizationDenied):
        AccessControl().authorize(context, AccessRequest("read", "resource", frozenset({"scope"})))
