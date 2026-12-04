"""Isolated identities and review evidence for OPT-02 tests only."""

from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from threading import Lock
from types import SimpleNamespace
from uuid import UUID

from backend.tests.unit.test_b1_semantics import _MemoryStore
from backend.tests.unit.test_be06_a123_service import MemoryRepository as AssetStore
from backend.tests.unit.test_be07_a6_service import MemoryRepository as LifecycleStore
from cognitive_platform import abc_provider
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a123_model import SubjectRef
from cognitive_platform.domains.a_assets.a6_model import CompatibilityProof, ConsumerDependency
from cognitive_platform.domains.a_assets.a6_service import ReviewDecision, ReviewerAuthorization
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
from scripts.seeds.a1_minimum_trusted import (
    APPLY, CHECK, EvidenceSource, MinimumAssetSeeder, REFERENCE, Repositories, SeedApproval, SeedError,
    SeedRequest, SeedTarget, VERSION, WRITE_ACTIONS,
)
from scripts.poc.be10.run import LIMITS as UNUSED_C2_LIMITS


APPROVAL = "opt02-test-approval"
NOW = datetime(2026, 12, 3, 8, tzinfo=UTC)
REQUEST = SeedRequest(SeedTarget(UUID("11111111-1111-4111-8111-111111111111")), "tenant_issue_fix",
                      "u_issue_fix_operator", "app_issue_fix", SubjectRef("USER", "u_issue_fix_owner"))
DEPENDENCY = ConsumerDependency("opt02.test", "minimum-b1", "1.1.0")


class TestApprovalSource:
    """A preloaded test decision and an independent observer of committed review evidence."""

    __test__ = False

    def __init__(self, decision, observe, *, clock=None, lookup=None):
        self.decision = decision
        self.observe = observe
        self.available = True
        self.now = NOW
        self.clock = clock or (lambda: self.now)
        self.lookup = lookup

    def read(self, reference):
        if not self.available:
            raise RuntimeError("test approval source unavailable")
        decision = self.decision if self.lookup is None else self.lookup(reference)
        return decision if decision is not None and decision.reference == reference else None

    def verify_review(self, reference, claim):
        approval = self.read(reference)
        now = self.clock()
        # The MySQL recipe pins the session to UTC and B1 returns its DATETIME as a naive datetime.
        reviewed_at = claim.reviewed_at if claim.reviewed_at.tzinfo is not None else claim.reviewed_at.replace(tzinfo=UTC)
        if (approval is None or approval.revoked or not approval.valid_from <= now < approval.expires_at
                or "b1.review" not in approval.actions or claim.key != approval.request.version
                or claim.digest != approval.request.digest or claim.revision != 1
                or not approval.valid_from <= reviewed_at <= now):
            return None
        expected_actors = {kind: sha256(subject.encode()).hexdigest() for kind, subject in (
            ("user", approval.request.operator), ("application", approval.request.application),
        )}
        if self.observe(claim) != (expected_actors, reviewed_at):
            return None
        return ReviewerAuthorization(claim, ReviewDecision.ALLOW, reference)


class TestAccess:
    __test__ = False

    def __init__(self, request, asset_id):
        self.request = request
        self.asset_id = asset_id
        self.operator, self.observer, self.other = object(), object(), object()
        self.revoked = set()
        self.contexts = {evidence: SecurityContext(
            CallMode.DELEGATED, Principal(PrincipalKind.USER, user), Principal(PrincipalKind.APPLICATION, app),
            "opt02-test-fixture",
        ) for evidence, user, app in (
            (self.operator, request.operator, request.application),
            (self.observer, "u_issue_fix_observer", "app_issue_fix_observer"),
            (self.other, "u_issue_fix_other", "app_issue_fix_other"),
        )}
        self.denied_principals = set()

    def authenticate(self, evidence):
        return self.contexts.get(evidence)

    def tenant_for(self, evidence):
        if evidence not in self.contexts:
            return None
        return "tenant_issue_fix_other" if evidence is self.other else self.request.tenant

    def grant(self, principal, request):
        evidence = next((key for key, context in self.contexts.items()
                         if principal in (context.user, context.client)), None)
        if evidence is None or principal in self.denied_principals:
            return None
        catalog = frozenset({"a4/catalog/consumer"})
        if evidence is self.other or evidence in self.revoked:
            if request.action != "a4.discover" or request.scope != catalog:
                return None
        else:
            reads = {"b1.read", "b1.list_versions", "a1.read", "a123.read", "a6.read", "a6.resolve", "a4.discover",
                     "a4.context.summary", "a4.context.standard", "a4.projection.read"}
            writes = set(WRITE_ACTIONS) | {"a3.assign"}
            if request.action not in (reads | writes if evidence is self.operator else reads):
                return None
            scopes = set(catalog) | {self.request.scope, VERSION.model.scope(), VERSION.scope(), self.request.owner.scope()}
            if any(scope.startswith("a1/asset/") for scope in request.scope):
                asset_id = self.asset_id()
                if asset_id is not None:
                    scopes.add(f"a1/asset/{asset_id}")
            if not request.scope <= scopes:
                return None
        return Grant(principal, request.action, request.resource, request.scope)

    def eligible(self, evidence, subject):
        return evidence is self.operator and subject == self.request.owner

    def asset_ids(self, evidence, view):
        asset_id = self.asset_id() if evidence is self.observer and evidence not in self.revoked else None
        return (asset_id,) if asset_id else ()


