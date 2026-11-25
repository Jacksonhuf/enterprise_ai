"""HTTP-independent identity values. Construction does not establish trust."""

from dataclasses import dataclass, field
from enum import Enum

from cognitive_platform.shared.errors import InvalidSecurityContext


class PrincipalKind(Enum):
    USER = "user"
    APPLICATION = "application"
    AGENT = "agent"
    SERVICE = "service"


class CallMode(Enum):
    DIRECT = "direct"
    DELEGATED = "delegated"


@dataclass(frozen=True)
class Principal:
    kind: PrincipalKind
    subject: str = field(repr=False)

    def __post_init__(self):
        if not isinstance(self.kind, PrincipalKind) or not isinstance(self.subject, str) or not self.subject.strip():
            raise InvalidSecurityContext()


@dataclass(frozen=True)
class SecurityContext:
    mode: CallMode
    user: Principal | None = field(default=None, repr=False)
    client: Principal | None = field(default=None, repr=False)
    source: str = field(default="", repr=False)

    def __post_init__(self):
        if not isinstance(self.source, str) or not self.source.strip():
            raise InvalidSecurityContext()
        if not isinstance(self.user, Principal) or self.user.kind is not PrincipalKind.USER:
            raise InvalidSecurityContext()
        if self.mode is CallMode.DIRECT:
            if self.client is not None:
                raise InvalidSecurityContext()
        elif self.mode is CallMode.DELEGATED:
            if not isinstance(self.client, Principal) or self.client.kind not in (PrincipalKind.APPLICATION, PrincipalKind.AGENT):
                raise InvalidSecurityContext()
        else:
            raise InvalidSecurityContext()
