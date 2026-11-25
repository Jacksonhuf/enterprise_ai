# BE-05｜S3 前置检查与集中门禁

日期：2026-11-20（北京时间）。范围：仓库、本机安装文件与离线方案。未连接任何数据库，未执行 Java/Ontop CLI、OBDA 验证或 SPARQL，未读取真实凭据，未写 C1/A5，未重跑 S0/S1/S2。

## 1. S2 证据与阶段状态

| 项目 | 状态 | 证据 |
|---|---|---|
| A5 核心及真实 MySQL 持久化 | **PASSED** | [S2 真实持久化报告](BE-05_s2_real_mysql_persistence_20261120.md)：MySQL 8.4.11，1 项通过、退出 0；跨连接读回、历史不变、CAS 一胜一冲突、回滚通过。隔离库保留 1 条合成 Mapping、2 条修订，本轮未重连。 |
| C1 内部服务及隔离持久化 | **PASSED（既有 BE-04）** | [BE-04 执行报告](BE-04_execution_report_20261120.md)：已验证隔离环境，不等于正式 C1 登记。 |
| 正式 C1 登记及引用闭环 | **BLOCKED / NOT_RUN** | 正式库地址、可信调用装配、现场快照、凭据引用及真实 ID 未确认；未登记。 |
| A/B 方案及 11 表清单 | **PASSED（仅离线）** | 配方、TTL 术语、查询投影与无密模板通过静态检查。真实候选组装与持久化 **BLOCKED / NOT_RUN**。 |
| Ontop 安装和配置检查 | **PASSED（仅静态）** | 检查本地启动脚本、JAR 和 JDK 发行元数据；未运行启动器。 |
| Ontop A/B 真实 PoC | **NOT_RUN** | JDBC、OBDA、SPARQL 均未运行；G2-ONTOP 待批。 |

其他证据入口：[S0/S1](BE-05_s0_s1_and_g2_db_request_20261120.md)、[S2 环境门禁](BE-05_s2_mysql_gate_20261120.md)、[BE-04 MySQL 门禁](BE-04_mysql_gates_review_20261120.md)、[BE-03 B1](BE-03_b1_business_semantic_assets_report_20261120.md)。

## 2. C1 正式登记准备

- **服务实现具备，正式装配待确认。** 已有内部公共方法 `register_source`、`register_resource`、`get_source`、`get_resource`；应用入口只装配健康路由，没有正式 C1 运行入口或可信 G1 provider 装配证据。`ecp_c1_be04_test`、`ecp_b1_be03_test`、`ecp_a5_be05_test` 都是隔离库；现有记录未指明正式平台元数据库，本轮未连接核实。
- **身份及登记方式。** 指定登记操作者、可信 IdentityProvider/PolicyProvider、本地受控入口和元数据库连接工厂。`c1.register`/`c1.read` 限于批准的来源和资源；委托调用的用户与 Application/Agent 均须获准。C1 公共读接口要求显式 ID，登记方法接收调用方分配的 ID，并非自增生成；先由授权元数据负责人依据正式清单去重、校验定位与 ID 占用，已有一致记录则复用，不存在才分配并冻结持久 ID。不能用 `fixture-*`、`be04-src-*` 或生成的占位符冒充登记；MySQL 权限不能替代 G1。
- **登记资料。** A/B 各建议一条可独立绑定凭据引用的逻辑 `MYSQL` 来源；11 张表为 `RELATIONAL/TABLE`，建议 A 源 `REFERENCED`、B 平台复制目标 `HELD`，请负责人确认。B 组沿用 BE-04 可审查批次证据；不为补来源边额外登记其他表。管理员指定两套非秘密 `credential_ref` 及仓库外的受保护解释方式；尚未确认引用或账号。C1 只保存引用，A5 不解析或持有秘密。
- **结构快照。** A 组有仓库种子 DDL 与说明书 D09 基准；B 组有 BE-04 目标 DDL、候选键、结构摘要和 85 行历史证据。批准后仅采集 11 表定位、列名、原 SQL 类型/精度/空值、排序规则、键/索引和审查后的非敏感注释，记录时间与结构摘要。C1 可保存注释及带时区的观测时间，但不提供列类型；由可信 `StructureReader` 供应独立审查的归一类型快照，绑定 `source_id/source_revision/resource_id/revision/database/table`，未知列类型标为 `unsupported`，由 A5 固化并校验结构指纹。当前均没有可签收的现场快照，不用注释猜类型。

## 3. A/B 真实候选方案（未登记、未持久化）

