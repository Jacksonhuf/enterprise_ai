"""All positive evidence and grants here are controlled test doubles only."""

import traceback

import pytest

from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest, Grant
from cognitive_platform.shared.errors import AuthorizationDenied, InternalCallError, InvalidSecurityContext
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


USER = Principal(PrincipalKind.USER, "test-user")
CLIENT = Principal(PrincipalKind.AGENT, "test-agent")
REQUEST = AccessRequest("read", "test-resource", frozenset({"scope-a"}))


class TestOnlyIdentity:
    __test__ = False

    def __init__(self, context):
        self.context = context
        self.evidence = object()

    def authenticate(self, evidence):
        return self.context if evidence is self.evidence else None


class TestOnlyPolicy:
    __test__ = False

    def __init__(self, grants):
        self.grants = grants
        self.checked = []

    def grant(self, principal, request):
        self.checked.append((principal, request))
        return self.grants.get(principal)


def test_only_setup(client=None):
    identity = TestOnlyIdentity(SecurityContext(CallMode.DIRECT if client is None else CallMode.DELEGATED, USER, client, "test-only"))
    grants = {p: Grant(p, "read", "test-resource", frozenset({"scope-a", "scope-b"})) for p in (USER, client) if p is not None}
    return identity, TestOnlyPolicy(grants)


# This is a helper, not a pytest case.
test_only_setup.__test__ = False


@pytest.mark.parametrize("missing", ["both", "identity", "policy"])
def test_no_default_trust_or_policy(missing):
    identity, policy = test_only_setup()
    control = AccessControl(None if missing in ("both", "identity") else identity, None if missing in ("both", "policy") else policy)
    with pytest.raises(AuthorizationDenied):
        control.authorize(identity.evidence, REQUEST)


@pytest.mark.parametrize("evidence", [None, {"user_id": "test-user", "authenticated": True}, SecurityContext(CallMode.DIRECT, USER, source="self-reported")])
def test_self_reported_identity_is_not_evidence(evidence):
    identity, policy = test_only_setup()
    with pytest.raises(AuthorizationDenied):
        AccessControl(identity, policy).authorize(evidence, REQUEST)
    assert policy.checked == []


@pytest.mark.parametrize("client", [None, CLIENT, Principal(PrincipalKind.APPLICATION, "test-app")])
def test_explicit_test_doubles_allow_only_unchanged_constraints(client):
    identity, policy = test_only_setup(client)
    allowed = AccessControl(identity, policy).authorize(identity.evidence, REQUEST)
    assert allowed is REQUEST
    assert allowed.scope == frozenset({"scope-a"})
    assert [p for p, _ in policy.checked] == ([USER] if client is None else [USER, client])


@pytest.mark.parametrize("missing", [USER, CLIENT])
def test_either_dual_identity_grant_missing_denies(missing):
    identity, policy = test_only_setup(CLIENT)
    del policy.grants[missing]
    with pytest.raises(AuthorizationDenied):
        AccessControl(identity, policy).authorize(identity.evidence, REQUEST)


@pytest.mark.parametrize("principal", [USER, CLIENT])
@pytest.mark.parametrize("change", ["principal", "resource", "action", "scope"])
def test_each_identity_must_match_resource_action_and_scope(principal, change):
    identity, policy = test_only_setup(CLIENT)
    values = dict(principal=principal, action="read", resource="test-resource", scope=frozenset({"scope-a"}))
    values[change] = {"principal": Principal(PrincipalKind.USER, "other-user"), "resource": "app-only", "action": "use-app", "scope": frozenset({"scope-b"})}[change]
    policy.grants[principal] = Grant(**values)
    with pytest.raises(AuthorizationDenied):
        AccessControl(identity, policy).authorize(identity.evidence, REQUEST)


def test_dual_scopes_cannot_be_unioned():
    identity, policy = test_only_setup(CLIENT)
    policy.grants[USER] = Grant(USER, "read", "test-resource", frozenset({"scope-a"}))
    policy.grants[CLIENT] = Grant(CLIENT, "read", "test-resource", frozenset({"scope-b"}))
    request = AccessRequest("read", "test-resource", frozenset({"scope-a", "scope-b"}))
    with pytest.raises(AuthorizationDenied):
        AccessControl(identity, policy).authorize(identity.evidence, request)


@pytest.mark.parametrize("action,resource,scope", [
    ("", "r", frozenset({"a"})), (None, "r", frozenset({"a"})),
    ("read", " ", frozenset({"a"})), ("read", None, frozenset({"a"})),
    ("read", "r", None), ("read", "r", frozenset()),
    ("read", "r", {"a"}), ("read", "r", "a"),
    ("read", "r", frozenset({""})), ("read", "r", frozenset({None})),
])
def test_empty_unknown_or_mutable_constraints_deny(action, resource, scope):
    with pytest.raises(AuthorizationDenied):
        AccessRequest(action, resource, scope)
    with pytest.raises(AuthorizationDenied):
        Grant(USER, action, resource, scope)


@pytest.mark.parametrize("provider", ["identity", "policy"])
@pytest.mark.parametrize("failure", [RuntimeError, TimeoutError])
def test_provider_failure_is_closed_and_does_not_leak(provider, failure, caplog):
    identity, policy = test_only_setup()

    def broken(*args):
        raise failure("sentinel-token-password")

    if provider == "identity":
        identity.authenticate = broken
    else:
        policy.grant = broken
    with pytest.raises(AuthorizationDenied) as caught:
        AccessControl(identity, policy).authorize(identity.evidence, REQUEST)
    error = caught.value
    assert str(error) == "Authorization denied"
    assert error.__context__ is None and error.__cause__ is None
    assert "sentinel-token-password" not in "".join(traceback.format_exception(error)) + caplog.text


@pytest.mark.parametrize("context", [None, True, {"authenticated": True}])
def test_invalid_identity_provider_result_denies(context):
    identity, policy = test_only_setup()
    identity.context = context
    with pytest.raises(AuthorizationDenied):
        AccessControl(identity, policy).authorize(identity.evidence, REQUEST)


@pytest.mark.parametrize("grant", [None, True, {"allowed": True}])
def test_invalid_or_denied_policy_result_denies(grant):
    identity, policy = test_only_setup()
    policy.grants[USER] = grant
    with pytest.raises(AuthorizationDenied):
        AccessControl(identity, policy).authorize(identity.evidence, REQUEST)


def test_internal_errors_distinguishable_and_values_redacted():
    assert isinstance(AuthorizationDenied(), InternalCallError)
    assert not isinstance(AuthorizationDenied(), InvalidSecurityContext)
    assert "test-resource" not in repr(REQUEST)
    assert "scope-a" not in repr(REQUEST)
    assert "test-user" not in repr(Grant(USER, "read", "test-resource", REQUEST.scope))
