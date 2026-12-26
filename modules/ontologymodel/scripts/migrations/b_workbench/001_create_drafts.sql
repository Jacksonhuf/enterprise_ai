-- Explicit only. Check target, both table names and privileges before applying.
-- MySQL DDL commits separately. Never run this from startup or the supply-chain seed.
USE cognitive_platform_metadata;

CREATE TABLE b_workbench_draft (
    tenant_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    draft_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    asset_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NULL,
    professional_version VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
    document_json JSON NOT NULL,
    publication_json JSON NULL,
    pending_json JSON NULL,
    current_asset CHAR(32) CHARACTER SET ascii COLLATE ascii_bin
        GENERATED ALWAYS AS (IF(professional_version IS NULL, asset_id, NULL)) STORED,
    PRIMARY KEY (tenant_id, draft_id),
    UNIQUE KEY b_workbench_one_current (tenant_id, current_asset),
    UNIQUE KEY b_workbench_version (tenant_id, asset_id, professional_version),
    CONSTRAINT b_workbench_valid CHECK (revision > 0 AND (
        (professional_version IS NULL AND publication_json IS NULL) OR
        (professional_version IS NOT NULL AND asset_id IS NOT NULL
         AND publication_json IS NOT NULL AND pending_json IS NULL)
    ))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE b_workbench_operation (
    tenant_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    draft_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    request_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    slot_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    request_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    actor_id VARCHAR(255) NOT NULL,
    action_name ENUM('create', 'revise', 'save', 'publish') NOT NULL,
    previous_revision BIGINT UNSIGNED NULL,
    revision BIGINT UNSIGNED NOT NULL,
    changed_at DATETIME(6) NOT NULL,
    receipt_json JSON NOT NULL,
    PRIMARY KEY (tenant_id, request_id),
    UNIQUE KEY b_workbench_replay (tenant_id, slot_digest),
    KEY b_workbench_history (tenant_id, draft_id, revision),
    CONSTRAINT b_workbench_operation_draft FOREIGN KEY (tenant_id, draft_id)
        REFERENCES b_workbench_draft (tenant_id, draft_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;
