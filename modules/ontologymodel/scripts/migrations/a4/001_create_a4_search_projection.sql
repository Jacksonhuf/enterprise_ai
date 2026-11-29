-- Apply explicitly to platform metadata using the migration account.
CREATE TABLE a4_search_projection (
    asset_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,
    generation BIGINT UNSIGNED NOT NULL,
    fingerprint CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
    document JSON NULL,
    CHECK ((fingerprint IS NULL) = (document IS NULL))
) ENGINE = InnoDB;