class _ReviewStore(_MemoryStore):
    def review(self, stored_id, outcome, actors):
        row = super().review(stored_id, outcome, actors)
        row["created_at"] = NOW
        return row


class MemoryStorage:
    evidence_source = EvidenceSource.OFFLINE_FIXTURE
    target = REQUEST.target

    def __init__(self):
        self.b1, self.assets, self.lifecycle = _ReviewStore(), AssetStore(), LifecycleStore()
        self.lock = Lock()

    def readers(self):
        return Repositories(self.b1, self.assets, self.lifecycle)

    def writers(self, assert_exclusive):
        assert_exclusive()
        return self.readers()

    @contextmanager
    def exclusive(self):
        if not self.lock.acquire(blocking=False):
            raise SeedError("SEED_ALREADY_RUNNING")
        try:
            def assert_exclusive():
                assert self.lock.locked()
            yield assert_exclusive
        finally:
            self.lock.release()

    def observation(self, claim):
        version = self.b1.version(VERSION)
        if version is not None:
            for record in self.b1.reviews(version["id"]):
                if record["revision"] == claim.revision and record["outcome"] == "APPROVED":
                    return record["actors"], record["created_at"]
        return None

    def counts(self):
        return (len(self.b1.models), len(self.b1.versions), sum(len(p[3]) for p in self.b1.packages.values()),
                len(self.assets.assets), sum(len(records) for records in self.assets.changes.values()),
                sum(len(records) for records in self.lifecycle.records.values()))


class SeedFixture:
    def __init__(self):
        self.storage = MemoryStorage()
        self.security = TestAccess(REQUEST, lambda: self.storage.assets.find(REFERENCE))
        self.approvals = TestApprovalSource(SeedApproval(APPROVAL, REQUEST, frozenset((CHECK, APPLY, *WRITE_ACTIONS)),
                                                        NOW - timedelta(minutes=1), NOW + timedelta(minutes=1), False),
                                            self.storage.observation)

    def seeder(self, request=REQUEST, reference=APPROVAL):
        return make_seeder(request, self.security, self.approvals, self.storage, reference)


def make_seeder(request, security, approvals, storage, reference=APPROVAL):
    return MinimumAssetSeeder(request, approval_reference=reference, evidence=security.operator,
                              identity_provider=security, policy_provider=security, tenant_for=security.tenant_for,
                              directory=security, approvals=approvals, storage=storage, clock=approvals.clock)


def build_a4(monkeypatch, repositories, security, approvals, reference=APPROVAL):
    def unused(*args):
        raise AssertionError("Non-OPT-02 provider used in the minimum seed test")

    def verify(claim):
        return approvals.verify_review(reference, claim)

    def compatible(evidence, dependency, version):
        request = security.request
        if (dependency == DEPENDENCY and version.asset_id == security.asset_id()
                and version.key == request.version and version.digest == request.digest):
            return CompatibilityProof(dependency, version, True)
        return None

    with monkeypatch.context() as patch:
        for name, repo in (("B1Repository", repositories.b1), ("AssetRepository", repositories.assets),
                           ("LifecycleRepository", repositories.lifecycle), ("MySQLProjection", SimpleNamespace())):
            patch.setattr(abc_provider, name, lambda _, repo=repo: repo)
        providers = abc_provider.build_abc_providers(
            connections=abc_provider.AbcConnections(*(unused,) * 7), identity_provider=security, policy_provider=security,
            discovery_scope=security, reviewer_verifier=SimpleNamespace(verify=verify),
            structure_reader=SimpleNamespace(read=unused), resource_readiness=SimpleNamespace(resource=unused),
            deployment_resolver=SimpleNamespace(resolve=unused), confirmation_authority=SimpleNamespace(verify=unused),
            scope_authority=SimpleNamespace(resolve=unused), audit_port=SimpleNamespace(record=unused),
            c2_limits=UNUSED_C2_LIMITS,
            version_compatibility=SimpleNamespace(check=compatible),
        )
    evidence = {"Bearer fixture-observer": security.observer, "Bearer fixture-other": security.other}
    runtime = TrustedHttpRuntime(a4_evidence=lambda request: evidence.get(request.headers.get("authorization")),
                                 verify_bearer=unused)
    return providers, compose_api(providers, runtime)


def interrupt_after(monkeypatch, service, method):
    original = getattr(service, method)

    def lost_result(*args, **kwargs):
        original(*args, **kwargs)
        raise InterruptedError("test interruption after the domain call committed")

    monkeypatch.setattr(service, method, lost_result)
