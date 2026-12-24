-- Dedicated, separately marked synthetic acceptance facts; no business table is changed.
CREATE TABLE IF NOT EXISTS `mcp_work_center_load_acceptance` (
    `allocation_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `operation_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `work_center_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `plant_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `business_date` DATE NOT NULL,
    `business_timezone` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `observed_at_utc` DATETIME(6) NOT NULL,
    `allocation_kind` ENUM('PLANNED','ACTUAL') NOT NULL,
    `resource_hours` DECIMAL(12,4) NOT NULL,
    `capacity_available_hours` DECIMAL(10,2) NOT NULL,
    `capacity_maintenance_hours` DECIMAL(10,2) NOT NULL,
    `capacity_overtime_hours` DECIMAL(10,2) NOT NULL,
    `source_ref` VARCHAR(255) NOT NULL,
    `source_revision` VARCHAR(64) NOT NULL,
    PRIMARY KEY (`allocation_id`),
    KEY `work_center_day` (`work_center_id`, `business_date`),
    CHECK (`resource_hours` >= 0),
    CHECK (`capacity_available_hours` >= 0 AND `capacity_maintenance_hours` >= 0 AND `capacity_overtime_hours` >= 0),
    CHECK (CHAR_LENGTH(TRIM(`source_ref`)) > 0 AND CHAR_LENGTH(TRIM(`source_revision`)) > 0)
) ENGINE=InnoDB;
