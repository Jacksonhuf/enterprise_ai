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
