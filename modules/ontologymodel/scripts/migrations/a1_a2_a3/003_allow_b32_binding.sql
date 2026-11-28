-- Preserve all prior identity kinds and admit the B3.2 professional binding.
ALTER TABLE a1_asset
    DROP CHECK a1_asset_kind_be11,
    ADD CONSTRAINT a1_asset_kind_be13 CHECK (
        (module_code = 'B1' AND object_type = 'MODEL' AND domain_key <> '' AND source_revision IS NULL)
        OR (module_code = 'C1' AND object_type = 'DATA_RESOURCE' AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'A5' AND object_type = 'MAPPING' AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'B2' AND object_type IN ('TERM', 'METRIC', 'RULE')
            AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'B3' AND object_type = 'ANALYSIS_METHOD' AND domain_key = '' AND source_revision IS NOT NULL)
    );
