CREATE DATABASE IF NOT EXISTS Ontology_Demo_Database
DEFAULT CHARACTER SET utf8mb4
DEFAULT COLLATE utf8mb4_general_ci;

CREATE TABLE customers (
    customer_id VARCHAR(50) NOT NULL,
    customer_name VARCHAR(200) NOT NULL,
    priority_level VARCHAR(20) NOT NULL,
    credit_limit DECIMAL(18,2) NULL,
    penalty_threshold_days INT NOT NULL,
    penalty_rate DECIMAL(8,4) NOT NULL,
    max_penalty_cap DECIMAL(18,2) NULL,
    force_majeure_clause TINYINT(1) NULL,

    delivery_reliability DECIMAL(5,4) NOT NULL,
    complaint_sensitivity VARCHAR(10) NOT NULL,
    account_manager VARCHAR(100) NULL,

    PRIMARY KEY (customer_id)
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;

INSERT INTO customers (
    customer_id,
    customer_name,
    priority_level,
    credit_limit,
    penalty_threshold_days,
    penalty_rate,
    max_penalty_cap,
    force_majeure_clause,
    delivery_reliability,
    complaint_sensitivity,
    account_manager
)
VALUES
('CUST_VIP_01', '华东终端集团', 'VIP', NULL, 2, 0.0800, NULL, NULL, 0.9700, 'High', NULL),
('CUST_KEY_01', '华南渠道客户', 'Key', NULL, 3, 0.0500, NULL, NULL, 0.9200, 'Medium', NULL),
('CUST_STD_01', '北方标准客户', 'Standard', NULL, 5, 0.0300, NULL, NULL, 0.9000, 'Low', NULL),
('CUST_STD_02', '海外OEM客户', 'Standard', NULL, 4, 0.0400, NULL, NULL, 0.8800, 'Medium', NULL);


CREATE TABLE customer_orders (
    order_id VARCHAR(50) NOT NULL,
    customer_id VARCHAR(50) NOT NULL,
    item_id VARCHAR(50) NOT NULL,
    quantity DECIMAL(18,4) NOT NULL,
    unit VARCHAR(20) NULL,
    requested_date DATE NOT NULL,
    committed_date DATE NOT NULL,
    order_priority INT NOT NULL,
    order_type VARCHAR(20) NOT NULL,
    special_requirements JSON NULL,
    status VARCHAR(30) NOT NULL,
    created_at DATETIME NOT NULL
);
INSERT INTO customer_orders (
    order_id,
    customer_id,
    item_id,
    quantity,
    unit,
    requested_date,
    committed_date,
    order_priority,
    order_type,
    special_requirements,
    status,
    created_at
)
VALUES
('SO1001', 'CUST_VIP_01', 'FG_A100', 180, NULL, '2026-04-10', '2026-04-10', 1, 'Rush', NULL, 'Confirmed', '2026-04-01 09:00:00'),
('SO1002', 'CUST_KEY_01', 'FG_A100', 200, NULL, '2026-04-12', '2026-04-12', 2, 'Standard', NULL, 'Confirmed', '2026-04-01 09:10:00'),
('SO1003', 'CUST_STD_01', 'FG_B200', 120, NULL, '2026-04-08', '2026-04-08', 3, 'Standard', NULL, 'InProgress', '2026-03-31 11:00:00'),
('SO1004', 'CUST_STD_02', 'FG_C300', 90, NULL, '2026-04-14', '2026-04-14', 4, 'Frame', NULL, 'Confirmed', '2026-04-01 14:00:00');




CREATE TABLE finished_items (
    item_id VARCHAR(50) NOT NULL,
    item_description VARCHAR(200) NOT NULL,
    item_category VARCHAR(20) NOT NULL,
    safety_stock DECIMAL(18,4) NOT NULL,
    min_order_quantity DECIMAL(18,4) NOT NULL,
    lot_size_rule VARCHAR(50) NOT NULL,
    shelf_life_days INT NULL,
    abc_classification VARCHAR(10) NOT NULL
) ENGINE=InnoDB
DEFAULT CHARSET=utf8mb4;

INSERT INTO finished_items (
    item_id,
    item_description,
    item_category,
    safety_stock,
    min_order_quantity,
    lot_size_rule,
    shelf_life_days,
    abc_classification
)
VALUES
('FG_A100', '智能网关A100', 'MTO', 20, 50, 'Multiples', NULL, 'A'),
('FG_B200', '控制器B200', 'MTS', 30, 40, 'Fixed', NULL, 'B'),
('FG_C300', '边缘终端C300', 'ATO', 10, 20, 'Multiples', NULL, 'A'),
('FG_D400', '工业采集器D400', 'MTO', 15, 30, 'Multiples', NULL, 'B');


CREATE TABLE work_centers (
    wc_id VARCHAR(50) NOT NULL,
    wc_name VARCHAR(200) NOT NULL,
    wc_type VARCHAR(20) NOT NULL,
    plant_id VARCHAR(50) NOT NULL,
    standard_capacity_per_day DECIMAL(18,4) NOT NULL,
    efficiency_factor DECIMAL(8,4) NOT NULL,
    overtime_capacity_per_day DECIMAL(18,4) NOT NULL,
    overtime_cost_rate DECIMAL(18,4) NULL,
    bottleneck_flag TINYINT(1) NOT NULL,
    utilization_target DECIMAL(8,4) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO work_centers (wc_id, wc_name, wc_type, plant_id, standard_capacity_per_day, efficiency_factor, overtime_capacity_per_day, bottleneck_flag, utilization_target, overtime_cost_rate)
VALUES
('WC_SMT_01', 'SMT-01贴片线', 'Machine', 'PLANT1', 16, 0.9, 4, 1, 0.85, NULL),
('WC_ASM_01', '组装线-01', 'Mixed', 'PLANT1', 18, 0.95, 3, 0, 0.88, NULL),
('WC_TEST_01', '测试线-01', 'Machine', 'PLANT1', 14, 0.92, 2, 0, 0.85, NULL),
('WC_PACK_01', '包装线-01', 'Labor', 'PLANT1', 20, 0.97, 2, 0, 0.9, NULL),
('WC_MANUAL_01', '手工替代线', 'Labor', 'PLANT1', 12, 0.82, 3, 0, 0.8, NULL);

CREATE TABLE work_center_calendar (
    calendar_id VARCHAR(50) NOT NULL,
    wc_id VARCHAR(50) NOT NULL,
    work_date DATE NOT NULL,
    available_hours DECIMAL(10,2) NOT NULL,
    maintenance_hours DECIMAL(10,2) NOT NULL,
    overtime_hours DECIMAL(10,2) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO work_center_calendar (calendar_id, wc_id, work_date, available_hours, maintenance_hours, overtime_hours)
VALUES
('WC_SMT_01_1', 'WC_SMT_01', '2026-04-02', 16, 0, 4),
('WC_SMT_01_2', 'WC_SMT_01', '2026-04-03', 16, 0, 4),
('WC_SMT_01_3', 'WC_SMT_01', '2026-04-04', 16, 0, 4),
('WC_SMT_01_4', 'WC_SMT_01', '2026-04-05', 16, 2, 4),
('WC_SMT_01_5', 'WC_SMT_01', '2026-04-06', 16, 2, 4),
('WC_SMT_01_6', 'WC_SMT_01', '2026-04-07', 16, 0, 4),
('WC_SMT_01_7', 'WC_SMT_01', '2026-04-08', 16, 0, 4),
('WC_SMT_01_8', 'WC_SMT_01', '2026-04-09', 16, 0, 4),
('WC_SMT_01_9', 'WC_SMT_01', '2026-04-10', 16, 0, 4),
('WC_SMT_01_10', 'WC_SMT_01', '2026-04-11', 16, 0, 4),
('WC_SMT_01_11', 'WC_SMT_01', '2026-04-12', 16, 0, 4),
('WC_SMT_01_12', 'WC_SMT_01', '2026-04-13', 16, 0, 4),
('WC_SMT_01_13', 'WC_SMT_01', '2026-04-14', 16, 0, 4),
('WC_SMT_01_14', 'WC_SMT_01', '2026-04-15', 16, 0, 4),
('WC_ASM_01_1', 'WC_ASM_01', '2026-04-02', 16, 0, 2),
('WC_ASM_01_2', 'WC_ASM_01', '2026-04-03', 16, 0, 2),
('WC_ASM_01_3', 'WC_ASM_01', '2026-04-04', 16, 0, 2),
('WC_ASM_01_4', 'WC_ASM_01', '2026-04-05', 16, 0, 2),
('WC_ASM_01_5', 'WC_ASM_01', '2026-04-06', 16, 0, 2),
('WC_ASM_01_6', 'WC_ASM_01', '2026-04-07', 16, 0, 2),
('WC_ASM_01_7', 'WC_ASM_01', '2026-04-08', 16, 0, 2),
('WC_ASM_01_8', 'WC_ASM_01', '2026-04-09', 16, 0, 2),
('WC_ASM_01_9', 'WC_ASM_01', '2026-04-10', 16, 0, 2),
('WC_ASM_01_10', 'WC_ASM_01', '2026-04-11', 16, 0, 2),
('WC_ASM_01_11', 'WC_ASM_01', '2026-04-12', 16, 0, 2),
('WC_ASM_01_12', 'WC_ASM_01', '2026-04-13', 16, 0, 2),
('WC_ASM_01_13', 'WC_ASM_01', '2026-04-14', 16, 0, 2),
('WC_ASM_01_14', 'WC_ASM_01', '2026-04-15', 16, 0, 2),
('WC_TEST_01_1', 'WC_TEST_01', '2026-04-02', 16, 0, 2),
('WC_TEST_01_2', 'WC_TEST_01', '2026-04-03', 16, 0, 2),
('WC_TEST_01_3', 'WC_TEST_01', '2026-04-04', 16, 0, 2),
('WC_TEST_01_4', 'WC_TEST_01', '2026-04-05', 16, 0, 2),
('WC_TEST_01_5', 'WC_TEST_01', '2026-04-06', 16, 0, 2),
('WC_TEST_01_6', 'WC_TEST_01', '2026-04-07', 16, 0, 2),
('WC_TEST_01_7', 'WC_TEST_01', '2026-04-08', 16, 0, 2),
('WC_TEST_01_8', 'WC_TEST_01', '2026-04-09', 16, 0, 2),
('WC_TEST_01_9', 'WC_TEST_01', '2026-04-10', 16, 0, 2),
('WC_TEST_01_10', 'WC_TEST_01', '2026-04-11', 16, 0, 2),
('WC_TEST_01_11', 'WC_TEST_01', '2026-04-12', 16, 0, 2),
('WC_TEST_01_12', 'WC_TEST_01', '2026-04-13', 16, 0, 2),
('WC_TEST_01_13', 'WC_TEST_01', '2026-04-14', 16, 0, 2),
('WC_TEST_01_14', 'WC_TEST_01', '2026-04-15', 16, 0, 2),
('WC_PACK_01_1', 'WC_PACK_01', '2026-04-02', 18, 0, 2),
('WC_PACK_01_2', 'WC_PACK_01', '2026-04-03', 18, 0, 2),
('WC_PACK_01_3', 'WC_PACK_01', '2026-04-04', 18, 0, 2),
('WC_PACK_01_4', 'WC_PACK_01', '2026-04-05', 18, 0, 2),
('WC_PACK_01_5', 'WC_PACK_01', '2026-04-06', 18, 0, 2),
('WC_PACK_01_6', 'WC_PACK_01', '2026-04-07', 18, 0, 2),
('WC_PACK_01_7', 'WC_PACK_01', '2026-04-08', 18, 0, 2),
('WC_PACK_01_8', 'WC_PACK_01', '2026-04-09', 18, 0, 2),
('WC_PACK_01_9', 'WC_PACK_01', '2026-04-10', 18, 0, 2),
('WC_PACK_01_10', 'WC_PACK_01', '2026-04-11', 18, 0, 2),
('WC_PACK_01_11', 'WC_PACK_01', '2026-04-12', 18, 0, 2),
('WC_PACK_01_12', 'WC_PACK_01', '2026-04-13', 18, 0, 2),
('WC_PACK_01_13', 'WC_PACK_01', '2026-04-14', 18, 0, 2),
('WC_PACK_01_14', 'WC_PACK_01', '2026-04-15', 18, 0, 2),
('WC_MANUAL_01_1', 'WC_MANUAL_01', '2026-04-02', 16, 0, 4),
('WC_MANUAL_01_2', 'WC_MANUAL_01', '2026-04-03', 16, 0, 4),
('WC_MANUAL_01_3', 'WC_MANUAL_01', '2026-04-04', 16, 0, 4),
('WC_MANUAL_01_4', 'WC_MANUAL_01', '2026-04-05', 16, 0, 4),
('WC_MANUAL_01_5', 'WC_MANUAL_01', '2026-04-06', 16, 0, 4),
('WC_MANUAL_01_6', 'WC_MANUAL_01', '2026-04-07', 16, 0, 4),
('WC_MANUAL_01_7', 'WC_MANUAL_01', '2026-04-08', 16, 0, 4),
('WC_MANUAL_01_8', 'WC_MANUAL_01', '2026-04-09', 16, 0, 4),
('WC_MANUAL_01_9', 'WC_MANUAL_01', '2026-04-10', 16, 0, 4),
('WC_MANUAL_01_10', 'WC_MANUAL_01', '2026-04-11', 16, 0, 4),
('WC_MANUAL_01_11', 'WC_MANUAL_01', '2026-04-12', 16, 0, 4),
('WC_MANUAL_01_12', 'WC_MANUAL_01', '2026-04-13', 16, 0, 4),
('WC_MANUAL_01_13', 'WC_MANUAL_01', '2026-04-14', 16, 0, 4),
('WC_MANUAL_01_14', 'WC_MANUAL_01', '2026-04-15', 16, 0, 4);

CREATE TABLE production_orders (
    wo_id VARCHAR(50) NOT NULL,
    order_id VARCHAR(50) NULL,
    item_id VARCHAR(50) NOT NULL,
	routing_id VARCHAR(50) NULL,-- 新增，CustomerOrder → ProductionOrder → Routing
    planned_quantity DECIMAL(18,4) NOT NULL,
    confirmed_quantity DECIMAL(18,4) NOT NULL,
    scrap_quantity DECIMAL(18,4) NULL,
    planned_start DATETIME NOT NULL,
    planned_end DATETIME NOT NULL,
    actual_start DATETIME NULL,
    actual_end DATETIME NULL,
    forecast_end DATETIME NULL,
    priority INT NOT NULL,
    status VARCHAR(30) NOT NULL,
    delay_risk_score DECIMAL(8,4) NULL,
    bom_snapshot JSON NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO production_orders (wo_id, order_id, item_id, planned_quantity, confirmed_quantity, scrap_quantity, planned_start, planned_end, actual_start, actual_end, forecast_end, priority, status, delay_risk_score, bom_snapshot)
VALUES
('WO1001', 'SO1001', 'FG_A100', 180, 40, NULL, '2026-04-02 08:00:00', '2026-04-09 18:00:00', '2026-04-02 08:00:00', NULL, '2026-04-10 18:00:00', 1, 'InProgress', 0.32, NULL),
('WO1002', 'SO1002', 'FG_A100', 200, 0, NULL, '2026-04-03 08:00:00', '2026-04-11 18:00:00', NULL, NULL, '2026-04-12 18:00:00', 2, 'Planned', 0.46, NULL),
('WO1003', 'SO1003', 'FG_B200', 120, 80, NULL, '2026-04-01 08:00:00', '2026-04-07 18:00:00', '2026-04-01 08:00:00', NULL, '2026-04-08 12:00:00', 3, 'InProgress', 0.18, NULL),
('WO1004', 'SO1004', 'FG_C300', 90, 0, NULL, '2026-04-04 08:00:00', '2026-04-13 18:00:00', NULL, NULL, '2026-04-14 18:00:00', 4, 'Planned', 0.29, NULL);

CREATE TABLE operations (
    op_id VARCHAR(50) NOT NULL,
    wo_id VARCHAR(50) NOT NULL,
    op_sequence INT NOT NULL,
    op_description VARCHAR(200) NOT NULL,
    wc_id VARCHAR(50) NOT NULL,
    setup_time_hours DECIMAL(12,4) NOT NULL,
    process_time_per_unit_hours DECIMAL(12,6) NOT NULL,
    queue_time_hours DECIMAL(12,4) NOT NULL,
    move_time_hours DECIMAL(12,4) NOT NULL,
    total_lead_time_hours DECIMAL(14,4) NULL,
    actual_setup_time DECIMAL(12,4) NULL,
    actual_processing_time DECIMAL(12,4) NULL,
    parallel_flag TINYINT(1) NOT NULL,
    status VARCHAR(30) NULL,
    completion_percentage DECIMAL(6,2) NOT NULL,
    quality_hold_flag TINYINT(1) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO operations (op_id, wo_id, op_sequence, op_description, wc_id, setup_time_hours, process_time_per_unit_hours, queue_time_hours, move_time_hours, total_lead_time_hours, actual_setup_time, actual_processing_time, parallel_flag, status, completion_percentage, quality_hold_flag)
VALUES
('OP1001', 'WO1001', 10, 'SMT贴片', 'WC_SMT_01', 2.0, 0.035, 1.5, 0.5, 10.3000, NULL, NULL, 0, NULL, 55, 0),
('OP1002', 'WO1001', 20, '总装', 'WC_ASM_01', 1.0, 0.025, 1.0, 0.5, 7.0000, NULL, NULL, 0, NULL, 30, 0),
('OP1003', 'WO1001', 30, '测试', 'WC_TEST_01', 0.5, 0.020, 1.0, 0.2, 5.3000, NULL, NULL, 0, NULL, 0, 0),
('OP1004', 'WO1001', 40, '包装', 'WC_PACK_01', 0.3, 0.012, 0.5, 0.2, 3.1600, NULL, NULL, 0, NULL, 0, 0),
('OP2001', 'WO1002', 10, 'SMT贴片', 'WC_SMT_01', 2.0, 0.035, 1.5, 0.5, 11.0000, NULL, NULL, 0, NULL, 0, 0),
('OP2002', 'WO1002', 20, '总装', 'WC_ASM_01', 1.0, 0.025, 1.0, 0.5, 7.5000, NULL, NULL, 0, NULL, 0, 0),
('OP2003', 'WO1002', 30, '测试', 'WC_TEST_01', 0.5, 0.020, 1.0, 0.2, 5.7000, NULL, NULL, 0, NULL, 0, 0),
('OP2004', 'WO1002', 40, '包装', 'WC_PACK_01', 0.3, 0.012, 0.5, 0.2, 3.4000, NULL, NULL, 0, NULL, 0, 0),
('OP3001', 'WO1003', 10, '总装', 'WC_ASM_01', 1.0, 0.020, 0.8, 0.2, 4.4000, NULL, NULL, 0, NULL, 70, 0),
('OP3002', 'WO1003', 20, '测试', 'WC_TEST_01', 0.5, 0.015, 0.6, 0.2, 3.1000, NULL, NULL, 0, NULL, 40, 0),
('OP4001', 'WO1004', 10, '预装', 'WC_MANUAL_01', 1.5, 0.030, 0.8, 0.3, 5.3000, NULL, NULL, 0, NULL, 0, 0),
('OP4002', 'WO1004', 20, '测试', 'WC_TEST_01', 0.5, 0.020, 0.8, 0.2, 3.3000, NULL, NULL, 0, NULL, 0, 1);


CREATE TABLE operation_dependencies (
    id VARCHAR(50) NOT NULL,
    op_id VARCHAR(50) NOT NULL,
    predecessor_op_id VARCHAR(50) NOT NULL,
    overlap_percentage DECIMAL(6,2) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO operation_dependencies (id, op_id, predecessor_op_id, overlap_percentage)
VALUES
('DEP1001', 'OP1002', 'OP1001', 1),
('DEP1002', 'OP1003', 'OP1002', 1),
('DEP1003', 'OP1004', 'OP1003', 1),
('DEP2001', 'OP2002', 'OP2001', 1),
('DEP2002', 'OP2003', 'OP2002', 1),
('DEP2003', 'OP2004', 'OP2003', 1),
('DEP3001', 'OP3002', 'OP3001', 1),
('DEP4001', 'OP4002', 'OP4001', 1);

CREATE TABLE inventory (
    inventory_id VARCHAR(50) NOT NULL,
    item_id VARCHAR(50) NOT NULL,
    plant_id VARCHAR(50) NOT NULL,
    storage_location VARCHAR(50) NOT NULL,
    on_hand_qty DECIMAL(18,4) NOT NULL,
    in_transit_qty DECIMAL(18,4) NOT NULL,
    reserved_qty DECIMAL(18,4) NOT NULL,
    available_qty DECIMAL(18,4) NOT NULL,
    reorder_point DECIMAL(18,4) NOT NULL,
    last_updated DATETIME NOT NULL,
    data_source VARCHAR(30) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO inventory (inventory_id, item_id, plant_id, storage_location, on_hand_qty, in_transit_qty, reserved_qty, available_qty, reorder_point, last_updated, data_source)
VALUES
('INV001', 'FG_A100', 'PLANT1', 'FG', 40, 0, 20, 20, 20, '2026-04-02 08:00:00', 'SAP_SNAPSHOT'),
('INV002', 'FG_B200', 'PLANT1', 'FG', 150, 0, 30, 120, 30, '2026-04-02 08:00:00', 'SAP_SNAPSHOT'),
('INV003', 'FG_C300', 'PLANT1', 'FG', 30, 0, 10, 20, 15, '2026-04-02 08:00:00', 'SAP_SNAPSHOT'),
('INV004', 'COMP_CHIP_X1', 'PLANT1', 'RM', 180, 100, 220, 60, 50, '2026-04-02 08:00:00', 'SAP_SNAPSHOT'),
('INV005', 'COMP_BOARD_A', 'PLANT1', 'RM', 500, 0, 180, 320, 100, '2026-04-02 08:00:00', 'SAP_SNAPSHOT'),
('INV006', 'COMP_CASE_A', 'PLANT1', 'RM', 380, 0, 120, 260, 80, '2026-04-02 08:00:00', 'SAP_SNAPSHOT'),
('INV007', 'COMP_CHIP_X1_ALT', 'PLANT1', 'RM', 200, 0, 20, 180, 50, '2026-04-02 08:00:00', 'SAP_SNAPSHOT'),
('INV008', 'COMP_TESTKIT', 'PLANT1', 'RM', 260, 0, 40, 220, 50, '2026-04-02 08:00:00', 'SAP_SNAPSHOT'),
('INV009', 'COMP_PANEL_C', 'PLANT1', 'RM', 110, 0, 30, 80, 40, '2026-04-02 08:00:00', 'SAP_SNAPSHOT');


CREATE TABLE inventory_inbound (
    inbound_id VARCHAR(50) NOT NULL,
    item_id VARCHAR(50) NOT NULL,
    source_type VARCHAR(20) NOT NULL,
    source_id VARCHAR(50) NOT NULL,
    expected_arrival_date DATE NOT NULL,
    quantity DECIMAL(18,4) NOT NULL,
    status VARCHAR(30) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO inventory_inbound (inbound_id, item_id, source_type, source_id, expected_arrival_date, quantity, status)
VALUES
('INB001', 'COMP_CHIP_X1', 'PO', 'PO9001', '2026-04-07', 100, 'Delayed'),
('INB002', 'COMP_PANEL_C', 'PO', 'PO9002', '2026-04-05', 100, 'Planned');


CREATE TABLE bom_headers (
    bom_id VARCHAR(50) NOT NULL,
    bom_version VARCHAR(30) NOT NULL,
    parent_item_id VARCHAR(50) NOT NULL,
    effective_from DATE NOT NULL,
    effective_to DATE NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO bom_headers (bom_id, bom_version, parent_item_id, effective_from, effective_to)
VALUES
('BOM_A100', 'V1', 'FG_A100', '2026-01-01', NULL),
('BOM_B200', 'V1', 'FG_B200', '2026-01-01', NULL),
('BOM_C300', 'V1', 'FG_C300', '2026-01-01', NULL);

CREATE TABLE bom_items (
    bom_item_id VARCHAR(50) NOT NULL,
    bom_id VARCHAR(50) NOT NULL,
    child_item_id VARCHAR(50) NOT NULL,
    level INT NOT NULL,
    quantity_per DECIMAL(18,6) NOT NULL,
    scrap_factor DECIMAL(10,6) NOT NULL,
    phantom_flag TINYINT(1) NOT NULL,
    purchase_or_make VARCHAR(20) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO bom_items (bom_item_id, bom_id, child_item_id, level, quantity_per, scrap_factor, phantom_flag, purchase_or_make)
VALUES
('BOMI_A100_1', 'BOM_A100', 'COMP_CHIP_X1', 1, 1, 1.02, 0, 'Buy'),
('BOMI_A100_2', 'BOM_A100', 'COMP_BOARD_A', 1, 1, 1.01, 0, 'Buy'),
('BOMI_A100_3', 'BOM_A100', 'COMP_CASE_A', 1, 1, 1.0, 0, 'Buy'),
('BOMI_A100_4', 'BOM_A100', 'COMP_TESTKIT', 1, 1, 1.0, 0, 'Buy'),
('BOMI_B200_1', 'BOM_B200', 'COMP_BOARD_A', 1, 1, 1.0, 0, 'Buy'),
('BOMI_B200_2', 'BOM_B200', 'COMP_CASE_A', 1, 1, 1.0, 0, 'Buy'),
('BOMI_C300_1', 'BOM_C300', 'COMP_PANEL_C', 1, 1, 1.05, 0, 'Buy'),
('BOMI_C300_2', 'BOM_C300', 'COMP_CASE_A', 1, 1, 1.0, 0, 'Buy');


CREATE TABLE bom_alternatives (
    alt_id VARCHAR(50) NOT NULL,
    bom_item_id VARCHAR(50) NOT NULL,
    alt_item_id VARCHAR(50) NOT NULL,
    usage_priority INT NOT NULL,
    substitution_ratio DECIMAL(12,6) NOT NULL,
    approval_status VARCHAR(30) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO bom_alternatives (alt_id, bom_item_id, alt_item_id, usage_priority, substitution_ratio, approval_status)
VALUES
('ALT_A100_1', 'BOMI_A100_1', 'COMP_CHIP_X1_ALT', 1, 1, 'Approved');

CREATE TABLE suppliers (
    supplier_id VARCHAR(50) NOT NULL,
    supplier_name VARCHAR(200) NOT NULL,
    supplier_tier VARCHAR(30) NOT NULL,
    standard_lt_days INT NOT NULL,
    rush_lt_days INT NOT NULL,
    lt_variability DECIMAL(10,6) NOT NULL,
    moq DECIMAL(18,4) NOT NULL,
    capacity_limit DECIMAL(18,4) NOT NULL,
    on_time_rate DECIMAL(8,4) NOT NULL,
    quality_pass_rate DECIMAL(8,4) NOT NULL,
    average_delay_days DECIMAL(10,4) NOT NULL,
    geo_risk_level VARCHAR(20) NOT NULL,
    single_source_flag TINYINT(1) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO suppliers (supplier_id, supplier_name, supplier_tier, standard_lt_days, rush_lt_days, lt_variability, moq, capacity_limit, on_time_rate, quality_pass_rate, average_delay_days, geo_risk_level, single_source_flag)
VALUES
('SUP001', '芯片核心供应商', 'Tier1', 7, 3, 0.28, 100, 1000, 0.79, 0.95, 2.5, 'Medium', 1),
('SUP002', 'PCB板供应商', 'Tier1', 5, 2, 0.12, 100, 3000, 0.94, 0.98, 0.6, 'Low', 0),
('SUP003', '结构件供应商', 'Approved', 4, 2, 0.09, 100, 2500, 0.96, 0.99, 0.3, 'Low', 0),
('SUP004', '替代芯片供应商', 'Backup', 6, 3, 0.18, 80, 900, 0.9, 0.94, 1.2, 'Low', 0),
('SUP005', '面板供应商', 'Tier2', 5, 3, 0.15, 100, 1200, 0.88, 0.97, 1.0, 'Medium', 0);

CREATE TABLE item_suppliers (
    id VARCHAR(50) NOT NULL,
    item_id VARCHAR(50) NOT NULL,
    supplier_id VARCHAR(50) NOT NULL,
    is_primary TINYINT(1) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO item_suppliers (id, item_id, supplier_id, is_primary)
VALUES
('IS001', 'COMP_CHIP_X1', 'SUP001', 1),
('IS002', 'COMP_BOARD_A', 'SUP002', 1),
('IS003', 'COMP_CASE_A', 'SUP003', 1),
('IS004', 'COMP_CHIP_X1_ALT', 'SUP004', 1),
('IS005', 'COMP_PANEL_C', 'SUP005', 1),
('IS006', 'COMP_TESTKIT', 'SUP002', 0);


CREATE TABLE routings (
    routing_id VARCHAR(50) NOT NULL,
    item_id VARCHAR(50) NOT NULL,
    routing_version VARCHAR(30) NOT NULL,
    routing_type VARCHAR(30) NOT NULL,
    total_lead_time_days DECIMAL(12,4) NOT NULL,
    critical_path_ops JSON NULL,
    bottleneck_wc_id VARCHAR(50) NOT NULL,
    min_batch_size DECIMAL(18,4) NOT NULL,
    max_batch_size DECIMAL(18,4) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO routings (routing_id, item_id, routing_version, routing_type, total_lead_time_days, bottleneck_wc_id, min_batch_size, max_batch_size)
VALUES
('RT_A100_STD', 'FG_A100', 'V1', 'Standard', 5.5, 'WC_SMT_01', 50, 500),
('RT_A100_ALT', 'FG_A100', 'V1', 'Alternative', 6.2, 'WC_MANUAL_01', 50, 300),
('RT_B200_STD', 'FG_B200', 'V1', 'Standard', 3.5, 'WC_ASM_01', 40, 300),
('RT_C300_STD', 'FG_C300', 'V1', 'Standard', 4.5, 'WC_TEST_01', 20, 200);

CREATE TABLE routing_operations (
    routing_op_id VARCHAR(50) NOT NULL,
    routing_id VARCHAR(50) NOT NULL,
    op_sequence INT NOT NULL,
    wc_id VARCHAR(50) NOT NULL,
    standard_setup_hours DECIMAL(12,4) NOT NULL,
    standard_process_hours DECIMAL(12,6) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO routing_operations (routing_op_id, routing_id, op_sequence, wc_id, standard_setup_hours, standard_process_hours)
VALUES
('RTO_A100_10', 'RT_A100_STD', 10, 'WC_SMT_01', 2.0, 0.035),
('RTO_A100_20', 'RT_A100_STD', 20, 'WC_ASM_01', 1.0, 0.025),
('RTO_A100_30', 'RT_A100_STD', 30, 'WC_TEST_01', 0.5, 0.02),
('RTO_A100_40', 'RT_A100_STD', 40, 'WC_PACK_01', 0.3, 0.012),
('RTO_A100_ALT_10', 'RT_A100_ALT', 10, 'WC_MANUAL_01', 2.5, 0.05),
('RTO_A100_ALT_20', 'RT_A100_ALT', 20, 'WC_ASM_01', 1.0, 0.028),
('RTO_A100_ALT_30', 'RT_A100_ALT', 30, 'WC_TEST_01', 0.5, 0.02),
('RTO_A100_ALT_40', 'RT_A100_ALT', 40, 'WC_PACK_01', 0.3, 0.012),
('RTO_B200_10', 'RT_B200_STD', 10, 'WC_ASM_01', 1.0, 0.02),
('RTO_B200_20', 'RT_B200_STD', 20, 'WC_TEST_01', 0.5, 0.015),
('RTO_C300_10', 'RT_C300_STD', 10, 'WC_MANUAL_01', 1.5, 0.03),
('RTO_C300_20', 'RT_C300_STD', 20, 'WC_TEST_01', 0.5, 0.02);


CREATE TABLE routing_alternatives (
    id VARCHAR(50) NOT NULL,
    routing_id VARCHAR(50) NOT NULL,
    alternative_routing_id VARCHAR(50) NOT NULL,
    applicability_condition VARCHAR(1000) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO routing_alternatives (id, routing_id, alternative_routing_id, applicability_condition)
VALUES
('RA001', 'RT_A100_STD', 'RT_A100_ALT', 'SMT瓶颈负荷高于95%时启用');


CREATE TABLE atp_commitments (
    commitment_id VARCHAR(50) NOT NULL,
    order_id VARCHAR(50) NOT NULL,
    commitment_version INT NOT NULL,
    committed_date DATE NOT NULL,
    commitment_type VARCHAR(30) NOT NULL,
    confidence_score DECIMAL(8,4) NOT NULL,
    risk_level VARCHAR(20) NOT NULL,
    reason_chain_json JSON NOT NULL,
    cost_impact DECIMAL(18,4) NOT NULL,
    capacity_snapshot JSON NULL,
    inventory_snapshot JSON NULL,
    competing_orders JSON NULL,
    created_by VARCHAR(30) NOT NULL,
    created_at DATETIME NOT NULL,
    actual_delivery_date DATE NULL,
    deviation_days INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO atp_commitments (commitment_id, order_id, commitment_version, committed_date, commitment_type, confidence_score, risk_level, reason_chain_json, cost_impact, created_by, created_at, actual_delivery_date, deviation_days, capacity_snapshot, inventory_snapshot, competing_orders)
VALUES
('ATP001', 'SO1001', 1, '2026-04-10', 'Standard', 91, 'Low', '["历史承诺样本"]', 0, 'AI_AUTO', '2026-04-01 10:00:00', NULL, NULL, NULL, NULL, NULL),
('ATP002', 'SO1002', 1, '2026-04-12', 'Standard', 84, 'Medium', '["历史承诺样本"]', 0, 'AI_AUTO', '2026-04-01 10:20:00', NULL, NULL, NULL, NULL, NULL);


-- /NO INSERT/
-- 班次名称、起止时间、工作日配置
CREATE TABLE work_center_shifts (
    shift_id VARCHAR(50) NOT NULL,
    wc_id VARCHAR(50) NOT NULL,
    shift_name VARCHAR(50) NULL,
    start_time TIME NULL,
    end_time TIME NULL,
    available_days JSON NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 不同物料切换的非对称换型时间
CREATE TABLE work_center_setup_matrix (
    setup_id VARCHAR(50) NOT NULL,
    wc_id VARCHAR(50) NOT NULL,
    from_item_id VARCHAR(50) NULL,
    to_item_id VARCHAR(50) NULL,
    setup_time_hours DECIMAL(10,4) NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 维护计划时间窗口
CREATE TABLE work_center_maintenance_schedule (
    maintenance_id VARCHAR(50) NOT NULL,
    wc_id VARCHAR(50) NOT NULL,
    maintenance_type VARCHAR(50) NULL,
    start_datetime DATETIME NULL,
    end_datetime DATETIME NULL,
    status VARCHAR(30) NULL,
    description VARCHAR(500) NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

/*ComponentItem辅助主数据：原Seed只提供组件物料编码，没有提供描述等主数据。*/
CREATE TABLE component_items (
    item_id VARCHAR(50) NOT NULL,
    item_description VARCHAR(200) NULL,
    item_category VARCHAR(50) NULL,
    base_unit VARCHAR(20) NULL,
    purchase_or_make VARCHAR(20) NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO component_items (item_id, item_description, item_category, base_unit, purchase_or_make)
VALUES
('COMP_CHIP_X1', NULL, NULL, NULL, NULL),
('COMP_BOARD_A', NULL, NULL, NULL, NULL),
('COMP_CASE_A', NULL, NULL, NULL, NULL),
('COMP_CHIP_X1_ALT', NULL, NULL, NULL, NULL),
('COMP_TESTKIT', NULL, NULL, NULL, NULL),
('COMP_PANEL_C', NULL, NULL, NULL, NULL);


-- 采购订单辅助数据：原始在途数据仅给出PO号、物料、到货日期、数量和状态；
-- 供应商归属及正式采购订单业务信息没有来源，保持NULL
CREATE TABLE purchase_orders (
    po_id VARCHAR(50) NOT NULL,
    supplier_id VARCHAR(50) NULL,
    item_id VARCHAR(50) NULL,
    ordered_quantity DECIMAL(18,4) NULL,
    expected_arrival_date DATE NULL,
    status VARCHAR(30) NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO purchase_orders (po_id, supplier_id, item_id, ordered_quantity, expected_arrival_date, status)
VALUES
('PO9001', NULL, 'COMP_CHIP_X1', 100, '2026-04-07', 'Delayed'),
('PO9002', NULL, 'COMP_PANEL_C', 100, '2026-04-05', 'Planned');
-- 工艺路线模板级工序依赖
CREATE TABLE routing_operation_dependencies (
    dependency_id VARCHAR(50) NOT NULL,
    routing_op_id VARCHAR(50) NOT NULL,
    predecessor_routing_op_id VARCHAR(50) NOT NULL,
    overlap_percentage DECIMAL(6,2) NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;