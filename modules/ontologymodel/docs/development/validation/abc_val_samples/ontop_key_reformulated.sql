-- Actual ABC-VAL-04 Ontop reformulations; all three SQL hashes equal current worker startup proof.
-- Evidence excerpt. The page and JSON API do not accept SQL.

-- key.places, SHA-256 6e9618b5621ddd27dee647ccb1070ef42aa5d6f2be894ce56cb6cdb182255a85
SELECT 1 AS uselessVariable
FROM `customer_orders` v1
WHERE ('SO1002' = v1.`order_id` AND 'CUST_KEY_01' = v1.`customer_id`)
LIMIT 11;

-- key.orders, SHA-256 3fa71670c37b1906333fccf55471c2ffeef83838e928bb885f88e503002f6aee
SELECT 1 AS uselessVariable
FROM `customer_orders` v1
WHERE ('SO1002' = v1.`order_id` AND 'FG_A100' = v1.`item_id`)
LIMIT 11;

-- key.count, SHA-256 6521a084ef7fccf44edaf4adc387218067c7e0b997855362bef727579d282dff
SELECT COUNT(DISTINCT('urn:abc-val:customer-order/SO1002')) AS `v0`
FROM `customer_orders` v1
WHERE 'SO1002' = v1.`order_id`;
