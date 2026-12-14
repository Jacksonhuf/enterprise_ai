"""Explicit Windows-only AP-01/AP-02 for the enrolled T04 development instance."""

import argparse
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
import os
import subprocess
import sys
from uuid import uuid4

from cognitive_platform.domains.a_assets import a123_mysql, a6_mysql
from cognitive_platform.domains.a_assets.a123_model import Actor, AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a4_model import ContextLevel
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.a_assets.a6_model import LifecycleStatus, ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, LifecycleService, ReviewClaim, ReviewDecision, ReviewerAuthorization,
)
from cognitive_platform.domains.a_assets.be11_professional import EffectiveVersions
from cognitive_platform.domains.b_cognition import b1_mysql
from cognitive_platform.domains.b_cognition.b1_model import Limits, Member, Model, Version, package
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.g_governance.access_control import AccessControl

from .initialize import ROOT, load
from .local_02_accounts import CONFIG, HOST, METADATA, PORT, STORE, WINDOWS, account, admin, protected_store
from .local_02_dev import Connections, DevelopmentAuthority, denied, verify_connection
from .local_02_foundation import dry_run
from .validation.checks import require


VERSION = Version(Model("supply-chain", "supply-chain"), "1.2.0")
REF = ProfessionalRef(AssetKind.B1_MODEL, VERSION.model.model, VERSION.model.domain)
KEY = ProfessionalVersion(REF, VERSION.version)
ASSET = "ce642777c51940fba9c8327f066ab6e2"
SCOPE = f"a1/asset/{ASSET}"
DIGEST = "00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b"
MEMBER = "b6eb64dd188ea771f868e604fd70d7a6a18847cceb4ed9b4fd442451a4355952"
REASON = "本机开发初始正式语义包，接受 05C 已记录开放项"
CONSENT = STORE / "r2-consent.dpapi"
PROOF = STORE / "r2-review.dpapi"
REVOKED = STORE / "r2-review.revoked"
SHELL = WINDOWS / "WindowsPowerShell/v1.0/powershell.exe"


def now():
    return datetime.now(UTC)


def fingerprint(value):
    return sha256(value.encode()).hexdigest()


def protect(data, *, decrypt=False):
    """DPAPI CurrentUser authenticates the persisted envelope. No payload on argv."""
    action = "Unprotect" if decrypt else "Protect"
    script = (
        "Add-Type -AssemblyName System.Security; $ErrorActionPreference='Stop'; "
        "$inputStream=[Console]::OpenStandardInput(); $buffer=New-Object IO.MemoryStream; "
        "$inputStream.CopyTo($buffer); "
        f"$result=[Security.Cryptography.ProtectedData]::{action}($buffer.ToArray(),"
        "[Text.Encoding]::UTF8.GetBytes('T04-05C-R2'),[Security.Cryptography.DataProtectionScope]::CurrentUser); "
        "[Console]::OpenStandardOutput().Write($result,0,$result.Length)"
    )
    return subprocess.run([SHELL, "-NoProfile", "-NonInteractive", "-Command", script],
                          input=data, capture_output=True, timeout=15, check=True).stdout


def persist(path, record):
    sealed = protect(json.dumps(record, sort_keys=True).encode())
    require(protect(sealed, decrypt=True) == json.dumps(record, sort_keys=True).encode(), "DPAPI check failed")
    pending = path.with_suffix(f".{uuid4().hex}.pending")
    with pending.open("xb") as stream:
        stream.write(sealed)
        stream.flush()
        os.fsync(stream.fileno())
    # On Windows rename refuses to replace a prior consent or receipt.
    pending.rename(path)


def sealed_bytes(path):
    require(path.resolve() == path and path.is_file() and not path.is_symlink(), "Missing protected evidence")
    return path.read_bytes()


def read_record(path):
    return json.loads(protect(sealed_bytes(path), decrypt=True))


def binding(authority, instance):
    return dict(user=fingerprint(authority.user.subject), application=fingerprint(authority.app.subject),
                instance=fingerprint(instance), asset=ASSET, version=VERSION.scope(), digest=DIGEST, member=MEMBER,
                actions=["b1.review", "a6.activate"], reason=REASON)


