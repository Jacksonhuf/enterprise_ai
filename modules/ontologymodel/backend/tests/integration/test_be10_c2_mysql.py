"""GATE-DB/CREDENTIAL: use only the separately approved BE-10 metadata schema."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from uuid import uuid4

import mysql.connector
import pytest

from cognitive_platform.domains.c_resources.c2_model import RuntimeStatus
from cognitive_platform.domains.c_resources.c2_mysql import MySQLRuntimeRepository
from cognitive_platform.domains.c_resources.c2_obda import compile_config
from scripts.poc.be10.run import specimen


pytestmark = pytest.mark.skipif(os.getenv("BE10_MYSQL_L3") != "1", reason="Requires BE-10 GATE-DB/CREDENTIAL")


def connect():
    return mysql.connector.connect(
        host="127.0.0.1", port=3306, database="ecp_be10_meta", user="ecp_be10_runtime",
        password=os.environ["BE10_DB_RUNTIME_PASSWORD"], connection_timeout=5, read_timeout=10, write_timeout=10,
    )


def test_persist_across_connections_and_rollback_concurrent_runtime_revisions():
    observation = specimen()
    key = observation.dependencies.key.model_copy(update={"asset_id": uuid4().hex})
    observation = replace(observation, dependencies=observation.dependencies.model_copy(update={"key": key}))
    repository = MySQLRuntimeRepository(connect)

    # Verify approved target before C2 writes.
    with connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT @@server_uuid, DATABASE(), CURRENT_USER()")
            assert cursor.fetchone() == (os.environ["BE10_DB_EXPECTED_UUID"], "ecp_be10_meta",
                                         "ecp_be10_runtime@127.0.0.1")

    def append(*, should_rollback=False):
        with repository.transaction(key) as slot:
            config = compile_config(observation, slot.last + 1)
            status = RuntimeStatus(ref=config.ref, dependencies=config.dependencies, generator=config.generator,
                                   obda_digest=config.obda_digest, ontology_digest=config.ontology_digest,
                                   status="PREPARED")
            slot.append(config, status)
            if should_rollback:
                raise RuntimeError("synthetic-rollback")
            return config, status

    with pytest.raises(RuntimeError, match="synthetic-rollback"):
        append(should_rollback=True)
    with repository.transaction(key, readonly=True) as slot:
        assert slot.last == 0 and slot.get(1) is None

    with ThreadPoolExecutor(2) as executor:
        records = tuple(executor.map(lambda _: append(), range(2)))
    assert sorted(config.ref.revision for config, _ in records) == [1, 2]
    with repository.transaction(key, readonly=True) as slot:
        assert slot.last == 2 and slot.current is None
        assert all(slot.get(config.ref.revision) == (config, status) for config, status in records)
