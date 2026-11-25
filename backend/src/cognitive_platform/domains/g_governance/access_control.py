"""G1 public internal boundary. No providers are installed by default."""

from dataclasses import dataclass, field
from typing import Protocol

from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import Principal, SecurityContext


def _valid_target(action: str, resource: str, scope: frozenset[str]) -> bool:
    return (
        isinstance(action, str) and bool(action.strip())
        and isinstance(resource, str) and bool(resource.strip())
        and isinstance(scope, frozenset) and bool(scope)
        and all(isinstance(item, str) and bool(item.strip()) for item in scope)
    )


@dataclass(frozen=True)
class AccessRequest:
    action: str
    resource: str = field(repr=False)
    scope: frozenset[str] = field(repr=False)

    def __post_init__(self):
        if not _valid_target(self.action, self.resource, self.scope):
            raise AuthorizationDenied()


@dataclass(frozen=True)
class Grant:
    principal: Principal = field(repr=False)
    action: str
    resource: str = field(repr=False)
    scope: frozenset[str] = field(repr=False)

    def __post_init__(self):
        if not isinstance(self.principal, Principal) or not _valid_target(self.action, self.resource, self.scope):
            raise AuthorizationDenied()


class IdentityProvider(Protocol):
    def authenticate(self, evidence: object) -> SecurityContext | None: ...


class PolicyProvider(Protocol):
    def grant(self, principal: Principal, request: AccessRequest) -> Grant | None: ...


class AccessControl:
    def __init__(self, identity_provider: IdentityProvider | None = None, policy_provider: PolicyProvider | None = None):
        self._identity_provider = identity_provider
        self._policy_provider = policy_provider

    def authorize(self, evidence: object, request: AccessRequest) -> AccessRequest:
        """Return unchanged constraints or deny; this never accesses business data."""
        # Catch provider failures without retaining their potentially secret exception chain.
        try:
            permitted = self._permits(evidence, request)
        except Exception:
            permitted = False
        if not permitted:
            raise AuthorizationDenied()
        return request

    def _permits(self, evidence: object, request: AccessRequest) -> bool:
        if self._identity_provider is None or self._policy_provider is None:
            return False
        if not isinstance(request, AccessRequest):
            return False
        request.__post_init__()
        context = self._identity_provider.authenticate(evidence)
        if not isinstance(context, SecurityContext):
            return False
        context.__post_init__()
        principals = (context.user,) if context.client is None else (context.user, context.client)
        for principal in principals:
            grant = self._policy_provider.grant(principal, request)
            if not isinstance(grant, Grant):
                return False
            grant.__post_init__()
            if (
                grant.principal != principal or grant.action != request.action
                or grant.resource != request.resource or not request.scope <= grant.scope
            ):
                return False
        return True
