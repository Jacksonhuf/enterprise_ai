-- Draft for local demo review only. Do not publish this independent asset without scope approval.
-- Normalize only the view's join key; do not alter either business source table.
CREATE SQL SECURITY INVOKER VIEW `Ontology_Demo_Database`.`mcp_atp_commitment_history` AS
SELECT `commitment_id`, CONVERT(`order_id` USING utf8mb4) COLLATE utf8mb4_general_ci AS `order_id`,
       `commitment_version`, `committed_date`, `confidence_score`, `commitment_type`, `cost_impact`
FROM `Ontology_Demo_Database`.`atp_commitments`;
