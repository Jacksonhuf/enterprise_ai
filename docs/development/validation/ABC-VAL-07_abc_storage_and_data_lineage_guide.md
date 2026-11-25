# ABC-VAL｜A/B/C 底层存储与业务数据链路透视

核验日期 2026-11-24。主线为当前工作台 KEY 客户 `CUST_KEY_01 → SO1002 → FG_A100`。

## 1. 模块职责与存储位置

| 模块 | 在工作台背后的作用 | 数据落在哪里 |
| --- | --- | --- |
| A1 | 给 B1 模型登记统一资产 ID | 元数据库 `a1_asset` |
| A2 | 管理资产名称、描述、业务域、认知分类和标签 | 元数据库 `a2_asset_metadata` |
| A3 | 管理 Owner、维护人员和责任变更 | 元数据库 `a3_asset_responsibility` 和 `a3_asset_responsibility_history` |
| A4 | 按权限即时组织资产列表、摘要、专业及执行上下文 | 无独立持久表，按次调用 A123、A6、B1 和 BE-08 等公开读入口 |
| A5 | 定义语义和物理字段的映射，选择正式版本，记发布操作 | 元数据库 `a5_mapping`、`a5_mapping_revision`、`a5_mapping_formal`、`a5_publish_operation` |
| A6 | 记录统一资产何时生效、停用，以及生效指向的 B1 版本 | 元数据库 `a6_asset_lifecycle_event` |
| B1 | 定义类、属性、关系和审核。保存供应链 TTL 原件 | 元数据库七张 `b1_*` 表，原件在 `b1_member.content` |
| B2/B3 | 设计上的业务运营知识、推理与行动知识 | 当前工作台链路未发现领域服务、迁移表或使用样例 |
| C1 | 登记事实来源和三张表的位置 | 登记在元数据库 `c1_*`。客户、订单、成品值在事实库 |
| C2 | 编译 A5 与 B1、激活配置、通过 Ontop 对事实进行受控语义查询 | 元数据库 `c2_runtime_slot` 和 `c2_runtime_config`。部署使用 `mapping.obda`、`ontology.ttl` 等工件，事实仍在 MySQL |
| BE-08 | 执行固定订单 COUNT，核对依赖与授权，持久化证据 | 元数据库 `be08_runtime_evidence`。本次页面读回的 COUNT 另有工作台会话内的已验证结果关联 |

元数据库为 `ecp_abcval_meta`，事实库为 `ecp_abcval_facts`。25 张相关表的精确字段定义来自仓库 DDL，包括 22 个元数据表和 3 个事实表。ABC-VAL-04 记录了九份模块迁移和事实初始化。 [实测与迁移账本](ABC-VAL-04_s2_s3_real_integration_report.md) · [表结构与脱敏样例](abc_val_samples/database_schema_and_samples.json)

**证据口径。** 当前工作台运行回执记录了部署、HTTP 冒烟和调用结果。VS Code 已有的 MySQL 结果视图直接展示了一条 A1 行。历史真实 MySQL 读回覆盖三表事实、B1/A6/C1、正式 Mapping、C2 及 BE-08 证据投影。当前 A5/C2 的技术配置按源码重建并用当前运行摘要和工件字节核对。完整 HTTP 示例来自本轮离线调用，使用自己的测试 ID。对未能获取原始行或当前原始响应的字段标记 `NOT_VERIFIED`。 [当前运行脱敏回执](../../../.tmp/abc-val-demo/abd7250dbcbe404e93feb524101e3db0/worker.json) · [历史 MySQL 脱敏回执](../../../.tmp/abc-val-real-dba-05/result.json)

## 2. 资产和语义版本怎样存储

### A1、A2、A3

