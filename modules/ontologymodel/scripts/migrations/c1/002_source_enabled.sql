-- Explicit opt-in after backup and review of the target metadata database.
-- Existing sources retain their revision and availability. No application startup DDL.
ALTER TABLE c1_source
    ADD COLUMN enabled TINYINT UNSIGNED NOT NULL DEFAULT 1,
    ADD CONSTRAINT chk_c1_source_enabled CHECK (enabled IN (0, 1));
