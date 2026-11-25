-- G-MYSQL-LOAD review draft. Apply only after checking the approved local instance and database.
-- Each column retains its source name, type, nullability, default, collation and comment.
CREATE DATABASE `cognitive_platform_data` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE TABLE `cognitive_platform_data`.`inventory` (
  `inventory_id` varchar(50) NOT NULL COMMENT '库存记录编号；库存快照或库位记录的标识；候选业务键',
  `item_id` varchar(50) NOT NULL COMMENT '库存物料号；成品或组件物料编码；普通字段',
  `plant_id` varchar(50) NOT NULL COMMENT '工厂编号；库存所在工厂；普通字段',
  `storage_location` varchar(50) NOT NULL COMMENT '库位代码；仓储位置或区域；普通字段',
  `on_hand_qty` decimal(18,4) NOT NULL COMMENT '现有库存数量；当前实际在库数量；普通字段',
  `in_transit_qty` decimal(18,4) NOT NULL COMMENT '在途数量；已发货但尚未入库的数量；普通字段',
  `reserved_qty` decimal(18,4) NOT NULL COMMENT '已预留数量；已经为其他需求锁定的数量；普通字段',
  `available_qty` decimal(18,4) NOT NULL COMMENT '可用数量；可供承诺计算使用的可用库存数量；普通字段',
  `reorder_point` decimal(18,4) NOT NULL COMMENT '再订货点；达到该阈值需考虑补货；普通字段',
  `last_updated` datetime NOT NULL COMMENT '库存更新时间；库存快照的刷新时间；普通字段',
  `data_source` varchar(30) NOT NULL COMMENT '库存数据来源标识；SAP_LIVE、SAP_SNAPSHOT或MES_ADJUSTED等来源代码；普通字段',
  PRIMARY KEY (`inventory_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='库存余额快照；业务含义：保存成品或组件在工厂库位的现货、在途、预留、可用数量和快照来源。；业务域：供应域；责任部门：待确认';

CREATE TABLE `cognitive_platform_data`.`inventory_inbound` (
  `inbound_id` varchar(50) NOT NULL COMMENT '入库在途编号；预计入库单据的标识；候选业务键',
  `item_id` varchar(50) NOT NULL COMMENT '在途物料号；预计入库的物料编码；普通字段',
  `source_type` varchar(20) NOT NULL COMMENT '来源单据类型；如PO等预计入库来源类别；普通字段',
  `source_id` varchar(50) NOT NULL COMMENT '来源单据编号；对应采购单或其他来源业务编号；普通字段',
  `expected_arrival_date` date NOT NULL COMMENT '预计到货日期；该批物料的预计到达日期；普通字段',
  `quantity` decimal(18,4) NOT NULL COMMENT '预计到货数量；预计入库数量；普通字段',
  `status` varchar(30) NOT NULL COMMENT '在途状态；计划中、延迟等在途处理状态；普通字段',
  PRIMARY KEY (`inbound_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='在途入库明细；业务含义：记录物料预计到货数量、来源单据、日期和状态，支持未来库存可用性判断。；业务域：供应域；责任部门：待确认';

CREATE TABLE `cognitive_platform_data`.`purchase_orders` (
  `po_id` varchar(50) NOT NULL COMMENT '采购订单号；用于在途入库示例的采购订单标识；候选业务键',
  `supplier_id` varchar(50) DEFAULT NULL COMMENT '供应商编号；采购订单对应供应商，原始Seed缺失；普通字段',
  `item_id` varchar(50) DEFAULT NULL COMMENT '采购物料号；采购订单预定采购的组件；普通字段',
  `ordered_quantity` decimal(18,4) DEFAULT NULL COMMENT '采购数量；采购订单数量；普通字段',
  `expected_arrival_date` date DEFAULT NULL COMMENT '预计收货日期；该采购订单预计送达日期；普通字段',
  `status` varchar(30) DEFAULT NULL COMMENT '采购订单状态；该采购订单的计划或延误状态；普通字段',
  PRIMARY KEY (`po_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='采购订单辅助记录；业务含义：保存用于在途入库演示的采购订单编号、物料、预计到货、数量与状态；供应商来源在样例中为空。；业务域：供应域；责任部门：待确认';

CREATE TABLE `cognitive_platform_data`.`work_center_calendar` (
  `calendar_id` varchar(50) NOT NULL COMMENT '日历记录编号；工作中心日历记录标识；候选业务键',
  `wc_id` varchar(50) NOT NULL COMMENT '工作中心编号；该日历所属工作中心；普通字段',
  `work_date` date NOT NULL COMMENT '工作日期；产能日历对应日期；普通字段',
  `available_hours` decimal(10,2) NOT NULL COMMENT '可用工时；该日期正常可用工时；普通字段',
  `maintenance_hours` decimal(10,2) NOT NULL COMMENT '维护占用工时；该日期维护占用的工时；普通字段',
  `overtime_hours` decimal(10,2) NOT NULL COMMENT '加班可用工时；该日期可增加的加班工时；普通字段',
  PRIMARY KEY (`calendar_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='工作中心可用日历；业务含义：逐工作中心与日期保存可用工时、维护占用和加班工时，供产能计算使用。；业务域：生产域；责任部门：待确认';

CREATE TABLE `cognitive_platform_data`.`work_center_shifts` (
  `shift_id` varchar(50) NOT NULL COMMENT '班次记录编号；工作中心班次配置记录标识；候选业务键',
  `wc_id` varchar(50) NOT NULL COMMENT '工作中心编号；该班次适用的工作中心；普通字段',
  `shift_name` varchar(50) DEFAULT NULL COMMENT '班次名称；早班、中班或夜班等名称；普通字段',
  `start_time` time DEFAULT NULL COMMENT '班次开始时间；单个班次的开始时刻；普通字段',
  `end_time` time DEFAULT NULL COMMENT '班次结束时间；单个班次的结束时刻；普通字段',
  `available_days` json DEFAULT NULL COMMENT '适用工作日；班次生效的星期或工作日JSON配置；普通字段',
  PRIMARY KEY (`shift_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='工作中心班次配置；业务含义：保存工作中心的班次名称、时间区间和适用工作日。；业务域：生产域；责任部门：待确认';

CREATE TABLE `cognitive_platform_data`.`work_center_maintenance_schedule` (
  `maintenance_id` varchar(50) NOT NULL COMMENT '维护计划编号；工作中心维护计划标识；候选业务键',
  `wc_id` varchar(50) NOT NULL COMMENT '工作中心编号；被维护的工作中心；普通字段',
  `maintenance_type` varchar(50) DEFAULT NULL COMMENT '维护类型；预防性或其他维护活动类别；普通字段',
  `start_datetime` datetime DEFAULT NULL COMMENT '维护开始时间；维护窗口的开始时间；普通字段',
  `end_datetime` datetime DEFAULT NULL COMMENT '维护结束时间；维护窗口的结束时间；普通字段',
  `status` varchar(30) DEFAULT NULL COMMENT '维护状态；计划中或已完成等维护状态；普通字段',
  `description` varchar(500) DEFAULT NULL COMMENT '维护说明；此次维护活动的描述文本；普通字段',
  PRIMARY KEY (`maintenance_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='工作中心维护计划；业务含义：维护工作中心的计划维护窗口、状态和维护类型。；业务域：生产域；责任部门：待确认';

CREATE TABLE `cognitive_platform_data`.`atp_commitments` (
  `commitment_id` varchar(50) NOT NULL COMMENT '承诺记录编号；独立ATP交期承诺记录的标识；候选业务键',
  `order_id` varchar(50) NOT NULL COMMENT '关联销售订单号；此交期承诺对应的客户订单；普通字段',
  `commitment_version` int NOT NULL COMMENT '承诺版本；同一订单的交期承诺版本序号；普通字段',
  `committed_date` date NOT NULL COMMENT '承诺交期；该版本承诺的交付日期；普通字段',
  `commitment_type` varchar(30) NOT NULL COMMENT '承诺方案类型；标准、加班、优先级调整、分批或替代工艺方案；普通字段',
  `confidence_score` decimal(8,4) NOT NULL COMMENT '承诺置信评分；交期方案的信心分值，文档以0至100描述；普通字段',
  `risk_level` varchar(20) NOT NULL COMMENT '承诺风险等级；该交期承诺的高、中、低风险评级；普通字段',
  `reason_chain_json` json NOT NULL COMMENT '推理解释链；说明承诺原因的JSON数组或结构；普通字段；数据分类候选：内部业务候选：决策解释',
  `cost_impact` decimal(18,4) NOT NULL COMMENT '方案成本增量；相对标准方案的附加成本；普通字段；数据分类候选：敏感业务候选：方案成本',
  `capacity_snapshot` json DEFAULT NULL COMMENT '产能快照；承诺当时用于计算的产能状态JSON；普通字段；数据分类候选：内部业务候选：产能数据',
  `inventory_snapshot` json DEFAULT NULL COMMENT '库存快照；承诺当时用于计算的库存状态JSON；普通字段；数据分类候选：内部业务候选：库存数据',
  `competing_orders` json DEFAULT NULL COMMENT '竞争订单快照；争用同类资源的订单JSON列表；普通字段',
  `created_by` varchar(30) NOT NULL COMMENT '承诺创建主体；AI自动、人工确认或人工覆盖的来源代码；普通字段',
  `created_at` datetime NOT NULL COMMENT '承诺创建时间；本次承诺形成的时间；普通字段',
  `actual_delivery_date` date DEFAULT NULL COMMENT '实际交货日期；该订单最终实际交付日期；普通字段',
  `deviation_days` int DEFAULT NULL COMMENT '履约偏差天数；实际交货日期减承诺日期，正数为延期；普通字段',
  PRIMARY KEY (`commitment_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='ATP交期承诺记录；业务含义：记录客户订单历次交期承诺、风险与置信度、原因链、成本影响、数据快照及履约反馈。；业务域：计划域；责任部门：待确认';

