-- Explicit B2 migration. The reviewer and the withdrawal authority are host-verified.
CREATE TABLE b2_term_review_event (
    kind ENUM('TERM', 'METRIC', 'RULE') NOT NULL,
    object_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    event_no TINYINT UNSIGNED NOT NULL,
    version_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    actor_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    grant_json JSON NOT NULL,
    decision_json JSON NOT NULL,
    decision_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    recorded_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (kind, object_id, revision, event_no),
    CONSTRAINT b2_term_review_version FOREIGN KEY (kind, object_id, revision)
        REFERENCES b2_version (kind, object_id, revision),
    CONSTRAINT b2_term_review_kind CHECK (kind = 'TERM'),
    CONSTRAINT b2_term_review_sequence CHECK (event_no IN (1, 2))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
