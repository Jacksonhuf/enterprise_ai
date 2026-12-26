-- Candidate for a separately approved, empty target. Stop on any error.
SET NAMES utf8mb4;
USE `cognitive_platform_data`;

CREATE TABLE `finished_items` (
    `item_id` VARCHAR(50) NOT NULL COMMENT '统一物料号',
    `item_description` VARCHAR(200) NOT NULL COMMENT '成品名称',
    `item_category` VARCHAR(30) NOT NULL COMMENT '成品分类',
    `safety_stock` DECIMAL(18,4) NOT NULL COMMENT '安全库存数量',
    `min_order_quantity` DECIMAL(18,4) NOT NULL COMMENT '最小订单量',
    PRIMARY KEY (`item_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='成品角色专用属性';

CREATE TABLE `component_items` (
    `item_id` VARCHAR(50) NOT NULL COMMENT '统一物料号',
    `item_description` VARCHAR(200) NOT NULL COMMENT '组件名称',
    `unit` VARCHAR(30) NOT NULL COMMENT '组件计量单位',
    `safety_stock` DECIMAL(18,4) NULL COMMENT '安全库存数量',
    PRIMARY KEY (`item_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='组件角色专用属性';

CREATE TABLE `customer_orders` (
    `order_id` VARCHAR(50) NOT NULL COMMENT '销售订单编号',
    `customer_id` VARCHAR(50) NOT NULL COMMENT '客户编号',
    `item_id` VARCHAR(50) NOT NULL COMMENT '订购物料',
    `quantity` DECIMAL(18,4) NOT NULL COMMENT '订单数量',
    `unit` VARCHAR(30) NOT NULL COMMENT '订单单位',
    `requested_date` DATE NOT NULL COMMENT '订单需求日',
    `committed_date` DATE NOT NULL COMMENT '订单登记承诺日，有效实际承诺使用 ATP',
    `status` VARCHAR(30) NOT NULL COMMENT '订单状态',
    `created_at` DATETIME NOT NULL COMMENT '建单时间 UTC',
    `plant_id` VARCHAR(50) NOT NULL COMMENT '订单工厂',
    `customer_grade` VARCHAR(30) NOT NULL COMMENT '由源客户生成的最小客户统计维度',
    `order_priority` INT NULL COMMENT '订单优先序',
    `order_type` VARCHAR(30) NULL COMMENT '订单类型',
    PRIMARY KEY (`order_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='客户销售订单';

CREATE TABLE `atp_commitments` (
    `commitment_id` VARCHAR(50) NOT NULL COMMENT '承诺记录编号',
    `order_id` VARCHAR(50) NOT NULL COMMENT '销售订单编号',
    `commitment_version` INT NOT NULL COMMENT '同订单承诺版本号',
    `committed_date` DATE NOT NULL COMMENT '该版本承诺日',
    `actual_delivery_date` DATE NULL COMMENT '该版本对应实际交付日',
    `committed_qty` DECIMAL(18,4) NOT NULL COMMENT '该版本承诺数量',
    `quantity_unit` VARCHAR(30) NOT NULL COMMENT '承诺数量单位',
    `created_at` DATETIME NOT NULL COMMENT '生成时间 UTC',
    PRIMARY KEY (`commitment_id`),
    FOREIGN KEY (`order_id`) REFERENCES `customer_orders` (`order_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='订单有效承诺及实际交付';

CREATE TABLE `inventory` (
    `inventory_id` VARCHAR(50) NOT NULL COMMENT '库存记录号',
    `item_id` VARCHAR(50) NOT NULL COMMENT '统一物料号',
    `plant_id` VARCHAR(50) NOT NULL COMMENT '工厂编号',
    `storage_location` VARCHAR(50) NOT NULL COMMENT '库位编号',
    `on_hand_qty` DECIMAL(18,4) NOT NULL COMMENT '现有库存',
    `in_transit_qty` DECIMAL(18,4) NOT NULL COMMENT '该库位汇总快照在途，用于对账',
    `reserved_qty` DECIMAL(18,4) NOT NULL COMMENT '已预留数量',
    `available_qty` DECIMAL(18,4) NOT NULL COMMENT '现货减占用后可用余额，最低零，未覆盖占用另列',
    `reorder_point` DECIMAL(18,4) NOT NULL COMMENT '补货阈值',
    `last_updated` DATETIME NOT NULL COMMENT '快照观察时间 UTC',
    `data_source` VARCHAR(30) NOT NULL COMMENT '来源系统标识',
    `unit` VARCHAR(30) NOT NULL COMMENT '库存数量单位',
    `reservation_scope` VARCHAR(30) NOT NULL COMMENT '预留包含的需求范围',
    `reported_available` DECIMAL(18,4) NULL COMMENT '原系统报告可用量',
    `uncovered_reserved_qty` DECIMAL(18,4) NULL COMMENT '超出现货的占用数量',
    PRIMARY KEY (`inventory_id`),
    UNIQUE (`item_id`, `plant_id`, `storage_location`, `last_updated`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='物料库存余额快照';

CREATE TABLE `purchase_orders` (
    `po_id` VARCHAR(50) NOT NULL COMMENT '采购订单行编号',
    `supplier_id` VARCHAR(50) NOT NULL COMMENT '供应商编号',
    `item_id` VARCHAR(50) NOT NULL COMMENT '采购物料',
    `ordered_quantity` DECIMAL(18,4) NOT NULL COMMENT '订单数量',
    `expected_arrival_date` DATE NOT NULL COMMENT '预计到达日',
    `status` VARCHAR(30) NOT NULL COMMENT '采购状态',
    `plant_id` VARCHAR(50) NOT NULL COMMENT '目的工厂',
    `storage_location` VARCHAR(50) NOT NULL COMMENT '目的库位',
    `unit` VARCHAR(30) NOT NULL COMMENT '采购数量单位',
    `received_quantity` DECIMAL(18,4) NOT NULL COMMENT '截至观察点已到货量',
    `observed_at` DATETIME NOT NULL COMMENT '采购观察时间 UTC',
    PRIMARY KEY (`po_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='采购订单首期单行';

CREATE TABLE `inventory_inbound` (
    `inbound_id` VARCHAR(50) NOT NULL COMMENT '在途明细主键',
    `item_id` VARCHAR(50) NOT NULL COMMENT '统一物料号',
    `source_type` VARCHAR(30) NOT NULL COMMENT '来源单据类型',
    `source_id` VARCHAR(50) NOT NULL COMMENT '对应采购行',
    `expected_arrival_date` DATE NOT NULL COMMENT '当前预计到货日期',
    `quantity` DECIMAL(18,4) NOT NULL COMMENT '观察点未到货数量',
    `status` VARCHAR(30) NOT NULL COMMENT '在途状态',
    `plant_id` VARCHAR(50) NOT NULL COMMENT '目的工厂',
    `storage_location` VARCHAR(50) NOT NULL COMMENT '目的库位',
    `unit` VARCHAR(30) NOT NULL COMMENT '余额单位',
    `observed_at` DATETIME NOT NULL COMMENT '在途观察点 UTC',
    PRIMARY KEY (`inbound_id`),
    FOREIGN KEY (`source_id`) REFERENCES `purchase_orders` (`po_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='独立在途余额';

CREATE TABLE `work_center_calendar` (
    `calendar_id` VARCHAR(50) NOT NULL COMMENT '资源日历键',
    `wc_id` VARCHAR(50) NOT NULL COMMENT '工作中心编号',
    `work_date` DATE NOT NULL COMMENT '容量业务日期',
    `available_hours` DECIMAL(10,2) NOT NULL COMMENT '当天基础工时',
    `maintenance_hours` DECIMAL(10,2) NOT NULL COMMENT '经校验维护占用工时',
    `overtime_hours` DECIMAL(10,2) NOT NULL COMMENT '审核的加班额度',
    PRIMARY KEY (`calendar_id`),
    UNIQUE (`wc_id`, `work_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='工作中心日期容量';

CREATE TABLE `work_center_shifts` (
    `shift_id` VARCHAR(50) NOT NULL COMMENT '班次编号',
    `wc_id` VARCHAR(50) NOT NULL COMMENT '工作中心编号',
    `shift_name` VARCHAR(30) NOT NULL COMMENT '班次名称',
    `start_time` TIME NOT NULL COMMENT '起始时刻',
    `end_time` TIME NOT NULL COMMENT '结束时刻',
    `available_days` JSON NOT NULL COMMENT 'ISO 工作日序号',
    PRIMARY KEY (`shift_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='工作中心班次';

CREATE TABLE `work_center_maintenance_schedule` (
    `maintenance_id` VARCHAR(50) NOT NULL COMMENT '维护记录编号',
    `wc_id` VARCHAR(50) NOT NULL COMMENT '工作中心编号',
    `maintenance_type` VARCHAR(30) NOT NULL COMMENT '维护类别',
    `start_datetime` DATETIME NOT NULL COMMENT '维护开始 UTC',
    `end_datetime` DATETIME NOT NULL COMMENT '维护结束 UTC',
    `status` VARCHAR(30) NOT NULL COMMENT '维护状态',
    `description` VARCHAR(200) NOT NULL COMMENT '维护描述',
    PRIMARY KEY (`maintenance_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='工作中心维护窗口';

CREATE TABLE `production_orders` (
    `prod_order_id` VARCHAR(50) NOT NULL COMMENT '工单号',
    `order_id` VARCHAR(50) NOT NULL COMMENT '关联客户订单',
    `item_id` VARCHAR(50) NOT NULL COMMENT '生产物料',
    `quantity` DECIMAL(18,4) NOT NULL COMMENT '工单数量',
    `unit` VARCHAR(30) NOT NULL COMMENT '工单数量单位',
    `plant_id` VARCHAR(50) NOT NULL COMMENT '工厂编号',
    `bom_id` VARCHAR(50) NOT NULL COMMENT '采用 BOM 头版本',
    `routing_id` VARCHAR(50) NOT NULL COMMENT '采用路线版本',
    `planned_start` DATETIME NOT NULL COMMENT '计划开工 UTC',
    `planned_end` DATETIME NOT NULL COMMENT '计划完工 UTC',
    `status` VARCHAR(30) NOT NULL COMMENT '工单状态',
    PRIMARY KEY (`prod_order_id`),
    FOREIGN KEY (`order_id`) REFERENCES `customer_orders` (`order_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='带 BOM 和工艺版本快照的生产工单';

CREATE TABLE `operations` (
    `operation_id` VARCHAR(50) NOT NULL COMMENT '工单工序号',
    `prod_order_id` VARCHAR(50) NOT NULL COMMENT '工单编号',
    `routing_operation_id` VARCHAR(50) NOT NULL COMMENT '实际采用工序模板',
    `wc_id` VARCHAR(50) NOT NULL COMMENT '实际工作中心',
    `planned_hours` DECIMAL(10,2) NOT NULL COMMENT '工时计划',
    `actual_hours` DECIMAL(10,2) NULL COMMENT '实际有效工时',
    `status` VARCHAR(30) NULL COMMENT '工序状态',
    PRIMARY KEY (`operation_id`),
    FOREIGN KEY (`prod_order_id`) REFERENCES `production_orders` (`prod_order_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='实际工单工序';

CREATE TABLE `operation_dependencies` (
    `dependency_id` VARCHAR(50) NOT NULL COMMENT '实际工序依赖键',
    `prod_order_id` VARCHAR(50) NOT NULL COMMENT '工单编号',
    `predecessor_id` VARCHAR(50) NOT NULL COMMENT '前置实际工序',
    `successor_id` VARCHAR(50) NOT NULL COMMENT '后续实际工序',
    PRIMARY KEY (`dependency_id`),
    FOREIGN KEY (`prod_order_id`) REFERENCES `production_orders` (`prod_order_id`),
    FOREIGN KEY (`predecessor_id`) REFERENCES `operations` (`operation_id`),
    FOREIGN KEY (`successor_id`) REFERENCES `operations` (`operation_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='实际工序依赖';

CREATE TABLE `metric_results` (
    `result_id` VARCHAR(50) NOT NULL COMMENT '结果样板键',
    `metric_revision` VARCHAR(30) NOT NULL COMMENT '候选指标口径版本',
    `plant_id` VARCHAR(50) NOT NULL COMMENT '固定工厂范围',
    `customer_grade` VARCHAR(30) NOT NULL COMMENT '客户等级',
    `period_start` DATE NOT NULL COMMENT '承诺日范围起始含',
    `period_end` DATE NOT NULL COMMENT '承诺日范围结束不含',
    `value` DECIMAL(18,4) NOT NULL COMMENT '比例结果',
    `unit` VARCHAR(30) NOT NULL COMMENT '指标单位',
    `eligible_count` INT NOT NULL COMMENT '有效已交付订单数',
    `qualified_count` INT NOT NULL COMMENT '准时有效订单数',
    `observed_at` DATETIME NOT NULL COMMENT '来源观察点 UTC',
    `observation_batch` VARCHAR(50) NOT NULL COMMENT '同源批次',
    `time_role` VARCHAR(30) NOT NULL COMMENT '日期角色',
    `grain` VARCHAR(30) NOT NULL COMMENT '结果粒度',
    `contributor_scope` VARCHAR(200) NOT NULL COMMENT '来源切片标识，真实授权和审计另核验',
    PRIMARY KEY (`result_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='OTD 固定切片的结果直读样板';

CREATE TABLE `wo_bom_freeze` (
    `freeze_id` VARCHAR(50) NOT NULL COMMENT '冻结记录键',
    `prod_order_id` VARCHAR(50) NOT NULL COMMENT '工单号',
    `freeze_batch` VARCHAR(50) NOT NULL COMMENT '冻结批次',
    `line_path` VARCHAR(200) NOT NULL COMMENT '从根到当前自制件的行键路径',
    `bom_id` VARCHAR(50) NOT NULL COMMENT '冻结版本头',
    `item_id` VARCHAR(50) NOT NULL COMMENT '当前父项',
    `plant_id` VARCHAR(50) NOT NULL COMMENT '适用厂',
    `need_date` DATE NOT NULL COMMENT '独立需求日',
    `frozen_at` DATETIME NOT NULL COMMENT '冻结时间UTC',
    `origin` VARCHAR(30) NOT NULL COMMENT '依据来源',
    PRIMARY KEY (`freeze_id`),
    UNIQUE (`prod_order_id`, `freeze_batch`, `line_path`),
    FOREIGN KEY (`prod_order_id`) REFERENCES `production_orders` (`prod_order_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='工单按路径冻结的版本证据';

CREATE TABLE `purchase_eta_history` (
    `observation_id` VARCHAR(50) NOT NULL COMMENT '观察键',
    `po_id` VARCHAR(50) NOT NULL COMMENT '采购行',
    `observed_at` DATETIME NOT NULL COMMENT '观察时刻UTC',
    `observation_batch` VARCHAR(50) NOT NULL COMMENT '观察批次',
    `supplier_id` VARCHAR(50) NOT NULL COMMENT '当期供应商',
    `item_id` VARCHAR(50) NOT NULL COMMENT '物料',
    `plant_id` VARCHAR(50) NOT NULL COMMENT '工厂',
    `storage_location` VARCHAR(50) NOT NULL COMMENT '库位',
    `unit` VARCHAR(30) NOT NULL COMMENT '单位',
    `expected_arrival_date` DATE NOT NULL COMMENT '当次预计到货日',
    `origin` VARCHAR(30) NOT NULL COMMENT '依据来源',
    PRIMARY KEY (`observation_id`),
    UNIQUE (`po_id`, `observed_at`),
    FOREIGN KEY (`po_id`) REFERENCES `purchase_orders` (`po_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin COMMENT='采购行预计到货时间观察历史';