def enroll(authority, instance):
    import ctypes

    require(not CONSENT.exists() and not PROOF.exists() and not REVOKED.exists(), "Existing evidence needs review")
    name = subprocess.run([WINDOWS / "whoami.exe"], capture_output=True, text=True, check=True).stdout.strip()
    message = (
        f"当前 Windows 用户 {name}\n已登记应用 {authority.app.subject}\n\n"
        "请确认你本人使用此账户担任本机 B1 专业审核负责人及本次生效操作者，"
        "操作期间没有其他人或程序同时修改该包、审核或 A6 状态。\n\n"
        f"supply-chain/supply-chain@1.2.0\nSHA-256 {DIGEST}\nA1 {ASSET}\n"
        f"{REASON}。\n\n"
        "确认后，应用可在 30 分钟内执行一次 AP-01 APPROVED 和获证后的 AP-02 本机生效，"
        "限已登记开发会话有效期内。审核证明由本机 Windows 用户保护，有效期 365 天，可提前撤销。"
        "取消将停止写入。"
    )
    require(ctypes.windll.user32.MessageBoxW(None, message, "T04-05C-R2 · 本机审核身份绑定",
                                            0x40000 | 0x10000 | 0x100 | 0x24) == 6, "Operator declined binding")
    require(authority.authenticate(authority.evidence) is not None, "Enrollment expired")
    accepted = now()
    persist(CONSENT, dict(binding=binding(authority, instance), reference="local.r2." + uuid4().hex,
                          request_id=uuid4().hex, issued=accepted.isoformat(),
                          write_until=min(accepted + timedelta(minutes=30), authority.expiry).isoformat(),
                          valid_until=(accepted + timedelta(days=365)).isoformat()))


def environment():
    sid = protected_store()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    require(config["sid"] == sid and fingerprint(config["uuid"]).startswith("6b9d0cbbf615"),
            "Unexpected Windows identity or database")
    authority = DevelopmentAuthority(sid, datetime.fromisoformat(config["expires_at"]),
                                     lambda: (STORE / "revoked").exists())
    require(authority.authenticate(authority.evidence) is not None, "Development authority unavailable")
    report, ddl = dry_run(load("validation/LOCAL-01_SCOPE.json"))
    plan = report["b1"]
    require((plan["domain"], plan["model"], plan["version"], plan["package_sha256"], plan["member_sha256"])
            == (VERSION.model.domain, VERSION.model.model, VERSION.version, DIGEST, MEMBER), "Wrong manifest")
    connections = Connections(config, readonly=True)
    for domain in ("a123", "b1", "a6"):
        verify_connection(connections, domain, ddl)
    return config, authority, plan["member"]


def validate_consent(record, expected, *, writing=False):
    current = now()
    issued = datetime.fromisoformat(record["issued"])
    deadline = datetime.fromisoformat(record["write_until"])
    expiry = datetime.fromisoformat(record["valid_until"])
    require(record["binding"] == expected and not REVOKED.exists() and issued <= current < expiry
            and issued < deadline <= issued + timedelta(minutes=30) and expiry == issued + timedelta(days=365)
            and (not writing or current < deadline), "Missing, revoked, mismatched or expired approval")


class LocalReviewer:
    """Check the protected, synchronous B1 receipt against the latest owning-service claim."""

    def __init__(self, authority, instance):
        self.expected = binding(authority, instance)
        self.seals = (sealed_bytes(CONSENT), sealed_bytes(PROOF))
        self.consent, self.proof = (json.loads(protect(data, decrypt=True)) for data in self.seals)

    def verify(self, claim):
        try:
            validate_consent(self.consent, self.expected)
            receipt = self.proof
            # The owning B1 writer uses UTC DATETIME (naive on MySQL readback).
            reviewed_at = claim.reviewed_at
            if reviewed_at.tzinfo is None:
                reviewed_at = reviewed_at.replace(tzinfo=UTC)
            if (type(claim) is ReviewClaim and claim.key == KEY and claim.digest == DIGEST
                    and type(claim.revision) is int and claim.revision > 0
                    and receipt["consent"] == self.consent and receipt["revision"] == claim.revision
                    and receipt["outcome"] == "APPROVED" and receipt["reviewed_at"] == reviewed_at.isoformat()
                    and datetime.fromisoformat(self.consent["issued"]) <= reviewed_at
                    < datetime.fromisoformat(self.consent["write_until"]) and reviewed_at <= now()
                    and (sealed_bytes(CONSENT), sealed_bytes(PROOF)) == self.seals):
                return ReviewerAuthorization(claim, ReviewDecision.ALLOW, self.consent["reference"])
        except (ValueError, OSError, KeyError, TypeError, AttributeError):
            pass
        return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)