| 权威表 | 主要字段及格式 | 写入和读取口径 |
| --- | --- | --- |
| `a1_asset` | `asset_id CHAR(32) PK`。`module_code VARCHAR(2)`、`object_type VARCHAR(16)`、`object_id/domain_key VARCHAR(64)` 组成唯一专业绑定。`title VARCHAR(160)`、`technical_type VARCHAR(32)`。`source_revision` 可空，`snapshot_revision BIGINT UNSIGNED`。UTC 时间写入 `DATETIME(6)`，`registered_by JSON` | `AssetService.register_asset` 通过专业来源登记，`find_by_professional_ref` 反查，`get_asset/list_assets` 读取资产和关联元数据。DDL 区分 B1 模型、C1 数据资源和 A5 Mapping。B1 绑定有业务域，专业来源修订为空。 |
| `a2_asset_metadata` | `asset_id CHAR(32) PK/FK`、`metadata_json JSON`、`revision BIGINT UNSIGNED` | JSON 字段名是 `name`、`description`、`business_domains`、`cognition_categories`、`technical_types`、`tags`。后四项为数组。`update_metadata(..., expected_revision=...)` 使用预期修订。A2 的业务域数组是分类，A1 的 `domain_key` 是专业绑定键。 |
| `a3_asset_responsibility` | `asset_id CHAR(32) PK/FK`，Owner/maintainer 各有 `*_kind ENUM('USER','GROUP')`、`*_subject VARCHAR(160)`。`revision BIGINT UNSIGNED` | Owner 必填，维护人种类和主体成对。`update_responsibility` 先核对主体与独立权限，再按修订更新。 |
| `a3_asset_responsibility_history` | `(asset_id,revision) PK`。`previous_subjects/current_subjects JSON`（前者可空）。`actor JSON`、`changed_at DATETIME(6)`、`reason VARCHAR(512)` | 首登记写入初始责任和初始历史。`responsibility_history` 使用独立核权的读入口。 |

现场 A1 行为 `317df48ae9394df19c63688e075ada5e`，绑定 `B1/MODEL/abc-val/supply-chain`，标题 `ABC-VAL supply chain`，专业类型 `SEMANTIC_MODEL`，资产快照修订 1。sample 保留真实 A1 时间与关联字段，省略登记主体摘要。A2/A3 原始行未另读，样例是实际离线 Service 返回。 [A123 服务](../../../backend/src/cognitive_platform/domains/a_assets/a123_service.py) · [A123 迁移](../../../scripts/migrations/a1_a2_a3/001_create_a123_assets.sql) · [实际 A1 行及定义](abc_val_samples/database_schema_and_samples.json) · [A2/A3 服务样例](abc_val_samples/module_service_samples.json)

### A6 与 B1

| 权威表 | 主要字段、约束和内容 |
| --- | --- |
| `a6_asset_lifecycle_event` | `(asset_id,revision) PK`，资产外键指 A1。`asset_status/previous_status ENUM('EFFECTIVE','INACTIVE')`。`activated_revision BIGINT UNSIGNED`。`professional_kind/domain/object/version` 四个字符串，`version_digest CHAR(64)`、`review_revision BIGINT UNSIGNED`、`review_ref VARCHAR(128)` 确切指向专业版本和审核。附 `actor JSON`、时间、原因与 `request_id CHAR(32)`。生效事件要求 `activated_revision=revision`，停用事件保留较早的生效修订。 |
| `b1_model`、`b1_version` | 模型表按 `domain_key VARBINARY(64) PK`，`model_key VARBINARY(64) UNIQUE`，保存 `label`。版本表以自增 `id BIGINT UNSIGNED` 为 PK、`(model_key,version_key)` 唯一，保存包 `digest CHAR(64)`、`validation JSON` 和 `graph_metadata JSON`。 |
| `b1_member` | `(version_id,name) PK`，版本外键。保存原始 TTL 字节 `content MEDIUMBLOB`、成员 SHA-256 `digest CHAR(64)`。成员摘要与整个包的摘要属于不同层。 |
| `b1_entity`、`b1_annotation` | `b1_entity` 按 `(version_id,iri)` 保存索引，IRI 是 `VARBINARY(1024)`，另有 `is_object BOOLEAN`、`data JSON`、`search_text MEDIUMTEXT`。注解表按 `(version_id,iri,revision)` 留历史，引用实体索引。它们保存本体定义和注解。 |
| `b1_review`、`b1_reference` | 审核按 `(version_id,revision)` 保存 `outcome VARCHAR(24)`、`actors JSON`、时间。跨版本语义引用按 `(source_version_id,edge_digest BINARY(32))` 保存来源/谓词/目标 IRI、可选 `bound_id` 和 `candidate_ids JSON`。本场景未检查两张表的全部项目。 |

