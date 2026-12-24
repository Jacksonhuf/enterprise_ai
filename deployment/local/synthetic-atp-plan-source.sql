-- Dedicated synthetic ATP alternatives; no historical commitment or order row is modified.
CREATE TABLE IF NOT EXISTS `mcp_atp_plan_acceptance` (
    `plan_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `receipt_id` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `order_id` VARCHAR(50) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `available_on` DATE NOT NULL,
    `quantity` DECIMAL(18,4) NOT NULL,
    `incremental_cost` DECIMAL(18,4) NOT NULL,
    `currency` CHAR(3) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    `evidence_ref` VARCHAR(255) NOT NULL,
    `source_ref` VARCHAR(255) NOT NULL,
    `source_revision` VARCHAR(64) NOT NULL,
    PRIMARY KEY (`plan_id`),
    UNIQUE KEY `receipt_id` (`receipt_id`),
    KEY `order_id` (`order_id`),
    CHECK (`quantity` > 0),
    CHECK (`incremental_cost` >= 0),
    CHECK (CHAR_LENGTH(TRIM(`evidence_ref`)) > 0 AND CHAR_LENGTH(TRIM(`source_ref`)) > 0)
) ENGINE=InnoDB;