| 组 / 表 | 候选业务键 | 历史行数 | 现有 B1 IRI 或明确缺口 |
|---|---|---:|---|
| A / `customer_orders` | `order_id` | 4 | `sc:CustomerOrder`；订单号、状态、日期、数量；经工单的 `order_id` 关联 `sc:triggers`。 |
| A / `production_orders` | `wo_id` | 4 | `sc:ProductionOrder`；工单号、计划量、计划起止、可空报废量；经工序的 `wo_id` 关联 `sc:contains`。 |
| A / `operations` | `op_id` | 12 | `sc:Operation` / `sc:TimeModel` 和 `sc:time_model`；整数序号、0/1 布尔、现有工时属性；不把单位加工时间当工序总工时。 |
| A / `operation_dependencies` | `id` | 8 | `sc:OperationDependency`；`sc:dependency_predecessor` / `sc:dependency_successor`；`predecessor_op_id → op_id` 派生 `sc:precedes`，不使用 `overlap_percentage`。 |
| B / `inventory` | `inventory_id` | 9 | `sc:Inventory` / `sc:QuantityModel`、`sc:quantity_model` 和四维数量。 |
| B / `atp_commitments` | `commitment_id` | 2 | `sc:ATPCommitment` 现有标量；不解析 JSON，不推断跨库订单边。 |
| B / `inventory_inbound` | `inbound_id` | 2 | `sc:InTransitItem`；仅 PO 类型填 `sc:po_id`，映射 `sc:expected_arrival` 与 `sc:in_transit_detail_quantity`；不推断库存归属。 |
| B / `purchase_orders` | `po_id` | 2 | C1 资源和 A5 依赖；独立核对 2 条采购引用，不造采购单类或对象边。 |
| B / `work_center_calendar` | `calendar_id` | 70 | C1 资源和 A5 依赖；不把逐日日历映射为标准产能。 |
| B / `work_center_shifts` | `shift_id` | 0 | `sc:ShiftDef` / `sc:shift_name`；不造 WorkCenter 端点。 |
| B / `work_center_maintenance_schedule` | `maintenance_id` | 0 | `sc:MaintenancePlan`；缺明确端点，暂不生成维护关联，不造属性。 |

