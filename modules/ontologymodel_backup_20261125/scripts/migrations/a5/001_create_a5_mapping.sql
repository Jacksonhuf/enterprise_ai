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
