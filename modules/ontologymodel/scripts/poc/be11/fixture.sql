-- DEMO. Supplements three existing data_setup fixtures in the BE-11 facts schema.
INSERT INTO customer_orders (
    order_id, customer_id, item_id, quantity, requested_date, committed_date, order_priority, order_type, status, created_at
) VALUES
('BE11-SO-05', 'CUST_KEY_01', 'FG_A100', 10, '2026-05-06', '2026-05-06', 2, 'Standard', 'Confirmed', '2026-05-01 09:00:00');

INSERT INTO atp_commitments (
    commitment_id, order_id, commitment_version, committed_date, commitment_type, confidence_score,
    risk_level, reason_chain_json, cost_impact, created_by, created_at, actual_delivery_date, deviation_days
) VALUES
('BE11-002-A', 'SO1002', 2, '2026-04-10', 'Standard', 90, 'Low', '[]', 0, 'DEMO', '2026-04-02 10:00:00', '2026-04-12', 2),
('BE11-002-B', 'SO1002', 2, '2026-04-12', 'Standard', 90, 'Low', '[]', 0, 'DEMO', '2026-04-02 11:00:00', '2026-04-12', 0),
('BE11-003-A', 'SO1003', 1, '2026-04-08', 'Standard', 90, 'Low', '[]', 0, 'DEMO', '2026-04-01 10:00:00', '2026-04-09', 1),
('BE11-004-A', 'SO1004', 1, '2026-05-01', 'Standard', 90, 'Low', '[]', 0, 'DEMO', '2026-04-01 10:00:00', '2026-04-30', -1),
('BE11-005-A', 'BE11-SO-05', 1, '2026-05-06', 'Standard', 90, 'Low', '[]', 0, 'DEMO', '2026-05-02 10:00:00', '2026-05-07', 1);
