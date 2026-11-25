"""Do not opt in until G2-DB for the dedicated BE-05 schema is approved."""

from concurrent.futures import ThreadPoolExecutor
import os
from threading import Barrier
from uuid import uuid4

import mysql.connector
import pytest

from backend.tests.unit.test_a5_mapping import EVIDENCE, fixture
from cognitive_platform.domains.a_assets.a5_model import A5Error
from cognitive_platform.domains.a_assets.a5_mysql import MySQLRepository


pytestmark = pytest.mark.skipif(os.getenv("A5_MYSQL_L2") != "1", reason="Requires independent G2-DB approval")
SCHEMA = "ecp_a5_be05_test"


def test_real_append_read_race_and_rollback():
    def connect():
        return mysql.connector.connect(host="127.0.0.1", port=3306, database=SCHEMA, connection_timeout=5,
                                       user=os.environ["A5_MYSQL_USER"], password=os.environ["A5_MYSQL_PASSWORD"])

    repository = MySQLRepository(connect)
    service, _, _, _, _, candidates = fixture(repository)
    draft = candidates["A"]
    key = f"test-be05-{uuid4().hex}"
    first = service.create(EVIDENCE, key, draft)
    assert service.get(EVIDENCE, key) == first
    with pytest.raises(A5Error, match="ALREADY_EXISTS"):
        service.create(EVIDENCE, key, draft)

    barrier = Barrier(2, timeout=10)

    def race(label):
        barrier.wait()
        try:
            return service.revise(EVIDENCE, key, draft.model_copy(update={"name": label}), expected_revision=1)
        except A5Error as failure:
            assert failure.code == "WRITE_CONFLICT"
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = tuple(pool.map(race, ("writer-one", "writer-two")))
    winners = tuple(result for result in results if result is not None)
    assert len(winners) == 1 and winners[0].revision == 2
    assert service.get(EVIDENCE, key) == winners[0]
    assert service.get(EVIDENCE, key, revision=1) == first
    with pytest.raises(A5Error, match="ALREADY_EXISTS"):
        with repository.transaction() as store:
            store.append(first, 2)
    assert service.get(EVIDENCE, key) == winners[0]
