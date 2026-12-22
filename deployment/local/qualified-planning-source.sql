-- Run only against a selected local demo schema. No rows or grants are created.
-- These tables are for approved upstream inputs, not an MCP write surface.
CREATE TABLE IF NOT EXISTS `mcp_substitution_qualification` (
    `qualification_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `bom_line_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `bom_version` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `primary_item_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `alternate_item_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `plant_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `effective_from` DATE NOT NULL,
    `effective_to` DATE NOT NULL COMMENT 'Exclusive end',
    `primary_unit` VARCHAR(30) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `alternate_unit` VARCHAR(30) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `primary_units_per_alternate_unit` DECIMAL(18,8) NOT NULL,
    `decision` ENUM('APPROVED','REJECTED','PENDING') NOT NULL,
    `source_ref` VARCHAR(255) NOT NULL,
    `source_revision` VARCHAR(64) NOT NULL,
    PRIMARY KEY (`qualification_id`),
    KEY `qualification_scope` (`bom_line_id`, `bom_version`, `plant_id`, `effective_from`),
    CHECK (`effective_from` < `effective_to`),
    CHECK (`primary_item_id` <> `alternate_item_id`),
    CHECK (`primary_units_per_alternate_unit` > 0),
    CHECK (CHAR_LENGTH(TRIM(`source_ref`)) > 0 AND CHAR_LENGTH(TRIM(`source_revision`)) > 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS `mcp_operation_day_allocation` (
    `allocation_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `operation_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `work_center_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `plant_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `business_date` DATE NOT NULL,
    `business_timezone` VARCHAR(64) NOT NULL COMMENT 'IANA time zone; validated at ingestion',
    `observed_at_utc` DATETIME(6) NOT NULL,
    `allocation_kind` ENUM('PLANNED','ACTUAL') NOT NULL,
    `resource_hours` DECIMAL(12,4) NOT NULL COMMENT 'Resource hours assigned to this business date',
    `source_ref` VARCHAR(255) NOT NULL,
    `source_revision` VARCHAR(64) NOT NULL,
    PRIMARY KEY (`allocation_id`),
    KEY `allocation_scope` (`plant_id`, `work_center_id`, `business_date`, `observed_at_utc`),
    UNIQUE KEY `allocation_source_identity` (`source_ref`, `source_revision`, `allocation_kind`,
                                             `operation_id`, `work_center_id`, `business_date`),
    CHECK (`resource_hours` >= 0),
    CHECK (CHAR_LENGTH(TRIM(`source_ref`)) > 0 AND CHAR_LENGTH(TRIM(`source_revision`)) > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;
