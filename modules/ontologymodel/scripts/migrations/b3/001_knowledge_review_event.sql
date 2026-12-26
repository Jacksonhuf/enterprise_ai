-- Explicit P7-1 cutover only. Preserve existing professional definitions and evidence.
CREATE TABLE b3_review_event (
    kind CHAR(4) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    object_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    version_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    draft_key CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    draft_revision BIGINT UNSIGNED NOT NULL,
    event_json JSON NOT NULL,
    event_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    recorded_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (kind, object_id, revision),
    UNIQUE KEY b3_review_retry (draft_key, draft_revision),
    CONSTRAINT b3_review_version FOREIGN KEY (kind, object_id, revision)
        REFERENCES b3_version (kind, object_id, revision),
    CONSTRAINT b3_review_kind CHECK (kind IN ('B3.1','B3.3','B3.4','B3.5')),
    CONSTRAINT b3_review_revision CHECK (draft_revision > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;
