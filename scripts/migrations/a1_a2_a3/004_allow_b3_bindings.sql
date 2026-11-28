-- Preserve the BE-13 analysis-method binding and admit four new B3 professional types.
ALTER TABLE a1_asset
    DROP CHECK a1_asset_kind_be13,
    ADD CONSTRAINT a1_asset_kind_be131 CHECK (
        (module_code = 'B1' AND object_type = 'MODEL' AND domain_key <> '' AND source_revision IS NULL)
        OR (module_code = 'C1' AND object_type = 'DATA_RESOURCE' AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'A5' AND object_type = 'MAPPING' AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'B2' AND object_type IN ('TERM', 'METRIC', 'RULE')
            AND domain_key = '' AND source_revision IS NOT NULL)
        OR (module_code = 'B3' AND object_type IN (
            'EXPERIENCE', 'ANALYSIS_METHOD', 'JUDGMENT', 'DECISION_LOGIC', 'ACTION_KNOWLEDGE')
            AND domain_key = '' AND source_revision IS NOT NULL)
    );
