# BE-04 Neo4j 实例图设计与 TTL 映射审查报告

2026-11-20（北京时间）。**G-GRAPH-MAP 已获用户批准。** 范围为用户指定的 14 张 MySQL 源表及独立离线图准备。G-NEO4J-WRITE 和历史 Demo 清理获明确授权后已完成真实加载、校验及复跑，证据见 [验收报告](BE-04_execution_report_20261120.md)。

B1 正式 TTL 模型包是企业业务语义的权威。本次 Neo4j 投影严格以这 14 张表为数据范围，只选择有关系分析价值的业务实例及其必要来源结构。TTL 对象、属性和关系超出本批数据范围，属于投影边界。仅对 14 张源表内有实际转换需求、但缺乏声明对应或端点语义不同的数据记录映射缺口。

## 1. 语义模型依据和发布证据

- 仓库中唯一位于 `backend/resources/ontology/` 的 B1 供应链模型成员为 [B1_supply_chain_ontology_v1.1.ttl](../../../backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl)。它由 Git 跟踪，来源提交为 `5d47cdc`。本次工作区原始字节 SHA-256 为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`。
- 本体 IRI 为 `urn:enterprise-cognitive-platform:supply-chain#SupplyChainOntology`，`owl:versionInfo` 为 `1.1.0`，没有独立 `owl:versionIRI`。下文 `sc:` 展开为 `urn:enterprise-cognitive-platform:supply-chain#`。
- BE-03 执行说明书 §4.1 将此文件列为未审核输入。BE-03 隔离测试记录证明该文件作为样本进行过导入，A6 正式发布和有效版本没有可核验证据。用户已批准该 Git 版本及确切摘要作为本次 **BE-04 离线图实例设计的版本锚点**。
- RDFLib 7.6.0 对本地原始文件解析出 **1,315 个 RDF 三元组、28 个 OWL Class、54 个对象属性、132 个数据属性**。11 个明确标记的核心类为 Customer、CustomerOrder、FinishedItem、WorkCenter、ProductionOrder、Operation、Inventory、BOMLevel、Supplier、Routing、ATPCommitment。其余包括抽象类、值对象及工序依赖辅助记录。模板工序是 `sc:OperationTemplate`。
- 实际公理含命名类子类关系、属性 `rdfs:domain` / `rdfs:range`、156 个功能属性和 5 项 `owl:inverseOf` 声明。未发现实例声明、`owl:hasKey`、`owl:Restriction`、SHACL、导入或传递性声明。功能属性约束每个主体至多一个值，唯一身份和必填规则根据源键、空值策略和离线校验落实。注释中的枚举、值域、百分比和业务单位保留原文含义，未自动升格为校验规则。

## 2. 节点与 14 表逐项转换规则

所有业务与技术节点另加工程标记 `:BE04Entity`。语义类以 `class_iri` 保留完整 IRI。每行中同名图属性对应同名 TTL 局部名，显式箭头表示重命名。技术字段与关系仅属于该脚本的持久化设计。源列、注释、类型及业务键的现场证据见 [S0 只读核验](BE-04_s0_read_only_20261120.md)。

