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
