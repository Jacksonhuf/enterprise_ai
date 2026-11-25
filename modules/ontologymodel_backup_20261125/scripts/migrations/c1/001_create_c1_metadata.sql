-- G-DB review only until a specific schema, migration account and test scope are approved.
-- The operator must select and verify the approved metadata schema before applying.
CREATE TABLE c1_source (
    source_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,
    kind VARCHAR(16) CHARACTER SET ascii NOT NULL,
    title VARCHAR(160) NOT NULL,
    host VARCHAR(253) CHARACTER SET ascii NULL,
    port SMALLINT UNSIGNED NULL,
    credential_ref VARCHAR(96) CHARACTER SET ascii NULL,
    revision BIGINT UNSIGNED NOT NULL DEFAULT 1,
    CHECK (kind IN ('MYSQL', 'NEO4J', 'DOCUMENT')),
    CHECK ((host IS NULL) = (port IS NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE c1_resource (
    resource_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,
    source_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    kind VARCHAR(16) CHARACTER SET ascii NOT NULL,
    title VARCHAR(160) NOT NULL,
    supply_mode VARCHAR(16) CHARACTER SET ascii NULL,
    document_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
    location JSON NOT NULL,
    revision BIGINT UNSIGNED NOT NULL DEFAULT 1,
    FOREIGN KEY (source_id) REFERENCES c1_source (source_id),
    FOREIGN KEY (document_id) REFERENCES c1_resource (resource_id),
    CHECK (JSON_TYPE(location) = 'OBJECT'),
    CHECK (kind IN ('RELATIONAL', 'GRAPH', 'DOCUMENT', 'CHUNK', 'VECTOR', 'INDEX')),
    CHECK ((kind IN ('CHUNK', 'VECTOR', 'INDEX')) = (document_id IS NOT NULL)),
    CHECK ((kind = 'RELATIONAL' AND supply_mode IN ('HELD', 'REFERENCED') AND supply_mode IS NOT NULL)
        OR (kind <> 'RELATIONAL' AND supply_mode IS NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE c1_resource_origin (
    resource_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    origin_resource_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    batch_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
    PRIMARY KEY (resource_id, origin_resource_id),
    FOREIGN KEY (resource_id) REFERENCES c1_resource (resource_id),
    FOREIGN KEY (origin_resource_id) REFERENCES c1_resource (resource_id),
    CHECK (resource_id <> origin_resource_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