B1 通过 `B1Service.catalog/read_package/browse` 返回模型、确切包和索引，`record_review` 记录专业审核。A6 通过 `LifecycleService.get_lifecycle/history/resolve_effective` 读取当前和历史，按修订号选最新事件。生效时 `B1LifecycleAdapter.read_approval` 核对包验证、最新审核和独立审核时授权。当前链中的 B1 业务版本是 `1.1.0`，A6 生效修订为 1。B1 包摘要是 `333c8911637024e63d5c36f4e29a01f37a42bdb3085dd47d1acb28357677ac76`，成员原件摘要起始 `e30820ae`。实测投影与当前 C2 摘要一致。B1 版本表自增主键及原始审核行时间仍为 NOT_VERIFIED。 [B1 服务](../../../backend/src/cognitive_platform/domains/b_cognition/b1_service.py) · [B1 迁移](../../../scripts/migrations/b1/001_create_b1_semantic_assets.sql) · [A6 服务](../../../backend/src/cognitive_platform/domains/a_assets/a6_service.py) · [A6 迁移](../../../scripts/migrations/a6/001_create_a6_lifecycle.sql)

B1 原件中的三类是 `sc:Customer`、`sc:CustomerOrder`、`sc:FinishedItem`。`sc:places` 的 domain/range 是客户/订单，`sc:orders` 的是订单/成品。`customer_id/order_id/item_id` 为 `xsd:string`，`quantity` 为 `xsd:decimal`，订单两项日期为 `xsd:date`。这些是业务语义和类型定义。`sourceFieldPath` 是本体来源说明，实际数据库映射由 A5 的 Resource、ClassItem、DataItem、ObjectItem 给出。 [原始 TTL](../../../backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl) · [KEY 所需声明的原文片段](abc_val_samples/b1_key_excerpt.ttl)

**B2/B3 的边界。** B2 的已确认分类是术语、指标、规则、流程规范及运营制度知识。B3 的已确认分类是经验、分析方法、推理判断、决策及行动知识。本次检查的 B 领域代码与迁移只有 B1。工作台 `count_orders` 是 BE-08 绑定的固定 C2 查询，未见它引用一个 B2 正式业务指标。业务链组合由工作台的订单 IRI 关联完成，未见 B3 推理或行动执行。正式设计与当前样例分别记录。 [CAP-009—020](../../01-business-design/01_capability_catalog_v1.2.md) · [DEC-008/009](../../01-business-design/01_decision_log_v1.2.md)

## 3. Mapping、资源与 C2 工件

### A5 保存定义，正式选择决定消费

| 权威表 | 主要字段与作用 |
| --- | --- |
| `a5_mapping` | `mapping_id VARBINARY(64) PK`、`current_revision BIGINT UNSIGNED`。这里的 current 是最新保存候选。 |
| `a5_mapping_revision` | `(mapping_id,revision) PK`、Mapping 外键、`snapshot JSON`。快照包括 `candidate`、B1 成员摘要、结构摘要、静态校验状态、写入时刻及操作者。 |
| `a5_mapping_formal` | `mapping_id PK`，`(mapping_id,revision) FK` 引用确切候选。`generation BIGINT UNSIGNED CHECK >0`，`status` 限 PUBLISHED 或 REVOKED。A5 正式证明按 `a5.release.<mapping_id>.<generation>` 生成。 |
| `a5_publish_operation` | `operation_id CHAR(32) PK`、摘要化 `owner_ref CHAR(64)`、Mapping/修订外键、`expected_generation`、`mapping_digest CHAR(64)`、`details JSON`、`published/finished BOOLEAN`、可空 `failure_code VARCHAR(64)`。用来区分已受理、已发布和启用结果对账。 |

`A5Service.create/revise/get/validate` 管理与读取候选，`get_formal_revision/get_effective_revision` 读取正式选择，`derivation_input` 按确切修订提供给 C2。已保存的新候选不替换正式依赖。`PublishAndEnableService.execute/get_status` 关联后端可信意图、正式发布、候选验证和显式激活。当前 Mapping 是 `abc-val-workbench-abd7250dbcbe`，正式 r1 / generation 1，启动操作 ID 为 `45f8d84f34fa4eba9870d150f81ffb3e`。启动回执和摘要重算相符。当前完整 `snapshot` 行及 journal 的原始 JSON 未另选取。 [A5 服务](../../../backend/src/cognitive_platform/domains/a_assets/a5_service.py) · [发布编排](../../../backend/src/cognitive_platform/a5_publish_enable.py) · [A5 迁移目录](../../../scripts/migrations/a5/) · [摘要一致的 Mapping 样例](abc_val_samples/a5_mapping_example.json)

