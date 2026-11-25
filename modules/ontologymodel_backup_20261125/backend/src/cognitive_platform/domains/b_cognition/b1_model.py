from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
import re

from cognitive_platform.shared.errors import InternalCallError


class B1Error(InternalCallError):
    def __init__(self, code, validation=()):
        self.code = code
        self.validation = tuple(validation)
        super().__init__(code)


def now():
    return datetime.now(UTC).isoformat()


def level(stage, status, validator, started=None, *diagnostics):
    return {"stage": stage, "status": status, "applicable": status != "NOT_APPLICABLE", "validator": validator,
            "started": started, "diagnostics": list(diagnostics)}


def token(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}", value) and ".." not in value


@dataclass(frozen=True)
class Model:
    domain: str
    model: str

    def valid(self):
        return token(self.domain) and token(self.model)

    def scope(self):
        return f"b1/model/{self.domain}/{self.model}"


@dataclass(frozen=True)
class Version:
    model: Model
    version: str

    def valid(self):
        return type(self.model) is Model and self.model.valid() and token(self.version)

    def scope(self):
        return f"{self.model.scope()}/version/{self.version}"


@dataclass(frozen=True)
class Member:
    name: str
    content: bytes = field(repr=False)

    @property
    def digest(self):
        return sha256(self.content).hexdigest()


@dataclass(frozen=True)
class Limits:
    members: int = 16
    member_bytes: int = 524_288
    package_bytes: int = 2_097_152
    triples: int = 20_000
    timeout: float = 5.0

    def __post_init__(self):
        for name, ceiling in (("members", 16), ("member_bytes", 524_288), ("package_bytes", 2_097_152), ("triples", 20_000)):
            value = getattr(self, name)
            if type(value) is not int or not 0 < value <= ceiling:
                raise B1Error("INVALID_LIMITS")
        if type(self.timeout) not in (int, float) or not 0 < self.timeout <= 5:
            raise B1Error("INVALID_LIMITS")


def package(members, limits):
    started = now()
    invalid = None
    names = set()
    total = 0
    if type(members) not in (list, tuple) or not 1 <= len(members) <= limits.members:
        invalid = "MEMBER_COUNT"
    else:
        for member in members:
            if (type(member) is not Member or not token(member.name) or not member.name.endswith(".ttl")
                    or member.name.casefold() in names):
                invalid = "MEMBER_NAME"
                break
            names.add(member.name.casefold())
            if type(member.content) is not bytes or not 1 <= len(member.content) <= limits.member_bytes:
                invalid = "MEMBER_BYTES"
                break
            total += len(member.content)
            if total > limits.package_bytes:
                invalid = "PACKAGE_BYTES"
                break
            try:
                member.content.decode("utf-8-sig")
            except UnicodeError:
                invalid = "MEMBER_ENCODING"
                break
    if invalid:
        raise B1Error("VALIDATION_FAILED", (level(1, "FAILED", "B1/1", started, invalid),))
    ordered = tuple(sorted(members, key=lambda member: member.name))
    fingerprint = sha256()
    for member in ordered:
        fingerprint.update(member.name.encode("ascii") + b"\x00" + len(member.content).to_bytes(8, "big"))
        fingerprint.update(member.content)
        fingerprint.update(bytes.fromhex(member.digest))
    return ordered, fingerprint.hexdigest(), level(1, "PASSED", "B1/1", started)