| 源表 · 键 · 行数 | 节点或边及 TTL 对应 | 源字段、归并与缺口 |
|---|---|---|
| `customers` · `customer_id` · 4 | `:Customer` → `sc:Customer` | 投影 `customer_id, customer_name, priority_level, delivery_reliability`。`credit_limit, account_manager, complaint_sensitivity, penalty_threshold_days, penalty_rate, max_penalty_cap, force_majeure_clause` 有已声明语义，本批按最小范围排除授信、人员、合同及客户评价字段，保留在源库。客户订单未列入图输入。 |
| `suppliers` · `supplier_id` · 5 | `:Supplier` → `sc:Supplier`，每行附 `:LeadTimeDef`、`:DeliveryKPI` | 主节点投影 `supplier_id, supplier_name, supplier_tier, moq, capacity_limit, geo_risk_level, single_source_flag`。提前期 `standard_lt_days→standard_lt, rush_lt_days→rush_lt, lt_variability`。绩效 `on_time_rate, quality_pass_rate, average_delay_days`。用语义边连接各值对象。 |
| `finished_items` · `item_id` · 4 | `:FinishedItem` → `sc:FinishedItem` | 直投 `item_id, item_description, item_category, safety_stock, min_order_quantity, lot_size_rule, shelf_life_days, abc_classification`。 |
| `component_items` · `item_id` · 6 | `:BE04Component`，开放外部对象，无 `class_iri` | 技术投影 `item_id, item_description, item_category, base_unit, purchase_or_make`。B1 未声明 ComponentItem 类，成品域属性的相同名称不用于判定组件语义。成品与组件来源身份独立。 |
| `work_centers` · `wc_id` · 5 | `:WorkCenter` → `sc:WorkCenter`，每行附 `:CapacityModel` | 主节点 `wc_id, wc_name, wc_type, plant_id, bottleneck_flag, utilization_target`。值对象 `standard_capacity_per_day→standard_capacity, efficiency_factor, overtime_capacity_per_day→overtime_capacity, overtime_cost_rate`。产能单位保持源口径；班次、维护、日历属于用户指定的 MySQL 目标组。 |
| `bom_headers` · `bom_id` · 3 | `:BE04BOMHeader`，无对应 TTL 类 | 结构记录保存 `bom_id, bom_version, effective_from, effective_to`，`parent_item_id` 用于父项关联。版本、生效期及父项经 `bom_id` 投影到 `:BOMLevel`。即使表头无明细，表头来源也可追溯。 |
| `bom_items` · `bom_item_id` · 8 | `:BOMLevel` → `sc:BOMLevel` | `bom_item_id` 为技术源键。投影 `bom_id, level→bom_level, quantity_per, scrap_factor, phantom_flag, purchase_or_make`。从表头取得 `bom_version, effective_from, effective_to, parent_item_id`。按 `child_item_id` 指向组件。现场 8 条全部匹配组件，3 条表头父项全部匹配成品。 |
| `bom_alternatives` · `alt_id` · 1 | `:AlternativeItem` → `sc:AlternativeItem` | `alt_id` 为技术源键。投影 `usage_priority, substitution_ratio, approval_status`。从 `bom_item_id` 连到对应层级，从 `alt_item_id` 连到组件；现场 1 条均匹配。审批状态仅保留源事实。 |
| `item_suppliers` · `id` · 6 | 技术边 `:BE04_SUPPLIED_BY` | `item_id` 解析到组件，`supplier_id` 解析到供应商；保存 `is_primary` 及源键 `id`。TTL `sc:sourced_from` 的主体是 BOMLevel，在本表中没有直接声明的 BOMLevel 供应事实。 |
| `routings` · `routing_id` · 4 | `:Routing` → `sc:Routing` | 投影 `routing_id, routing_version, routing_type, total_lead_time_days→routing_total_lead_time, min_batch_size, max_batch_size`；`item_id` 与 `bottleneck_wc_id` 形成语义边。4 条 `critical_path_ops` 均为空。TTL 目标为实际 Operation，保留模板/实际工序语义缺口，后续非空值报告待审。 |
| `routing_operations` · `routing_op_id` · 12 | `:OperationTemplate` → `sc:OperationTemplate` | `routing_op_id` 为技术源键。字段 `op_sequence→template_op_sequence, standard_setup_hours→template_standard_setup, standard_process_hours→template_standard_process`；`routing_id` 及 `wc_id` 形成语义边。保留工时原值，加工工时的单位解释仍待业务确认。 |
| `routing_alternatives` · `id` · 1 | `:ALTERNATIVE_ROUTINGS` → `sc:alternative_routings` | `routing_id→alternative_routing_id`。关系保留源键 `id` 和技术属性 `applicability_condition`，原文随来源保留，不执行。现场两端属同一成品。 |
| `routing_operation_dependencies` · `dependency_id` · 0 | 技术边 `:BE04_TEMPLATE_PRECEDES` | `predecessor_routing_op_id→routing_op_id`，保留 `dependency_id, overlap_percentage`，单位口径待确认。TTL `sc:precedes`、`sc:OperationDependency` 的端点为实际 Operation，本表端点均为模板。 |
| `work_center_setup_matrix` · `setup_id` · 0 | 存在换型记录时每工作中心一个 `:SetupTimeMatrix` → `sc:SetupTimeMatrix`，每行一个 `:BE04SetupTransition` | `wc_id` 锚定工作中心，`setup_id` 标识技术行，`setup_time_hours` 为技术属性。分别解析 `from_item_id`、`to_item_id`；非对称保留方向。TTL 提供矩阵槽位，内部字段无声明。空端点记录为未给出，缺失或多命中视为异常。 |

## 3. 图关系与 TTL 方向

| 关系类型 | 方向 | 本体 IRI 或工程说明 |
|---|---|---|
| `SUPPLY_LEAD_TIME`、`DELIVERY_PERFORMANCE` | Supplier → LeadTimeDef / DeliveryKPI | `sc:supply_lead_time`、`sc:delivery_performance` |
| `CAPACITY_MODEL`、`SETUP_MATRIX` | WorkCenter → CapacityModel / SetupTimeMatrix | `sc:capacity_model`、`sc:setup_matrix` |
| `PARENT_ITEM`、`CHILD_ITEM` | BOMLevel → FinishedItem 或 BE04Component / BE04Component | `sc:parent_item`、`sc:child_item`。两项保持 `OPEN_EXTERNAL_ENTITY`，组件为源标识的外部对象。 |
| `ALTERNATIVE_ITEMS`、`ALT_ITEM_REF` | BOMLevel → AlternativeItem → BE04Component | `sc:alternative_items`、`sc:alt_item_ref`。外部对象保留 OPEN。 |
| `ROUTING_ITEM_REF`、`BOTTLENECK_WC` | Routing → FinishedItem / WorkCenter | `sc:routing_item_ref`、`sc:bottleneck_wc`。`sc:has_routing` 是 TTL 声明的逆关系，查询时从反向遍历取得，避免存储两个来源相同的边。 |
| `ROUTING_OPERATIONS`、`TEMPLATE_WC_REF` | Routing → OperationTemplate → WorkCenter | `sc:routing_operations`、`sc:template_wc_ref` |
| `ALTERNATIVE_ROUTINGS` | Routing → Routing | `sc:alternative_routings`。条件为技术附带字段。 |
| `BE04_BOM_FOR_PARENT`、`BE04_HAS_LEVEL` | BE04BOMHeader → 父项 / BOMLevel | 工程边，保留源表结构。成品到 BOM 层级可反向遍历 `PARENT_ITEM`。`sc:defined_by`、`sc:bom_ref` 本批不额外发射。 |
| `BE04_SUPPLIED_BY` | BE04Component → Supplier | 工程边，保留供货行。 |
| `BE04_TEMPLATE_PRECEDES` | OperationTemplate → OperationTemplate | 工程边，前驱到后继。 |
| `BE04_HAS_TRANSITION`、`BE04_FROM_ITEM`、`BE04_TO_ITEM` | SetupTimeMatrix → BE04SetupTransition → 指定物料端点 | 工程边，显式保留方向和来源。 |

