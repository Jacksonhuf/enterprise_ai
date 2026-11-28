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
