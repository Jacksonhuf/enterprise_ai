-- Run in the isolated integration database after the supply-chain schema seed.
-- INVOKER preserves the caller's existing read privileges on both source tables.
CREATE SQL SECURITY INVOKER VIEW replenishment_bom_lines AS
SELECT item.bom_item_id,
       header.parent_item_id,
       header.bom_id,
       header.bom_version,
       header.effective_from,
       header.effective_to,
       item.child_item_id,
       item.level,
       item.quantity_per,
       item.scrap_factor,
       item.phantom_flag,
       item.purchase_or_make
  FROM bom_headers AS header
  JOIN bom_items AS item ON item.bom_id = header.bom_id;