本批映射覆盖 6 个核心类，包括 Customer、Supplier、FinishedItem、WorkCenter、BOMLevel 和 Routing。CustomerOrder、ProductionOrder、Operation、Inventory、ATPCommitment 位于本批图输入范围之外。真实源端 dry-run 转换得到 **67 个业务及结构节点、83 条关系**，两张空图源表由合成样例补足验证。

## 4. 稳定身份、来源和执行控制

1. 建议实例 IRI 格式为 `urn:enterprise-cognitive-platform:demo:ontology_demo_database:<table>:<encoded-key>[:<role>]`。键按原始 UTF-8 大小写与字符保留，保留字符逐段百分号编码，查找以二进制精确匹配，忽略同名合并。每表键非空、无首尾空白且唯一后才构图；类型/来源不同即拥有独立身份。供应商、工作中心的值对象使用同一行的固定角色后缀；矩阵以工作中心键及固定角色生成。模型版本独立于实例身份。
2. 边用产生该边的源记录和固定角色生成 `edge_id`。关系的首尾 IRI、关系类型和属性均进入批次校验。节点和边保留源库、源表、候选键名与源键、配置给定的 C1 `source_resource_id`、本体 IRI/版本/文件摘要、图设计版本及初次加载批次。跨表补足的 BOM 层级属性记录表头来源键。来源表与安全定位由离线配置提供。
3. 可审查约束候选为 `:BE04Entity(instance_id)` 唯一及批次标记 `:BE04LoadBatch(dataset)` 唯一。关系身份通过独占目标写入、批次锁/唯一标记和整体前后核验保证；是否可额外使用独立关系唯一约束留待核对服务版本及权限。DDL 由 G-NEO4J-WRITE 审查并执行。
4. 源为固定 14 表只读一致性快照。预检候选键、类型、关联、映射版与 TTL 摘要；空的可选属性按缺省保存，DECIMAL 保留原精度的十进制字面量，日期保留日期类型，0/1 才能转换为布尔。必需引用缺失、歧义、键冲突、无法解释的类型或工作中心换型物料双命中均阻断实际加载，并记录源表、源键、列、候选端点与错误码。业务值不写入运行异常日志。
5. 首批候选以已审批的独占空目标为前提，统一事务提交。相同快照与映射再次运行须核对节点、边、来源与摘要后返回已有批次；部分或冲突数据停止并提交差异。源记录缺失、字段变化、TTL 或映射升级时，禁止据此自动删除或覆盖目标，另行审查更新与恢复范围。
6. 批次报告记各源表读入、成功映射、异常引用、保留字段、节点/边数量和摘要、映射版本、目标组件版本与重跑结果。生产图查询账号与离线加载账号分别管理。图准备清单作为离线工程资产维护，A5 保留正式业务 Mapping 的唯一写入权威。

## 5. 审查与实际加载状态

- 现场 MySQL 二进制聚合确认有效输入 59 行。物料分域复核为 BOM 父项 3 条成品、子项 8 条组件、替代项 1 条组件，均单一命中。两个路由端点均匹配，当前无跨成品的路线替代。两个空表的关联规则由实际字段注释支持，尚无非空现场数据。
- 项目配置为 `bolt://localhost:7687`、目标库 `neo4j`，实际服务端为 5.26.32 Community。历史连接失败与非预期 Demo 数据阻塞均已解决。用户明确授权清理 14 个历史节点、8 条关系后，已创建两个唯一性约束并真实提交 67 个业务/结构节点、1 个批次节点、83 条关系。独立校验及幂等复跑通过。
- G-GRAPH-MAP 批准后已完成 [转换、加载及独立校验工具](../../../scripts/data_prep/be04/README.md)，按 §2–4 生成实例，采用本次明确批准的管理账号执行模式。来源引用沿用离线清单中的稳定 `be04-src-*` 标识，正式 C1 对应登记仍由后续资源管理任务承接。
