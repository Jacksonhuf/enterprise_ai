-- Candidate for a separately approved, empty table set. Stop on any error.
SET NAMES utf8mb4;
USE `ontology_demo_database`;
START TRANSACTION;

INSERT INTO `plants` (`plant_id`, `plant_name`) VALUES
    ('P-N', '北厂'),
    ('P-S', '南厂');

INSERT INTO `storage_locations` (`storage_location`, `plant_id`, `location_name`) VALUES
    ('N-A', 'P-N', '北厂主库'),
    ('N-B', 'P-N', '北厂备库'),
    ('S-A', 'P-S', '南厂主库'),
    ('S-B', 'P-S', '南厂备库');

INSERT INTO `items` (`item_id`, `item_description`, `item_category`, `base_unit`, `is_finished`, `is_component`, `procurement_mode`) VALUES
    ('P001', '供应链物料 P001', 'MTO', 'EA', 1, 0, 'MAKE'),
    ('P002', '供应链物料 P002', 'MTO', 'EA', 1, 0, 'MAKE'),
    ('P003', '供应链物料 P003', 'MTO', 'EA', 1, 0, 'MAKE'),
    ('P004', '供应链物料 P004', 'MTO', 'EA', 1, 0, 'MAKE'),
    ('M001', '供应链物料 M001', 'MTO', 'EA', 1, 1, 'MAKE'),
    ('M002', '供应链物料 M002', 'COMPONENT', 'EA', 0, 1, 'BUY'),
    ('M003', '供应链物料 M003', 'COMPONENT', 'EA', 0, 1, 'BUY'),
    ('M004', '供应链物料 M004', 'COMPONENT', 'EA', 0, 1, 'BUY'),
    ('M005', '供应链物料 M005', 'COMPONENT', 'EA', 0, 1, 'BUY'),
    ('M006', '供应链物料 M006', 'COMPONENT', 'EA', 0, 1, 'BUY'),
    ('M007', '供应链物料 M007', 'COMPONENT', 'EA', 0, 1, 'BUY'),
    ('M008', '供应链物料 M008', 'COMPONENT', 'EA', 0, 1, 'BUY'),
    ('M009', '供应链物料 M009', 'COMPONENT', 'EA', 0, 1, 'BUY'),
    ('M010', '供应链物料 M010', 'COMPONENT', 'EA', 0, 1, 'BUY'),
    ('M011', '供应链物料 M011', 'COMPONENT', 'EA', 0, 1, 'BUY'),
    ('M012', '供应链物料 M012', 'COMPONENT', 'EA', 0, 1, 'BUY'),
    ('M013', '供应链物料 M013', 'COMPONENT', 'EA', 0, 1, 'BUY'),
    ('M014', '供应链物料 M014', 'COMPONENT', 'EA', 0, 1, 'BUY'),
    ('M015', '供应链物料 M015', 'COMPONENT', 'EA', 0, 1, 'BUY');

INSERT INTO `customers` (`customer_id`, `customer_name`, `priority_level`) VALUES
    ('C01', '样板客户 1', 'STRATEGIC'),
    ('C02', '样板客户 2', 'STRATEGIC'),
    ('C03', '样板客户 3', 'STANDARD'),
    ('C04', '样板客户 4', 'STANDARD'),
    ('C05', '样板客户 5', 'STANDARD');

INSERT INTO `suppliers` (`supplier_id`, `supplier_name`) VALUES
    ('S01', '样板供应商 1'),
    ('S02', '样板供应商 2'),
    ('S03', '样板供应商 3'),
    ('S04', '样板供应商 4'),
    ('S05', '样板供应商 5');

INSERT INTO `finished_items` (`item_id`, `item_description`, `item_category`, `safety_stock`, `min_order_quantity`) VALUES
    ('P001', '供应链物料 P001', 'MTO', 20, 1),
    ('P002', '供应链物料 P002', 'MTO', 20, 1),
    ('P003', '供应链物料 P003', 'MTO', 20, 1),
    ('P004', '供应链物料 P004', 'MTO', 20, 1),
    ('M001', '供应链物料 M001', 'MTO', 20, 1);

INSERT INTO `component_items` (`item_id`, `item_description`, `unit`, `safety_stock`) VALUES
    ('M001', '供应链物料 M001', 'EA', 10),
    ('M002', '供应链物料 M002', 'EA', 10),
    ('M003', '供应链物料 M003', 'EA', 10),
    ('M004', '供应链物料 M004', 'EA', 10),
    ('M005', '供应链物料 M005', 'EA', 10),
    ('M006', '供应链物料 M006', 'EA', 10),
    ('M007', '供应链物料 M007', 'EA', 10),
    ('M008', '供应链物料 M008', 'EA', 10),
    ('M009', '供应链物料 M009', 'EA', 10),
    ('M010', '供应链物料 M010', 'EA', 10),
    ('M011', '供应链物料 M011', 'EA', 10),
    ('M012', '供应链物料 M012', 'EA', 10),
    ('M013', '供应链物料 M013', 'EA', 10),
    ('M014', '供应链物料 M014', 'EA', 10),
    ('M015', '供应链物料 M015', 'EA', 10);

INSERT INTO `customer_contracts` (`contract_version_id`, `contract_id`, `version`, `customer_id`, `item_id`, `plant_id`, `valid_from`, `valid_to`, `status`, `allows_substitution`) VALUES
    ('CV-01', 'CT-01', 1, 'C01', 'P001', 'P-N', '2026-01-01', '2027-01-01', 'EFFECTIVE', 1),
    ('CV-02', 'CT-02', 1, 'C02', 'P001', 'P-N', '2026-01-01', '2027-01-01', 'EFFECTIVE', 0),
    ('CV-03', 'CT-03', 1, 'C03', 'P001', 'P-N', '2026-01-01', '2027-01-01', 'EFFECTIVE', 0),
    ('CV-04', 'CT-04', 1, 'C04', 'P001', 'P-N', '2026-01-01', '2027-01-01', 'EFFECTIVE', 0),
    ('CV-05', 'CT-05', 1, 'C05', 'P001', 'P-N', '2026-01-01', '2027-01-01', 'EFFECTIVE', 0);

