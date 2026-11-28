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
