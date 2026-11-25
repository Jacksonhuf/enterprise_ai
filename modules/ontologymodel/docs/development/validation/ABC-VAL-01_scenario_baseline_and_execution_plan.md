# ABC-VAL-01 业务场景基线与执行方案

**2026-11-23｜第一阶段交付｜第二阶段未启动｜第三阶段未启动**

## 1. 结论与范围

三表合成种子、B1 供应链 TTL 和 A/B/C 各域应用服务已具备。**第二阶段尚不具备直接运行完整离线场景的条件。** 现成的测试可分项复用。完整场景仍需项目负责人确定 A5 正式修订语义、批准关键权威的测试替身，并授权建立统一场景夹具、装配和 BE-08/C2 适配。本文件给出执行顺序和通过条件。第二阶段以无页面的隔离技术集成为目标，第三阶段另行授权。

本文件使用四类标记。**现场事实**来自源码、种子或 TTL 的静态检查。**历史证据**保留实测报告的环境和覆盖范围。**建议**是阶段二、三的候选方案。**测试假设／待决策**由项目负责人和相应模块权威签认后才可作为执行输入。

现场为 `master`、`HEAD 6cb8a7e90a7aef839b94361312322dcb0b4298ec`。A4 路由挂载及 BE-09/10 交付中有未提交工作区内容，本方案的接口判断包括该工作区。阶段一只读核对，未运行后端测试、加载环境配置、连接组件或使用凭据。

