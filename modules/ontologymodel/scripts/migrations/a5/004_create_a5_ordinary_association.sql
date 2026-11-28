-- A5 ordinary relations are independent of Mapping revisions.
CREATE TABLE a5_ordinary_association (
    association_id CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,
    source_asset_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    association_json JSON NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    withdrawn_at DATETIME(6) NULL,
    KEY a5_association_outgoing (source_asset_id, withdrawn_at, association_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
