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