A5 的 ClassItem 用资源、主键和 IRI 模板构造实例。DataItem 用列和类型映射属性，实际订单状态由 `customer_orders.status` 映射到 `sc:order_status`。ObjectItem 的 `via` 为 `abc-customer-orders`。`places` 使用订单表的 `customer_id → order_id`，`orders` 使用 `order_id → item_id`。这些列名存放在结构化 Mapping 中。客户、订单和成品的事实行仍位于事实库。

### C1 登记位置，事实表存储业务数据

| 表 | 字段和约束 |
| --- | --- |
| `c1_source` | `source_id VARCHAR(64) PK`、类型 `MYSQL/NEO4J/DOCUMENT`、标题、可空 host/port 与配对检查、凭据引用、`revision BIGINT UNSIGNED`。 |
| `c1_resource` | `resource_id VARCHAR(64) PK`、来源和可选父文档 FK、类型、标题、供给方式、`location JSON` 和资源修订。关系型供给方式要求 HELD 或 REFERENCED，文档派生类型有父文档约束。 |
| `c1_resource_origin` | 资源与来源资源的复合 PK、双 FK、可选 `batch_id`，排除自引用。 |
| `customers` | `customer_id VARCHAR(50) PK`、`customer_name VARCHAR(200)`。 |
| `customer_orders` | `order_id VARCHAR(50) PK`。`customer_id/item_id VARCHAR(50) FK`。`quantity DECIMAL(18,4)`。`requested_date/committed_date DATE`。`status VARCHAR(30)`。所有字段 NOT NULL。 |
| `finished_items` | `item_id VARCHAR(50) PK`、`item_description VARCHAR(200)`。 |

来源 `abc-val-source` r1。当前 C2 依赖可对账的资源如下。服务入口为 `C1Service.get_source/get_resource/list_resources`。工作台的结构证明通过公开 C1 引用核对真实的库、表、列类型和可用性，未在 C1 的 `location` JSON 中复制一份行数据。 [C1 服务](../../../backend/src/cognitive_platform/domains/c_resources/c1_service.py) · [C1 迁移](../../../scripts/migrations/c1/001_create_c1_metadata.sql) · [事实库夹具](../../../scripts/poc/abc_val/fixture.sql) · [结构证明装配](../../../scripts/poc/abc_val/real_run.py)

| C1 资源 ID（均 r1） | 位置 | ABC-VAL-04 逐列 MySQL 对照的 KEY 行 |
| --- | --- | --- |
| `abc-customers` | `ecp_abcval_facts.customers` | `CUST_KEY_01`，华南渠道客户 |
| `abc-customer-orders` | `ecp_abcval_facts.customer_orders` | `SO1002 / CUST_KEY_01 / FG_A100 / 200.0000 / 2026-04-12 / 2026-04-12 / Confirmed` |
| `abc-finished-items` | `ecp_abcval_facts.finished_items` | `FG_A100`，智能网关A100 |

### C2 指针、配置和运行时

`c2_runtime_slot` 以 `(asset_id,mapping_id)` 为 PK，保存可空的 `current_revision` 及 `last_revision`，约束当前修订属于 1 至最后分配修订。`c2_runtime_config` 以 `(asset_id,mapping_id,revision)` 为 PK，引用槽位。`configuration JSON` 包含 `ref`、完整依赖、生成器、工件摘要、查询术语、OBDA 文本及 UTF-8 派生本体。`runtime_status JSON` 保存 PREPARED/VALIDATED/ACTIVE 等状态及绑定、验证/激活和失效引用。候选验证通过后由显式激活提交当前指针。服务通过 `get_runtime_pointer/get_runtime_status/execute_semantic_query` 分开读指针、读现行有效状态和执行查询。工作台再用实际单跳查询判定其当下可用性。 [C2 迁移](../../../scripts/migrations/c2/001_create_c2_runtime.sql) · [C2 仓储](../../../backend/src/cognitive_platform/domains/c_resources/c2_mysql.py) · [C2 服务](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py)

