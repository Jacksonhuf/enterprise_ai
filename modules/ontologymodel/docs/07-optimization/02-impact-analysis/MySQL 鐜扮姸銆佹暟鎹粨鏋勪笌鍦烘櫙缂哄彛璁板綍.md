# T04 环境阶段：MySQL 现状、数据结构与场景缺口记录

- 文档版本：v1.0
- 记录阶段：T04 环境准备第一大步
- 状态：MySQL 实例与两个数据库结构已确认；账号权限、业务数据内容和 ETL 过程尚未验收
- 记录依据：用户在 ChatGPT 对话中提供的 PowerShell、MySQL Workbench 查询结果
- 建议归档路径：`C:\enterprise-cognitive-platform\modules\ontologymodel\docs\07-optimization\02-impact-analysis\T04-环境-MySQL现状与数据缺口记录_v1.0.md`

## 1. 当前 MySQL 实例

| 项目 | 已确认结果 |
|---|---|
| 主机名 | `LAPTOP-735T8TIO` |
| MySQL 版本 | `8.4.11` |
| 监听端口 | `3306` |
| 数据目录 | `C:\ProgramData\MySQL\MySQL Server 8.4\Data\` |
| Windows 服务 | `MySQL84`，状态 `Running` |
| 服务进程 PID | `5844` |
| 监听进程 PID | `8016` |
| 进程关系 | 两者均为 `mysqld.exe`；PID 8016 的 ParentProcessId 为 5844 |
| Server UUID | `<REDACTED_INSTANCE_UUID>` |

初步判断：当前 3306 监听进程属于 MySQL84 服务进程树，现有证据没有显示需要安装第二套 MySQL。服务进程与监听子进程的可执行文件路径未能从 `Win32_Process` 读取（`ExecutablePath` 为空），但 MySQL 客户端成功返回了实例主机、端口、版本、数据目录和 UUID。

## 2. 用户确认的目标数据架构

本项目演示环境采用**一个 MySQL 实例、两个独立数据库**：

1. `ontology_demo_database`：模拟企业 ERP 等原始业务系统，是原始业务数据源。
2. `cognitive_platform_data`：认知平台关系型数据层，通过离线 ETL 将原始数据复制或加工后导入，供平台语义访问和演示使用。

两者共享同一 MySQL 服务、实例和物理资源，但逻辑数据库相互独立。平台数据库不要求与原始业务数据库建立业务语义上的一一对应关系，也不要求实时同步。离线 ETL 可复制原始数据或按平台需要加工数据。

本项目的另一条平台数据路径是 Neo4j：用于选择性保存适合图关系查询的业务实例和关系。B1 TTL 是不含业务实例的业务语义本体模型；平台 MySQL 与 Neo4j 分别保存不同类型的业务实例。B1 语义与物理数据的联系通过 A5 Mapping 权威及 C1 资源管理等平台能力建立，不由 C1 单独取代 A5 的 Mapping 权威。

目标访问路径：
- 关系型：`F → D → C2 → Ontop → MySQL（cognitive_platform_data）`
- 图数据：`F → D → C1 → Neo4j`

以上是目标架构与数据分工，不代表当前两条链路已完成真实接线。

## 3. 当前数据库清单

本机 MySQL `SHOW DATABASES` 返回的业务/历史库包括：

- `ontology_demo_database`
- `cognitive_platform_data`
- `manufacturing`
- `manufacturing_kg`
- `world`
- 多个 `ecp_*` 历史测试库及 `abc_issue_fix_*` 历史问题修复库

本记录不将历史测试库视为当前正式平台数据层，也不建议现在删除或清理任何数据库。

## 4. 原始业务数据库：ontology_demo_database

### 4.1 表结构

共发现 25 张表：

| 表名 | 已知记录数 |
|---|---:|
| `customers` | 4 |
| `customer_orders` | 4 |
| `atp_commitments` | 2 |
| `inventory` | 9 |
| `inventory_inbound` | 2 |
| `bom_headers` | 3 |
| `bom_items` | 8 |
| `bom_alternatives` | 1 |
| `component_items` | 6 |
| `suppliers` | 5 |
| `item_suppliers` | 未查 |
| `finished_items` | 未查 |
| `operations` | 未查 |
| `operation_dependencies` | 未查 |
| `routings` | 未查 |
| `routing_operations` | 未查 |
| `routing_alternatives` | 未查 |
| `routing_operation_dependencies` | 未查 |
| `production_orders` | 未查 |
| `purchase_orders` | 未查 |
| `work_centers` | 未查 |
| `work_center_calendar` | 未查 |
| `work_center_maintenance_schedule` | 未查 |
| `work_center_setup_matrix` | 未查 |
| `work_center_shifts` | 未查 |

说明：仅表结构查询覆盖全部 25 张表；行数查询目前只覆盖表格中有数字的 10 张表。未查不代表为空。

### 4.2 角色判断

该数据库包含客户、订单、库存、采购、BOM、工艺路线、生产订单、供应商和工作中心等原始业务系统模拟数据，适合作为项目原始业务数据源候选。

## 5. 平台关系型数据层：cognitive_platform_data

### 5.1 表结构及已知记录数

共发现 7 张表：

| 表名 | 已知记录数 |
|---|---:|
| `atp_commitments` | 2 |
| `inventory` | 9 |
| `inventory_inbound` | 2 |
| `purchase_orders` | 2 |
| `work_center_calendar` | 未查 |
| `work_center_maintenance_schedule` | 未查 |
| `work_center_shifts` | 未查 |

说明：已确认表存在；只有前四张表执行过行数查询。未查不代表为空。

### 5.2 角色判断

该数据库是当前平台关系型事实数据层的候选库。已有 ATP 承诺、库存、在途、采购订单和工作中心相关数据，适合优先评估 Ontop/C2 关系型访问。

但目前尚未证明 Ontop 已连接该库，也尚未核实数据的业务键、单位、时间、状态和场景覆盖。

## 6. 场景数据缺口初步记录

本节仅依据表存在性和已查记录数作初步判断；尚未检查行内容、字段、主外键、单位、业务键、时间和实际数据范围。不得将此表当作最终数据验收结论。

| 场景 | 原始业务库当前证据 | 平台 MySQL 当前证据 | 初步缺口/下一步 |
|---|---|---|---|
| A05 / BE-11 / OTD | `customers` 4、`customer_orders` 4、`atp_commitments` 2 | `customers`、`customer_orders` 不在已发现的 7 张表中；`atp_commitments` 2 | 检查平台是否需要将订单/客户维度数据通过离线 ETL 加载，或是否已有经审核的 OTD 结果；核对承诺版本、实际交付日期、客户等级、期间口径 |
| A06 / 时点可用库存 | `inventory` 9、`inventory_inbound` 2、`atp_commitments` 2 | 同名三表分别为 9、2、2 | 两侧均有表和少量记录，但未检查实际行；尚未确认预留口径、在途状态、业务键、单位、工厂/物料范围、时点和完整性；固定 DEMO 物料是否存在尚未核实 |
| A07 / CR-03 替代料 | `bom_headers` 3、`bom_items` 8、`bom_alternatives` 1、`component_items` 6、`suppliers` 5 | 当前 7 张表未包含 BOM/替代料/供应商表 | 平台关系型库可能缺少替代料相关事实；需结合 Neo4j 现有图数据检查 BOM/替代关系，以及批准适用、换算库存、质量认证、客户合同四类证据 |
| B3.2 / 物料齐套综合分析 | 存在 BOM、订单、工艺、供应商等相关表；部分记录数未查 | 有库存、在途、ATP、采购订单和工作中心数据 | 需要结合 Neo4j 的 BOM/供应/工艺图数据及平台 MySQL 交易事实；尚未证明业务对象、物料和工厂在两条路径上可通过统一语义和 Mapping 访问 |

### 6.1 重要解释

- 原始业务库与平台 MySQL 不要求逐条业务记录一一对应；平台库是通过离线 ETL 复制或加工后形成的演示/平台数据层。
- 后续 Codex 应根据业务场景检查平台数据是否满足业务需要，不应把“原始库与平台库没有一一对应关系”本身当成架构缺陷。
- 为可重复演示，可记录 ETL 批次、源文件/脚本版本和加载时间等技术来源信息；这用于数据治理和复现，不构成两套数据库的业务语义一一映射要求。
- 不应仅凭同名表或记录数相同，推断平台数据与原始数据内容一致。
- 所有正式业务口径仍由相应专业知识资产和业务负责人确认；离线场景固定预期不是正式业务定义。

## 7. 账号、权限与连接状态

| 项目 | 当前状态 |
|---|---|
| MySQL TCP 连接 | 已成功 |
| MySQL 实例信息查询 | 已成功 |
| 数据库列表查询 | 已成功 |
| 两库表结构查询 | 已成功 |
| 部分表行数查询 | 已成功 |
| 现有只读账号 | 尚未完成认证和有效权限验证 |
| `be05_ontop_b_ro` | 历史候选账号，尚未确认当前可登录及实际有效权限 |
| Ontop 使用该账号访问平台库 | 尚未验证 |
| MySQL 管理员账号归属/实例隔离 | 尚未完成完整交叉核验 |
| 本地 `.env`/秘密存储配置 | 尚未确认完成 |

本记录不包含任何密码、Token 或连接串。后续只读账号应只授予平台业务数据 schema/视图所需的 SELECT；C2 运行槽、审计和回执写权限必须使用独立身份。

## 8. 下一步待办（供后续 Codex 智能分析）

1. 检查所有关键表字段、主键、业务键、外键、单位、时间和状态字段；先只读，不修改数据。
2. 对 A05/A06/A07/B3.2 建立“场景所需数据字段—当前平台数据层实际字段”的覆盖矩阵。
3. 确认 `cognitive_platform_data` 是否已有可复用只读账号，并核验实际 grants；优先复用，不重复创建。
4. 确认 Ontop 的数据源配置是否指向 `cognitive_platform_data`，以及是否通过 A5 派生配置。
5. 完成 Neo4j 实例恢复和只读数据盘点后，判断其现有图数据与 B1 TTL、C1 资源、A5 Mapping 的关系。
6. 只有在确认缺失后，才设计最小离线 ETL/Seed 补充方案；不重建数据库、不复制第二套业务事实库。
7. 最终通过平台 MySQL/Ontop 和 Neo4j 两条真实访问路径验证场景。

## 9. 当前阶段状态

- MySQL 实例及两个目标数据库存在性：`CONFIRMED`
- 两库表结构：`CONFIRMED`
- 部分关键表行数：`CONFIRMED`
- MySQL 实际只读账号和权限：`NOT_VERIFIED`
- 平台数据完整性及业务字段覆盖：`NOT_VERIFIED`
- 原始库到平台库的 ETL 执行历史：`NOT_VERIFIED`
- Ontop → 平台 MySQL 真实访问：`NOT_VERIFIED`
- Neo4j 当前实例和数据：`NOT_VERIFIED`
- MySQL/Neo4j 双路径端到端：`NOT_RUN`

本文件是环境事实记录和后续分析输入，不是正式平台基线修订，不冻结 API/Schema，也不证明真实组件或 E2E 已通过。