def check_serial(instance):
    rows = admin("SELECT @@server_uuid, @@port, DATABASE(), CURRENT_USER(), "
                 "(SELECT COUNT(*) FROM information_schema.PROCESSLIST WHERE ID<>CONNECTION_ID() "
                 "AND (DB='cognitive_platform_metadata' OR USER IN ('t04r1_b1','t04r1_a6')));", "serial check")
    require(rows == [(instance, str(PORT), METADATA, "root@localhost", "0")], "Wrong instance or competing session")


def grants(connections, domain):
    with connections(domain) as connection, connection.cursor() as cursor:
        cursor.execute("SHOW GRANTS")
        return {row[0].replace(chr(96), "") for row in cursor.fetchall()}


@contextmanager
def temporary_insert(connections, domain, authority, consent):
    table = {"b1": "b1_review", "a6": "a6_asset_lifecycle_event"}[domain]
    instance = connections.config["uuid"]
    scope = f"{METADATA}.{table}"
    principal = f"'{account(domain)}'@'{HOST}'"
    target = f"ON {scope} TO {account(domain)}@{HOST}"
    original = grants(connections, domain)
    require(f"GRANT SELECT {target}" in original, "Expected read-only table grant missing")
    check_serial(instance)
    validate_consent(consent, binding(authority, instance), writing=True)
    require(read_record(CONSENT) == consent, "Consent changed")
    try:
        admin(f"GRANT INSERT ON {scope} TO {principal};", "temporary single-table permission")
        expected = (original - {f"GRANT SELECT {target}"}) | {f"GRANT SELECT, INSERT {target}"}
        require(grants(connections, domain) == expected, "Unexpected temporary grants")
        check_serial(instance)
        validate_consent(consent, binding(authority, instance), writing=True)
        if domain == "b1":
            authority.allow("b1.review", "b1.version", VERSION.scope())
        else:
            authority.allow("a6.activate", "a6.lifecycle", SCOPE, VERSION.scope())
        yield
    finally:
        for policy in authority.policy.values():
            policy.pop(("b1.review", "b1.version"), None)
            policy.pop(("a6.activate", "a6.lifecycle"), None)
        admin(f"REVOKE INSERT ON {scope} FROM {principal};", "restore original permissions")
        require(grants(connections, domain) == original, "Temporary grant cleanup needs attention")


