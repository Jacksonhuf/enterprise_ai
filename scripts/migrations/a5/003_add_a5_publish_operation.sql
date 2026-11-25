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