本次 C2 r1 摘要为 `e1031f2af65e51e8cb77c9008f0fef77db77b6a842c984452866a145fb42bdc9`。校验 CLI 返回 0，回执的 Ontop 私有回环端口为 18720。部署目录中 `mapping.obda` 为 5,004 字节，`ontology.ttl` 为 216,032 字节，另有未复制的连接 properties。两个可公开工件从当前目录读出并计算 SHA-256。重编译得到同一配置摘要和相同工件字节。C2 摘要校验覆盖依赖、生成器、两个工件摘要、术语表。修订独立于内容摘要，始终和 RuntimeKey 一起引用。当前 `runtime_status` 原始 JSON 和激活审计 ID 为 NOT_VERIFIED。 [C2 配置和工件清单](abc_val_samples/c2_config_example.json) · [真实 OBDA 片段](abc_val_samples/c2_mapping_excerpt.obda) · [确定性编译器](../../../backend/src/cognitive_platform/domains/c_resources/c2_obda.py)

**虚拟知识图谱的含义。** B1 的 TTL 提供语义结构，A5 规定如何从关系表取行以及怎样产生 RDF IRI。C2 加入范围后生成 SPARQL，Ontop 改写成 SQL 在 MySQL 取行，再把结果包装为语义关系。运行时存的是配置和证据，数据库业务行仍留在事实表。此链未执行 Neo4j 实例装载或查询，B1 的 `b1_entity` 里保存的也是本体定义索引。 [架构中的虚拟访问](../../03-architecture/03_platform_technical_architecture_consolidated_v0.3.md) · [C2 查询编译](../../../backend/src/cognitive_platform/domains/c_resources/c2_query.py) · [Ontop Adapter](../../../backend/src/cognitive_platform/domains/c_resources/c2_ontop.py)

## 4. BE-08 和 A4 如何提供执行证据

`IntegrationService.execute` 读 A1/A6/A5/C1/C2 公开权威，核对当前快照、正式修订、兼容性及范围。它生成一条 `call_id` 并透传 C2。`C2CountQueries` 只接受同调用 ID、配置、范围以及一行 `xsd:integer`。BE-08 将实际结果与固定基准比较，复核后由 `MySQLEvidenceStore.append` 写证据，`EvidenceReader.read` 按主体、资产、资源、Mapping、配置、查询和确切快照授权读回。 [BE-08 入口](../../../backend/src/cognitive_platform/be08_integration.py) · [受控 COUNT](../../../backend/src/cognitive_platform/be08_c2.py) · [Evidence Reader](../../../backend/src/cognitive_platform/be08_evidence.py)

`be08_runtime_evidence` 的 PK 是 `call_id CHAR(32)`。`started_at/finished_at DATETIME(6)` 记录时序，状态为 SUCCEEDED/DENIED/FAILED，失败码可空。成功行必有 `dependencies JSON`、`compatibility_ref/authorization_ref VARCHAR(128)` 和 `result_digest CHAR(64)`。失败行必有错误而无结果摘要。`dependencies` 包含资产、生效与审核修订、配置、固定查询、Mapping、来源/资源修订以及成功时的数据范围引用。页面 COUNT 来自当次 BE-08 返回的实际数值，工作台以会话内关联暂存并比对持久结果摘要。证据表不保存结果数字数组或完整业务行。 [证据 DDL](../../../scripts/migrations/be08/001_create_be08_runtime_evidence.sql) · [现行证据与历史授权读回](abc_val_samples/be08_evidence_examples.json)

| A4 级别或操作 | 公开 Service、Port 和投影 |
| --- | --- |
| DISCOVER | `A4Service.discover` 经 `DiscoveryScope.asset_ids` 取得授权候选，调用 A123 列表、A6 生命周期后再次核验。JSON 是 `items` 和 `next_after`。 |
| SUMMARY | `get_context(..., SUMMARY)` 读取 A123 资产与 A6 事件，输出 `level`、`asset`。资产包含名称、分类、所有者（可裁剪）、专业绑定及生效版本。 |
| STANDARD | 加 `professional` 和 `associations`。B1 catalog 与 A6/B1 审核适配校验确切模型和包。`DirectAssociations.read_direct` 为可选 Port，当前工作台没有给它装配，关联可见性返回 UNAVAILABLE。 |
| EXECUTION_CONTEXT | 再经 `ExecutionEvidenceReferences.read` 从 C2 已复核状态投影确切依赖，再由 BE-08 Reader 验证证据。`ExactCompatibility.proof_ref` 校验同一资产版本和依赖的兼容证明。返回前再次观察和核权。JSON 的 `execution` 含 `status/references/hint`。成功引用含 `dependency/compatibility_ref/evidence_id`，证据不具披露权时 ID 为空。 |