class LocalActivation:
    def __init__(self, config, authority, member_name):
        self.authority = authority
        self.evidence = authority.evidence
        self.instance = config["uuid"]
        self.read = Connections(config, readonly=True)
        self.write = Connections(config, readonly=False)
        self.member = Member(member_name, (ROOT / "package/ontology" / member_name).read_bytes())
        require(self.member.digest == MEMBER and package([self.member], Limits())[1] == DIGEST, "Wrong TTL bytes")
        authority.allow("b1.read", "b1.model", VERSION.model.scope())
        authority.allow("b1.list_versions", "b1.model", VERSION.model.scope())
        authority.allow("b1.read", "b1.version", VERSION.scope())
        authority.allow("a1.read", "a1.binding", REF.scope())
        authority.allow("a123.read", "a123.asset", SCOPE)
        authority.allow("a6.read", "a6.lifecycle", SCOPE)
        authority.allow("a6.history", "a6.lifecycle", SCOPE)
        self.providers = dict(identity_provider=authority, policy_provider=authority)
        self.b1 = B1Service(b1_mysql.MySQLRepository(lambda: self.read("b1")), **self.providers)
        self.assets = AssetService(a123_mysql.MySQLRepository(lambda: self.read("a123")),
                                   ProfessionalSources(b1=self.b1, c1=None, a5=None), **self.providers)
        self.approval = B1LifecycleAdapter(self.b1)
        self.life = self.lifecycle(self.read)
        self.consent = read_record(CONSENT) if CONSENT.exists() else None

    def lifecycle(self, connections):
        return LifecycleService(a6_mysql.MySQLRepository(lambda: connections("a6")), self.assets,
                                self.approval, **self.providers)

    def inspect(self):
        evidence = self.evidence
        require(self.assets.find_by_professional_ref(evidence, REF) == ASSET
                and self.assets.get_asset(evidence, ASSET).snapshot.ref == REF, "A1 binding changed")
        versions, after = [], ""
        while True:
            page = self.b1.list_versions(evidence, VERSION.model, after=after)
            versions.extend(page["versions"])
            after = page["next_after"]
            if not after:
                break
        require(versions == [VERSION.version], "Unexpected B1 version history")
        record = self.b1.read_package(evidence, VERSION)
        require(record["key"] == VERSION and record["digest"] == DIGEST
                and record["members"] == [(self.member.name, self.member.content, MEMBER)], "B1 package changed")
        stages = [(row["stage"], row["status"], row["applicable"]) for row in record["validation"]]
        require(stages == [(1, "PASSED", True), (2, "PASSED", True), (3, "PASSED", True),
                           (4, "NOT_APPLICABLE", False)], "Unexpected technical validation")
        history = []
        while True:
            events = self.life.history(evidence, ASSET, after_revision=history[-1].revision if history else 0, limit=100)
            history.extend(events)
            if len(events) < 100:
                break
        require(self.life.get_lifecycle(evidence, ASSET) == (history[-1] if history else None), "A6 changed")
        reviews = record["reviews"]
        require(len(reviews) <= 1 and len(history) <= 1 and (not history or reviews), "Conflicting history")
        return reviews, history

    def negative_checks(self):
        denied(lambda: self.b1.record_review(self.evidence, VERSION, "APPROVED"), self.read)
        denied(lambda: self.life.activate(self.evidence, ASSET, KEY, expected_revision=0, reason=REASON), self.read)

    def review(self):
        def connect():
            connection = self.write("b1")
            with connection.cursor() as cursor:
                cursor.execute("SET SESSION time_zone = '+00:00'")
            return connection

        writer = B1Service(b1_mysql.MySQLRepository(connect), **self.providers)
        with temporary_insert(self.read, "b1", self.authority, self.consent):
            require(self.inspect() == ([], []) and not PROOF.exists(), "Review or event already present")
            validate_consent(self.consent, binding(self.authority, self.instance), writing=True)
            started = now()
            try:
                receipt = writer.record_review(self.evidence, VERSION, "APPROVED")
            except Exception:
                self.inspect()  # No service receipt means no attestation, even on an ambiguous commit.
                raise
            ended = now()
            reviews, history = self.inspect()
            require(len(reviews) == 1 and not history, "Concurrent review or activation")
            row = reviews[0]
            reviewed = row["created_at"].replace(tzinfo=UTC)
            require(row["outcome"] == "APPROVED" and row["provenance"] == "G1"
                    and receipt == {"revision": row["revision"], "outcome": row["outcome"]}
                    and started <= reviewed <= ended, "B1 receipt or review time mismatch")
            persist(PROOF, dict(consent=self.consent, reviewed_at=reviewed.isoformat(), **receipt))

    def verify_review(self, reviews):
        require(len(reviews) == 1 and reviews[0]["outcome"] == "APPROVED", "No approved review")
        verifier = LocalReviewer(self.authority, self.instance)
        require(verifier.consent == self.consent, "Different approval")
        self.approval = B1LifecycleAdapter(self.b1, reviewer_verifier=verifier)
        self.life = self.lifecycle(self.read)
        expected = (DIGEST, reviews[0]["revision"], self.consent["reference"])
        require(self.approval.read_approval(self.evidence, KEY) == expected, "Unverified B1 review")

    def activate(self, reviews):
        with temporary_insert(self.read, "a6", self.authority, self.consent):
            require(self.inspect() == (reviews, []), "State changed before activation")
            self.verify_review(reviews)
            validate_consent(self.consent, binding(self.authority, self.instance), writing=True)
            writer = self.lifecycle(self.write)
            try:
                writer.activate(self.evidence, ASSET, KEY, expected_revision=0,
                                reason=REASON + " · " + self.consent["reference"], request_id=self.consent["request_id"])
            except Exception:
                current, events = self.inspect()
                if current != reviews or len(events) != 1 or events[0].request_id != self.consent["request_id"]:
                    raise

    def verify_event(self, event):
        identities = self.consent["binding"]
        version = EffectiveVersions(self.assets, self.life, self.approval).resolve(self.evidence, REF)
        reviewed_at = datetime.fromisoformat(read_record(PROOF)["reviewed_at"])
        require(event.status is LifecycleStatus.EFFECTIVE and event.version == version and version.asset_id == ASSET
                and version.key == KEY and version.digest == DIGEST and event.revision == version.lifecycle_revision
                and reviewed_at <= event.changed_at < datetime.fromisoformat(self.consent["write_until"])
                and event.request_id == self.consent["request_id"] and version.review_ref == self.consent["reference"]
                and event.actor == Actor(identities["user"], "application", identities["application"])
                and event.reason == REASON + " · " + self.consent["reference"], "Unexpected effective event")
        self.authority.allow("a4.context.summary", "a4.asset", SCOPE)
        self.authority.allow("a4.context.standard", "a4.asset", SCOPE)
        a4 = A4Service(self.assets, self.life, self.b1, self.approval, access=AccessControl(self.authority, self.authority))
        result = a4.get_context(self.evidence, ASSET, level=ContextLevel.STANDARD)
        require(result["asset"]["version"] == {"package_version": VERSION.version, "activation_revision": event.revision}
                and result["professional"]["package_digest"] == DIGEST
                and result["professional"]["review_revision"] == version.review_revision, "A4 version differs")
        return dict(status=event.status.value, revision=event.revision, changed_at=event.changed_at.isoformat(),
                    request_id=event.request_id, review_ref=version.review_ref, a4="STANDARD_VERIFIED")

    def run(self, mode):
        self.negative_checks()
        reviews, events = self.inspect()
        if mode == "apply" and not reviews:
            require(self.consent is not None and not PROOF.exists(), "Missing consent or prior receipt")
            self.review()
            reviews, events = self.inspect()
        if reviews:
            self.verify_review(reviews)
            if mode == "apply" and not events:
                self.activate(reviews)
                reviews, events = self.inspect()
                self.verify_review(reviews)
        if mode != "preflight":
            require(len(events) == 1, "Activation not verified")
        event = self.verify_event(events[0]) if events else None
        self.negative_checks()
        require(self.inspect() == (reviews, events), "History changed during verification")
        return dict(instance=fingerprint(self.instance)[:12], asset=ASSET, digest=DIGEST, member=MEMBER,
                    validation=["PASSED"] * 3 + ["NOT_APPLICABLE"], mode=mode, review_count=len(reviews),
                    review=reviews[0] if reviews else None, events=len(events), lifecycle=event,
                    unauthorized_writes_denied=4, grants="BASELINE", team_g="NOT_RUN")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "enroll", "apply", "verify"))
    parser.add_argument("--confirm-local-development", action="store_true", required=True)
    args = parser.parse_args(argv)
    try:
        config, authority, member = environment()
        runner = LocalActivation(config, authority, member)
        if args.mode == "enroll":
            require(runner.inspect() == ([], []), "Existing history")
            enroll(authority, config["uuid"])
            return 0
        if args.mode == "apply":
            import msvcrt

            with (STORE / "r2-serial.lock").open("a+b") as lock:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                result = runner.run(args.mode)
        else:
            result = runner.run(args.mode)
        print(json.dumps(result, default=str))
    except Exception as failure:
        detail = str(failure) if type(failure) is ValueError else getattr(failure, "code", type(failure).__name__)
        print(f"Local verification stopped ({detail})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
