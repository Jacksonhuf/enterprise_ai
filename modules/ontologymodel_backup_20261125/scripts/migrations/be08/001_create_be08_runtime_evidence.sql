-- Draft for manual execution in an independently approved BE-08 schema.
-- MySQL DDL commits implicitly. Review the target and recovery plan first.
CREATE TABLE be08_runtime_evidence (
    call_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    started_at DATETIME(6) NOT NULL,
    finished_at DATETIME(6) NOT NULL,
    status VARCHAR(9) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    failure_code VARCHAR(48) CHARACTER SET ascii COLLATE ascii_bin NULL,
    dependencies JSON NULL,
    compatibility_ref VARCHAR(128) CHARACTER SET ascii COLLATE ascii_bin NULL,
    authorization_ref VARCHAR(128) CHARACTER SET ascii COLLATE ascii_bin NULL,
    result_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
    PRIMARY KEY (call_id),
    CHECK (finished_at >= started_at),
    CHECK (
        (status = 'SUCCEEDED' AND failure_code IS NULL AND dependencies IS NOT NULL
         AND compatibility_ref IS NOT NULL AND authorization_ref IS NOT NULL AND result_digest IS NOT NULL)
        OR (status IN ('DENIED', 'FAILED') AND failure_code IS NOT NULL AND result_digest IS NULL)
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