设计依据为 [项目基线索引](../../00_current_project_baseline_index.md)、[总体技术架构 `4](../../03-architecture/03_platform_technical_architecture_consolidated_v0.3.md#第4章-数据ontology和知识资源架构)、[BE-08 任务书](../BE-08_abc_cross_module_integration_and_version_dependency_backend.md)、[BE-09 任务书](../BE-09_a4_asset_discovery_and_context_backend.md)、[BE-10 任务书](../BE-10_c2_relational_semantic_virtualization_backend.md)及上一轮对话中的《A/B/C后端整体状态与业务场景验证准备度核验报告》。历史 BE-08 证据覆盖真实隔离 MySQL 的 A/B/C 上游引用和证据写入，查询端为替身。历史 BE-10 证据覆盖真实 Ontop 合成夹具和独立 C2 仓储事务。两批证据分别作为参考，本场景状态仍为 `NOT_RUN`。 [BE-08 S2](../reports/BE-08_s2_db_execution_report_20261123.md) · [BE-10 S2](../reports/BE-10_s2_ontop_poc_report_20261123.md)

## 2. 业务事实与独立预期

### 2.1 原件与最小投影

**现场事实。** 下列数据由原始 SQL 的三个 `INSERT` 区段逐行对照。每表 4 个业务键均唯一，4 个订单的客户和成品引用都能在相应种子中找到。SQL 只有 `customers.customer_id` 声明为主键，订单和成品表的业务键在原 DDL 中为 `NOT NULL`，没有主键声明。以下列出的三表及投影是本场景取数范围，其余源字段不进入场景映射。 [原始 SQL](../../../scripts/data_setup/mysql/create-database.sql)

| 表 | 场景使用字段及源类型 | 键与连接 |
|---|---|---|
| `customers` | `customer_id VARCHAR(50)`、`customer_name VARCHAR(200)` | 实例键 `customer_id`，源 DDL 主键 |
| `customer_orders` | `order_id VARCHAR(50)`、`customer_id VARCHAR(50)`、`item_id VARCHAR(50)`、`quantity DECIMAL(18,4)`、`requested_date DATE`、`committed_date DATE`、`status VARCHAR(30)` | 实例键 `order_id`。`customer_id` 与客户键等值连接，`item_id` 与成品键等值连接 |
| `finished_items` | `item_id VARCHAR(50)`、`item_description VARCHAR(200)` | 实例键 `item_id` |

| 客户键 | 客户名称 | 成品键 | 成品描述 |
|---|---|---|---|
| `CUST_VIP_01` | 华东终端集团 | `FG_A100` | 智能网关A100 |
| `CUST_KEY_01` | 华南渠道客户 | `FG_B200` | 控制器B200 |
| `CUST_STD_01` | 北方标准客户 | `FG_C300` | 边缘终端C300 |
| `CUST_STD_02` | 海外OEM客户 | `FG_D400` | 工业采集器D400 |

上表并排展示两份独立主数据清单。实际关联按订单的两个引用确定。

| `order_id` | `customer_id` | `item_id` | `quantity` | `requested_date` | `committed_date` | `status` |
|---|---|---|---:|---|---|---|
| `SO1001` | `CUST_VIP_01` | `FG_A100` | 180 | 2026-04-10 | 2026-04-10 | `Confirmed` |
| `SO1002` | `CUST_KEY_01` | `FG_A100` | 200 | 2026-04-12 | 2026-04-12 | `Confirmed` |
| `SO1003` | `CUST_STD_01` | `FG_B200` | 120 | 2026-04-08 | 2026-04-08 | `InProgress` |
| `SO1004` | `CUST_STD_02` | `FG_C300` | 90 | 2026-04-14 | 2026-04-14 | `Confirmed` |

**原件指纹。** SQL SHA-256 为 `8cc1c199aa6c6bd6662d68dd9183df96ce79bc75d2ca83a01a5cd403e5888c7e`，TTL 文件 SHA-256 为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`。B1 包摘要由成员名、原始字节及成员摘要计算，执行时另外保存。换行、编码或数据变化时先重核基线。 [B1 包摘要实现](../../../backend/src/cognitive_platform/domains/b_cognition/b1_model.py)

**建议。** 阶段二把上述投影和 12 行原值提取为三表专项夹具，放在同一新建隔离事实库。保留行值、物理列名和上述类型，专项 DDL 对三个业务键加主键，另独立确认键大小写一致与引用完整。此约束只用于专项夹具。其预期不得从生成的 Mapping、C2 响应或测试替身反推。完整种子文件留作原件，阶段二执行器仅装载专项三表夹具。

### 2.2 语义、Mapping 项与实例 IRI

**现场事实。** 原始 B1 供应链模型的 `owl:versionInfo` 为 `1.1.0`，`sc:` 为 `urn:enterprise-cognitive-platform:supply-chain#`。`sc:places` 从 `Customer` 指向 `CustomerOrder`，`sc:orders` 从 `CustomerOrder` 指向 `FinishedItem`。`sc:customer_ref` 是 `places` 的反向属性，`sc:customer_order_item_ref` 与 `orders` 同向等价。场景显式映射 `places`、`orders`，无需以逆关系推理作为通过条件。 [TTL 原件](../../../backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl)

下表类、谓词及类型来自 TTL。**建议**中的 A5 项 ID 和实例 IRI 命名空间限该专项，待负责人确认。

| 类和建议类项 ID | 实例 IRI 模板和例子 | 数据属性与建议项 ID |
|---|---|---|
| `sc:Customer`／`customer` | `urn:abc-val:customer/{customer_id}`，例 `urn:abc-val:customer/CUST_VIP_01`、`urn:abc-val:customer/CUST_KEY_01` | `customer_id → sc:customer_id`（`customer.id`）、`customer_name → sc:customer_name`（`customer.name`），均为 `xsd:string` |
| `sc:CustomerOrder`／`customer-order` | `urn:abc-val:customer-order/{order_id}`，例 `urn:abc-val:customer-order/SO1001`、`urn:abc-val:customer-order/SO1002` | `order_id → sc:order_id`（`customer-order.id`）、`status → sc:order_status`（`customer-order.status`）为 `xsd:string`。`quantity → sc:quantity`（`customer-order.quantity`）为 `xsd:decimal`。`requested_date → sc:requested_date`（`customer-order.requested-date`）、`committed_date → sc:committed_date`（`customer-order.committed-date`）为 `xsd:date` |
| `sc:FinishedItem`／`finished-item` | `urn:abc-val:finished-item/{item_id}`，例 `urn:abc-val:finished-item/FG_A100` | `item_id → sc:item_id`（`finished-item.id`）、`item_description → sc:item_description`（`finished-item.description`），均为 `xsd:string` |

| 建议对象项 | `subject` → `object` | `via` 及列 |
|---|---|---|
| `places`，谓词 `sc:places` | `customer` → `customer-order` | `customer_orders` 对应的 C1 资源 ID。`subject_columns=("customer_id",)`，`object_columns=("order_id",)` |
| `orders`，谓词 `sc:orders` | `customer-order` → `finished-item` | 同一订单资源 ID。`subject_columns=("order_id",)`，`object_columns=("item_id",)` |

按 A5 类映射使用三个不同 IRI 前缀。关系项中的 `via` 和类项中的 `resource_id` 均填写 C1 返回并复核的资源 ID。客户和成品表通过 C2 生成的同源等值连接取值。A1 `asset_id` 标识 B1 模型资产，业务 IRI 标识行实例。两者都与 C1 资源 ID、A5 Mapping ID 独立。 [A5 值类型](../../../backend/src/cognitive_platform/domains/a_assets/a5_model.py) · [C2 OBDA 编译](../../../backend/src/cognitive_platform/domains/c_resources/c2_obda.py)

### 2.3 查询预期与共享成品负例

**独立对照。** 三个类各 4 个实例，两条谓词各 4 对。用订单 IRI 将两条查询结果连接，得到四条三元业务链，即 `CUST_VIP_01/SO1001/FG_A100`、`CUST_KEY_01/SO1002/FG_A100`、`CUST_STD_01/SO1003/FG_B200` 和 `CUST_STD_02/SO1004/FG_C300`。订单引用的不同成品为 3 个，`FG_D400` 在成品类中可见于全量对照角色且没有关联订单。属性对照按上表，数值按十进制值比较，另验证 RDF 数据类型，允许等价的小数词法表示。

**测试假设，待 D02 确认。** 两个委托上下文使用不同测试 User 和同一个获限权的测试 Application。按双方允许范围的交集授权。全量对照使用独立的测试双身份，只能访问本次合成夹具。下表为 `Query` 的项选择，`LIST` 可用 `subject` 做精确主体筛选。短键代表上节模板构造的完整 IRI。

| 用例 | 请求及测试范围 | 独立预期 |
|---|---|---|
| 全量基准 | 三个类分别 `COUNT`，随后分别调用 `customer/places`、`customer-order/orders` | 各类计数 4。两组边各 4 对。以同一 `ConfigRef` 下的订单 IRI 连接后与四条业务链完全一致 |
| VIP 正常 | `customer/places` 允许源 `CUST_VIP_01`、目标 `SO1001`。`customer-order/orders` 允许源 `SO1001`、目标 `FG_A100` | 两次分别仅返回 `CUST_VIP_01 → SO1001`、`SO1001 → FG_A100`。订单数量 180，状态 `Confirmed`，两项交期均为 `2026-04-10` |
| KEY 正常 | `customer/places` 允许源 `CUST_KEY_01`、目标 `SO1002`。`customer-order/orders` 允许源 `SO1002`、目标 `FG_A100` | 两次分别仅返回 `CUST_KEY_01 → SO1002`、`SO1002 → FG_A100`。订单数量 200，交期为 `2026-04-12` |
| 共享成品泄漏 | VIP 已可见 `FG_A100`，分别做未精确指定主体的订单类列表、计数和 `customer-order/orders`，再显式申请 `SO1002` | 列表单项 `SO1001`、计数 1、成品边只有 `SO1001 → FG_A100`。显式越界应在发出 Ontop 查询前拒绝。由 G1 拒发范围时为 `QUERY_DENIED`，若已发范围排除了指定主体，则为 `SCOPE_UNENFORCEABLE`。不能用 `FG_A100` 扩大源订单集合 |
| 目标钳制 | VIP 仍只允许源 `SO1001`，测试范围仅允许目标 `FG_B200`，用于隔离检验目标下推 | 两端允许集合非空且不相交于真实边，结果为 0 条，生成 SQL 应约束目标键。另测缺少、空或过期范围应拒绝，区分拒绝与被授权的空结果 |
| 双身份与撤销 | 去掉 User 或 Application，分别撤销任一方权限、让范围过期或错绑，运行期间撤销另设用例 | 前置拒绝无 Ontop 查询。运行中撤销若已执行事实查询，复核失败时不交付结果，保留相应审计证据。范围压缩须在 SQL 实际执行层得到验证 |
| BE-08 固定聚合 | 建议 `FixedQuery` 选 VIP 委托订单类 `COUNT`，`object_item="customer-order"`，无 `field_item`、`subject`、分页或降序 | 从真实 C2 `xsd:integer` 字面量转换为 `(1,)`，与独立行清单核对。不可从测试桩提前返回常量。按另一个固定定义可补全量 `(4,)`，每个定义独立登记及比对 |

隔离真库阶段由独立只读核验方执行固定对照。其结果只作为测试断言，与应用调用链分离。建议对全量和两类主体分别核对。

```sql
SELECT c.customer_id, o.order_id, f.item_id, o.quantity,
       o.requested_date, o.committed_date, o.status
FROM customers AS c
JOIN customer_orders AS o ON o.customer_id = c.customer_id
JOIN finished_items AS f ON f.item_id = o.item_id
ORDER BY o.order_id
```

对照还包括逐表行数、业务键去重、两侧孤儿数为 0 和 `COUNT(DISTINCT o.item_id)=3`。测试范围的独立预期从上表分别取 `SO1001`、`SO1002`。目前这些值来自原件文本核验。未来实际 Ontop 的 SQL 证据应分别展示关系主体、关系目标和聚合前事实范围。单看返回值不能验证下推。 [C2 查询编译](../../../backend/src/cognitive_platform/domains/c_resources/c2_query.py)

## 3. 真实调用矩阵

**状态口径。** `EXISTS` 为入口或工件已存在，`PARTIAL` 为核心入口存在但场景适配或证据欠缺，`MISSING` 为所需项在当前代码中未见，`BLOCKED` 为当前权限或依赖阻断执行。以下签名省略 `self`。`e` 为可信装配供应的不透明 `evidence`。

| 顺序／场景状态 | 当前应用服务或 Port 签名 | 输入、输出、版本及关联 |
|---|---|---|
| 0 受信装配／基础 `EXISTS`，正式 `BLOCKED` | `AccessControl.authorize(e, request)`。`IdentityProvider.authenticate(e)`。`PolicyProvider.grant(principal, request)` | 管理操作使用受信装配并逐项授权。C2 查询额外要求 `DELEGATED` 的真实形状，包含 User 和 Application/Agent。应用或脚本不自行声明授权。 |
| 1 B1／入口 `EXISTS` | `register(e, key, label)`、`import_package(e, key, members, *, targets=())`、`read_package(e, key)`、`browse(e, key)`、`record_review(e, key, outcome)` | 建议 `Model("abc-val", "supply-chain")`、`Version(model, "1.1.0")`，成员为原名 `B1_supply_chain_ontology_v1.1.ttl` 与原始字节。记录成员摘要和包摘要、技术校验、`APPROVED` 审核修订及受信审核证据。`read_package` 仍返回技术候选状态。 |
| 2 A1/A2/A3／入口 `EXISTS` | `AssetService.prepare_registration(e, ref)`、`register_asset(e, ref, *, responsibility=None)`、`find_by_professional_ref(e, ref)`、`get_asset(e, asset_id)`。`ResponsibilityDirectory.eligible(e, subject)` | `ProfessionalRef(B1_MODEL, ...)` 引用上一步逻辑模型。通过 `ProfessionalSources` 走 B1 `catalog`。登记显式提供受检 Owner，读回稳定 `asset_id`、分类、责任和各自修订。A123 已有 `update_metadata(e, asset_id, metadata, *, expected_revision)` 和 `update_responsibility(e, asset_id, responsibility, *, expected_revision, reason)`，基础场景可仅读登记结果。 |
| 3 A6／核心 `EXISTS`，证明 `PARTIAL` | `LifecycleService.activate(e, asset_id, key, *, expected_revision, reason, request_id=None)`、`get_lifecycle(e, asset_id)`、`history(e, asset_id, *, after_revision=0, limit=50)`、`resolve_effective(e, asset_id, *, dependency=None)`、`deactivate(e, asset_id, *, expected_revision, reason, request_id=None)`。`B1LifecycleAdapter.read_approval(e, key)`，`ReviewerAuthorizationVerifier.verify(claim)` | `ProfessionalVersion` 指向 `ProfessionalRef` 与 `1.1.0`。新资产从预期修订 0 生效，记录 A6 修订、`request_id`、包摘要、审核修订及 `review_ref`。A6 只在已有确切下游依赖且验证兼容后解析消费版本，BE-08 在第 8 步调用该入口。 |
| 4 C1／登记 `EXISTS`，结构和状态 `PARTIAL` | `C1Service.register_source(e, source)`、`register_resource(e, resource)`、`get_source(e, source_id)`、`get_resource(e, resource_id, *, source_ids=(), related_ids=())`。`StructureReader.read(e, ref) → RelationStructure｜None`、`UpstreamReadiness.resource(e, resource) → str｜None` | `DataSource(kind="MYSQL", ...)` 和三个 `DataResource`，定位用 `Relational(database=..., object_name=..., object_type="TABLE", supply_mode=...)`，建议 `REFERENCED`。登记返回修订 1，复读当前投影。结构快照绑定来源及资源 ID、各自修订、库、表和列类型。记录结构凭证与 `availability_ref`，凭据通过 `credential_ref`。 |
| 5 A5／候选 `EXISTS`，正式选择 `MISSING` | `validate(e, mapping_id, candidate)`、`create(e, mapping_id, candidate)`、`revise(e, mapping_id, candidate, *, expected_revision)`、`get(e, mapping_id, *, revision=None)`、`derivation_input(e, mapping_id, *, revision)`。`UpstreamReadiness.mapping(e, mapping_id, revision) → str｜None` | `Candidate(kind="RELATIONAL", b1=Anchor(...), resources=..., items=...)` 固定 B1 包摘要、C1 三个资源和来源修订。记录静态诊断、不可变候选修订、`structure_digest`、确切派生输入及成员摘要。正式修订和审批引用需走 D01 签认的提供方。 |
| 6 C2 控制面／服务 `EXISTS`，真实链 `BLOCKED` | `PublicDependencies(a5=..., b1=..., c1=..., a6=..., approvals=..., readiness=...)` 的 `observe(e, key)`。`prepare_runtime_config(e, key)`、`export_candidate(e, ref)`、`validate_runtime_config(e, ref)`、`activate_runtime_config(e, ref, *, expected_current, confirmation)`、`get_runtime_status(e, key, *, ref=None)` | `RuntimeKey(asset_id=..., mapping_id=...)` 构造 `ConfigRef(key, revision, digest)`。保存依赖快照、生成器、OBDA/派生 TTL 摘要。候选用确切 `ref` 读状态，当前指针用无 `ref` 查询，首次无当前配置时可得到 `CONFIG_NOT_ACTIVE`。用户确认调用 `ConfirmationAuthority.verify(e, config, expected_current, confirmation)`。`AuditPort.record(e, event)` 返回须与事件精确相等的 `AuditReceipt`。激活后独立读回 `ACTIVE` 和激活事件引用。 |
| 7 Ontop 与 C2 运行／适配器 `EXISTS`，场景部署 `PARTIAL` | `DeploymentResolver.resolve(configuration, connection) → Deployment｜None`。`OntopAdapter.validate(config, connection)`、`check(config, connection, binding)`、`execute(config, connection, binding, query, *, timeout)`。`C2Service.execute_semantic_query(e, request)`。`ScopeAuthority.resolve(e, context, request) → Scope｜None` | 运维装配已加载的不可变 Ontop 端点，运行仍由 C2 调用。验证绑定包含 `instance_ref`、`validation_ref`、`ontop_version`、`readonly_identity_ref`、`scope_proof_ref`，且配置、OBDA、TTL 与连接摘要相符。`QueryRequest(config, call_id, query)` 每次使用不同调用 ID，响应记录原 `call_id`、实际配置与 `scope_ref`。两条边共享确切配置，不共享单次调用 ID。 |
| 8 BE-08／协调 `EXISTS`，真实 C2 适配 `MISSING` | `IntegrationService.execute(e, asset_id, mapping_id)`。`ControlledQueries.describe(e, mapping_id, query_id)`、`execute(e, snapshot, authorization)`。`ResourceAvailability.is_available(e, resource)`。`QueryAuthorizer.authorize(e, request, dependency)`。`CompatibilityRegistry.find(e, dependency, version)`。`EvidenceWriter.append(record)` | 先读 A123/A6、A5、C1 及激活配置，构造确切 `DependencySnapshot`。`ExactCompatibility.proof_ref` 与 A6 `resolve_effective` 核验兼容。受控适配调用真正的 C2 固定计数，对照 `FixedQuery(query_id, digest, expected)`。BE-08 生成自己的 `call_id` 并追加同 ID 的证据，成功返回 `evidence_id`、快照和计数。当前 Port 缺关联传递，处理见 P0-04。 |
| 9 A4／B1 上下文 `EXISTS`，真实执行引用 `PARTIAL` | `A4Service.discover(e, query=DiscoverQuery())`、`get_context(e, asset_id, *, level=ContextLevel.SUMMARY, view=View.CONSUMER)`。`DiscoveryScope.asset_ids(e, view)`、`DirectAssociations.read_direct(e, asset_id, *, limit)`、`ExecutionReferences.read(e, version)` | 用同一 B1 `asset_id` 核验分类、Owner 裁剪、确切 B1 包、A6 消费视图。A4 只读消费经核验的 BE-08 依赖和兼容证明，可选已存在且有权披露的 `evidence_id`。执行证明缺失显示 `NOT_READY`。A5 普通关联是资产级，不能用于表示业务实例边。 |

实际签名依据 [B1](../../../backend/src/cognitive_platform/domains/b_cognition/b1_service.py)、[A123](../../../backend/src/cognitive_platform/domains/a_assets/a123_service.py)、[A6](../../../backend/src/cognitive_platform/domains/a_assets/a6_service.py)、[C1](../../../backend/src/cognitive_platform/domains/c_resources/c1_service.py)、[A5](../../../backend/src/cognitive_platform/domains/a_assets/a5_service.py)、[C2](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py)、[C2 值类型与 Port](../../../backend/src/cognitive_platform/domains/c_resources/c2_model.py)、[Ontop](../../../backend/src/cognitive_platform/domains/c_resources/c2_ontop.py)、[BE-08](../../../backend/src/cognitive_platform/be08_integration.py)、[A4](../../../backend/src/cognitive_platform/domains/a_assets/a4_service.py)及[A4 Port](../../../backend/src/cognitive_platform/domains/a_assets/a4_model.py)。

### 3.1 贯穿标识与证据

**建议。** 每次复跑分配一个专项 `run_id`，仅用于装配、报告目录和跨步骤交叉引用。保留 A1 `asset_id`、B1 `(domain, model, version, package_digest)`、A6 `request_id/lifecycle_revision/review_revision/review_ref`、C1 来源和资源修订、A5 `mapping_id/revision/approval_ref/structure_digest`、C2 `ConfigRef/activation_event_ref` 及 Ontop 实例与加载摘要。每次 C2 请求记录自己的 `call_id/scope_ref`。BE-08 另记录 `query_id/query_digest`、兼容与授权引用、证据 ID、结果摘要。若最终同意两层共用调用 ID，BE-08 生成该 ID 并经受信 Port 传递。若选择父子关联，则显式持久化映射。记录允许的非敏感引用和断言结果，隔离查询诊断只保存足以判定下推的脱敏结构。

## 4. P0/P1 缺口及最小处理

P0 阻断相应阶段二验收。P1 可独立推进，完成前应按项记录未验收范围。

### P0-01 A5 已保存修订与正式有效修订

**现场事实。** `a5_mapping.current_revision` 由 `create/revise` 的事务更新。省略 `revision` 时，`A5Service.get` 读该指针，写入的 `Snapshot.status` 仍为 `CANDIDATE`。C2 `PublicDependencies._observe` 先读取无修订的 A5 快照，再用该修订查 `UpstreamReadiness.mapping`，末尾再次读无修订快照。BE-08 `IntegrationService._observe` 同样从无修订 `get` 取快照。 [A5 仓储](../../../backend/src/cognitive_platform/domains/a_assets/a5_mysql.py) · [C2 依赖观察](../../../backend/src/cognitive_platform/domains/c_resources/c2_dependencies.py) · [BE-08 协调](../../../backend/src/cognitive_platform/be08_integration.py)

**具体影响。** 已激活配置基于正式 r1，保存未获批 r2 后，若 `mapping(e, id, 2)` 返回空，C2 会得到 `MAPPING_UNAVAILABLE`。`get_runtime_status` 的只读路径可投影为 `INVALIDATED`。查询或适用的状态转换路径取得审计回执后，可持久记录失效、清除当前指针，并在查询前拒绝。审计失败会中止相应状态提交。若 r2 已获正式证明，依赖指纹也会变化，r1 可变为 `STALE`。若两次观察之间保存草稿，还可能触发 `DEPENDENCY_CHANGED`。BE-08 可能因读到 r2、C2 仍返回对应 r1 的配置而得到 `CONFIGURATION_UNAVAILABLE`。同依赖失败时的 `last-good` 路径解决不了错误选择上游修订。 [C2 状态转换](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py) · [历史交接记录](../reports/BE-10_stage_closeout_and_handoff_20261123.md)

**建议，待 D01 决策。** A5 保留现有草稿读取语义，由 A5 权威给出受控的正式修订选择及证明，消费者按确切修订调用现有 `get/derivation_input`。C2 和 BE-08 对同一选择重复观察，区分无正式修订、明确撤销、不具可见权限及临时故障。避免把读失败或草稿当作撤销。若需要在 r1 继续服务时预验证未正式采用的 r2，应另确认“确切候选验证”入口与其授权。现有 `RuntimeKey` 只有资产与 Mapping ID，无法指定一个预发布修订。另一个可选的最小政策是“先采用 r2 再准备 C2”，其代价是 r1 到 r2 激活间可能存在已知不可用窗口，须明确签认。

**必测。** r1 正式有效且 `ACTIVE` → 仅保存 r2 草稿 → r1 状态、持久指针和 BE-08 消费保持有效。正式修订变更、确证撤销、观察期间切换分别有明确定义。预期需要基于 D01 决策。测试装配可用固定 r1 完成基础正例，仍须单列未修复的草稿漂移负例。

### P0-02 C1 结构与可用性证明

**现场事实。** C1 有连接和定位元数据，`Relational` 可记录注释，没有带列类型的受控结构快照和正式可用性状态。A5 `StructureReader` 验证库表、列及修订，C2 和 BE-08 各有不同的可用性消费 Port。`HELD/REFERENCED` 是供给方式。 [C1 值类型](../../../backend/src/cognitive_platform/domains/c_resources/c1_model.py) · [A5 结构校验](../../../backend/src/cognitive_platform/domains/a_assets/a5_validation.py) · [C2 契约](../../../contracts/BE-10_c2_runtime_provider_contract.md)

**建议，待 D02/D03。** C1 负责人提供或签认一个窄读取适配。离线从审核后的夹具清单取得结构。真库阶段从专项允许的事实表元数据生成规范类型并关联确切修订，独立验证键。把同一资源状态分别适配为 C2 的稳定证明引用和 BE-08 精确修订的布尔判断。权限拒绝与临时读失败需保持可区分。另分别验证错库、错列类型、来源修订推进、结构漂移、确认停用及凭据缺失。场景装配只使用公开 C1 服务，元数据预检单独授权。

### P0-03 A5 显式确认与 C2/Ontop 部署激活

**现场事实。** A5 当前无正式用户确认签发服务。C2 激活需要已验证候选、相符的 `expected_current`、受信确认、范围证明、上游复核及 G2 回执。Ontop Adapter 解析已经加载的部署，并比对配置、OBDA、TTL、连接摘要及部署绑定。原 PoC 命令可以生成固定工件和测试组件，当前没有把这些操作接到本场景 C2 持久指针的集成装配。 [C2 服务](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py) · [既有 PoC](../../../scripts/poc/be10/README.md)

**建议，待 D02/D03。** 在专项执行器中以当前有效依赖准备候选，导出精确工件，完成真实 Ontop `validate` 并启动本次私有 Endpoint。先用同一候选部署的专项探测核对固定查询结果和实际 SQL 下推，形成 `scope_proof_ref`。该探测是组件取证，最终技术验收仍走 C2 查询。受信解析器以确切工件、连接摘要、实例身份与范围证明形成固定 `Binding`，再调用 `C2Service.validate_runtime_config`。该方法做 ASK 并把返回绑定持久化，单凭 ASK 不能证明范围下推。激活会重核整个绑定，验证后若替换实例或补改证明，须用新候选重新验证。对照当前指针确认验证动作未切换，再由 A5 确认提供方签发绑定配置、预期当前指针及操作者的确认，由 C2 提交。离线或隔离替身是否允许模拟确认、审批和审计由 D02 决定，审计接收当次精确事件，落地指针另外核对。验证伪确认、错误指针、并发切换、错摘要、坏候选及审计故障。

### P0-04 BE-08 真实 C2 消费与证据关联

**现场事实。** C2 已提供 `get_runtime_status` 与 `execute_semantic_query`。BE-08 `ControlledQueries.describe` 未传 `asset_id`，`execute` 未收到协调层生成的 `call_id`。`QueryAuthorization` 包含 `proof_ref/data_scope_ref`，C2 自己根据确切 `QueryRequest`、委托上下文及有效期取得 `Scope`。`RuntimeConfiguration` 的 `config_id/revision` 是字符串，C2 引用由 `RuntimeKey`、整数修订、摘要构成。`EvidenceWriter` 只有追加。历史真库写入器为一次性装配，当前未见可复跑的写入及授权读回适配。 [BE-08 调用方契约](../../../contracts/BE-08_abc_integration_version_consumption_contract.md) · [C2 提供方契约](../../../contracts/BE-10_c2_runtime_provider_contract.md)

**建议，待 D04。** 最小专项让适配器绑定一个受信的 B1 资产和 Mapping，固定 `query_id` 与严格 `Query` 投影的规范摘要。`describe` 通过 `RuntimeKey` 读 `ACTIVE` 状态，构造可复核的 `config_id`、十进制修订字符串、摘要和 `validation_ref`。若需泛化到多个资产，明确把 `asset_id` 加到调用方契约。由 BE-08 将内部生成的 `call_id` 经受信 Port 向下传递，或选用可读回的父子关联。签认 `data_scope_ref` 与 C2 返回 `scope_ref` 的等价或受信映射，并令 G1 重新校验完整请求。如同一范围凭证必须绑定调用 ID，授权 Port 也须能获得受信请求上下文。适配器从真实 C2 结果取类型、数量和配置，校验范围与请求绑定后才构造 `QueryExecution`。固定预期、证据 ID 或授权引用都不得作为伪造查询结果的输入。

校验顺序为 `describe → 兼容及授权 → C2 执行一次 → 复核依赖与许可 → 追加证据 → 独立读回`。建议复用现有 BE-08 DDL，补专项最小事务 writer。用独立只读验证按 ID 对照，或由 BE-08 提供受权读 Port 给 A4。证据写入结果不明时查同一 ID，禁止重发查询。验证结果错配、范围错绑、证据提交失败和不重复执行。

### P1 A4 完整投影、运行边界和正式联验证据

- **A4。** 先完成进程内 B1 `SUMMARY/STANDARD`、权限裁剪和停用降级断言。接 `ExecutionReferences.read` 时只组合授权后的 C2 当前或确切历史状态和 BE-08 兼容证明。缺失证明返回 `NOT_READY`，证据 ID 单独校验权限。A5 普通关联若纳入专项，需 A5 提供真实只读投影和明确可见资产种类。A4 当前限 B1，业务两条边由 C2 查询。 [A4 契约](../../../contracts/BE-09_a4_discovery_context_contract.md)
- **运行边界。** 两次受控调用覆盖目标业务链，分别保留调用 ID 与返回前复核。若必须在单请求、同一数据库快照内返回三实体，由负责人决定受控形状及一致性要求。当前无跨域事务或一致性租约。JDBC 超时取消、并发负载、正式撤销竞态均记录为待正式取证。 [C2 运行约束](../../../contracts/BE-10_c2_runtime_provider_contract.md)
- **正式 D/G。** D1/D2/D3、G1 企业身份与历史证明、G2 持久审计由对应负责人交付。阶段二可凭批准替身完成技术验证。需要正式 BE-10 或项目端到端签收时，D/G 真实缺口升级为该验收的阻断项。 [BE-10 联合交接](../reports/BE-10_s3_cross_module_integration_report_20261123.md)

## 5. 测试替身边界

| 模块或证明 | 阶段二可提请批准的测试适配 | 必须真实或才能取得的结论 |
|---|---|---|
| F | 无页面专项入口只做测试编排，提供固定业务操作和测试 Application 身份引用 | 正式 F 意图理解、应用发布、真实客户端授权与 F 运行验收须真实 F。这些能力不计入阶段二 |
| D | 测试驱动构造受控 `QueryRequest`，直接经 C2 公开 Port 调用。收集测试关联记录 | 正式 D1 校验、D2 分派、D3 写入和重试必须用真实 D。BE-08 证据保持其自身用途 |
| G1 | 注入 `IdentityProvider/PolicyProvider`，运行真实 BE-02 `AccessControl`。测试 `ScopeAuthority` 绑定双身份、完整请求、有效期、源/目标集合与范围引用。可另模拟责任目录、审核时证明、A4 枚举和 BE-08 授权 | 模拟条件下可证明代码拒绝、给定范围生成及真实 SQL 下推。企业身份链、真实策略、审核时权限、撤销协议及实际权限联合验收须真实 G1 |
| G2 | 注入 `AuditPort`，按确切事件返回测试回执，覆盖拒绝、错配和丢失。测试回执独立标注 | 可验证 C2 回执依赖及本地指针对账。真实 G2 交付、持久事件读回、外部幂等与正式对账须真实 G2 |
| 上游关键权威 | 经同意可在测试装配提供固定的 A5 正式修订／确认、C1 可用性、确切兼容登记。实际 B1、A123、A6、C1、A5 应用服务继续使用 | 替身只能支持隔离技术结论。正式发布、置停、确认和兼容决策须回到各自权威。普通草稿不得通过替身被默认为正式 |
| 仓储和 Ontop | 离线环节可用受控内存仓储、测试传输或引擎替身，按项记录 | 真实隔离集成使用各域真实 MySQL Repository、C2 真实仓储、BE-08 真实证据写入和真实 Ontop。用真实 C2 响应验证 BE-08。固定返回值、回环假 HTTP 响应或手工直接 SPARQL 只可产生对应离线或组件专项证据 |

隔离技术签收应列出真实部分、全部替身和遗漏项。正式 `POC-ONTOP-01`、BE-10 整体、`BE10_E2E` 与 `ABC_BACKEND_E2E` 按各自任务书门槛另行签收。 [BE-10 签收条款](../BE-10_c2_relational_semantic_virtualization_backend.md) · [BE-02 安全契约](../../../contracts/BE-02_g1_security_contract.md)

## 6. 第二阶段执行方案

**以下命令和文件是下一阶段建议。当前阶段未创建对应源码、夹具或执行器，也未执行命令。**

### 6.1 离线集成

1. **取得执行范围。** 项目负责人确认 D01–D04 的适用决定、离线替身及代码白名单。清点并固定 Git HEAD 与 BE-09/10 工作区文件摘要，避免复跑使用不同实现。核对两个原件摘要、验收投影以及四条预期链。
2. **建立夹具与独立断言。** 从原件复制明确投影，断言首尾、数量、键唯一性和引用完整。独立期望用静态表和事实查询双重对照。设定测试应用、VIP、KEY、全量、管理及负测主体，形成窄授权夹具。装配各真实 Application Service，离线仅替换仓储、Ontop 传输及获准权威。
3. **执行成功链和负例。** 按矩阵先建立 B1/A123/A6/C1/A5，在内存仓储通过真实 C2 API 派生与验证，核对工件摘要、`PREPARED → VALIDATED → ACTIVE`、独立绑定、查询编译、同依赖坏候选、草稿与正式修订、越权、范围撤销和证据错配。另执行 BE-08 一次查询/一次追加及 A4 读上下文。凡遇到未签认的语义用例，记录 `BLOCKED` 与原因。
4. **固定运行入口。** 建议新增 `backend/tests/contract/test_abc_val_scenario.py`，采用已有 pytest 与 in-memory fixtures。以下模板在专项文件获准建成后运行。只选定离线目录，测试输出写独立临时目录。

```powershell
$env:PYTHONPATH = (Resolve-Path ./backend/src).Path
$env:PYTHON_DOTENV_DISABLED = '1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$env:PYTEST_ADDOPTS = ''
$env:PYTEST_PLUGINS = ''
& ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider backend/tests/unit backend/tests/contract
```

记载选中用例、断言、退出码及使用的替身。单独运行时将最后两个目录替换为该专项契约文件。`backend/tests/integration/test_mysql_connection.py` 为直接连接用例，离线入口不收集 integration。检查离线装配缺少连接工厂与真实传输时仍能运行，且无实库凭据注入。

### 6.2 真实隔离 MySQL 和 Ontop

1. **先确认方案与门禁。** 提交新专项的 `GATE-DB`、`GATE-CREDENTIAL`、`GATE-ONTOP`，并单列 SQL 诊断取证权限。如使用真实 G1/G2/D，另交对应联合验证授权。列出隔离实例地址、预期 UUID、非生产证明、版本、两个新 schema 和本次账号清单、逐表权限、DDL/种子 SHA-256、端点监听与网络隔离、退出和恢复操作。历史 BE-08/10 隔离账号已锁定，BE-10 专项 Ontop 已停止，旧对象的恢复、重用和清理均不在本方案的默认执行范围。 [历史 MySQL 终态](../reports/BE-08_s2_db_execution_report_20261123.md) · [历史 Ontop 终态及门禁](../reports/BE-10_s2_ontop_poc_report_20261123.md)
2. **获准后只读预检。** 校验实例 UUID、目标库/账号不存在、应用账号实际身份、组件版本和空闲监听位。建议沿用已验证的 MySQL 8.4.11、Ontop 5.5.0、Connector/J 26.10.0 组合，运行时再取证。出现目标冲突、版本显著偏离、摘要不符、权限过宽或无法隔离时停止该环节。凭据由获准渠道短期注入，回执中只保留身份引用。
3. **建立新的隔离数据。** 将七份域迁移按矩阵涉及的顺序显式应用到元数据 schema，至少保证 A123 在 A6 前。将专项 DDL/种子应用到事实 schema。迁移及种子权限只给获准 DDL/准备账号，域应用账号按各自表最小权限分离，C2 的事实 JDBC 账号只授三表 `SELECT`，另配独立只读对照。校验两库的实际隔离、行数、键和三表引用，核对不得写事实和越库读取的预期拒绝。
4. **用真实服务形成同一次配置。** 通过各域公开服务登记读回引用链，生成 C2 候选、记录产物摘要，在批准的私有端点加载确切工件。按 P0-03 先取固定范围探测与实例绑定，再由 C2 验证。比较验证前后的当前指针，首次无指针时应维持该状态。显式确认以激活前实际读回的预期指针为准，提交后跨连接核对 `ACTIVE` 和激活凭证。可参照现有组件执行器的隔离机制。旧脚本固化了旧库、端口和夹具，本场景需要独立装配。 [既有专项执行器](../../../scripts/poc/be10/isolated_run.py)
5. **查询和消费对账。** 在同一配置执行 `2.3`，验证真实结果、类型、次数、查询前拒绝或返回前撤销。实际走 BE-08 计数和证据 writer，独立读回关联 ID、版本和结果摘要。用同依赖的第二候选触发坏配置，复核现有指针仍可查询。另进行正式上游版本变化和撤销测试，旧配置应停止消费。读取 A4 上下文和已接的证明投影，确认过程无业务写入。
6. **可复跑入口。** 建议提供 `scripts/poc/abc_val/isolated_run.py`，为该场景单独实现只读预检、显式执行许可参数、目标摘要检查和终态回执。每次新建经过审批的运行目录、隔离库与账号，不将上一次用例的成功当作本次证据。拟用下列命令形式，参数名、清单文件及运行入口待第二阶段实现审查。独立真库测试如实现为 pytest，建议用专属 `ABC_VAL_REAL=1` 联合明确目标检测，默认跳过，执行器只选择专项测试。

```powershell
& ./.venv/Scripts/python.exe -B -m scripts.poc.abc_val.isolated_run <本次新运行目录> --manifest <本次批准的隔离清单> --approved-isolated-run
```

### 6.3 停止、回滚与留证

| 情形 | 处置和证据 |
|---|---|
| 预检、版本、权限、摘要或目标不符 | 停在变更前。保留不含凭据的差异，按最新批准范围决定能否重试 |
| DDL 或种子部分完成 | 回滚尚未提交的 DML。MySQL DDL 可能隐式提交，记录已创建对象和最终行数。在预批准处置内锁定仅本次新建账号，保留隔离对象供核对。删除、清空、再次解锁另行授权 |
| 候选部署、验证、确认或审计失败 | 停止本次候选进程，移除本次临时绑定，核对候选状态和实际指针。旧配置仅在依赖一致且仍有效时保留。上游撤销或漂移后通过正常校验与重新激活恢复。当前无通用手工回滚 API，禁止直接改指针 |
| 查询、证据写入或提交确认失败 | 停止受影响路径，按确切 `ConfigRef`、确认引用、A6 `request_id` 或 BE-08 `call_id` 独立读回判断提交结果。G2 的 `ACTIVATION_AUTHORIZED` 回执只表示授权，须与 C2 实际指针对账。证据不明时不得以重复执行业务查询恢复 |
| 成功终态 | 停止仅本次启动的组件，解除临时凭据注入，按批准范围锁定新账号。按清单核对残留对象和端点终态，保留版本、输入与工件摘要、执行和对照结果、脱敏 SQL 下推及证据关联回执 |

### 6.4 建议可编辑范围

| 路径 | 建议用途 |
|---|---|
| `backend/tests/contract/test_abc_val_scenario.py`、`backend/tests/integration/test_abc_val_isolated.py`、`backend/tests/fixtures/abc_val/` | 新增专项契约、真库受控入口及三表夹具/独立期望 |
| `scripts/poc/abc_val/` | 新增专项运行、预检、源字段对照、真实私有 Ontop 装配和脱敏结果收集。并行保留既有 BE-05/10 PoC |
| A5、C1、C2、BE-08 相关 `backend/src/cognitive_platform/` 文件和对应 `contracts/` | 仅在 D01、D03、D04 确认后，开放必要的正式修订消费、结构与可用性、部署证明、真实受控适配和证据读回的最小改动。按模块分别签认文件与写入权威 |
| `docs/development/validation/` | 独立保存阶段二结果与回执索引，运行临时产物和凭据使用批准的隔离路径 |

此表为建议白名单。第二阶段仍以进程内公开服务为入口，现有 DDL 优先复用。如必须新增持久表或迁移，按差异单独确认。正式前端、产品页面、共享配置和 D/G 团队实现由其各自授权管理。

## 7. 待项目负责人确认

| 决策 | 建议与影响 |
|---|---|
| **D01 A5 正式修订语义** | 由 A5 提供确切正式读，C2 与 BE-08 使用同一选择口径。确定候选验证与正式发布的先后、是否允许发布切换窗口，以及 r2 草稿、正式推进、撤销、故障的语义。这决定 P0-01 负测的通过预期 |
| **D02 权威与替身** | 逐项批准 F/D 测试驱动、G1/G2 Port、A5 确认/正式状态、C1 可用性、审核时证明和兼容登记的测试来源、作用域及可签结论。批准前完整离线闭环仍阻塞。正式联验另行对接真实提供方 |
| **D03 数据与隔离装配** | 确认现有 12 行投影、隔离 DDL 的键约束、按两跳拆两次调用、B1 逻辑键、IRI 模板和 C1 供给方式。确认 C1 结构取数权威、C2 真部署装配归属，随后单批审批真库、凭据、端点与诊断范围 |
| **D04 BE-08 读、执行与证据契约** | 确认固定 `COUNT`、查询摘要口径、`ConfigRef` 映射、同一调用 ID 或父子关系、`data_scope_ref` 比对、写入及授权读回责任。决定是否让 `describe` 显式接收资产标识 |
| **D05 阶段签收与页面开放** | 分开签收离线、带指定替身的真实隔离技术链、正式 D/G 联验。指定第三阶段是封闭的隔离验证界面还是面向真实主体。后者依赖正式身份、权限、审计与适用 D 消费链 |

## 8. 第三阶段前置条件及最小操作

仅在第二阶段已签收同场景真实隔离链后开放第三阶段开发权限。需有可复跑的独立数据库对照、C2 真实激活指针及 Ontop 查询、BE-08 证据读回和负测证据。验证 API 先签认可信身份、错误和授权边界。封闭隔离界面如需使用阶段二替身，沿用已批准身份范围并明确显示测试证据性质。对真实主体开放需正式 G1/G2 及适用的 D 调用链。

| 验证界面 | 所需真实后端入口及验证操作 |
|---|---|
| 最小配置端 | 按授权读 B1 确切包、A1/A6 及 C1 修订、A5 Mapping 与正式证明。通过 A5 `validate/create/revise` 校验及保存草稿，通过 C2 控制面发起准备和验证，提交由 A5 权威签发的确认并查看实际激活状态与指针。工件导出只经受信运维入口。验证保存草稿、仅验证候选、显式激活各自对当前指针的影响 |
| 最小应用查询端 | A4 已有 `GET /api/a4/assets` 与 `GET /api/a4/assets/{asset_id}/context`，可信请求装配待完成。验证 API 只封装批准的固定业务操作，通过受控 C2 消费入口执行客户→订单及订单→成品，真实应用入口按 D 契约分派。验证共享成品时两主体的不同结果和拒绝 |
| 最小证据面板 | 只读 C2 当前和确切历史状态、BE-08 受权证据读回及适用的 G2/D3 引用。展示调用关联、实际版本、结果分类和可披露证明。核对成功、拒绝、旧版本与证据权限裁剪。当前 BE-08 公开 Port 只有追加，读接口属前置交付 |

本节仅给验证操作和所需接口。第三阶段不由本文件自动启动。

## 9. 阶段验收标准

| 范围 | 通过条件 | 本轮状态 |
|---|---|---|
| **阶段一方案** | 原件和三表预期可追溯。逐项核对真实签名。明确 P0/P1、假设、负责人、替身、隔离步骤、门禁及停止条件。只有本 Markdown 新增 | 本文件已交付，D01–D05 待确认 |
| **阶段二离线** | 在新运行目录按单一入口执行。真实应用服务和对应替身可列举，正常链及范围、草稿、失效、确认、证据负测满足已签认语义。有入口、回执和退出码 | `NOT_RUN`，完整离线环节等决策及专项装配 |
| **阶段二隔离技术链** | 同一次运行从真实上游公开服务、持久化 A5/B1/C1/A6 依赖、实际 C2 激活、真实 Ontop 两条边及范围下推，到 BE-08 证据独立读回。可对照四条链和两个委托范围。复跑用新获准隔离对象，回执记录全部替身与失败边界 | `BLOCKED / NOT_RUN`，待离线通过、适配就绪及专项批准 |
| **正式联合验收** | 对应任务独立核对真实 G1/G2、真实 D2/D3、撤销及实际 SQL 约束、状态指针、证据故障和 A4/BE-08 消费，由各权威负责人签认 | `BE10_E2E=BLOCKED`。`ABC_BACKEND_E2E=NOT_RUN` |

**停止点。** 本次任务到阶段一文件核验结束。阶段二执行及其环境接入、阶段三验证 API 与页面均等待单独启动。


## 附录 D01—D05决策附录与最小实现差异分析

**2026-11-23｜只读核验｜建议待确认**

本附录细化正文 `7 的待决策事项。源码判断以 `master`、`HEAD 6cb8a7e` 和当前工作区 BE-09/10 交付为准。现场核验限本地文件，阶段二、三未启动。

### D01 A5 一键发布并启用

**建议决策。** 一个明确的「发布并启用」动作可以触发后端依次发布 A5 修订、准备并验证 C2 候选、以可信确认显式激活。**当前代码已有 C2 的分步入口，尚无可调用的一键链路。** 建议 ABC-VAL 首版采用先正式发布、再验证与启用的最小路径，允许可见的「已发布、待启用」窗口，是否接受这一窗口由负责人决定。保存草稿不影响正式运行。正式依赖变化后旧配置停止消费，新配置须重新准备、验证和激活。候选验证只产生验证结果。 [BE-10 确认决策](../BE-10_c2_relational_semantic_virtualization_backend.md) · [C2 提供方契约](../../../contracts/BE-10_c2_runtime_provider_contract.md)

#### 现有支持与缺口

| 环节 | 现场事实 | 对一键操作的影响 |
|---|---|---|
| A5 保存及读取 | `create/revise` 事务原子追加不可变 `CANDIDATE` 快照并推进 `a5_mapping.current_revision`。无修订参数的 `get` 读该保存指针。可用 `get(revision=...)`、`derivation_input(revision=...)` 读确切修订。`validate` 只做静态校验 | 缺发布命令及独立正式选择。C2、BE-08 都从保存指针读起。仅补就绪证明仍不能隔离草稿 |
| C2 准备及验证 | `prepare_runtime_config(evidence, key)` 的 `RuntimeKey` 只有资产和 Mapping ID。准备时观察当前正式依赖、分配候选，可令异依赖旧配置 `STALE` 并清空指针。`export_candidate` 要求 `c2.provision`。`validate_runtime_config(evidence, ref)` 解析已加载的部署绑定并做 ASK，通过后只写 `VALIDATED` | 分步接口可消费正式 r2，当前无法指定尚未正式采用的 r2 预验证。ASK 只探测端点，实际 SQL 范围下推须另行取证并固定 `scope_proof_ref` |
| C2 激活 | `activate_runtime_config(evidence, ref, expected_current=..., confirmation=...)` 要求动作授权、确切确认、预期指针、已验证候选、有效依赖及绑定。取得匹配的 G2 回执并复核后提交本地指针 | 缺 A5 侧可信确认提供方和固定编排。C2 比对配置和预期指针，操作者真实性、意图、失效和重放限制由 `ConfirmationAuthority.verify` 的可信实现负责 |
| 状态与证据 | `get_runtime_status(evidence, key, ref=None)` 支持当前或确切历史。只读时可投影 `STALE/INVALIDATED`，控制或查询链路可取得回执后持久化失效 | 发布结果、候选状态、C2 实际指针和审计回执分开核对。`ACTIVATION_AUTHORIZED` 仅说明已获准提交，实际切换以持久指针读回为准 |

[A5 服务](../../../backend/src/cognitive_platform/domains/a_assets/a5_service.py) · [A5 仓储](../../../backend/src/cognitive_platform/domains/a_assets/a5_mysql.py) · [C2 依赖观察](../../../backend/src/cognitive_platform/domains/c_resources/c2_dependencies.py) · [C2 服务](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py)

#### 最小调用顺序与确认

1. **预览并明确确认。** 用可信身份读取 r2、摘要、正式 r1、已知依赖和当前运行引用，显示拟执行动作及切换影响。用户点击「发布并启用」时记录操作 ID 和明确意图，绑定操作者及适用的委托身份、动作、资产、Mapping/r2 及摘要、预期正式 r1、依赖快照、预期运行指针、有效期。保存、仅校验和仅验证都无法签发该意图。客户端自报身份、布尔字段及运维账号均不能替代用户确认。
2. **A5 推进正式修订。** 在 A5 自身事务内比较预期正式修订，复核权限及确切 r2，提交独立正式指针及操作关联。保存指针继续表示草稿。C2 和 BE-08 用同一个受权正式读取选出精确修订，并在关键点复核。保存 r3 草稿不影响正式 r2。随后发生正式修订切换、撤销或依赖漂移时停止本次操作。
3. **C2 准备并验证。** 通过 C2 公开入口准备新配置。拥有独立 `c2.provision` 权限的可信运维装配导出确切工件、加载私有 Ontop、形成实际 SQL 范围证明和不可变部署绑定。C2 再通过自己的验证入口持久化该绑定。正式 r2 与旧配置依赖不同，准备时 r1 可能已被标为 `STALE` 并清空指针。现有链路不能承诺 r1 连续服务到 r2 启用。 [Ontop 绑定检查](../../../backend/src/cognitive_platform/domains/c_resources/c2_ontop.py)
4. **签发确切确认后显式激活。** 如负责人允许首次明确意图授权受限的后续动作，可信提供方在验证通过后，仅为该操作产生的确切 `ConfigRef`、预期当前指针和同一操作者签发确认。验证初始预期及本次可证状态转换。若本次准备使预期的 r1 失效，可将激活的预期指针绑定为 `None`。现有 prepare 没有前序指针或操作转换回执，需要加窄前置比较和回执，或同等的受权读回。看到空指针本身不足以证明是本操作清空。出现独立并发切换、证据不足、过期、撤销或配置改变时停止，要求新的可信确认。若授权规则要求用户在确认时已看到确切 `ConfigRef`，则先验证再安排一次明确启用确认。
5. **提交及对账。** 独立调用现有激活服务并读回确切配置与当前指针。成功须同时证明 A5 已正式发布 r2、C2 已激活匹配配置。相同操作 ID 重入先对账，再决定能否继续，避免重复发布、生成候选或切换。建议记录发布、验证、激活及失败步骤，便于恢复，不引入通用工作流。

若要求 r2 验证失败时 r1 仍可服务，则须在正式发布之前增加**按确切候选修订验证**的受控入口，隔离预验证与线上消费。切换时再核对实际正式依赖、审批与工件完全一致，并显式激活。预验证可缩短正式切换后的等待窗口。跨 A5、C2 原子切换或零中断仍需要另外的设计。

#### 事务与失败恢复

A5 正式发布与 C2 准备、验证、激活分别提交。C2 的 MySQL 仓储按同一运行键锁住本地槽位，激活核对上游状态及外部部署、审计。A5、Ontop 和 G2 不参加同一个数据库事务。恢复按本次操作与精确引用对账，不能将局部失败等同于全链回滚。 [C2 仓储](../../../backend/src/cognitive_platform/domains/c_resources/c2_mysql.py) · [BE-10 交接](../reports/BE-10_stage_closeout_and_handoff_20261123.md)

| 失效点 | 建议恢复与证据 |
|---|---|
| A5 发布冲突或提交不明 | CAS 拒绝即停止后续。提交不明按操作 ID、正式指针和 r2 快照读回。r2 仍是草稿时 r1 按原正式依赖消费 |
| r2 已正式发布，C2 准备、加载或验证失败 | 记录「已发布、未启用」、候选状态、失败步骤和原指针处置。确认上游已改变时 r1 不可作为 last-good。对账后若原确认和快照仍有效，可补做失败步骤。若恢复 r1，须由 A5 作新的正式采用并经 C2 重新验证和激活 |
| 校验后漂移、确认无效、竞争或重放 | C2 按 `DEPENDENCY_CHANGED`、`ACTIVATION_CONFLICT` 等拒绝。不给旧确认改绑新的候选或指针。重新观察，按需重新确认。撤销与暂时不可用分别对待 |
| G2 回执失败或 C2 提交结果不明 | G2 失败可阻止 C2 提交。也可能保留授权回执但 C2 尚未提交。按操作 ID、确认引用与确切 `ConfigRef` 对账后决定重试 |
| 同依赖坏候选 | 当前指针仍有效、依赖相同且实例复核通过时可保留 last-good。单独覆盖正式 r1→r2 漂移后禁止回退 |

验收至少覆盖草稿隔离、只验证不切指针、真实正式变化后旧配置拒绝、可信确认与伪造／重放、并发唯一胜出、审计与提交失败、同依赖 last-good、撤销后禁止回退。现有 C2 测试覆盖局部分支，关联到正式发布和同一个操作仍须补测。 [C2 单元用例](../../../backend/tests/unit/test_be10_c2_runtime.py)

### D02 可替换的 F/D/G 轻量测试适配

**建议决策。** 仅在 ABC-VAL 受信装配处注入测试实现，复用现有类型和 Port。当前未见正式 F/D 服务或正式 G1/G2 提供方。实际 BE-02 `AccessControl`、域服务、C2 权限与查询校验均保留。专项启动器固定替身，浏览器和业务请求无法切换。 [BE-02 安全契约](../../../contracts/BE-02_g1_security_contract.md) · [C2 Port](../../../backend/src/cognitive_platform/domains/c_resources/c2_model.py)

| 边界 | 最小替身 | 替换与签收边界 |
|---|---|---|
| F | 专项驱动只提交固定业务操作、参数和受信测试 Application 引用。可串接两条单跳查询 | 后续由真实 F 提供应用身份及正式 D 调用。测试不覆盖意图解析、会话、应用发布或正式令牌 |
| D | 驱动构造严格的 `QueryRequest` 并调用真实 `QueryProvider`，保留单次调用 ID 和错误 | D1/D2/D3 后续接投入参校验、分派和执行证据，C2 消费契约继续沿用。专项记录和 BE-08 证据按自身来源存放 |
| G1 | 测试 `IdentityProvider/PolicyProvider/ScopeAuthority` 识别固定主体，以双身份交集签发绑定完整请求、有效期、源和目标的范围。提供拒绝、撤销、错绑、过期分支。审核时证明、责任目录、兼容登记另标替身 | 可验证给定授权下的拒绝、查询构造和实际 SQL 下推。正式 G1 接入后另验真实身份、实际授权、历史审核及撤销 |
| G2 | 注入 `AuditPort` 返回与当次事件精确匹配的测试回执，覆盖故障和错配 | 正式 G2 负责持久读回、幂等、保留和对账。测试回执能验证 C2 协议与本地指针，不能签收正式审计 |

### D03 长期复用的 ABC-VAL Demo 环境

**建议决策。** 长期复用场景定义、隔离拓扑及初始化程序。验收使用新的可识别运行代次，Demo 可保留一个已核验代次展示。重置默认创建并切到新代。当前 `deployment/` 无部署文件，历史 PoC 执行器固化旧库、账号和夹具，不能直接作为本 Demo。 [历史 PoC](../../../scripts/poc/be10/isolated_run.py) · [历史专项门禁](../reports/BE-10_special_gate_request_20261123.md)

- **环境。** 采用专用非生产 MySQL 或经批准的隔离实例，元数据与三表事实使用两个独立 schema。每代清单记录 UUID、运行 ID、确切对象、组件版本、端点和负责人。部署私有 Ontop，单独 JDBC 账号只有本代三表 `SELECT`。域应用、DDL/种子和独立读回按最小权限分离。凭据短期注入，验证接口及测试授权提供方只在受控 Demo 装配中启用。
- **初始化。** 固定正文的 SQL、TTL 摘要、12 行三表最小投影、独立预期、迁移摘要、逻辑模型键和 IRI 模板。先预检实例、目标冲突、权限、端点和工件。显式应用域 DDL 和种子，通过公开服务登记并生效，记录本代实际 `asset_id`、修订、配置与读回证据。初始化重入只接受已有且一致的本代对象。半成品按上次回执处理或另建一代。应用启动不隐式迁移或播种。
- **重置及数据复用。** 新代重建同一三表事实与元数据，用独立对照和受权冒烟确认后再切换 Demo。停止已登记的旧代流量与组件，归档脱敏回执，按批准处置锁账号。清理库、卷和账号或再次解锁必须针对确切对象取得授权。历史 BE-08/10 环境及凭据不进入默认装配。种子业务键和 IRI 可复用，各代重新取得实例、配置、范围和执行证据。

### D04 BE-08 真实 C2 消费的最小选择

**现场事实。** BE-08 生成 32 位十六进制 `call_id`，成功时用同一值作为 `evidence_id`，证据失败也返回含该 ID 的 `EVIDENCE_UNAVAILABLE`。现有 `ControlledQueries.execute` 未接收该 ID，`describe` 只有 Mapping ID 和查询 ID。`QueryAuthorization` 有 `proof_ref/data_scope_ref`，C2 返回实际 `scope_ref`。历史隔离 writer 验证了事务与读回，仓库当前有写入 Port 和 DDL，尚无可复跑的正式适配。 [BE-08 源码](../../../backend/src/cognitive_platform/be08_integration.py) · [证据 DDL](../../../scripts/migrations/be08/001_create_be08_runtime_evidence.sql) · [历史 S2](../reports/BE-08_s2_db_execution_report_20261123.md)

**建议决策。** 本专项为适配器绑定一个受信 `RuntimeKey` 和固定 VIP 订单类 `COUNT`。采用**一个调用 ID 贯穿 BE-08 和 C2**，保持 C2 查询入口及 BE-08 证据表不变。

1. BE-08 与 C2 都使用 D01 的正式修订。`describe` 用受信绑定的运行键读 C2 当前 `ACTIVE`，核对资产、Mapping 及确切依赖。建议以运行键规范编码的 SHA-256 为 `config_id`、十进制修订字符串、原配置摘要及验证引用建立可复核投影。另固定严格 `Query` 的规范摘要及查询 ID。此编码和查询口径由契约签认。
2. 给 `ControlledQueries.execute` 增加关键字 `call_id`。为 `QueryAuthorizer.authorize` 提供同一 `call_id` 和确切配置投影，以便授权方及受信适配按同一规则构造完整 `QueryRequest`。BE-08 的前后授权观察使用同一请求标识。专项建议 C2 `scope_ref` 与 BE-08 `data_scope_ref` 相等。若正式 G1 交付采用不同引用，需有可信的一对一映射。C2 独立验证双身份、确切请求和实际范围。
3. 调用真实 C2 一次。核对实际 `call_id`、完整配置及依赖、`scope_ref`、一行 `xsd:integer` 和无后续分页，再转为 `QueryExecution.counts`。`(1,)` 仅是独立断言。BE-08 复核依赖和授权，按实际结果计算摘要。错绑按约定的拒绝或失败原因收敛，输入中的预期值和授权引用不替代 C2 回执。
4. 由 BE-08 所属最小事务 writer 追加一次，独立读回同一 ID 的版本、授权引用和结果摘要。现行 DDL 有 `authorization_ref`，无独立 `scope_ref`。优先由受信授权端通过该引用读回关联范围。持久化范围引用如另有硬要求，先签认证据投影。提交不明只查同一 ID，不自动重发查询。此关联 ID 本身不提供跨请求去重。

[BE-08 消费契约](../../../contracts/BE-08_abc_integration_version_consumption_contract.md) · [C2 查询契约](../../../contracts/BE-10_c2_runtime_provider_contract.md)

### D05 配置端、查询端和证据面板最小接口

| 验证入口 | 最小操作与结果 | 现有能力及差异 |
|---|---|---|
| 配置端 | 读草稿、正式修订、C2 当前及确切候选。校验和保存草稿，提交明确「发布并启用」，按操作 ID 读回实际状态。返回 A5 正式修订、C2 真实配置及「已发布未启用」等分态 | A5/C2 内部读、校验、保存、验证已有。补 D01 正式读写、确认编排和受权操作状态 |
| 查询端 | A4 发现及上下文。两种固定受控操作读取客户订单与订单成品。仅接收允许的筛选参数和分页，返回调用 ID、结果、实际版本及稳定错误 | A4 两条 GET 已挂载，可信请求依赖默认关闭。C2 有内部单跳 Provider。补封闭验证 API 与受信装配。面向真实主体时经适用 D 调用 |
| 证据面板 | 按授权查询确切 `operation_id/call_id`。展示 A5 发布、C2 启用状态、实际版本、结果或错误、BE-08 证据及可见 G2/D3 引用 | C2 有只读状态。BE-08 缺受权读回，A4 缺真实执行引用，D3/G2 由各域交付。隐藏凭据、底层连接、实际范围及无权证据 |

第二阶段真实技术链签收后再设计轻量 API 和验证界面。封闭 Demo 可用获准装配，面向真实主体的入口以正式身份、范围、审计及 D 调用链就绪为准。 [A4 REST](../../../backend/src/cognitive_platform/domains/a_assets/a4_rest.py) · [A4 契约](../../../contracts/BE-09_a4_discovery_context_contract.md)

### 最小补缺文件清单

以下均为获批后的编辑候选。`domains/` 路径位于 `backend/src/cognitive_platform/`。涉及正式修订和接口变化，先由对应负责人签认。

| 决策 | 现有文件与最小差异 | 候选新增工件 |
|---|---|---|
| D01 | `domains/a_assets/a5_service.py`、`a5_mysql.py`，必要时 `a5_model.py` 增独立正式读取及发布。`domains/c_resources/c2_dependencies.py` 改消费确切正式修订。`c2_service.py` 只补必要的前置比较／可核验回执。BE-08 的正式选择并入 D04 | A5 所属窄发布编排与确认适配。正式指针／操作记录方案签认后新增增量迁移 `scripts/migrations/a5/002_add_a5_release.sql`，保留原候选迁移。补 BE-05/10 契约、并发及恢复负测 |
| D02 | 复用 BE-02、C2、A4、BE-08 Port，替身不进入正式运行装配 | `backend/tests/fixtures/abc_val/`、`backend/tests/contract/test_abc_val_scenario.py` 的测试授权、审计与驱动 |
| D03 | 复用七份域迁移、种子和 TTL、历史 PoC 的预检与脱敏机制 | `scripts/poc/abc_val/` 专项装配、清单及初始化／重置说明。共享专项场景夹具与独立预期。C1 结构和可用性、C2 部署适配先在专项边界构建，正式提供方另签文件 |
| D04 | `backend/src/cognitive_platform/be08_integration.py`、`contracts/BE-08_abc_integration_version_consumption_contract.md`、现有 BE-08 测试。增受信调用关联，保持 C2 查询入口 | BE-08 归属的窄查询适配、事务 writer 和受权 reader。优先复用现有证据 DDL |
| D05 | 复用 `a4_rest.py`、`a4_service.py`、执行引用 Port 和 BE-08 只读投影 | 第三阶段启动时另列轻量 API、受信装配与界面文件 |

### 负责人确认、实施顺序与准入

| 事项 | 必须签认的问题及依赖 |
|---|---|
| D01 | 是否接受发布至激活间的不可用窗口，还是增加预发布验证。确认正式修订选择、草稿隔离、一次可信意图派生激活确认的规则，以及并发、失效和恢复责任。D04 与 D05 使用此决定 |
| D02 | 批准每个替身接点、主体及范围、模拟权威和可签收边界。D01 确认、D04 范围关联及 D03 专项环境均依赖批准的装配 |
| D03 | 确认 Demo owner、专用资源清单、数据摘要、保留／重置和清理职责。确认 C1 结构与可用性权威、C2 私有部署和凭据门禁 |
| D04 | 确认单一调用 ID、配置编码、固定 COUNT、范围引用等价与证据读回权限。依赖 D01 的正式修订、D02 的可信授权口径、D03 的实例及数据 |
| D05 | 确认封闭的验证界面或面向真实主体，以及可操作和披露字段。依赖 D01 的操作状态、D04 的真实证据及第二阶段验收 |

**推荐顺序。** 先签认 D01 正式修订和确认语义、批准 D02 替身。并行确定 D03 资源清单与 D04 调用契约。先以批准替身完成 A5→C2 状态与确认负测，再接 BE-08 消费和证据的离线联验。通过后按 D03 门禁执行真实隔离 MySQL/Ontop，核对业务结果和实际 SQL 范围。最后按 D05 审批验证界面。

**编码准入。** 项目负责人另行启动阶段二，签认 D01–D04 中本次要实施的决定、团队归属、文件清单和分项验收口径。涉及新持久化结构或正式语义变化，先更新对应决策和契约。固定包括 BE-09/10 工作区实现的执行基线，明确草稿、发布、确认、漂移、撤销和证据失败的预期。

**真实集成准入。** 同场景离线关键负测通过，确认专用实例、schema、账号、数据摘要、部署绑定和恢复清单，再分别取得数据库、凭据、Ontop、运行诊断的专项授权。真实 D/G 接入和正式端到端由对应团队另行交付、执行和签认。

**本轮停止点。** 完成只读核验和本附录追加。阶段二及真实环境操作等待下一步指令。
