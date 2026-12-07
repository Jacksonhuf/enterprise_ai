-- Optional SO1002 cost fixture for the selected demo business database.
-- The 180 hourly rate is synthetic. Keep the default seed and existing rates intact.
UPDATE work_centers
SET overtime_cost_rate = 180
WHERE wc_id = 'WC_SMT_01' AND overtime_cost_rate IS NULL;
