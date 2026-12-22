-- Draft for review: use only in the local demo schema; does not grant access.
-- A5 must verify that the registered inbound resource refers to this filtered view.
CREATE SQL SECURITY INVOKER VIEW `Ontology_Demo_Database`.`mcp_purchase_inbound` AS
SELECT `inbound_id`, `source_id`, `expected_arrival_date`, `quantity`
FROM `Ontology_Demo_Database`.`inventory_inbound`
WHERE BINARY `source_type` = BINARY 'PO';
