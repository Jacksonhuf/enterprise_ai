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
