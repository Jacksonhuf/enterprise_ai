-- Draft for an approved A-domain schema with the BE-06 a1_asset table.
-- Creates the append-only A6 lifecycle history and its index for current version reads.

CREATE TABLE a6_asset_lifecycle_event (
    asset_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    revision BIGINT UNSIGNED NOT NULL,
    asset_status ENUM('EFFECTIVE', 'INACTIVE') NOT NULL,
    previous_status ENUM('EFFECTIVE', 'INACTIVE') NULL,
    activated_revision BIGINT UNSIGNED NOT NULL,
    professional_kind VARCHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    professional_domain VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    professional_object VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    professional_version VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    version_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    review_revision BIGINT UNSIGNED NOT NULL,
    review_ref VARCHAR(128) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    actor JSON NOT NULL,
    changed_at DATETIME(6) NOT NULL,
    reason VARCHAR(512) NOT NULL,
    request_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    PRIMARY KEY (asset_id, revision),
    CONSTRAINT a6_lifecycle_asset FOREIGN KEY (asset_id) REFERENCES a1_asset (asset_id),
    CONSTRAINT a6_lifecycle_revision CHECK (activated_revision > 0 AND review_revision > 0 AND (
        (asset_status = 'EFFECTIVE' AND activated_revision = revision) OR
        (asset_status = 'INACTIVE' AND activated_revision < revision)
    ))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
