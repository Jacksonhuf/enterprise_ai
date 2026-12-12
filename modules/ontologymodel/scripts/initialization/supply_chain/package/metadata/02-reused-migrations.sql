-- Apply only to the approved new, empty schema.
USE cognitive_platform_metadata;

-- a1_a2_a3/001_create_a123_assets.sql
-- Draft. Apply manually only to the independently approved, empty A1/A2/A3 schema.
-- DDL commits implicitly in MySQL. Stop and inspect if any statement fails.

CREATE TABLE a1_asset (
    asset_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,
    module_code VARCHAR(2) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    object_type VARCHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    object_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    domain_key VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    title VARCHAR(160) NOT NULL,
    technical_type VARCHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    source_revision BIGINT UNSIGNED NULL,
    verified_at DATETIME(6) NOT NULL,
    created_at DATETIME(6) NOT NULL,
    registered_by JSON NOT NULL,
    snapshot_revision BIGINT UNSIGNED NOT NULL DEFAULT 1,
    UNIQUE KEY a1_professional_binding (module_code, object_type, object_id, domain_key),
    CONSTRAINT a1_asset_kind CHECK (
        (module_code = 'B1' AND object_type = 'MODEL' AND domain_key <> '' AND source_revision IS NULL)
        OR (module_code = 'C1' AND object_type = 'DATA_RESOURCE' AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'A5' AND object_type = 'MAPPING' AND domain_key = '' AND source_revision IS NOT NULL)
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE a2_asset_metadata (
    asset_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,
    metadata_json JSON NOT NULL,
    revision BIGINT UNSIGNED NOT NULL DEFAULT 1,
    CONSTRAINT a2_asset_identity FOREIGN KEY (asset_id) REFERENCES a1_asset (asset_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE a3_asset_responsibility (
    asset_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,
    owner_kind ENUM('USER', 'GROUP') NOT NULL,
    owner_subject VARCHAR(160) NOT NULL,
    maintainer_kind ENUM('USER', 'GROUP') NULL,
    maintainer_subject VARCHAR(160) NULL,
    revision BIGINT UNSIGNED NOT NULL DEFAULT 1,
    CONSTRAINT a3_asset_identity FOREIGN KEY (asset_id) REFERENCES a1_asset (asset_id),
    CONSTRAINT a3_owner_present CHECK (CHAR_LENGTH(owner_subject) > 0),
    CONSTRAINT a3_maintainer_pair CHECK (
        (maintainer_kind IS NULL AND maintainer_subject IS NULL)
        OR (maintainer_kind IS NOT NULL AND maintainer_subject IS NOT NULL AND CHAR_LENGTH(maintainer_subject) > 0)
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE a3_asset_responsibility_history (
    asset_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    previous_subjects JSON NULL,
    current_subjects JSON NOT NULL,
    actor JSON NOT NULL,
    changed_at DATETIME(6) NOT NULL,
    reason VARCHAR(512) NOT NULL,
    PRIMARY KEY (asset_id, revision),
    CONSTRAINT a3_history_responsibility FOREIGN KEY (asset_id) REFERENCES a3_asset_responsibility (asset_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- a1_a2_a3/002_allow_b2_binding.sql
-- Extend the original A1 kind check in one atomic MySQL DDL statement.
ALTER TABLE a1_asset
    DROP CHECK a1_asset_kind,
    ADD CONSTRAINT a1_asset_kind_be11 CHECK (
        (module_code = 'B1' AND object_type = 'MODEL' AND domain_key <> '' AND source_revision IS NULL)
        OR (module_code = 'C1' AND object_type = 'DATA_RESOURCE' AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'A5' AND object_type = 'MAPPING' AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'B2' AND object_type IN ('TERM', 'METRIC', 'RULE')
            AND domain_key = '' AND source_revision IS NOT NULL)
    );

-- a1_a2_a3/003_allow_b32_binding.sql
-- Preserve all prior identity kinds and admit the B3.2 professional binding.
ALTER TABLE a1_asset
    DROP CHECK a1_asset_kind_be11,
    ADD CONSTRAINT a1_asset_kind_be13 CHECK (
        (module_code = 'B1' AND object_type = 'MODEL' AND domain_key <> '' AND source_revision IS NULL)
        OR (module_code = 'C1' AND object_type = 'DATA_RESOURCE' AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'A5' AND object_type = 'MAPPING' AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'B2' AND object_type IN ('TERM', 'METRIC', 'RULE')
            AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'B3' AND object_type = 'ANALYSIS_METHOD' AND domain_key = '' AND source_revision IS NOT NULL)
    );

-- a1_a2_a3/004_allow_b3_bindings.sql
-- Preserve the BE-13 analysis-method binding and admit four new B3 professional types.
ALTER TABLE a1_asset
    DROP CHECK a1_asset_kind_be13,
    ADD CONSTRAINT a1_asset_kind_be131 CHECK (
        (module_code = 'B1' AND object_type = 'MODEL' AND domain_key <> '' AND source_revision IS NULL)
        OR (module_code = 'C1' AND object_type = 'DATA_RESOURCE' AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'A5' AND object_type = 'MAPPING' AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'B2' AND object_type IN ('TERM', 'METRIC', 'RULE')
            AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'B3' AND object_type IN (
            'EXPERIENCE', 'ANALYSIS_METHOD', 'JUDGMENT', 'DECISION_LOGIC', 'ACTION_KNOWLEDGE')
            AND domain_key = '' AND source_revision IS NOT NULL)
    );

-- a6/001_create_a6_lifecycle.sql
-- Draft for an approved A-domain schema with the BE-06 a1_asset table.
-- Creates the append-only A6 lifecycle history and its index for current version reads.

CREATE TABLE a6_asset_lifecycle_event (
    asset_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    asset_status ENUM('EFFECTIVE', 'INACTIVE') NOT NULL,
    previous_status ENUM('EFFECTIVE', 'INACTIVE') NULL,
    activated_revision BIGINT UNSIGNED NOT NULL,
    professional_kind VARCHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    professional_domain VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    professional_object VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    professional_version VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    version_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    review_revision BIGINT UNSIGNED NOT NULL,
    review_ref VARCHAR(128) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    actor JSON NOT NULL,
    changed_at DATETIME(6) NOT NULL,
    reason VARCHAR(512) NOT NULL,
    request_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    PRIMARY KEY (asset_id, revision),
    CONSTRAINT a6_lifecycle_asset FOREIGN KEY (asset_id) REFERENCES a1_asset (asset_id),
    CONSTRAINT a6_lifecycle_revision CHECK (activated_revision > 0 AND review_revision > 0 AND (
        (asset_status = 'EFFECTIVE' AND activated_revision = revision) OR
        (asset_status = 'INACTIVE' AND activated_revision < revision)
    ))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- b1/001_create_b1_semantic_assets.sql
CREATE TABLE b1_model (
    domain_key VARBINARY(64) NOT NULL PRIMARY KEY,
    model_key VARBINARY(64) NOT NULL UNIQUE,
    label VARCHAR(160) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE b1_version (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    model_key VARBINARY(64) NOT NULL,
    version_key VARBINARY(64) NOT NULL,
    digest CHAR(64) CHARACTER SET ascii NOT NULL,
    validation JSON NOT NULL,
    graph_metadata JSON NOT NULL,
    UNIQUE KEY b1_version_model (model_key, version_key),
    FOREIGN KEY (model_key) REFERENCES b1_model (model_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE b1_member (
    version_id BIGINT UNSIGNED NOT NULL,
    name VARBINARY(64) NOT NULL,
    content MEDIUMBLOB NOT NULL,
    digest CHAR(64) CHARACTER SET ascii NOT NULL,
    PRIMARY KEY (version_id, name),
    FOREIGN KEY (version_id) REFERENCES b1_version (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE b1_entity (
    version_id BIGINT UNSIGNED NOT NULL,
    iri VARBINARY(1024) NOT NULL,
    is_object BOOLEAN NOT NULL,
    data JSON NOT NULL,
    search_text MEDIUMTEXT NOT NULL,
    PRIMARY KEY (version_id, iri),
    KEY b1_entity_iri (iri, version_id),
    FOREIGN KEY (version_id) REFERENCES b1_version (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE b1_annotation (
    version_id BIGINT UNSIGNED NOT NULL,
    iri VARBINARY(1024) NOT NULL,
    revision INT UNSIGNED NOT NULL,
    data JSON NOT NULL,
    search_text MEDIUMTEXT NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (version_id, iri, revision),
    FOREIGN KEY (version_id, iri) REFERENCES b1_entity (version_id, iri)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE b1_review (
    version_id BIGINT UNSIGNED NOT NULL,
    revision INT UNSIGNED NOT NULL,
    outcome VARCHAR(24) CHARACTER SET ascii NOT NULL,
    actors JSON NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (version_id, revision),
    FOREIGN KEY (version_id) REFERENCES b1_version (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE b1_reference (
    source_version_id BIGINT UNSIGNED NOT NULL,
    edge_digest BINARY(32) NOT NULL,
    source_iri VARBINARY(1024) NOT NULL,
    relation_iri VARBINARY(1024) NOT NULL,
    target_iri VARBINARY(1024) NOT NULL,
    bound_id BIGINT UNSIGNED NULL,
    candidate_ids JSON NOT NULL,
    PRIMARY KEY (source_version_id, edge_digest),
    KEY b1_reference_reverse (bound_id, target_iri, source_version_id),
    FOREIGN KEY (source_version_id, source_iri) REFERENCES b1_entity (version_id, iri),
    FOREIGN KEY (bound_id, target_iri) REFERENCES b1_entity (version_id, iri)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- b2/001_create_b2_definitions.sql
-- Explicit migration for B2-owned professional metadata.
CREATE TABLE b2_object (
    kind ENUM('TERM', 'METRIC', 'RULE') NOT NULL,
    object_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    domain_key VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    current_revision BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (kind, object_id),
    KEY b2_object_domain (kind, domain_key, object_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE b2_version (
    kind ENUM('TERM', 'METRIC', 'RULE') NOT NULL,
    object_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    definition_json JSON NOT NULL,
    recorded_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (kind, object_id, revision),
    CONSTRAINT b2_version_object FOREIGN KEY (kind, object_id) REFERENCES b2_object (kind, object_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE b2_term_guard (
    guard_id TINYINT UNSIGNED NOT NULL PRIMARY KEY
) ENGINE=InnoDB;
INSERT INTO b2_term_guard (guard_id) VALUES (1);

-- b32/001_create_b32_versions.sql
-- Apply explicitly using the migration account. The service account needs SELECT and INSERT only.
CREATE TABLE b32_version (
    object_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    domain_key VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    definition_json JSON NOT NULL,
    PRIMARY KEY (object_id, revision),
    KEY b32_domain_object (domain_key, object_id, revision)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

-- b3/001_create_b3_versions.sql
-- DDL commits separately. Apply before the explicit B3.2 copy and service cutover.
CREATE TABLE IF NOT EXISTS b3_version (
    kind CHAR(4) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    object_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    domain_key VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    definition_json JSON NOT NULL,
    CONSTRAINT b3_version_kind CHECK (kind IN ('B3.1', 'B3.2', 'B3.3', 'B3.4', 'B3.5')),
    PRIMARY KEY (kind, object_id, revision),
    KEY b3_domain_object (kind, domain_key, object_id, revision)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

-- c1/001_create_c1_metadata.sql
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

-- a5/001_create_a5_mapping.sql
CREATE TABLE a5_mapping (
    mapping_id VARBINARY(64) NOT NULL,
    current_revision BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (mapping_id)
) ENGINE=InnoDB;

CREATE TABLE a5_mapping_revision (
    mapping_id VARBINARY(64) NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    snapshot JSON NOT NULL,
    PRIMARY KEY (mapping_id, revision),
    CONSTRAINT fk_a5_revision_mapping FOREIGN KEY (mapping_id) REFERENCES a5_mapping (mapping_id)
) ENGINE=InnoDB;

-- a5/002_add_a5_release.sql
CREATE TABLE a5_mapping_formal (
    mapping_id VARBINARY(64) NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    generation BIGINT UNSIGNED NOT NULL,
    status VARCHAR(9) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    PRIMARY KEY (mapping_id),
    CONSTRAINT fk_a5_formal_revision FOREIGN KEY (mapping_id, revision)
        REFERENCES a5_mapping_revision (mapping_id, revision),
    CONSTRAINT ck_a5_formal_generation CHECK (generation > 0),
    CONSTRAINT ck_a5_formal_status CHECK (status IN ('PUBLISHED', 'REVOKED'))
) ENGINE=InnoDB;

-- a5/003_add_a5_publish_operation.sql
CREATE TABLE a5_publish_operation (
    operation_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    owner_ref CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    mapping_id VARBINARY(64) NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    expected_generation BIGINT UNSIGNED NOT NULL,
    mapping_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    details JSON NOT NULL,
    published BOOLEAN NOT NULL DEFAULT FALSE,
    finished BOOLEAN NOT NULL DEFAULT FALSE,
    failure_code VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
    PRIMARY KEY (operation_id),
    CONSTRAINT fk_a5_publish_operation_revision FOREIGN KEY (mapping_id, revision)
        REFERENCES a5_mapping_revision (mapping_id, revision)
) ENGINE=InnoDB;

-- a5/004_create_a5_ordinary_association.sql
-- A5 ordinary relations are independent of Mapping revisions.
CREATE TABLE a5_ordinary_association (
    association_id CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,
    source_asset_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    association_json JSON NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    withdrawn_at DATETIME(6) NULL,
    KEY a5_association_outgoing (source_asset_id, withdrawn_at, association_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- a4/001_create_a4_search_projection.sql
-- Apply explicitly to platform metadata using the migration account.
CREATE TABLE a4_search_projection (
    asset_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,
    generation BIGINT UNSIGNED NOT NULL,
    fingerprint CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
    document JSON NULL,
    CHECK ((fingerprint IS NULL) = (document IS NULL))
) ENGINE = InnoDB;

-- c2/001_create_c2_runtime.sql
-- Execute explicitly against an approved platform metadata schema.
CREATE TABLE c2_runtime_slot (
    asset_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    mapping_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    current_revision BIGINT UNSIGNED NULL,
    last_revision BIGINT UNSIGNED NOT NULL DEFAULT 0,
    PRIMARY KEY (asset_id, mapping_id),
    CHECK (current_revision IS NULL OR current_revision BETWEEN 1 AND last_revision)
) ENGINE=InnoDB;

CREATE TABLE c2_runtime_config (
    asset_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    mapping_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    configuration JSON NOT NULL,
    runtime_status JSON NOT NULL,
    PRIMARY KEY (asset_id, mapping_id, revision),
    CONSTRAINT fk_c2_runtime_slot FOREIGN KEY (asset_id, mapping_id)
        REFERENCES c2_runtime_slot (asset_id, mapping_id),
    CHECK (revision > 0)
) ENGINE=InnoDB;

-- be08/001_create_be08_runtime_evidence.sql
-- Draft for manual execution in an independently approved BE-08 schema.
-- MySQL DDL commits implicitly. Review the target and recovery plan first.
CREATE TABLE be08_runtime_evidence (
    call_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    started_at DATETIME(6) NOT NULL,
    finished_at DATETIME(6) NOT NULL,
    status VARCHAR(9) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    failure_code VARCHAR(48) CHARACTER SET ascii COLLATE ascii_bin NULL,
    dependencies JSON NULL,
    compatibility_ref VARCHAR(128) CHARACTER SET ascii COLLATE ascii_bin NULL,
    authorization_ref VARCHAR(128) CHARACTER SET ascii COLLATE ascii_bin NULL,
    result_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
    PRIMARY KEY (call_id),
    CHECK (finished_at >= started_at),
    CHECK (
        (status = 'SUCCEEDED' AND failure_code IS NULL AND dependencies IS NOT NULL
         AND compatibility_ref IS NOT NULL AND authorization_ref IS NOT NULL AND result_digest IS NOT NULL)
        OR (status IN ('DENIED', 'FAILED') AND failure_code IS NOT NULL AND result_digest IS NULL)
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
