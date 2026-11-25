from dataclasses import replace

import pytest

from cognitive_platform.domains.c_resources.c1_model import (
    C1Error, ColumnComment, DataResource, DataSource, Derivative, Document, Graph, Origin, Relational,
)


@pytest.mark.parametrize("location, kind", [
    (Relational("business", "items", "TABLE", "HELD", table_comment="库存",
                column_comments=(ColumnComment("code", "物料编码"),),
                comments_observed_at="2026-11-20T17:00:00+08:00"), "RELATIONAL"),
    (Relational("external", "balance", "VIEW", "REFERENCED"), "RELATIONAL"),
    (Graph("neo4j", subgraph="plant", load_batch_id="load-1"), "GRAPH"),
    (Document("documents/spec.pdf", summary="作业说明", external_id="vendor-13"), "DOCUMENT"),
    (Derivative("CHUNK", "doc", "chunks/1"), "CHUNK"),
    (Derivative("VECTOR", "doc", "vectors/1"), "VECTOR"),
    (Derivative("INDEX", "doc", "indexes/1"), "INDEX"),
])
def test_supported_resource_locations(location, kind):
    resource = DataResource("asset-1", "source-1", "Resource", location, (Origin("input-1", "load-1"),))
    resource.validate()
    assert resource.kind == kind


@pytest.mark.parametrize("source", [
    DataSource("db", "MYSQL", "Database", "mysql://user:password@example.test", 3306),
    DataSource("db", "MYSQL", "Database", "db.example.test", 3306, "plaintext=example"),
    DataSource("db", "MYSQL", "password=example", "db.example.test", 3306),
    DataSource("db", "MYSQL", "Database", None, 3306),
])
def test_source_rejects_secret_bearing_settings(source):
    with pytest.raises(C1Error, match="INVALID_INPUT") as failure:
        source.validate()
    assert "example" not in str(failure.value)


@pytest.mark.parametrize("location", [
    Document("https://storage.example.test/spec.pdf?token=example"),
    Document("docs/../spec.pdf"),
    Document("docs/spec.pdf", summary="Authorization: Bearer example"),
    Relational("db", "table", "TABLE", "OTHER"),
    Relational("db", "table", "TABLE", "HELD", column_comments=(
        ColumnComment("id", "编号"), ColumnComment("id", "其他描述"),
    )),
])
def test_unsafe_or_inconsistent_location_is_invalid(location):
    with pytest.raises(C1Error, match="INVALID_INPUT"):
        DataResource("resource", "source", "Metadata", location).validate()


def test_resource_rejects_self_links_and_duplicate_origins():
    doc = DataResource("doc", "source", "Metadata", Document("docs/one"))
    for resource in (replace(doc, origins=(Origin("doc"),)),
                     replace(doc, origins=(Origin("another", "1"), Origin("another", "2"))),
                     replace(doc, location=Derivative("CHUNK", "doc", "chunks/one"))):
        with pytest.raises(C1Error, match="INVALID_ASSOCIATION"):
            resource.validate()


@pytest.mark.parametrize("observed_at", [None, "2026-11-20", "missing"])
def test_native_comment_snapshot_requires_timestamp_with_timezone(observed_at):
    table = Relational("business", "items", "TABLE", "HELD", table_comment="库存",
                       comments_observed_at=observed_at)
    with pytest.raises(C1Error, match="INVALID_COMMENT_SNAPSHOT"):
        table.validate()
