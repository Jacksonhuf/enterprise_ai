"""Verify concurrency, cross-connection reads, and rollback on the BE-06 schema.

Requires G2 approval, four empty migrated tables, and the isolated app credential.
A passing run leaves one synthetic asset and two responsibility history entries.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import replace
import os
from threading import Barrier
from uuid import uuid4

import mysql.connector
import pytest

from cognitive_platform.domains.a_assets.a123_model import (
    AssetError, AssetKind, Metadata, ProfessionalRef, ProfessionalSnapshot, Responsibility, SubjectRef,
)
from cognitive_platform.domains.a_assets.a123_mysql import MySQLRepository
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


pytestmark = pytest.mark.skipif(os.getenv("BE06_MYSQL_L2") != "1", reason="Requires independent BE-06 G2-DB approval")
SCHEMA = "ecp_a123_be06_test"
APP_USER = "a123_be06_app"
EVIDENCE = object()
OWNER = SubjectRef("USER", "be06-fixture-owner")
OTHER = SubjectRef("GROUP", "be06-fixture-team")
TABLES = ("a1_asset", "a2_asset_metadata", "a3_asset_responsibility", "a3_asset_responsibility_history")


class Identity:
    def authenticate(self, evidence):
        if evidence is EVIDENCE:
            return SecurityContext(CallMode.DELEGATED, Principal(PrincipalKind.USER, "be06-fixture-user"),
                                   Principal(PrincipalKind.APPLICATION, "be06-fixture-app"), "be06-g2-fixture")


class ScopedPolicy:
    def __init__(self, refs):
        self.grants = {("a1.binding", action): frozenset(ref.scope() for ref in refs)
                       for action in ("a1.register", "a1.read", "a3.assign")}
        self.grants["a1.binding", "a3.assign"] |= {OWNER.scope(), OTHER.scope()}

    def grant(self, principal, request):
        if scope := self.grants.get((request.resource, request.action)):
            return Grant(principal, request.action, request.resource, scope)

    def add_asset(self, asset_id):
        scope = frozenset({f"a1/asset/{asset_id}"})
        for action in ("a123.read", "a2.update", "a3.update", "a3.history"):
            self.grants["a123.asset", action] = scope
        self.grants["a123.asset", "a3.assign"] = scope | {OWNER.scope(), OTHER.scope()}


class SyntheticSource:
    def read(self, evidence, ref):
        assert evidence is EVIDENCE
        return ProfessionalSnapshot(ref, "隔离测试资源", "RELATIONAL", 1)


class SyntheticDirectory:
    def eligible(self, evidence, subject):
        return evidence is EVIDENCE and subject in (OWNER, OTHER)


class InstrumentedRepository(MySQLRepository):
    def __init__(self, connect, method, wrap):
        super().__init__(connect)
        self._method = method
        self._wrap = wrap

    @contextmanager
    def transaction(self, *, readonly=False):
        with super().transaction(readonly=readonly) as store:
            if not readonly:
                setattr(store, self._method, self._wrap(getattr(store, self._method)))
            yield store


@pytest.fixture
def connect():
    if os.getenv("BE06_MYSQL_SCHEMA") != SCHEMA or not os.getenv("BE06_MYSQL_PASSWORD"):
        pytest.fail("Missing explicit BE-06 isolated schema selection or temporary credential", pytrace=False)

    def open_connection():
        return mysql.connector.connect(
            host="127.0.0.1", port=3306, database=SCHEMA, user=APP_USER, password=os.environ["BE06_MYSQL_PASSWORD"],
            charset="utf8mb4", connection_timeout=5, read_timeout=15, write_timeout=15, autocommit=False,
        )

    return open_connection


def counts(connect):
    try:
        with closing(connect()) as connection, closing(connection.cursor()) as cursor:
            cursor.execute("SELECT DATABASE(), CURRENT_USER(), CURRENT_ROLE(), @@sql_mode")
            schema, account, active_roles, sql_mode = cursor.fetchone()
            assert (schema, account, active_roles) == (SCHEMA, f"{APP_USER}@127.0.0.1", "NONE")
            assert {"STRICT_TRANS_TABLES", "STRICT_ALL_TABLES"}.intersection(sql_mode.split(","))
            result = []
            for table in TABLES:
                cursor.execute(f"SELECT COUNT(*) FROM {table}")
                result.append(cursor.fetchone()[0])
            return tuple(result)
    except mysql.connector.Error:
        pytest.fail("BE-06 isolated schema verification failed", pytrace=False)


def rendezvous(barrier, operation, *, after=False):
    def synchronized(*args):
        if after:
            result = operation(*args)
            barrier.wait(timeout=10)
            return result
        barrier.wait(timeout=10)
        return operation(*args)

    return synchronized


def test_mysql_cross_connection_unique_binding_cas_and_atomic_rollback(connect):
    assert counts(connect) == (0, 0, 0, 0), "Stop if the approved isolated schema is not empty"
    ref = ProfessionalRef(AssetKind.C1_RESOURCE, f"be06-{uuid4().hex}")
    fault_ref = replace(ref, object_id=f"be06-{uuid4().hex}")
    policy = ScopedPolicy((ref, fault_ref))

    def service(repository):
        return AssetService(repository, SyntheticSource(), identity_provider=Identity(), policy_provider=policy,
                            directory=SyntheticDirectory())

    fault_attempts = []

    def fail_history(operation):
        def insert_without_required_reason(asset_id, change):
            fault_attempts.append(change.revision)
            operation(asset_id, replace(change, reason=None))

        return insert_without_required_reason

    failing = service(InstrumentedRepository(connect, "append_history", fail_history))
    with pytest.raises(AssetError, match="^STORAGE_ERROR$"):
        failing.register_asset(EVIDENCE, fault_ref, responsibility=Responsibility(OWNER))
    assert fault_attempts == [1] and counts(connect) == (0, 0, 0, 0)

    inserts = Barrier(2)
    concurrent = service(InstrumentedRepository(connect, "insert", lambda operation: rendezvous(inserts, operation)))
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(concurrent.register_asset, EVIDENCE, ref, responsibility=Responsibility(owner))
                   for owner in (OWNER, OTHER)]
        asset_id, second_id = (result.result(timeout=25) for result in futures)
    assert asset_id == second_id and counts(connect) == (1, 1, 1, 1)

    policy.add_asset(asset_id)
    reader = service(MySQLRepository(connect))
    original = reader.get_asset(EVIDENCE, asset_id)
    assert reader.find_by_professional_ref(EVIDENCE, ref) == asset_id
    assert reader.find_by_professional_ref(EVIDENCE, fault_ref) is None
    assert original.metadata.name == "隔离测试资源"
    assert reader.update_metadata(EVIDENCE, asset_id, Metadata("隔离通用元数据"), expected_revision=1) == 2
    with pytest.raises(AssetError, match="^STORAGE_ERROR$"):
        failing.update_responsibility(EVIDENCE, asset_id, Responsibility(OWNER, OTHER), expected_revision=1,
                                      reason="验证更新回滚")
    assert reader.get_asset(EVIDENCE, asset_id).responsibility == original.responsibility
    assert fault_attempts == [1, 2] and counts(connect) == (1, 1, 1, 1)

    reads = Barrier(2)
    concurrent = service(InstrumentedRepository(connect, "get", lambda operation: rendezvous(reads, operation, after=True)))

    def update(owner):
        try:
            return concurrent.update_responsibility(EVIDENCE, asset_id, Responsibility(owner, OTHER),
                                                    expected_revision=1, reason="验证并发更新")
        except AssetError as failure:
            return failure.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert set(pool.map(update, (OWNER, OTHER))) == {2, "WRITE_CONFLICT"}
    after = reader.get_asset(EVIDENCE, asset_id)
    history = reader.responsibility_history(EVIDENCE, asset_id)
    assert after.metadata.name == "隔离通用元数据" and after.metadata_revision == 2
    assert after.responsibility_revision == 2 and [event.revision for event in history] == [1, 2]
    assert history[1].previous == original.responsibility and history[1].current == after.responsibility
    assert counts(connect) == (1, 1, 1, 2)