INSERT INTO `item_suppliers` (`qualification_id`, `item_id`, `supplier_id`, `plant_id`, `valid_from`, `valid_to`, `status`) VALUES
    ('QUAL-01', 'M005', 'S01', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED'),
    ('QUAL-02', 'M002', 'S02', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED'),
    ('QUAL-03', 'M003', 'S03', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED'),
    ('QUAL-04', 'M004', 'S04', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED'),
    ('QUAL-05', 'M006', 'S05', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED'),
    ('QUAL-06', 'M007', 'S01', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED'),
    ('QUAL-07', 'M008', 'S02', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED'),
    ('QUAL-08', 'M009', 'S03', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED'),
    ('QUAL-S02', 'M002', 'S02', 'P-S', '2026-01-01', '2027-01-01', 'APPROVED');

INSERT INTO `quality_certifications` (`cert_id`, `qualification_id`, `valid_from`, `valid_to`, `status`, `purpose`) VALUES
    ('CERT-01', 'QUAL-01', '2026-01-01', '2027-01-01', 'APPROVED', 'SUBSTITUTION'),
    ('CERT-02', 'QUAL-02', '2026-01-01', '2027-01-01', 'APPROVED', 'SUBSTITUTION'),
    ('CERT-03', 'QUAL-03', '2026-01-01', '2026-05-31', 'APPROVED', 'SUBSTITUTION'),
    ('CERT-04', 'QUAL-04', '2026-01-01', '2027-01-01', 'APPROVED', 'SUBSTITUTION'),
    ('CERT-05', 'QUAL-05', '2026-01-01', '2027-01-01', 'APPROVED', 'SUBSTITUTION'),
    ('CERT-06', 'QUAL-06', '2026-01-01', '2027-01-01', 'APPROVED', 'SUBSTITUTION'),
    ('CERT-07', 'QUAL-07', '2026-01-01', '2027-01-01', 'APPROVED', 'SUBSTITUTION'),
    ('CERT-08', 'QUAL-08', '2026-01-01', '2027-01-01', 'APPROVED', 'SUBSTITUTION');

INSERT INTO `customer_orders` (`order_id`, `customer_id`, `item_id`, `quantity`, `unit`, `requested_date`, `committed_date`, `status`, `created_at`, `plant_id`, `customer_grade`) VALUES
    ('SO-001', 'C01', 'P001', 60, 'EA', '2026-06-10', '2026-06-10', 'DELIVERED', '2026-05-20 09:00:00', 'P-N', 'STRATEGIC'),
    ('SO-002', 'C02', 'P001', 20, 'EA', '2026-06-10', '2026-06-10', 'DELIVERED', '2026-05-20 09:00:00', 'P-N', 'STRATEGIC'),
    ('SO-003', 'C01', 'P001', 20, 'EA', '2026-06-10', '2026-06-10', 'DELIVERED', '2026-05-20 09:00:00', 'P-N', 'STRATEGIC'),
    ('SO-004', 'C02', 'P001', 20, 'EA', '2026-06-10', '2026-06-10', 'DELIVERED', '2026-05-20 09:00:00', 'P-N', 'STRATEGIC'),
    ('SO-005', 'C01', 'P001', 20, 'EA', '2026-06-10', '2026-06-10', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STRATEGIC'),
    ('SO-006', 'C02', 'P001', 20, 'EA', '2026-06-10', '2026-06-10', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STRATEGIC'),
    ('SO-007', 'C01', 'P001', 20, 'EA', '2026-06-10', '2026-06-10', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STRATEGIC'),
    ('SO-008', 'C05', 'P001', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-009', 'C01', 'P001', 20, 'EA', '2026-06-10', '2026-06-10', 'DELIVERED', '2026-05-20 09:00:00', 'P-S', 'STRATEGIC'),
    ('SO-010', 'C04', 'P001', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-011', 'C05', 'P004', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-012', 'C03', 'P001', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-013', 'C04', 'P002', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-014', 'C05', 'P003', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-015', 'C03', 'P004', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-016', 'C04', 'P001', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-017', 'C05', 'P002', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-018', 'C03', 'P003', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-019', 'C04', 'P004', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-020', 'C05', 'P001', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-021', 'C03', 'P002', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-022', 'C04', 'P003', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-023', 'C05', 'P004', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-024', 'C03', 'P001', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-025', 'C04', 'P002', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-026', 'C05', 'P003', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-027', 'C03', 'P004', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-028', 'C04', 'P001', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-029', 'C05', 'P002', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-030', 'C03', 'P003', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-031', 'C04', 'P004', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-032', 'C05', 'P001', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-033', 'C03', 'P002', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-034', 'C04', 'P003', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-035', 'C05', 'P004', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-036', 'C03', 'P001', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-037', 'C04', 'P002', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-038', 'C05', 'P003', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD'),
    ('SO-039', 'C03', 'P004', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-S', 'STANDARD'),
    ('SO-040', 'C04', 'P001', 20, 'EA', '2026-08-15', '2026-08-15', 'OPEN', '2026-05-20 09:00:00', 'P-N', 'STANDARD');

INSERT INTO `atp_commitments` (`commitment_id`, `order_id`, `commitment_version`, `committed_date`, `actual_delivery_date`, `committed_qty`, `quantity_unit`, `created_at`) VALUES
    ('ATP-001-B', 'SO-001', 2, '2026-06-10', '2026-06-09', 60, 'EA', '2026-05-26 10:00:00'),
    ('ATP-002', 'SO-002', 1, '2026-06-10', '2026-06-10', 20, 'EA', '2026-05-26 10:00:00'),
    ('ATP-003', 'SO-003', 1, '2026-06-10', '2026-06-08', 20, 'EA', '2026-05-26 10:00:00'),
    ('ATP-004', 'SO-004', 1, '2026-06-10', '2026-06-13', 20, 'EA', '2026-05-26 10:00:00'),
    ('ATP-001-OLD', 'SO-001', 1, '2026-06-08', '2026-06-09', 60, 'EA', '2026-05-25 10:00:00'),
    ('ATP-001-A', 'SO-001', 2, '2026-06-10', '2026-06-14', 60, 'EA', '2026-05-25 10:00:00'),
    ('ATP-005', 'SO-005', 1, '2026-06-10', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-006-A', 'SO-006', 1, '2026-06-10', '2026-06-09', 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-006-B', 'SO-006', 2, '2026-05-31', '2026-06-09', 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-007', 'SO-007', 1, '2026-07-01', '2026-07-01', 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-008', 'SO-008', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-009', 'SO-009', 1, '2026-06-10', '2026-06-09', 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-010', 'SO-010', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-011', 'SO-011', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-012', 'SO-012', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-013', 'SO-013', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-014', 'SO-014', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-015', 'SO-015', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-016', 'SO-016', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-017', 'SO-017', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-018', 'SO-018', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-019', 'SO-019', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-020', 'SO-020', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-021', 'SO-021', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-022', 'SO-022', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-023', 'SO-023', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-024', 'SO-024', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-025', 'SO-025', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-026', 'SO-026', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-027', 'SO-027', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-028', 'SO-028', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-029', 'SO-029', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-030', 'SO-030', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-031', 'SO-031', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-032', 'SO-032', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-033', 'SO-033', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-034', 'SO-034', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-035', 'SO-035', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-036', 'SO-036', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-037', 'SO-037', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-038', 'SO-038', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-039', 'SO-039', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-040', 'SO-040', 1, '2026-08-15', NULL, 20, 'EA', '2026-05-25 10:00:00'),
    ('ATP-011-B', 'SO-011', 2, '2026-08-20', NULL, 20, 'EA', '2026-05-27 10:00:00'),
    ('ATP-012-B', 'SO-012', 2, '2026-08-20', NULL, 20, 'EA', '2026-05-27 10:00:00'),
    ('ATP-013-B', 'SO-013', 2, '2026-08-20', NULL, 20, 'EA', '2026-05-27 10:00:00'),
    ('ATP-014-B', 'SO-014', 2, '2026-08-20', NULL, 20, 'EA', '2026-05-27 10:00:00'),
    ('ATP-015-B', 'SO-015', 2, '2026-08-20', NULL, 20, 'EA', '2026-05-27 10:00:00'),
    ('ATP-016-B', 'SO-016', 2, '2026-08-20', NULL, 20, 'EA', '2026-05-27 10:00:00'),
    ('ATP-017-B', 'SO-017', 2, '2026-08-20', NULL, 20, 'EA', '2026-05-27 10:00:00');

INSERT INTO `inventory` (`inventory_id`, `item_id`, `plant_id`, `storage_location`, `on_hand_qty`, `in_transit_qty`, `reserved_qty`, `available_qty`, `reorder_point`, `last_updated`, `data_source`, `unit`, `reservation_scope`) VALUES
    ('INV-01', 'M002', 'P-N', 'N-A', 50, 45, 10, 40, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-02', 'M002', 'P-N', 'N-B', 70, 25, 20, 50, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-03', 'M002', 'P-S', 'S-A', 500, 0, 0, 500, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-04', 'M002', 'P-N', 'N-A', 999, 0, 0, 999, 10, '2026-05-31 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-05', 'M003', 'P-N', 'N-A', 140, 0, 10, 130, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-06', 'M004', 'P-N', 'N-A', 120, 0, 0, 120, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-07', 'M005', 'P-N', 'N-A', 48, 0, 0, 48, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-10-N', 'P001', 'P-N', 'N-A', 30, 0, 0, 30, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-10-S', 'P001', 'P-S', 'S-A', 40, 0, 0, 40, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-11-N', 'P002', 'P-N', 'N-A', 31, 0, 0, 31, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-11-S', 'P002', 'P-S', 'S-A', 41, 0, 0, 41, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-12-N', 'P003', 'P-N', 'N-A', 32, 0, 0, 32, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-12-S', 'P003', 'P-S', 'S-A', 42, 0, 0, 42, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-13-N', 'P004', 'P-N', 'N-A', 33, 0, 0, 33, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-13-S', 'P004', 'P-S', 'S-A', 43, 0, 0, 43, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-14-N', 'M001', 'P-N', 'N-A', 34, 0, 0, 34, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-14-S', 'M001', 'P-S', 'S-A', 44, 0, 0, 44, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-15-N', 'M006', 'P-N', 'N-A', 35, 0, 0, 35, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-15-S', 'M006', 'P-S', 'S-A', 45, 0, 0, 45, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-16-N', 'M007', 'P-N', 'N-A', 36, 0, 0, 36, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-16-S', 'M007', 'P-S', 'S-A', 46, 0, 0, 46, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-17-N', 'M008', 'P-N', 'N-A', 37, 0, 0, 37, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-17-S', 'M008', 'P-S', 'S-A', 47, 0, 0, 47, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-18-N', 'M009', 'P-N', 'N-A', 38, 0, 0, 38, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-18-S', 'M009', 'P-S', 'S-A', 48, 0, 0, 48, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-19-N', 'M010', 'P-N', 'N-A', 39, 0, 0, 39, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-19-S', 'M010', 'P-S', 'S-A', 49, 0, 0, 49, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-20-N', 'M011', 'P-N', 'N-A', 40, 0, 0, 40, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-20-S', 'M011', 'P-S', 'S-A', 50, 0, 0, 50, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-21-N', 'M012', 'P-N', 'N-A', 41, 0, 0, 41, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-21-S', 'M012', 'P-S', 'S-A', 51, 0, 0, 51, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-22-N', 'M013', 'P-N', 'N-A', 42, 0, 0, 42, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-22-S', 'M013', 'P-S', 'S-A', 52, 0, 0, 52, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-23-N', 'M014', 'P-N', 'N-A', 43, 0, 0, 43, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-23-S', 'M014', 'P-S', 'S-A', 53, 0, 0, 53, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-24-N', 'M015', 'P-N', 'N-A', 44, 0, 0, 44, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS'),
    ('INV-24-S', 'M015', 'P-S', 'S-A', 54, 0, 0, 54, 10, '2026-06-01 00:00:00', 'T04_SOURCE', 'EA', 'OTHER_DEMANDS');

INSERT INTO `purchase_orders` (`po_id`, `supplier_id`, `item_id`, `ordered_quantity`, `expected_arrival_date`, `status`, `plant_id`, `storage_location`, `unit`, `received_quantity`, `observed_at`) VALUES
    ('PO-01', 'S02', 'M002', 20, '2026-06-04', 'SHIPPED', 'P-N', 'N-A', 'EA', 5, '2026-06-01 00:00:00'),
    ('PO-02', 'S02', 'M002', 30, '2026-06-08', 'SHIPPED', 'P-N', 'N-B', 'EA', 5, '2026-06-01 00:00:00'),
    ('PO-03', 'S02', 'M002', 35, '2026-06-10', 'CONFIRMED', 'P-N', 'N-A', 'EA', 5, '2026-06-01 00:00:00'),
    ('PO-04', 'S02', 'M002', 105, '2026-06-11', 'SHIPPED', 'P-N', 'N-A', 'EA', 5, '2026-06-01 00:00:00'),
    ('PO-05', 'S02', 'M002', 205, '2026-06-05', 'CANCELLED', 'P-N', 'N-A', 'EA', 5, '2026-06-01 00:00:00'),
    ('PO-06', 'S02', 'M002', 305, '2026-06-05', 'SHIPPED', 'P-S', 'S-A', 'EA', 5, '2026-06-01 00:00:00'),
    ('PO-07', 'S02', 'M002', 405, '2026-06-05', 'SHIPPED', 'P-N', 'N-B', 'EA', 5, '2026-05-31 00:00:00'),
    ('PO-08', 'S01', 'M005', 21, '2026-06-15', 'CONFIRMED', 'P-N', 'N-A', 'EA', 5, '2026-06-01 00:00:00'),
    ('PO-09', 'S01', 'M005', 23, '2026-06-15', 'CONFIRMED', 'P-N', 'N-A', 'EA', 5, '2026-06-01 00:00:00'),
    ('PO-10', 'S01', 'M005', 25, '2026-06-15', 'CONFIRMED', 'P-N', 'N-A', 'EA', 5, '2026-06-01 00:00:00'),
    ('PO-11', 'S01', 'M005', 27, '2026-06-15', 'CONFIRMED', 'P-N', 'N-A', 'EA', 5, '2026-06-01 00:00:00'),
    ('PO-12', 'S01', 'M005', 29, '2026-06-15', 'CONFIRMED', 'P-N', 'N-A', 'EA', 5, '2026-06-01 00:00:00'),
    ('PO-13', 'S01', 'M005', 31, '2026-06-15', 'CONFIRMED', 'P-N', 'N-A', 'EA', 5, '2026-06-01 00:00:00'),
    ('PO-14', 'S01', 'M005', 33, '2026-06-15', 'CONFIRMED', 'P-N', 'N-A', 'EA', 5, '2026-06-01 00:00:00'),
    ('PO-15', 'S01', 'M005', 35, '2026-06-15', 'CONFIRMED', 'P-N', 'N-A', 'EA', 5, '2026-06-01 00:00:00');

INSERT INTO `inventory_inbound` (`inbound_id`, `item_id`, `source_type`, `source_id`, `expected_arrival_date`, `quantity`, `status`, `plant_id`, `storage_location`, `unit`, `observed_at`) VALUES
    ('IN-01', 'M002', 'PO', 'PO-01', '2026-06-04', 15, 'SHIPPED', 'P-N', 'N-A', 'EA', '2026-06-01 00:00:00'),
    ('IN-02', 'M002', 'PO', 'PO-02', '2026-06-08', 25, 'SHIPPED', 'P-N', 'N-B', 'EA', '2026-06-01 00:00:00'),
    ('IN-03', 'M002', 'PO', 'PO-03', '2026-06-10', 30, 'CONFIRMED', 'P-N', 'N-A', 'EA', '2026-06-01 00:00:00'),
    ('IN-04', 'M002', 'PO', 'PO-04', '2026-06-11', 100, 'SHIPPED', 'P-N', 'N-A', 'EA', '2026-06-01 00:00:00'),
    ('IN-05', 'M002', 'PO', 'PO-05', '2026-06-05', 200, 'CANCELLED', 'P-N', 'N-A', 'EA', '2026-06-01 00:00:00'),
    ('IN-06', 'M002', 'PO', 'PO-06', '2026-06-05', 300, 'SHIPPED', 'P-S', 'S-A', 'EA', '2026-06-01 00:00:00'),
    ('IN-07', 'M002', 'PO', 'PO-07', '2026-06-05', 400, 'SHIPPED', 'P-N', 'N-B', 'EA', '2026-05-31 00:00:00'),
    ('IN-08', 'M005', 'PO', 'PO-08', '2026-06-15', 16, 'CONFIRMED', 'P-N', 'N-A', 'EA', '2026-06-01 00:00:00'),
    ('IN-09', 'M005', 'PO', 'PO-09', '2026-06-15', 18, 'CONFIRMED', 'P-N', 'N-A', 'EA', '2026-06-01 00:00:00'),
    ('IN-10', 'M005', 'PO', 'PO-10', '2026-06-15', 20, 'CONFIRMED', 'P-N', 'N-A', 'EA', '2026-06-01 00:00:00'),
    ('IN-11', 'M005', 'PO', 'PO-11', '2026-06-15', 22, 'CONFIRMED', 'P-N', 'N-A', 'EA', '2026-06-01 00:00:00'),
    ('IN-12', 'M005', 'PO', 'PO-12', '2026-06-15', 24, 'CONFIRMED', 'P-N', 'N-A', 'EA', '2026-06-01 00:00:00'),
    ('IN-13', 'M005', 'PO', 'PO-13', '2026-06-15', 26, 'CONFIRMED', 'P-N', 'N-A', 'EA', '2026-06-01 00:00:00'),
    ('IN-14', 'M005', 'PO', 'PO-14', '2026-06-15', 28, 'CONFIRMED', 'P-N', 'N-A', 'EA', '2026-06-01 00:00:00'),
    ('IN-15', 'M005', 'PO', 'PO-15', '2026-06-15', 30, 'CONFIRMED', 'P-N', 'N-A', 'EA', '2026-06-01 00:00:00');

INSERT INTO `bom_headers` (`bom_id`, `item_id`, `bom_version`, `plant_id`, `effective_from`, `effective_to`, `status`) VALUES
    ('BH-01', 'P001', 'V2', 'P-N', '2026-06-01', '2027-01-01', 'RELEASED'),
    ('BH-02', 'M001', 'V1', 'P-N', '2026-01-01', '2027-01-01', 'RELEASED'),
    ('BH-OLD', 'P001', 'V1', 'P-N', '2026-01-01', '2026-06-01', 'RELEASED'),
    ('BH-S1', 'P001', 'V1', 'P-S', '2026-01-01', '2027-01-01', 'RELEASED'),
    ('BH-P2', 'P002', 'V1', 'P-N', '2026-01-01', '2027-01-01', 'RELEASED'),
    ('BH-P3', 'P003', 'V1', 'P-N', '2026-01-01', '2027-01-01', 'RELEASED'),
    ('BH-P4', 'P004', 'V1', 'P-N', '2026-01-01', '2027-01-01', 'RELEASED');

INSERT INTO `bom_items` (`bom_line_id`, `bom_id`, `component_item_id`, `quantity_per`, `unit`, `scrap_rate`, `line_no`) VALUES
    ('BL-01', 'BH-01', 'M001', 1, 'EA', 0, 1),
    ('BL-02', 'BH-01', 'M002', 3, 'EA', 0, 2),
    ('BL-03', 'BH-01', 'M004', 1, 'EA', 0, 3),
    ('BL-04', 'BH-02', 'M003', 2, 'EA', 0, 4),
    ('BL-05', 'BH-02', 'M004', 1, 'EA', 0, 5),
    ('BL-06', 'BH-OLD', 'M002', 2, 'EA', 0, 6),
    ('BL-07', 'BH-S1', 'M002', 1, 'EA', 0, 7),
    ('BL-P2-1', 'BH-P2', 'M006', 1, 'EA', 0.0500, 1),
    ('BL-P2-2', 'BH-P2', 'M007', 2, 'EA', 0, 2),
    ('BL-P2-3', 'BH-P2', 'M008', 3, 'EA', 0, 3),
    ('BL-P2-4', 'BH-P2', 'M009', 4, 'EA', 0, 4),
    ('BL-P2-5', 'BH-P2', 'M010', 5, 'EA', 0, 5),
    ('BL-P2-6', 'BH-P2', 'M011', 6, 'EA', 0, 6),
    ('BL-P3-1', 'BH-P3', 'M007', 1, 'EA', 0.0500, 1),
    ('BL-P3-2', 'BH-P3', 'M008', 2, 'EA', 0, 2),
    ('BL-P3-3', 'BH-P3', 'M009', 3, 'EA', 0, 3),
    ('BL-P3-4', 'BH-P3', 'M010', 4, 'EA', 0, 4),
    ('BL-P3-5', 'BH-P3', 'M011', 5, 'EA', 0, 5),
    ('BL-P3-6', 'BH-P3', 'M012', 6, 'EA', 0, 6),
    ('BL-P4-1', 'BH-P4', 'M008', 1, 'EA', 0.0500, 1),
    ('BL-P4-2', 'BH-P4', 'M009', 2, 'EA', 0, 2),
    ('BL-P4-3', 'BH-P4', 'M010', 3, 'EA', 0, 3),
    ('BL-P4-4', 'BH-P4', 'M011', 4, 'EA', 0, 4),
    ('BL-P4-5', 'BH-P4', 'M012', 5, 'EA', 0, 5),
    ('BL-P4-6', 'BH-P4', 'M013', 6, 'EA', 0, 6);

INSERT INTO `bom_alternatives` (`alternative_id`, `bom_line_id`, `alternate_item_id`, `plant_id`, `effective_from`, `effective_to`, `status`, `substitution_ratio`, `unit`) VALUES
    ('ALT-01', 'BL-02', 'M005', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED', 0.5000, 'EA'),
    ('ALT-02', 'BL-02', 'M006', 'P-N', '2026-01-01', '2027-01-01', 'REJECTED', 1, 'EA'),
    ('ALT-03', 'BL-04', 'M006', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED', 1, 'EA'),
    ('ALT-04', 'BL-05', 'M007', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED', 1, 'EA'),
    ('ALT-05', 'BL-03', 'M008', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED', 1, 'EA');

INSERT INTO `work_centers` (`wc_id`, `wc_name`, `plant_id`, `wc_type`, `standard_capacity_per_day`) VALUES
    ('WC-N1', '工作中心 WC-N1', 'P-N', 'ASSEMBLY', 8),
    ('WC-N2', '工作中心 WC-N2', 'P-N', 'ASSEMBLY', 8),
    ('WC-N3', '工作中心 WC-N3', 'P-N', 'ASSEMBLY', 8),
    ('WC-S1', '工作中心 WC-S1', 'P-S', 'ASSEMBLY', 8),
    ('WC-S2', '工作中心 WC-S2', 'P-S', 'ASSEMBLY', 8);

INSERT INTO `work_center_calendar` (`calendar_id`, `wc_id`, `work_date`, `available_hours`, `maintenance_hours`, `overtime_hours`) VALUES
    ('CAL-WC-N1-7', 'WC-N1', '2026-06-07', 8, 0, 0),
    ('CAL-WC-N1-8', 'WC-N1', '2026-06-08', 8, 0, 0),
    ('CAL-WC-N1-9', 'WC-N1', '2026-06-09', 8, 0, 0),
    ('CAL-WC-N1-10', 'WC-N1', '2026-06-10', 8, 1, 0),
    ('CAL-WC-N1-11', 'WC-N1', '2026-06-11', 8, 0, 0),
    ('CAL-WC-N1-12', 'WC-N1', '2026-06-12', 8, 0, 0),
    ('CAL-WC-N1-13', 'WC-N1', '2026-06-13', 8, 0, 0),
    ('CAL-WC-N2-7', 'WC-N2', '2026-06-07', 8, 0, 0),
    ('CAL-WC-N2-8', 'WC-N2', '2026-06-08', 8, 0, 0),
    ('CAL-WC-N2-9', 'WC-N2', '2026-06-09', 8, 0, 0),
    ('CAL-WC-N2-10', 'WC-N2', '2026-06-10', 8, 0, 0),
    ('CAL-WC-N2-11', 'WC-N2', '2026-06-11', 8, 0, 0),
    ('CAL-WC-N2-12', 'WC-N2', '2026-06-12', 8, 0, 0),
    ('CAL-WC-N2-13', 'WC-N2', '2026-06-13', 8, 0, 0),
    ('CAL-WC-N3-7', 'WC-N3', '2026-06-07', 8, 0, 0),
    ('CAL-WC-N3-8', 'WC-N3', '2026-06-08', 8, 0, 0),
    ('CAL-WC-N3-9', 'WC-N3', '2026-06-09', 8, 0, 0),
    ('CAL-WC-N3-10', 'WC-N3', '2026-06-10', 8, 0, 0),
    ('CAL-WC-N3-11', 'WC-N3', '2026-06-11', 8, 0, 0),
    ('CAL-WC-N3-12', 'WC-N3', '2026-06-12', 8, 0, 0),
    ('CAL-WC-N3-13', 'WC-N3', '2026-06-13', 8, 0, 0),
    ('CAL-WC-S1-7', 'WC-S1', '2026-06-07', 8, 0, 0),
    ('CAL-WC-S1-8', 'WC-S1', '2026-06-08', 8, 0, 0),
    ('CAL-WC-S1-9', 'WC-S1', '2026-06-09', 8, 0, 0),
    ('CAL-WC-S1-10', 'WC-S1', '2026-06-10', 8, 0, 0),
    ('CAL-WC-S1-11', 'WC-S1', '2026-06-11', 8, 0, 0),
    ('CAL-WC-S1-12', 'WC-S1', '2026-06-12', 8, 0, 0),
    ('CAL-WC-S1-13', 'WC-S1', '2026-06-13', 8, 0, 0),
    ('CAL-WC-S2-7', 'WC-S2', '2026-06-07', 8, 0, 0),
    ('CAL-WC-S2-8', 'WC-S2', '2026-06-08', 8, 0, 0),
    ('CAL-WC-S2-9', 'WC-S2', '2026-06-09', 8, 0, 0),
    ('CAL-WC-S2-10', 'WC-S2', '2026-06-10', 8, 0, 0),
    ('CAL-WC-S2-11', 'WC-S2', '2026-06-11', 8, 0, 0),
    ('CAL-WC-S2-12', 'WC-S2', '2026-06-12', 8, 0, 0),
    ('CAL-WC-S2-13', 'WC-S2', '2026-06-13', 8, 0, 0);

INSERT INTO `work_center_shifts` (`shift_id`, `wc_id`, `shift_name`, `start_time`, `end_time`, `available_days`) VALUES
    ('SHIFT-WC-N1', 'WC-N1', 'DAY', '08:00:00', '16:00:00', '[1,2,3,4,5,6,7]'),
    ('SHIFT-WC-N2', 'WC-N2', 'DAY', '08:00:00', '16:00:00', '[1,2,3,4,5,6,7]'),
    ('SHIFT-WC-N3', 'WC-N3', 'DAY', '08:00:00', '16:00:00', '[1,2,3,4,5,6,7]'),
    ('SHIFT-WC-S1', 'WC-S1', 'DAY', '08:00:00', '16:00:00', '[1,2,3,4,5,6,7]'),
    ('SHIFT-WC-S2', 'WC-S2', 'DAY', '08:00:00', '16:00:00', '[1,2,3,4,5,6,7]');

INSERT INTO `work_center_maintenance_schedule` (`maintenance_id`, `wc_id`, `maintenance_type`, `start_datetime`, `end_datetime`, `status`, `description`) VALUES
    ('MT-01', 'WC-N1', 'PREVENTIVE', '2026-06-10 10:00:00', '2026-06-10 11:00:00', 'PLANNED', '主轴例行维护');

INSERT INTO `work_center_setup_matrix` (`setup_id`, `wc_id`, `from_item_id`, `to_item_id`, `setup_hours`) VALUES
    ('SET-01', 'WC-N1', 'P001', 'P002', 0.50);

INSERT INTO `routings` (`routing_id`, `item_id`, `routing_version`, `plant_id`, `effective_from`, `effective_to`, `status`) VALUES
    ('RT-01', 'P001', 'V2', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED'),
    ('RT-02', 'P001', 'V1', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED'),
    ('RT-03', 'P002', 'V1', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED'),
    ('RT-04', 'P003', 'V1', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED'),
    ('RT-05', 'P004', 'V1', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED'),
    ('RT-06', 'M001', 'V1', 'P-N', '2026-01-01', '2027-01-01', 'APPROVED');

INSERT INTO `routing_operations` (`routing_operation_id`, `routing_id`, `wc_id`, `operation_sequence`, `operation_name`, `standard_hours`) VALUES
    ('RO-1-1', 'RT-01', 'WC-N1', 1, '工序模板 1-1', 1),
    ('RO-1-2', 'RT-01', 'WC-N2', 2, '工序模板 1-2', 2),
    ('RO-1-3', 'RT-01', 'WC-N3', 3, '工序模板 1-3', 3),
    ('RO-2-1', 'RT-02', 'WC-N1', 1, '工序模板 2-1', 1),
    ('RO-2-2', 'RT-02', 'WC-N2', 2, '工序模板 2-2', 2),
    ('RO-2-3', 'RT-02', 'WC-N3', 3, '工序模板 2-3', 3),
    ('RO-3-1', 'RT-03', 'WC-N1', 1, '工序模板 3-1', 1),
    ('RO-3-2', 'RT-03', 'WC-N2', 2, '工序模板 3-2', 2),
    ('RO-3-3', 'RT-03', 'WC-N3', 3, '工序模板 3-3', 3),
    ('RO-4-1', 'RT-04', 'WC-N1', 1, '工序模板 4-1', 1),
    ('RO-4-2', 'RT-04', 'WC-N2', 2, '工序模板 4-2', 2),
    ('RO-4-3', 'RT-04', 'WC-N3', 3, '工序模板 4-3', 3),
    ('RO-5-1', 'RT-05', 'WC-N1', 1, '工序模板 5-1', 1),
    ('RO-5-2', 'RT-05', 'WC-N2', 2, '工序模板 5-2', 2),
    ('RO-5-3', 'RT-05', 'WC-N3', 3, '工序模板 5-3', 3),
    ('RO-6-1', 'RT-06', 'WC-N1', 1, '工序模板 6-1', 1),
    ('RO-6-2', 'RT-06', 'WC-N2', 2, '工序模板 6-2', 2),
    ('RO-6-3', 'RT-06', 'WC-N3', 3, '工序模板 6-3', 3);

INSERT INTO `routing_alternatives` (`routing_alternative_id`, `routing_id`, `alternative_routing_id`, `status`) VALUES
    ('RA-01', 'RT-01', 'RT-02', 'APPROVED');

INSERT INTO `routing_operation_dependencies` (`dependency_id`, `routing_id`, `predecessor_id`, `successor_id`) VALUES
    ('RD-1-2', 'RT-01', 'RO-1-1', 'RO-1-2'),
    ('RD-1-3', 'RT-01', 'RO-1-2', 'RO-1-3'),
    ('RD-2-2', 'RT-02', 'RO-2-1', 'RO-2-2'),
    ('RD-2-3', 'RT-02', 'RO-2-2', 'RO-2-3'),
    ('RD-3-2', 'RT-03', 'RO-3-1', 'RO-3-2'),
    ('RD-3-3', 'RT-03', 'RO-3-2', 'RO-3-3'),
    ('RD-4-2', 'RT-04', 'RO-4-1', 'RO-4-2'),
    ('RD-4-3', 'RT-04', 'RO-4-2', 'RO-4-3'),
    ('RD-5-2', 'RT-05', 'RO-5-1', 'RO-5-2'),
    ('RD-5-3', 'RT-05', 'RO-5-2', 'RO-5-3'),
    ('RD-6-2', 'RT-06', 'RO-6-1', 'RO-6-2'),
    ('RD-6-3', 'RT-06', 'RO-6-2', 'RO-6-3');

INSERT INTO `production_orders` (`prod_order_id`, `order_id`, `item_id`, `quantity`, `unit`, `plant_id`, `bom_id`, `routing_id`, `planned_start`, `planned_end`, `status`) VALUES
    ('WO-01', 'SO-001', 'P001', 60, 'EA', 'P-N', 'BH-01', 'RT-01', '2026-06-10 08:00:00', '2026-06-10 16:00:00', 'RELEASED'),
    ('WO-02', 'SO-002', 'P001', 20, 'EA', 'P-N', 'BH-01', 'RT-01', '2026-06-11 08:00:00', '2026-06-11 16:00:00', 'RELEASED'),
    ('WO-03', 'SO-003', 'P001', 20, 'EA', 'P-N', 'BH-01', 'RT-01', '2026-06-12 08:00:00', '2026-06-12 16:00:00', 'RELEASED'),
    ('WO-04', 'SO-004', 'P001', 20, 'EA', 'P-N', 'BH-01', 'RT-01', '2026-06-13 08:00:00', '2026-06-13 16:00:00', 'RELEASED'),
    ('WO-05', 'SO-005', 'P001', 20, 'EA', 'P-N', 'BH-01', 'RT-01', '2026-06-14 08:00:00', '2026-06-14 16:00:00', 'RELEASED'),
    ('WO-06', 'SO-006', 'P001', 20, 'EA', 'P-N', 'BH-01', 'RT-01', '2026-06-15 08:00:00', '2026-06-15 16:00:00', 'RELEASED'),
    ('WO-07', 'SO-007', 'P001', 20, 'EA', 'P-N', 'BH-01', 'RT-01', '2026-06-16 08:00:00', '2026-06-16 16:00:00', 'RELEASED'),
    ('WO-08', 'SO-008', 'P001', 20, 'EA', 'P-N', 'BH-01', 'RT-01', '2026-06-17 08:00:00', '2026-06-17 16:00:00', 'RELEASED'),
    ('WO-09', 'SO-010', 'P001', 20, 'EA', 'P-N', 'BH-01', 'RT-01', '2026-06-18 08:00:00', '2026-06-18 16:00:00', 'RELEASED');

INSERT INTO `operations` (`operation_id`, `prod_order_id`, `routing_operation_id`, `wc_id`, `planned_hours`, `actual_hours`, `status`) VALUES
    ('OP-01', 'WO-01', 'RO-1-1', 'WC-N1', 1, NULL, 'SCHEDULED'),
    ('OP-02', 'WO-01', 'RO-1-2', 'WC-N2', 2, NULL, 'SCHEDULED'),
    ('OP-02-1', 'WO-02', 'RO-1-1', 'WC-N1', 1, NULL, 'SCHEDULED'),
    ('OP-02-2', 'WO-02', 'RO-1-2', 'WC-N2', 2, NULL, 'SCHEDULED'),
    ('OP-03-1', 'WO-03', 'RO-1-1', 'WC-N1', 1, NULL, 'SCHEDULED'),
    ('OP-03-2', 'WO-03', 'RO-1-2', 'WC-N2', 2, NULL, 'SCHEDULED'),
    ('OP-04-1', 'WO-04', 'RO-1-1', 'WC-N1', 1, NULL, 'SCHEDULED'),
    ('OP-04-2', 'WO-04', 'RO-1-2', 'WC-N2', 2, NULL, 'SCHEDULED'),
    ('OP-05-1', 'WO-05', 'RO-1-1', 'WC-N1', 1, NULL, 'SCHEDULED'),
    ('OP-05-2', 'WO-05', 'RO-1-2', 'WC-N2', 2, NULL, 'SCHEDULED'),
    ('OP-06-1', 'WO-06', 'RO-1-1', 'WC-N1', 1, NULL, 'SCHEDULED'),
    ('OP-06-2', 'WO-06', 'RO-1-2', 'WC-N2', 2, NULL, 'SCHEDULED'),
    ('OP-07-1', 'WO-07', 'RO-1-1', 'WC-N1', 1, NULL, 'SCHEDULED'),
    ('OP-07-2', 'WO-07', 'RO-1-2', 'WC-N2', 2, NULL, 'SCHEDULED'),
    ('OP-08-1', 'WO-08', 'RO-1-1', 'WC-N1', 1, NULL, 'SCHEDULED'),
    ('OP-08-2', 'WO-08', 'RO-1-2', 'WC-N2', 2, NULL, 'SCHEDULED'),
    ('OP-09-1', 'WO-09', 'RO-1-1', 'WC-N1', 1, NULL, 'SCHEDULED'),
    ('OP-09-2', 'WO-09', 'RO-1-2', 'WC-N2', 2, NULL, 'SCHEDULED');

INSERT INTO `operation_dependencies` (`dependency_id`, `prod_order_id`, `predecessor_id`, `successor_id`) VALUES
    ('OD-01', 'WO-01', 'OP-01', 'OP-02'),
    ('OD-02', 'WO-02', 'OP-02-1', 'OP-02-2'),
    ('OD-03', 'WO-03', 'OP-03-1', 'OP-03-2'),
    ('OD-04', 'WO-04', 'OP-04-1', 'OP-04-2'),
    ('OD-05', 'WO-05', 'OP-05-1', 'OP-05-2'),
    ('OD-06', 'WO-06', 'OP-06-1', 'OP-06-2'),
    ('OD-07', 'WO-07', 'OP-07-1', 'OP-07-2'),
    ('OD-08', 'WO-08', 'OP-08-1', 'OP-08-2'),
    ('OD-09', 'WO-09', 'OP-09-1', 'OP-09-2');

INSERT INTO `metric_results` (`result_id`, `metric_revision`, `plant_id`, `customer_grade`, `period_start`, `period_end`, `value`, `unit`, `eligible_count`, `qualified_count`, `observed_at`, `observation_batch`, `time_role`, `grain`, `contributor_scope`) VALUES
    ('OTD-JUNE-N', 'otd-be11-v1-candidate', 'P-N', 'STRATEGIC', '2026-06-01', '2026-07-01', 75.00, 'PERCENT', 4, 3, '2026-07-02 00:00:00', 't04-otd-20260702-v1', 'COMMITTED_DATE', 'PLANT_CUSTOMER_GRADE_PERIOD', 'P-N/STRATEGIC/2026-06');

COMMIT;