- A = `ontology_demo_database` 4 表、历史 28 行；D09 候选业务键不能等同物理主键。B = `cognitive_platform_data` 7 表、历史 85 行；BE-04 目标 DDL 声明上述主键，须现场确认。空键、重复键、精确 JOIN 端点、异常布尔和计数是 G2-ONTOP 的只读数据准入检查，不是本轮或 C1 结构采集的证据。
- `sc:` 展开为 `urn:enterprise-cognitive-platform:supply-chain#`；本体 IRI 为 `sc:SupplyChainOntology`。B1 TTL 1.1.0，原件 SHA-256 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`；无 `owl:imports`。离线核对 A 的 33 项、B 的 32 项配方声明，IRI 均存在且 OWL 类型匹配。待通过批准环境的 B1 `read_package` / `browse` 确认确切 `(domain, model, version, package digest)` 和成员原件摘要；**原件摘要不是 B1 包摘要**。如未登记该 B1 候选包，另提原件登记/导入许可，不从隔离库借用测试身份，不要求 A6 发布或修改 TTL。
- 上表每行的真实 `resource_id`、`source_id`、两级修订和类型快照均待补，不分配占位 ID。复用 `candidates.candidate` 组装 A/B 各一条候选；具备受信输入后用 `A5Service.validate`，另批目标与写入后才 `create`，授权读回确切不可变修订供 C2 派生。A5 消费者需 C1 `read`、确切版本的 `b1.read` 和所需 `a5.validate/create/read/derive`（按操作者与 Mapping/资源范围授予）。不写 S2 库，不借用合成 Mapping；实例 IRI 不宣称与 BE-04 图融合。

## 4. Ontop 静态预检与运行边界

- `C:\ontop\ontop.bat` 存在；脚本用 `JAVA_HOME` 或 PATH 选 Java，classpath 包含 `lib\*`、`jdbc\*`。可读取 `C:\ontop\lib\ontop-cli-5.5.0.jar` 和 `C:\ontop\jdbc\mysql-connector-j-26.10.0.jar`；预期类存在，manifest 分别为 5.5.0、26.10.0。PATH 对应 Eclipse Adoptium JDK 的 release 文件为 17.0.20.1。未启动；S0 沙箱中 CLI 帮助失败的历史现象尚未复核。参考 [Ontop CLI](https://ontop-vkg.org/guide/cli.html)、[Ontop MySQL 配置](https://ontop-vkg.org/guide/databases/mysql.html)，实际接受参数以获准环境的本机帮助为准。
- `scripts/poc/be05/`：A/B 模板各绑定自己的库，保留 `useCursorFetch=true` 及 `com.mysql.cj.jdbc.Driver`，凭据为空；`A.rq`、`B.rq` 通过 RDFLib 静态语法解析，投影与 runner 预期一致。查询 SHA-256：A `2ea19a1fa6dd459940186146c1c1bfee1fcad8f9d7b7b9223a1951b2eb0daa31`；B `f1fa4e722e4e493f645ebfdb68f6d36f707e906bdbbf4cdcde7042271b2196e7`。项目 Python `-B -c`，设置 `PYTHONPATH=backend/src`、禁用 dotenv，使用 RDFLib、AST 和 ZIP 离线检查，退出 `0`；不代表 Ontop 解析通过。
- **独立 JDBC 账号**：由管理员确认或另批预置两名仅限回环的账号。A 只拥有上表 A 四张表的表级 `SELECT`，B 只拥有上表 B 七张表的表级 `SELECT`；不授库级通配、DML/DDL、授权转授或角色继承权限。获准后核验账号、活动/强制角色及脱敏 `SHOW GRANTS`；不挪用管理员或 S2 账号，不做跨库联邦。
- **建议的首次现场顺序**：获准后沿用本机 PowerShell，从 `C:\ontop` 用 `& 'C:\ontop\ontop.bat'` 先执行无凭据的 `--version`、`help validate`、`help query`。现有 `run_group` 先业务库预检才调用 Ontop，故 CLI 启动检查必须单独前置，失败则先不读业务库。之后在受控 Python 中分别运行 A/B `run_group`，从授权 A5 修订派生，先固定聚合准入，再 `validate -m <obda> -t <ttl> -p <properties>` 和 `query -m <obda> -t <ttl> -p <properties> -q <fixed-query> -o <csv>`。不启 Endpoint，不手写第二套 Mapping。A 预期订单工单 4、工单工序 12、正向依赖 8 且反向 0；B 预期完整库存数量模型 9、ATP 2、在途 2、采购匹配 2、班次/维护各 0。数据库或结果漂移、JDBC/CLI/映射错误均停止，不改数据迎合预期。
- **凭据和产物**：两份仓库外 ACL 保护的 properties（严格四项、无转义 ASCII），两套不存在的独立运行目录，选址和保留策略待确认。密码不进参数、日志、Git 或回执；不启 DEBUG。仅保留获准的版本、A5 修订、摘要、进程退出结果和聚合；不输出原始业务行。

## 5. 独立门禁申请与推荐顺序

| 门禁 | 待批准对象、权限 | 预期影响及停点 |
|---|---|---|
| 1. 正式落点与装配 | 指定元数据库实例/库名、B1/C1/A5 归属、可信身份/策略与操作者；批准只读元数据库预检及 B1/C1 公共接口的受权读取。 | 只核验迁移、授权、资源和包锚点，不做 DDL。缺表、缺可信入口或库址未定就停，迁移/装配另批。 |
| 2. 仅采集业务表结构 | `127.0.0.1:3306` 的 A/B 白名单 11 表；用只对该范围可见的账号查询 `INFORMATION_SCHEMA.TABLES/COLUMNS/STATISTICS/KEY_COLUMN_USAGE` 或逐表 `SHOW CREATE TABLE`。 | 不读业务行，不做行数或键数据扫描，不写表；差异先审查。可与步骤 1 并行申请。 |
| 3. C1 正式登记写入 | 核准目标库、两条逻辑来源、11 张表、ID 分配与去重责任、归属和安全引用；仅调用 C1 公共服务复用/补登。元数据连接只需 C1 所需表读取、`c1_source` / `c1_resource` 的 `INSERT`；不补写 origins，不授权业务表写入。 | 每次 C1 调用独立提交，不假定 13 项全局原子。记录新增、复用、已提交项及授权回读。遇冲突停止，不覆盖、不直写业务表、不自动撤销；任何修订、正式迁移或账号变更另批。 |
| 4. A5 真实候选写入 | 真实 C1/B1 可授权读回、版本/结构指纹匹配且静态通过后，批准两条独立 A5 候选与初始修订、目标和执行者；本项只需 A5 两表 `SELECT` / `INSERT`。 | 不写其他模块或业务表，不激活 A6；发现既有候选冲突即停，修订权限另批。 |
| 5. 独立 G2-ONTOP | 批准本机 PowerShell 启动复核、两组表级只读账号、凭据文件及产物位置、固定聚合准入、两套 `validate/query`。账号若未预置，创建和授予表级 `SELECT` 另列授权。 | 不试写、不安装、不开放 Endpoint。A/B 须各有 JDBC、OBDA 和 SPARQL 实测证据方可通过。独立组件 PoC 若使用替代来源须另批，不计正式 C1 引用闭环。 |

**最短路径：先定元数据库和可信装配，同时审批 11 表只读结构 → C1 登记 → A5 两套不可变候选 → 独立 G2-ONTOP → A/B 验证。** 当前阻塞为正式库和 G1 装配、真实 C1 ID 与现场结构、可授权读取的 B1 包，以及两套 JDBC 账号/配置。本报告完成即停止，等待负责人审查。
