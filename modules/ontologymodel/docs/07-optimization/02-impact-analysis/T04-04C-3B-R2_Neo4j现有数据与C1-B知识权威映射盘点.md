# T04-04C-3B-R2 Neo4j 现有数据与 C1/B 知识权威映射盘点

## 当前本机核验

2026-12-10 从当前桌面会话探测 `127.0.0.1` 和 `::1` 的 7687（Bolt）、7474（HTTP）、7473（HTTPS），六个组合均连接超时。未找到可归属的 Windows Neo4j 服务登记、已打开的 Neo4j 桌面应用或已确认的安装目录。Docker 本机引擎管道不可用，WSL 枚举被拒绝，项目配置和已检本地引用未提供可归属的 Neo4j 连接。用户说明本机曾有安装和数据。已检范围不足以判断安装、数据目录、实例是否存在或其他本地端口是否在运行。

| 项目 | 当前状态 |
| --- | --- |
| 监听、进程、版本、安装路径、数据库清单或其他应用使用情况 | 预期端点连接未成功，实际值未知 |
| 当前账号、认证和数据可见范围 | `NEO4J_BLOCKED_AUTH` 是登录前置条件缺口，实际认证为 `NOT_RUN`，无登录拒绝结果 |
| 标签、关系、数量、关键属性、约束、索引、脱敏样例、C1/A5 关联 | 当前实例未读取，均为 `NOT_RUN` |
| `NEO4J_READ_ONLY_INVENTORIED` | 未达到 |

## 2026-11-20 BE-04 历史资产线索

历史真实运行记录为 Neo4j 5.26.32 Community、数据库 `neo4j`、本地 Bolt 7687。该次图切片从 14 张来源表选取 59 条来源行，落入 67 个业务或结构节点、1 个 `BE04LoadBatch` 节点和 83 条关系。报告记录 `be04_instance_id` 与 `be04_load_dataset` 两条唯一约束，当前索引与约束待确认。历史预检曾找到 14 节点和 8 条关系，随后在当时的单独授权下清理并加载。现场切片的历史指纹为 `929fff7e4edf63621dbac101f059e1a21559679836624621db100ae05ec82b2d`，可供后续对照。用户记得的图与历史记录的关系仍待核实。来源如下。[BE-04 实际执行记录](../../development/reports/BE-04_execution_report_20261120.md#L64-L117)、[BE-04 机器可读运行记录](../../development/reports/BE-04_neo4j_real_run_20261120.json)。

| 主题 | 历史结构与脱敏形状 | C1/B 专业归属和需核实事项 |
| --- | --- | --- |
| 主数据、供应和工厂 | `Customer`、`Supplier`、`FinishedItem`、`WorkCenter`，后者带 `plant_id`。外购组件使用本地 `BE04Component`，有 `BE04_SUPPLIED_BY` | 核实源实例和对象键后可作 C1 图资源。B1 TTL 权威定义核心类和关系，历史的供应关系语义与 B1 `sourced_from` 范围有差异。工厂属性不足以确认独立工厂节点 |
| BOM、工艺和替代 | 脱敏结构示例 `(BOMLevel)-[:CHILD_ITEM]->(BE04Component)`。有 `BE04BOMHeader`、`Routing`、`OperationTemplate`、`BE04_TEMPLATE_PRECEDES`、`AlternativeItem`、`ALTERNATIVE_ROUTINGS` | 检查来源和时间后可作 C1 关系证据。技术载体与 B1 类对应关系需由 A5 审核，模板先后与实际工序先后具有不同来源。替代关系记录与 B2.3 规则或 B3 正式知识分别治理 |
| 订单、事实、指标和知识引用 | 历史范围排除 `CustomerOrder`、`ProductionOrder`、实际 `Operation`、`Inventory` 和 `ATPCommitment`，无可确认的正式 B2 指标或 B3 引用 | 图切片仅支持覆盖范围内的关系检索。指标口径、规则、分析方法和知识发布仍由 B 专业资产负责 |
| 标识、版本和批次 | 历史使用 `instance_id`、`edge_id`、适用时的 `class_iri`、`source_resource_id`、`bom_version`、`routing_version`、`effective_from/to`、`approval_status`、批次标签 | 历史 `be04-src-*` 是离线来源键。需核对 C1 正式资源及版本、A5 Mapping、B1 有效模型、权限和批次摘要。可比较历史结构指纹及来源后再判断登记必要性 |

本地历史映射的 LF SHA-256 为 `f72c4017bd08fe0557e707aea60140b5b9ebea585b9a8d3be318f65a5352514c`，与 Git 及历史已审映射吻合。B1 TTL 的 SHA-256 为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`。这两个文件锚点可帮助核对谱系，实际图批次和当前 A6 激活模型仍需独立验证。来源如下。[历史图实例与 TTL 对照](../../development/reports/BE-04_neo4j_instance_design_and_ttl_mapping_review_20261120.md)、[历史图映射](../../../scripts/data_prep/be04/neo4j_mapping.json)、[B1 TTL 模型](../../../backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl)。

## 复用条件与责任

优先保留现有图，待实际盘点确认实例、批次、归属、对象语义、资源版本、最小只读权限和现有消费者。符合条件后可按 C1 已有入口在后续任务登记或复用版本化图资源，并由 A5 承担需要审核的技术映射。证据不足的图继续作为本机历史或演示资料管理。F 组织任务，经 D 派发至 C1，再由 C1 受控查询 Neo4j。图数据所有者负责加载与更新，查询身份和加载身份分离。

B1 由 TTL 模型定义业务语义，B2 持有指标与规则，B3 持有独立的业务推理和行动知识，U-KG 在逻辑层按权限组织已发布资产与引用。B3 与 E 服务分属各自权威，B3 无需引用 E。以上结论来自目标设计，当前图的专业资产引用状态仍待验证。来源如下。[A 模块目标](../target-design/A模块讨论收敛与T04交接文档_v1.0.md)、[B 模块目标 §5–6](../target-design/B模块整体需求收口与认知网络设计_v1.0.md)、[C1 模型](../../../backend/src/cognitive_platform/domains/c_resources/c1_model.py)。
