CREATE TABLE customers (
    customer_id VARCHAR(50) NOT NULL PRIMARY KEY,
    customer_name VARCHAR(200) NOT NULL
);
CREATE TABLE finished_items (
    item_id VARCHAR(50) NOT NULL PRIMARY KEY,
    item_description VARCHAR(200) NOT NULL
);
CREATE TABLE customer_orders (
    order_id VARCHAR(50) NOT NULL PRIMARY KEY,
    customer_id VARCHAR(50) NOT NULL,
    item_id VARCHAR(50) NOT NULL,
    quantity DECIMAL(18,4) NOT NULL,
    requested_date DATE NOT NULL,
    committed_date DATE NOT NULL,
    status VARCHAR(30) NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers (customer_id),
    FOREIGN KEY (item_id) REFERENCES finished_items (item_id)
);

INSERT INTO customers (customer_id, customer_name) VALUES
('CUST_VIP_01', '华东终端集团'),
('CUST_KEY_01', '华南渠道客户'),
('CUST_STD_01', '北方标准客户'),
('CUST_STD_02', '海外OEM客户');
INSERT INTO finished_items (item_id, item_description) VALUES
('FG_A100', '智能网关A100'),
('FG_B200', '控制器B200'),
('FG_C300', '边缘终端C300'),
('FG_D400', '工业采集器D400');
INSERT INTO customer_orders (order_id, customer_id, item_id, quantity, requested_date, committed_date, status) VALUES
('SO1001', 'CUST_VIP_01', 'FG_A100', 180, '2026-04-10', '2026-04-10', 'Confirmed'),
('SO1002', 'CUST_KEY_01', 'FG_A100', 200, '2026-04-12', '2026-04-12', 'Confirmed'),
('SO1003', 'CUST_STD_01', 'FG_B200', 120, '2026-04-08', '2026-04-08', 'InProgress'),
('SO1004', 'CUST_STD_02', 'FG_C300', 90, '2026-04-14', '2026-04-14', 'Confirmed');