A4 本身没有持久表。C2 当前可用也不自动意味着任一主体可见执行证据。A4 明确区分资产可见、专业上下文和可披露证据。独立 A4 REST 的默认受信依赖关闭，工作台调用 A4 Application Service，只在状态页投影状态与耗时，在证据页投影 execution。约 2 秒的观察检查在同步调用前后完成。 [A4 服务和 Ports](../../../backend/src/cognitive_platform/domains/a_assets/a4_service.py) · [A4 契约](../../../contracts/BE-09_a4_discovery_context_contract.md) · [三个级别和 DISCOVER 的实际离线 JSON](abc_val_samples/a4_context_responses.json)

## 5. KEY 链路追踪

| 步骤 | 真正传递的值 | 位置或实测证据 |
| --- | --- | --- |
| 1. 事实 | 客户 PK `CUST_KEY_01`。订单 PK `SO1002`。订单的 `customer_id=CUST_KEY_01`、`item_id=FG_A100`。成品 PK `FG_A100` | 三张 MySQL 事实表。`SO1001` 也指向 `FG_A100`，但客户为 VIP。事实历史独立回读证据见 §3。 |
| 2. 结构和语义 | 三个 C1 资源 r1，指向真实表。B1 1.1.0 提供三个类、两个业务关系。A5 正式 r1/generation 1 选择业务键模板和关联列 | C1 登记、B1 TTL、A5 快照/C2 摘要对应。 |
| 3. 运行生成 IRI | `urn:abc-val:customer/CUST_KEY_01`、`urn:abc-val:customer-order/SO1002`、`urn:abc-val:finished-item/FG_A100` | C2 派生 OBDA 的模板和 MySQL 业务键共同生成。它们是结果中的语义标识。 |
| 4. 两个单跳 | 当前 KEY `places` 调用 `4efb0203d8874a3e91439d383fa8ca31`，`orders` 调用 `3b4899b7e91647039451371a0314303e` | 先以 C2 请求绑定主体和 Application。编译器将授权主体与目标 IRI 放入 SPARQL `VALUES`。Ontop 生成的 SQL 先限客户/订单键或订单/成品键。chain 在工作台按订单 IRI 关联结果。 |
| 5. COUNT | 实际 `[1]`，同一 BE-08 证据/调用 ID `bcfee17cdf7d4b31902a4e4ccb982f9f` | BE-08 观察当前配置，独立的一次 C2 COUNT 和真实证据写入/授权读回。运行回执通过断言验证。 |
| 6. A4 | KEY 读取执行上下文 `COMPATIBLE`，耗时 `135.38 ms`，引用与该证据 ID 一致。跨用例访问被拒绝 | 当前 HTTP 冒烟。原始完整 HTTP JSON 未保存在回执中，本轮不增加执行记录取样。 |

两条关系的 SQL 原文来自 ABC-VAL-04 的真实 Ontop 诊断。当前启动时 KEY 各形状的 SQL 摘要逐条匹配，查询调用 ID 仍是各次运行独立生成。共享成品情形中 `orders` SQL 约束同时含 `order_id='SO1002'` 和 `item_id='FG_A100'`，COUNT 的 SQL 在聚合前按订单键筛选。不会因为两个客户共享物料而把另一订单读入。 [真实 SQL 及对账](abc_val_samples/ontop_key_reformulated.sql) · [本次调用和历史返回](abc_val_samples/key_query_readback.json) · [由实际编译器重编的 SPARQL](abc_val_samples/c2_key_queries.sparql)

## 6. 网页字段逐项溯源

