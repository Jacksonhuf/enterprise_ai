-- Execute explicitly after the metadata backup. One immutable review per professional rule version.
CREATE TABLE b2_rule_review_event (
    kind ENUM('TERM','METRIC','RULE') NOT NULL,
    object_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    version_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    draft_key CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    draft_revision BIGINT UNSIGNED NOT NULL,
    event_json JSON NOT NULL,
    event_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    recorded_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (kind, object_id, revision),
    UNIQUE KEY b2_rule_review_retry (draft_key, draft_revision),
    CONSTRAINT b2_rule_review_version FOREIGN KEY (kind, object_id, revision)
        REFERENCES b2_version (kind, object_id, revision),
    CONSTRAINT b2_rule_review_kind CHECK (kind = 'RULE'),
    CONSTRAINT b2_rule_review_revision CHECK (draft_revision > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
