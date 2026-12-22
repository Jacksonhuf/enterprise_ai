-- Local Ontology_Demo_Database only. Back up customer_orders before running.
-- Ontop can compare the related keys in its generated SQL. Keep each key's
-- collation aligned with its authoritative product/customer source column.
ALTER TABLE `Ontology_Demo_Database`.`customer_orders`
    MODIFY `item_id` VARCHAR(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
    MODIFY `customer_id` VARCHAR(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL;