| 网页显示 | HTTP 字段 | 存储或计算权威 |
| --- | --- | --- |
| B1 模型名称、版本、有效状态 | status 的 `model.name/version/status` | 名称取 A4 STANDARD 里的 B1 label，可回落到资产名称。版本和有效状态取 A6 当前事件。 |
| A1 资产及 A6 生效修订 | `asset.id/lifecycle_revision` | A1 PK 与最新 A6 事件。A4 回应里的 `activation_revision` 代表最近生效修订。 |
| Mapping ID、正式修订、代次、状态 | `mapping.id/revision/generation/status` | A5 `get_formal_revision` → `a5_mapping_formal`。最新保存候选修订可独立增长。 |
| C2 当前配置、摘要和运行状态 | `configuration.revision/digest`、`activation` | 持久槽指针与配置确切引用。ACTIVE 显示经当前绑定与实际单跳查询验证。只有指针时可显示 UNVERIFIED。 |
| Ontop 可用或不可用原因 | `ontop.available/reason` | 测试用例在 C2 当前绑定下发起单跳，实际失败原因被裁剪后返回。 |
| A4 三个级别状态、耗时 | status 的 `a4.<level>.status/elapsed_ms` | 即时调用 A4。耗时由工作台的单调时钟测量。 |
| 关系行、组合链、是否还有后续行 | query 的 `rows`、`calls.<hop>.rows/has_more` | C2 规范化的 RDF 结果。chain 行用两次单跳的订单 IRI 连接。 |
| 调用 ID、配置版本、授权范围 | `calls.<hop>.call_id/configuration/scope_ref` | 调用 ID 由工作台生成，C2 回显该 ID 和实际生效的配置及本次授权引用。 |
| COUNT、证据 ID、证据状态 | query 或 evidence 的 `counts/evidence_id/call_id/status` | 实际 COUNT 从 BE-08 结果取得，证据行通过 BE-08 Reader 授权读取，持久 ID 是 `call_id`。 |
| COUNT 授权及范围、结果摘要 | `authorization_ref/scope_ref/result_digest` | BE-08 证据列及 `dependencies.data_scope_ref`。工作台确认结果摘要匹配本会话的结果。 |
| 证据页 C2 配置与 A4 执行引用/耗时 | `configuration`、`a4.status/elapsed_ms/data.references.evidence_id` | 当前确切配置和已授权证据，复核后通过 A4 读取。证据行、A4 的授权引用、工作台响应三者各有边界。 |

页面选择 KEY 只是选择后端预设受信的测试用例。启动器创建双身份和范围，C2 编译实际约束。运行回执使用专项 G1、G2 和受控驱动。正式平台身份、审计与 D 调用链未在本轮验收。样例提供三种 JSON API 的字段和跨主体拒绝响应。 [工作台视图](../../../backend/src/cognitive_platform/abc_val_workbench.html) · [HTTP 路由](../../../backend/src/cognitive_platform/abc_val_rest.py) · [聚合和证据读回](../../../backend/src/cognitive_platform/abc_val_workbench.py) · [工作台实际离线 JSON](abc_val_samples/workbench_api_offline_responses.json)

## 7. 现场可确认范围

- **直接 MySQL 观察**。本轮通过 VS Code 已打开的 SELECT 结果读取 A1 行，没有在客户端运行新查询。三表各 4 行和字段值、A6 生效版本、C1 修订、历史 A5/C2 状态及历史一条 BE-08 证据来自此前独立真实读回。
- **当前真实运行回执和工件**。当前服务回执报告 READY、HTTP 冒烟 PASSED。确认独立 Mapping、配置/部署版本、两条 KEY 调用 ID、COUNT 证据及 A4 匹配。保留的 OBDA/派生 TTL 已按字节对验，历史 KEY SQL 原文与当前启动证明摘要匹配。工作台认证门禁返回 HTTP 401，Ontop 回环 TCP 可连。这两项现场探测没有提交 SPARQL。
- **源码、DDL 和离线样例**。22 张元数据表与 3 张事实表的类型及约束来自实际迁移和专用夹具。A5 配置和 C2 依赖为摘要相等的重建。B1 原始声明和工作台/A4 完整 JSON 样例均附来源。
- **NOT_VERIFIED**。本轮未获已确认的只读 MySQL 会话凭据，现有工作台浏览标签亦未向工具提供可读取的已认证页面。未另读 A2/A3、B1 实际内部自增 ID 和审核原始行、A5 操作行详情、C2 的完整运行状态 JSON、当前 KEY 证据原始时间/授权引用/原始依赖 JSON，也未采集当前完整 HTTP 给调用者的响应体。历史样例、摘要一致样例和离线 API 记录均有单独标识。记录的 A4 真实时延是这次工作台冒烟的观测值。

本轮产物为本说明和 [脱敏样例目录](abc_val_samples/README.md)。现存工作台和数据库使用原有运行状态。
