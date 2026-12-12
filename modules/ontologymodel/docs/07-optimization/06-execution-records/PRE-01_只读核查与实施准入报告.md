# PRE-01 只读核查与实施准入报告

2026-12-11（Asia/Shanghai）｜T04 ABC｜工作线 I / P / X｜G0 等待用户审核

## 1. 准入结论

| 验收项 | 状态 | 本轮结果 |
| --- | --- | --- |
| 仓库、工程边界及初始化落位 | **PASS** | 当前分支为 `codex/t04-abc`，HEAD 与 ENV-01B 一致。建议独立工件落在 `modules/ontologymodel/scripts/initialization/supply_chain/`，现有改动纳入保护。 |
| 源表、事实表及管理元数据的仓库结构 | **PASS** | 识别 25 个原始库建表定义、7 个事实库建表定义、29 个 ABC/BE-08 管理表定义，逐项对照仓库脚本、应用服务和契约。附录 A 列出列类型和键。 |
| MySQL 本机服务及版本 | **PASS** | `MySQL84` 运行，服务 PID 5844。3306 监听 PID 8016，服务握手报 8.4.11。与 ENV-01B 的进程、端口、版本相符。 |
| 本轮 MySQL 实际 schema、DDL、有效账号和管理库归属 | **BLOCKED** | 当前无已获准且可安全使用的结构查询会话。两库 25/7 和既有目标授权来自 ENV-01B。目标管理库的存在性、实际大小写、表及依赖仍待认证查询。 |
| Neo4j 专用容器与服务发现 | **PASS** | `manufacturing-neo4j` 运行，专用数据卷 `manufacturing_neo4j_data`，7474/7687 可达，HTTP discovery 报 5.26.32 Community。 |
| Neo4j 实际库名、图只读账号、有效权限、C1 受控图查询 | **BLOCKED** | 缺已获准的 Neo4j 会话，实际 database 暂未确认。代码有 C1 图资源元数据，真实 C1 图查询入口还未接通。 |
| Ontop 本机安装 / 正式运行目标 | **PASS / BLOCKED** | 5.5.0 与 JDBC 驱动可见。本轮没有确认 ACTIVE ConfigRef、批准的部署或实际 Ontop→MySQL 只读认证。 |
| A/B/C 和 FactPorts 源码核查 | **PASS** | 区分现行 HTTP、模块内 Application Service、注入 Port 以及离线回归证据。真实 FactPorts 三个提供端和真实 G/D/F 消费 **BLOCKED**。 |
| 本轮运行验收 | **NOT_RUN** | 未执行单元、契约、集成、业务查询、真实组件 PoC 或 E2E。单独执行了本地 TTL 解析、依赖检查和基础服务探测。 |

G0 审阅后，可单独派发第二阶段离线工件。真实运行（LOCAL）另需具名只读身份、实际结构、正式配置和运行者审批。PRE-01 的唯一新增文件是本报告，含一次性人工操作清单，停在 G0。

## 2. 依据、工作树与工程落位

- 工作树 `C:/enterprise-cognitive-platform`，模块 `modules/ontologymodel`，HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`。开工 67 个状态条目（7 已修改、60 未跟踪），附录 C 完整保留。
- 平台正式依据为根与模块 AGENTS、基线索引中的业务蓝图/能力目录/决策日志 V1.2、产品 V1.1、架构/工程参考/技术交接 V0.3。重点为 DEC-033/034、架构 §4 与 §7、A—G 写入权威及显式迁移。模块级依据为目标索引和 A/B 原文，另以 T04-03 差异和接口协作台账、04B、04C-2、R1、ENV-01B 作历史证据。初始化主设计的 INIT-D01–D10 指示方向，物理 Schema、公开接口及跨团队契约留待各自评审。 [根基线](../../../../../docs/00_current_project_baseline_index.md) · [模块基线](../../00_current_project_baseline_index.md) · [A/B 目标索引及原文](../target-design/target-design-index.md) · [初始化主设计](../../../backend/resources/data%20initialization/T04_ABC基础数据与B知识资产初始化需求及详细设计_v1.0.md)
- 工程位于模块根。后续可由该目录以 `python -B -m scripts.initialization.supply_chain.<入口>` 运行，沿用模块根作为 `scripts.*` 的导入根，沿用现有 `backend/src` 导入设置加载 `cognitive_platform`。工件路径相对其清单或模块根解析。模块的 `backend/resources/data initialization/` 现有主设计纳入保护；上述代码落位仍是候选，本轮没有创建它。I 调用正式服务，P 经独立批准修补通用缺口，X 交接给对端。
- 普通 ABC 入口 `main:app` 注册健康、管理和现有验证工作台路由，构建工件无需接入普通启动。现有 ABC-VAL 演示路由与 ONTOEXEC 历史 seed 消费各有回归和对端用途；独立启动和无演示包的通用性作为后续 SC-06 实测。 [模块入口](../../../backend/src/cognitive_platform/main.py) · [现有组合根](../../../backend/src/cognitive_platform/composition.py)

### 已有脚本处置

| 分类 | 路径 | 核查结论与处理条件 |
| --- | --- | --- |
| 通用能力可复用 | `scripts/seeds/a1_minimum_trusted.py`、`a1_seed_mysql.py` | 复用责任核验、版本/摘要核对、最小权限、检查模式与幂等思路；固定规格、批准标识、项目身份与具体演示数据留在 I。脚本及现有测试受保护。 |
| 通用工具可复用 | `scripts/data_prep/be04/{mysql_plan,mysql_copy,verify_mysql}.py` | 复用计划、隔离源/目标、结构对照、校验和回读模式。现有工具绑定七表、两个库、DDL 摘要和角色。新白名单、DDL、源/目标配置需新版工件；不运行旧工具复验旧行。 |
| 通用工具可复用 | `scripts/data_prep/be04/{graph_plan,neo4j_store,neo4j_load,verify_neo4j}.py` | 复用确定性键、约束、来源标记、批次/干跑、幂等与分离读写的模式。十四表和历史技术标签仅作参照；用新版 TTL、C1 实际来源 ID 和新图白名单。 |
| 旧专项替换候选 | `scripts/seeds/{a1_minimum,c2_minimum}.py`、`scripts/seeds/data/t04_supply_scenarios_v1.json` | 旧专用流程、业务库默认值、试运行审批/配置与固定场景可由新工件承接。历史 PoC、契约和单测仍引用这些工件；先迁移消费者或保留夹具，当前保护。 |
| 旧专项替换候选 | `scripts/data_setup/neo4j/load_graph.py` | 仓库中实际为 0 字节。历史记录保留，新图入口放 I。 |
| 仍依赖或受保护 | `scripts/data_setup/mysql/create-database.sql`、`issue-373-so1002-demo-cost.sql`、`scripts/poc/{abc_val,be05,be10,be11}/`、`scripts/migrations/` | 原 seed 被 ABC-VAL、BE-11、A5 测试及历史交接引用。ONTOEXEC 另有 `data/upstream_src/create-database.sql` 的镜像及转换消费者，须对端批准才更新。Issue 373 补丁有历史发布上下文。现有迁移、通用回归、历史证据和 V1.1 TTL 纳入保护。 |

证据见[种子入口目录](../../../scripts/seeds)、[BE-04 入口及保护条件](../../../scripts/data_prep/be04/README.md)、[ABC-VAL Seed 路径](../../../scripts/poc/abc_val/scenario.py#L19)、[历史 T04 单测引用](../../../backend/tests/unit/test_t04_supply_facts.py#L14)、[ONTOEXEC 启动依赖](../../../../../ontoexec/README.md)。

## 3. MySQL / 图结构、接口字段与候选白名单

仓库原始 DDL 的库名拼写为 `Ontology_Demo_Database`。ENV-01B 的认证会话看到 `ontology_demo_database`（25 基表）和 `cognitive_platform_data`（7 基表）。本轮握手无认证，尚未读取 `@@lower_case_table_names`。原始仓库 DDL 仅为 `customers.customer_id` 声明物理主键，未声明物理外键；其余键按业务引用核查。目标仓库 DDL 七表分别以稳定单列键做主键，未声明外键，采用 InnoDB/utf8mb4；列的默认、空值和注释见附录 A 链接。历史七表列定义摘要一致，源侧无这七个物理主键，目标有，且历史未见目标触发器。本轮仅核对 DDL、映射和历史结构证据。 [历史双库结构报告](../02-impact-analysis/T04-ENV-01B_MySQL双库结构与七表数据一致性验证报告.md)

| 类别 | 表/图及主要读写字段或依赖 | 第二阶段候选 |
| --- | --- | --- |
| 库存/采购（SC-02、SC-03、SC-04） | `inventory`：主键、物料/工厂/库位、`on_hand_qty`、`reserved_qty`、`last_updated`。`inventory_inbound`：独立键、`source_type/source_id`、物料、`expected_arrival_date`、数量和状态。`purchase_orders`：`po_id`、供应商/物料、预计日、采购量、状态。 | 保留三张事实表。补共同观察点、物料单位、发运目的工厂/库位、采购行/实收/未到货及对当前需求的预留归属。现货、预留从同一余额源作独立集合也可，预留与在途分开验键和覆盖。快照在途汇总有独立用途。 |
| 交付（SC-01） | `atp_commitments`：`commitment_id,order_id,commitment_version,committed_date,actual_delivery_date`。BE-11 从 `customer_orders.order_id/customer_id` 联到客户及承诺，使用客户等级/统计窗口。 | 保留承诺；新增 `customer_orders`。`customers` 先评估只给客户键和已审等级的受控维度视图，避免把信用等无关字段放入运行授权。补工厂、需求切片、承诺量、正式有效选择和同版稳定排序。 |
| 生产产能（SC-07） | `work_center_calendar` 依 `wc_id,work_date` 和工时；`work_center_shifts` 依资源/起止时间/适用日；`work_center_maintenance_schedule` 依资源/维护窗口/状态。现有生产和工艺依赖通过工单、工序、工艺版本及资源键连接。 | 保留三张工作中心表；纳入 `production_orders`、`operations` 候选，`work_centers` 仅必要维度，评估 `operation_dependencies` 是否确需 SQL。审核工厂、实际工序与模板区分、BOM/工艺版本、时区、容量单位及维护重叠。 |
| 图事实（SC-03、SC-04、SC-07） | BE-04 从 14 表投影客户、供应商、物料、BOM、路线/工序、资源和换型关系，结构清单来自映射文件。旧 `BE04*` 标签有技术含义。 | Neo4j 主存多版本 BOM、按 BOM 行/工厂适用的替代、供货资格、质量认证、客户合同、模板/依赖。引用订单/工厂/资源时仅共享必要键；采购、库存、在途、承诺、工单及实际工序主体继续归 MySQL。 |
| 按需候选 | `finished_items/component_items`、`bom_headers/bom_items`、供应商/工厂库位维度、已审核指标结果。 | 只在 C2 实际受控计算需要时批准表或视图。物料统一 `item_id` 和基础单位，跨角色不分裂身份。新候选首先明确工厂/库位、合同及认证独立键、BOM 有效范围/版本、正式结果的指标摘要/粒度/时间角色/观察/证据。 |

历史图投影的 14 张源表为 `customers`、`suppliers`、`finished_items`、`component_items`、`work_centers`、`bom_headers`、`bom_items`、`bom_alternatives`、`item_suppliers`、`routings`、`routing_operations`、`routing_alternatives`、`routing_operation_dependencies`、`work_center_setup_matrix`。这份清单记录现有图脚本的结构依赖，供新图映射评审。

候选第一批是现有七表加 `customer_orders`、`production_orders`、`operations`；客户/工作中心维度优先窄视图，其他表需具体场景证明。平台事实以相同源工件生成或离线选择性复制，保持共有字段兼容；当需要修正源类型、键、空值或加列时，源/目标共审，不由第二套转换口径单独生成。图与关系数据的共同观察须明确签发，不能从相同资产名称或生成批次号推导跨存储事务一致性。白名单只用于评审，正式 G 数据范围和实际表/视图权限待批准。 [事实映射](../../../scripts/data_prep/be04/mysql_mapping.json) · [图映射](../../../scripts/data_prep/be04/neo4j_mapping.json) · [BE-11 字段及来源](../../../scripts/poc/be11/README.md)

## 4. 管理元数据与迁移矩阵

ABC 默认 `config.py → db.py → MYSQL_DATABASE`，域仓储通常由公开组合根注入连接工厂并使用无 schema 前缀的表名。受信宿主依其适配器配置；WeKnora 预生产 C2 还有 `ABC_C2_MYSQL_USER / ABC_C2_MYSQL_PASSWORD` 以及 `ABC_C2_MANIFEST_FILE`。源码、脚本和部署的限定搜索未找到将运行目标固定为 `cognitive_platform_metadata` 的配置。迁移目录提供显式 SQL，仓库源码不能证明本机已经应用。B1 在 Git 有 V1.1 TTL，导入后还由 B1 MySQL 持久化包成员字节及版本索引。没有查到以 Neo4j 作为 B1 正式持久化的入口。 [连接配置](../../../backend/src/cognitive_platform/config.py) · [预生产宿主](../../../backend/src/cognitive_platform/weknora_preprod_host.py#L581) · [域迁移](../../../scripts/migrations)

| 现有写入权威及仓库对象 | 关键依赖 | 到 `cognitive_platform_metadata` 的处置建议 |
| --- | --- | --- |
| A1–A3：`a1_asset`、`a2_asset_metadata`、`a3_asset_responsibility[_history]` | A2/A3 物理 FK 到 A1；责任历史到 A3。A1 对 `module_code/object_type/object_id/domain_key` 唯一，B1/B2/B3/旧 B3.2 专业引用由服务校验。 | 复用域表与顺序迁移。只将已确认演示 A1/B 绑定及依附记录列清理候选。保护正式资产、责任历史和外部仍引用 ID。 |
| A4：`a4_search_projection` | 投影依 A1/A6 及专业读取；资产 ID、源/投影版本逻辑引用。 | 复用结构，由 A4 按正式资产重建演示投影。保护现行消费者和非演示索引。 |
| A5：`a5_mapping[_revision/_formal]`、`a5_publish_operation`、`a5_ordinary_association` | 版本、正式指针、发布操作有 Mapping 物理 FK。A5 内容/普通关联逻辑引用 B1 版本与 IRI、C1 resource、A 资产端点，C2 消费正式版本/生成代/摘要。 | 复用结构与发布约束；只清理已撤销且经确认无 C2、证据或外部版本引用的旧演示记录。保护正式发布、普通关联和操作审计。 |
| A6：`a6_asset_lifecycle_event` | 物理 FK 到 A1，专业版本/摘要、审核和依赖为逻辑引用。 | 保持 A1/A6 表在同一管理库并保留事件追溯。演示引用先停用及复核，下游解除前保护历史。 |
| B1：`b1_model`、`b1_version`、`b1_member`、`b1_entity`、`b1_annotation`、`b1_review`、`b1_reference` | 模型→版本→成员/实体/审核，注释和引用有实体复合 FK；引用也可指 B1 精确目标版本。A1/A5/A6/C2 依赖版本与摘要。 | 复用包存储/校验。保护已发布 TTL、审阅、历史和兼容引用；新包另版导入，回退使用仍有效且已验证版本。 |
| B2：`b2_object`、`b2_version`、`b2_term_guard` | 版本到对象物理 FK；术语/规则/指标与 B1/A、获取来源审批、审核及版本摘要逻辑绑定。 | 复用当前 TERM、METRIC、RULE 表；保护专业正文与回执。B2.4/2.5 是否扩展模型须单独评审。 |
| B3：`b3_version`、旧 `b32_version` | 分类服务按 `kind/object_id/revision`，依赖和内容摘要、A1/A6/A4 引用。仓库有 `scripts/migrations/b3/copy_b32.py` 旧兼容迁移。 | 复用通用 B3 分类存储，保护旧 B3.2 兼容对象。旧表仅在版本/摘要齐备且消费者迁完后列废弃候选；脚本本轮未执行。 |
| C1：`c1_source`、`c1_resource`、`c1_resource_origin` | 源/文档/来源边实体 FK；`credential_ref`、逻辑定位、批次、源/资源版本被 A5/C2 与 A4 使用。 | 复用结构和实际登记服务；先冻结新来源/图范围。旧演示资源有边或正式配置引用时受保护，仅按 ID 清理。 |
| C2：`c2_runtime_slot`、`c2_runtime_config` | 配置 FK 到运行槽；逻辑引用 A6 资产、A5 正式依据、B1、C1、部署及 G 记录。 | 复用版本化槽，候选需重新派生及验证；保护现有 ACTIVE/last-good、撤销状态和回执。旧文件与记录按部署所有者批准处置。 |
| BE-08/G 与 D/E/F | `be08_runtime_evidence` 按 call ID 留证，旧运行证据按引用/摘要关联合约。ONTOEXEC 有自身管理/事实文件；Go 宿主有 JSON/SQLite/Postgres/MySQL 选项及独立 `applications/migrations`，有效部署 DSN 未见。 | 保护审计、身份、会话、授权、正式执行和其他模块表，保持各自写入权威。真实外键/逻辑引用要在对端核查。不能用 BE-08 旧回执替换新 FactPorts 原子整包证明。 |

迁移准入以真实结构为前提。先核对目标库是否已存在、表/列/键/触发器及空值默认、版本表和归属，再由权威模块评估复用或增量迁移。已存在则按实际库和表集合验证；确证缺失时才单独评审同实例正式管理库建设。既有源模拟、平台事实与正式管理用途都已有明确边界，没有新增独立第三测试库的需求。正式迁移另需演示 ID/依赖白名单、备份和回退演练。切换失败时先恢复连接目标，再恢复获准受影响对象或重新校验尚有效的旧配置，保留证据和版本指针。 [A1/A6 约束](../../../scripts/migrations/a6/001_create_a6_lifecycle.sql) · [B1 真实字段](../../../scripts/migrations/b1/001_create_b1_semantic_assets.sql) · [C1 约束](../../../scripts/migrations/c1/001_create_c1_metadata.sql) · [C2 槽](../../../scripts/migrations/c2/001_create_c2_runtime.sql) · [Go 宿主存储选项](../../../../../backend/platform/cmd/cognara-dev/main.go#L27)

## 5. 正式入口、通用缺口与对端协作

| 能力 | 已定位的入口及权限/版本 | 当前准入 |
| --- | --- | --- |
| A1/A2/A3 | `POST /api/a1/assets`；`AssetService.register_asset / update_metadata / update_responsibility / responsibility_history`。责任校验、专业绑定及期望修订由服务处理。 | **PASS** 源码入口。初始化走现有 HTTP 或 Application Service，后者需宿主提供受信身份及依赖。 |
| A4 | `GET /api/a4/assets`、`GET /api/a4/assets/{asset_id}/context`；受信组合根挂 `POST /api/a4/context-bundle`。`A4Service.discover / get_context / get_context_bundle`，读取专业正文及 A6 有效版本；现行 ContextLevel 和 Bundle v1 仍服务存量消费者。Go `connectors/abc/client.go` 和 ONTOEXEC `api.py / asset_resolver.py` 有实际调用代码。 | **PASS** 现行入口。目标统一组织机制、局部与公共约束、跨根依赖语义、预算及兼容切换按 IF-001/002/003/008 审核。消费者实际联调 **NOT_RUN**。 |
| A5/A6 | `A5Service.validate / create / revise / publish / get_effective_revision / derivation_input`，普通关联服务单独管理。发布操作走 A5 正式代/修订/审核，组合协调 A5→C2。`LifecycleService.activate / deactivate / resolve_effective` 复核精确版本、审批、确定性兼容并防止旧代覆盖。 | **PASS** 服务与契约。没有定位完整的正式 A5/C1 管理 HTTP 套件。采用现有 Module Service/Contract；补接口由 P 独立评审。 |
| B1 | `POST /api/b1/model-imports`，另有 version-browser、model-versions、version-references、version-graph、model-discovery、model-comparison；`B1Service.import_package / read_package / browse`。发布衔接专业审核和 A6。 | **PASS** 源码入口及本地 V1.1 RDFLib 解析：1315 triples，28 类、54 对象属性、132 数据属性。V1.2 兼容及真实导入 **NOT_RUN**。 |
| B2/B3 | `B2Service.create / edit / get / content / dependencies / plan_metric_acquisition`；现存 `Kind` 只有 TERM、METRIC、RULE。`B3Service.for_kind` 提供 B3.1–B3.5 专业分类服务，调用 `create / edit / get / exact / dependencies`；精确读绑定修订及摘要。 | **PASS** 已有 Application Service。B2.4/2.5 的专业数据类型和写入入口 **BLOCKED**（P/专业设计审批），其演示内容可先做离线工件。B3 正式审核、跨类别依赖和 A4/D/F 联验 **NOT_RUN**。 |
| C1 | `C1Service.register_source / register_resource / get_resource / describe_resource`。`describe_resource` 返回经授权的资源元数据；关系结构证明由 A5 `StructureProvider.read` 注入，旧 C2 seed 的 `StructureProofs` 示例查询 `information_schema.COLUMNS`。Neo4j 源/图资源登记类型已有。 | **PASS** 资源元数据和结构 Port。可配置、获权的正式结构探查提供方和图查询/版本/范围/证据真实接入 **BLOCKED**，归 P（IF-010 及 A5/C1 结构权威）。 |
| C2 | `C2Service.prepare_runtime_config / export_candidate / validate_runtime_config / activate_runtime_config / get_runtime_status`。检查正式 A5、有效 B1/A6、C1 版本、Ontop 连接/部署且遵守撤销。旧受信 HTTP `POST /c2/v1/semantic-query` 调 `execute_semantic_query`，INPROC 同类。`execute_reviewed_result` 与 `execute_verified_facts` 是另两条服务路径。 | **PASS** 结构存在。真实 ACTIVE、Ontop 身份、派生配置绑定、读后权限、完整性和回执 **BLOCKED**；回退必须复验仍有效旧配置。 |

以上应用入口均以受信证据及具体服务授权为前提。主要证据为 [A1/B1 HTTP](../../../backend/src/cognitive_platform/authoring_rest.py)、[A4 HTTP](../../../backend/src/cognitive_platform/domains/a_assets/a4_rest.py)、[A5 发布](../../../backend/src/cognitive_platform/domains/a_assets/a5_service.py#L205)、[C1 服务](../../../backend/src/cognitive_platform/domains/c_resources/c1_service.py#L133)、[C2 HTTP](../../../backend/src/cognitive_platform/c2_http.py)、[T04-03 接口协作台账](../02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)。

### FactPorts 与跨模块交接

| 接缝 | 当前状态与下一责任 |
| --- | --- |
| `resolve` | **PASS** 内部接缝。注入式 adapter 调 B2 精确计划，核对唯一启用来源、版本/摘要、请求与安全上下文、切片、review、有效期及声明集合。正式 B2 取得来源批准、C1 ID、A5/C2 精确绑定和来源侧可独立签发清单 **BLOCKED**。I 可做版本化业务批次和来源清单，专业/B2、A5/C1、数据责任人签认真实权威。 |
| 共同观察与覆盖 | **PASS** C2 离线实现具有 2–8 集合核验接缝；历史 04C-2 的独立预期属于旧离线证据。新正/负例、键粒度/单位/时间角色、覆盖清单与错误联接 oracle 归 I。真实签发、实际基线和权限范围归 P/X 共同核验，仍 **BLOCKED**。 |
| `read` | **PASS** 接缝接受已获准部署及预算，服务复核 ACTIVE、不变绑定、共同观察、覆盖键/页证据。真实逐集合有界 Ontop 读取和状态映射 **BLOCKED**，归 C2/Ontop 与来源负责人。 |
| `record` / G | **PASS** 内部要求记录整包和每集合持久回执，再复核授权/相同依赖后披露。真实 User+Application/Agent 双主体、实际贡献范围、撤权、原子留证与获权读证 **BLOCKED**，由 G 与 ABC 签约。 |
| D/E/F | **PASS** 源码证据存在旧 A4 和 C2 HTTP/INPROC 消费；在 `backend/platform`、`ontoexec`、`deployment` 限定检索无新 `c2_facts / FactPortProviders / execute_verified_facts` 消费匹配。D/F 的新真实路径及 E 固定步骤消费 **BLOCKED**，需对端审批请求/状态/回执、规则缺证语义、CR-03 跨存储分工。前端只核查依赖，消费验证留 X。 |

`build_abc_providers` 只有传入完整 `FactPortProviders` 才挂上 `c2_facts`；缺失时按不可用关闭。固定审核结果与旧语义查询各有独立路径。避免用旧 COUNT/LIST 替代已核验的多集合事实或用实际读取结果反推独立覆盖。 [内部端口](../../../backend/src/cognitive_platform/domains/c_resources/c2_fact_ports.py) · [组合注入](../../../backend/src/cognitive_platform/abc_provider.py#L296) · [披露与审计](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py#L499) · [R1 历史记录](./T04-04C-3B-R1_AB内装配与MySQL开发环境准备执行报告.md) · [ENV-01B 历史记录](./T04-ENV-01B_MySQL-Neo4j现有环境验证执行报告.md)


## 6. 本机环境、账号与操作清单

| 环境项 | 本轮证据与状态 |
| --- | --- |
| Python / ABC | 系统及模块 `.venv` 均为 Python 3.13.8。项目 venv 的 `pip check` 退出 0，FastAPI 0.161.1、uvicorn 0.54.0、mysql-connector-python 26.7.0、Neo4j driver 6.4.1、RDFLib 7.6.0 可用。根 README 的历史启动命令要按模块工作目录解释。启动和真实依赖组合 **NOT_RUN**。 |
| MySQL | `MySQL84` 服务和握手 **PASS**，CLI 在标准 MySQL 8.4 安装路径。本轮未发起登录、未读取密码、DSN 或加密登录文件内容。仅发现本机 MySQL 加密登录文件存在，尚无已获准项目登录引用。DB server UUID、实际 schema 大小写、资源归属及有效 grants 本轮 **BLOCKED**。 |
| 历史 MySQL 角色 | ENV-01B 记录 `be05_ontop_b_ro@127.0.0.1` 仅事实库七表 SELECT；目标现有身份优先复用。`be04_data_read` 和 `opt04a_facts_reader` 按原用途保护。`be05_ontop_a_ro` 只覆盖部分源表，历史未找到合格的专用源读身份。有效会话身份、角色、追加后的列/表权限均待实查。 |
| 本机配置来源 | 已查根、模块、ABC backend、根 backend、ONTOEXEC、deployment 的常用本地 `.env` 路径均未发现。模块 `.env.example` 有 `APP_NAME`、`MYSQL_HOST/PORT/DATABASE/USER/PASSWORD`，配置源码另读 `LOG_LEVEL`。BE-04 模板以 `BE04_MYSQL_*` 分源、目标读写及图源身份，Neo4j 使用 `NEO4J_URI/DATABASE/USER/PASSWORD`，图加载另有 `BE04_NEO4J_WRITE_*`。本进程未发现相应变量名。C1 管理表保存 `credential_ref`；受信宿主负责在本机安全入口解析或注入。 |
| Neo4j / Docker | 专用容器与 data 卷已核实，宿主端口对应。未触碰 `romantic_dijkstra`，无须人工启动容器。历史服务库候选为 `neo4j`，本轮实际库名/可访问角色/凭据引用 **BLOCKED**。 |
| Ontop / Java | Java 17.0.20.1、Ontop 5.5.0，安装目录 `C:/ontop` 且有 MySQL JDBC `26.10.0`。当前未设 `ABC_C2_MANIFEST_FILE`；限定目录未发现可证明生产或本机 ACTIVE 的工件。回环 8080、18710、18730、28710 本轮未连通。安装 **PASS**，正式派生/生效/只读查询 **BLOCKED**。 |
| Go / 前端 / 下游 | `backend/platform/go.mod` 要求 Go 1.26.0。`go` 在 PATH 和所检常见路径不可见，`go version` 未启动进程；可能有未配置的安装。Node v24.22.3、pnpm 11.25.0（均来自 Codex 运行环境）可执行，npm 未发现，前端未见 `node_modules/vite`；仓库含 npm lock，Vite dev 配置见源码。ONTOEXEC 仓库有自己的 requirements，所检项目 venv 不存在。全栈构建/启动 **NOT_RUN**。 |

访问角色按用途独立。原始库结构和获准源表仅 SELECT。目标事实运行身份仅白名单表/视图 SELECT。管理服务身份由各权威表限定日常读写，显式迁移账号持批准的 DDL。初始化写身份仅为获准源、事实和图对象的专用身份，平台管理记录仍经各权威服务写入。Neo4j 读与加载分开，Ontop 不使用管理员或迁移身份。

### 一次性人工操作清单

| ID / 影响 | 负责人、实际证据及为何人工 | 精确操作及单独授权边界 | 成功验证 |
| --- | --- | --- | --- |
| M01 · G0 | 用户。离线范围、表候选、P/X 缺口仍待审核。 | 审阅 §2–5 和 §7，确认独立目录与白名单，决定是否单独派发离线建设。 | 单独第二阶段任务说明范围及批准项。 |
| M02 · 仅 LOCAL | 用户/本机 MySQL 管理员负责提供现有会话，Codex 做结构对照。当前服务在线，无安全项目会话。已登录 UI 可更快核实实例授权。 | 在 Workbench 或批准的现有客户端选择本项目 3306 实例。用已获准结构查询身份执行附录 B 的身份、库名、表/列/键查询。若现有只读账号看不见目标管理库，由管理员自己从已批准会话确认存在性。仅对实际归属和已批准目标逐表取 DDL。仅反馈非敏感 schema 名/权限摘要或在安全入口准备已获准引用。任何建库/迁移独立批准。 | 匹配服务与历史 UUID，确认大小写模式、实际 25/7 表及目标管理库是否存在、管理表/外键与仓库差异。权限不足时明确标为不可见。 |
| M03 · 仅 LOCAL | MySQL 管理员/来源和目标所有人，Codex 做最小权限实测。历史目标有七表授权，源读范围不足。 | 先试现有已批准 `be05_ontop_b_ro` 的安全登录路径。白名单冻结后再由管理员在 Workbench 管理界面选中相应回环账号，按白名单逐表/视图设置 SELECT，核对无写/DDL/转授；源库复用可满足范围的专用只读账号，确证缺失才单独审批创建。凭据仅在本机安全入口输入，管理服务、迁移和初始化账户独立审批。 | 分别用已批准账号在其会话执行 `SELECT CURRENT_USER(), CURRENT_ROLE()`、`SHOW GRANTS FOR CURRENT_USER`；按需检查角色生效授权和实例强制角色。再用结构查询或 `SELECT <获准列> FROM <获准表> LIMIT 0` 验证。 |
| M04 · 仅 LOCAL | 图管理员/用户提供已有会话，Codex 校验 C1 引用。容器已运行，图 database 与只读访问未核实。 | 在现有专用 Neo4j Browser 或项目已批准的 Cypher 客户端输入本机凭据，核对连接指向 `manufacturing-neo4j`。在获准会话查看 `SHOW DATABASES`，切到相应项目库后执行 `RETURN 1 AS ok` 并使用现有项目权限核查方式确认读角色。只有确认缺口后才申请改授权；无需启动容器。 | 获准库名、online 状态、现有读身份及范围已确认；目标 C1 real resource ID 与批准库一致。图读取 P 项交付后再实测，PRE-01 无图样本查询。 |
| M05 · 仅 LOCAL | ABC/C2、部署和 A5 所有者，用户只在本机交互或授权时协助。已装 5.5.0，未确认正式 ACTIVE。 | 先核实现有部署；从 A5 有效发布与 B1/C1 派生候选，使用 M03 事实只读身份，按 C2 的 validate、部署核证、activate 顺序完成。启动或修改本机配置独立批准。 | `get_runtime_status` 返回实际 ACTIVE、ConfigRef/摘要与已批准部署一致，授权正例和撤销/版本负例有实际回执；缺一维时留 **BLOCKED**。 |
| M06 · 仅 LOCAL 全栈 | Go/前端/ONTOEXEC 负责人，Codex 先复用既有安装。Go 缺命令、前端缺已装依赖、ONTOEXEC 无所检 venv。 | 如确需全栈实测，先在获准终端定位现有 Go，验证 `go version` 满足项目 1.26.0 后再调整当前会话 PATH。确认前端包管理器与 lock，验证 Node/包管理器可执行、通过批准后按 lock 装项目依赖；ONTOEXEC 同样先定位既有 venv。安装/升级与服务启动分别审批。 | Go 版本、前端锁文件安装和项目构建、ONTOEXEC Python 依赖检查及实际应用健康检查有退出结果。离线 I 无需这些人工操作。 |
| M07 · LOCAL 写入审批 | 用户、DB/图/各域数据所有人。管理库和真实跨域引用尚未核实。 | 在第二阶段形成具体实例、库/表/图标签及稳定 ID 白名单和备份后，只批准必要的 DDL、演示资产替换和加载。共用表、正式知识、审计、权限和其他模块资产均由所有者核对依赖。批准前只生成计划。 | 历史配置和备份可恢复、约束有效、演示白名单与批准一致，非演示对象及回执可追溯。 |
| M08 · 仅真实链路 | ABC/C1/C2、业务、G、D/E/F 负责人。真实 FactPorts 和图调用仍缺正式接线。 | 审批 B2 来源、共同观察/每集合覆盖、C2 有界读取、G 持久证据、D/F 消费与 E 固定步骤。签认 CR-03 四证据和缺证语义、OTD 日期/版本、预留归属、损耗/转换及正式 TTL 语义变更。 | 实际组件、真实消费者和 E2E 证据齐备，各自使用正负样板及独立 oracle；通过后再评估正式基线修订。 |

Python、MySQL/Neo4j 服务和 Ontop 安装核实，无需人工重复。业务 DDL、数据、TTL、Mapping、图工件、场景和独立预期由 Codex 在另行派发后编制。

## 7. 第二阶段候选白名单与批次

| 批次与门禁 | 工作范围与验收 | 最小修改白名单候选 |
| --- | --- | --- |
| I-1 · G0 后离线 | 定 V1.2 候选、源/事实/图逻辑结构、角色共用业务键、新独立 oracle 及版本/来源协议。按 SC-01–08 做静态规格对照。物理 DDL、TTL 语义兼容和正式口径由专业所有者审核。 | `modules/ontologymodel/scripts/initialization/supply_chain/{README.md,manifest.*,ontology/,business_data/,graph_data/,scenarios/,validation/}`。 |
| I-2 · I-1 范围审核后离线 | 完成可重复工件和正式调用计划、检查模式、来源独立覆盖、B2/B3 知识及 A/C 映射。验证新输入、固定预期、错误联接、缺页、版本、单位、范围和依赖。 | 同一目录下 `metadata/mappings/`、`knowledge/`、统一入口和项目既有任务/执行记录。专用验证优先放 I，不改现行通用回归。 |
| P · 单独授权 | 先立项 C1 权威结构/图访问、缺失 B2.4/2.5 类型、C2 真实提供方、A4 兼容改进；优先复用现行 Service/Contract。 | 经批准的 `modules/ontologymodel/backend/src/cognitive_platform/` 对应 A/B/C 文件、需要的模块测试和 `contracts/`；确认真实结构后才按需要加显式域迁移。 |
| LOCAL · 单独批准环境/写入 | 按依赖从管理库检查或显式迁移、源/事实/图装载开始，随后走 B1/A1/A6、C1、A5、C2、B2/B3、A4 真实门禁。保留独立检查、运行版证据和恢复路径。 | 仅执行已批准工件对批准对象写入。普通平台启动无种子或迁移绑定。 |
| X · 对端审批 | D/E/F/G、Go 和前端的接口/消费交接。先确认现行契约兼容及所有者，再用真实身份和组件完成正负 E2E。 | 本任务只写模块执行报告和随独立任务批准的交接记录。 |

旧记录、已有未提交改动、历史交付和对端代码均列于保护范围。若 P 的接口或数据权威需要改变，先评审并更新正式契约/决策。PRE-01 对正式文档的实际改动为零。需要正式评审的差异包括 A4 三层上下文到统一组织、B2.4/2.5 专业写入、C1 图入口、FactPorts 和 G 回执、管理库实际 Schema 与共享引用。真实组件状态不能由离线工件通过推升。

## 8. 实际命令、结果与变更

| 检查 | 实际命令或方式 | 退出值与证据 |
| --- | --- | --- |
| Git 开工 | `git rev-parse HEAD`、`git rev-parse --show-toplevel`、`git status --short --branch --untracked-files=all`；以 `git -c core.quotePath=false status --short --branch --untracked-files=all` 留存可读版 | 0。完整快照见附录 C。开工 `git diff --stat` 仅既有七文件改变。 |
| 资料与源码 | `Get-Content -Encoding UTF8` 核对附件、模块 AGENTS/索引、主设计和当前正式基线；`rg -n` 定位 T04 报告、契约、服务、调用与脚本 | 有匹配的检索 0；对当前运行目标字面量 `cognitive_platform_metadata` 和 D/E/F 新 FactPorts 消费的限定检索 1（无匹配）。源码和历史证据见 §2–5。 |
| SQL/DDL 静态 | 模块 venv `python -B -X utf8 -`，标准库读文件，按每个 CREATE TABLE 的括号块提取列类型和键，断言 25/7；另用 `rg -ni 'create table\|foreign key\|references \|alter table'` 定位迁移和约束 | 0。附录 A 和 §4。未执行 SQL 文件或数据脚本。 |
| MySQL Windows 服务 | `sc.exe query MySQL84`；经批准补查 `sc.exe queryex MySQL84`、`Get-NetTCPConnection -State Listen -LocalPort 3306,7474,7687`，按 mysqld 过滤 CIM 进程 | 常规 SC 5（拒绝），经批准 SC 和复核命令均 0。服务 PID 5844、3306 监听 PID 8016。默认 CIM 列举被拒。 |
| 回环握手与发现 | PowerShell `TcpClient.ConnectAsync`：3306/33060/7474/7687 与已知应用端口，3306 仅读协议欢迎包；`Invoke-RestMethod http://127.0.0.1:7474/` 只取版本和 edition | 脚本 0，四端口可达。8000 超时，8080/5173/18082/18710/18730/28710 返回连接异常。脚本汇总探测，端点失败仍各自记录。 |
| Docker | `docker version --format '{{.Client.Version}}'`、`docker container inspect --format <名称/镜像/状态/端口/卷> manufacturing-neo4j` | 默认会话退出 1，API 管道拒绝。经批准仅检查目标容器，退出 0。见 §6。 |
| Ontop 与依赖 | `java -version`、`java -cp 'C:\ontop\lib\*;C:\ontop\jdbc\*' it.unibz.inf.ontop.cli.Ontop --version`、`.venv\Scripts\python.exe --version`（模块下）、`python --version`、模块 venv `python -B -m pip check`、`node --version`、`pnpm --version` | 均 0。`go version` 命令未找到，无 Go 进程退出码。配置目录搜索 `rg --files` 查 `.obda/.properties/manifest`：模块 0（只定位历史片段），安装和 deployment 1（无匹配）。 |
| TTL 本地解析 | 模块 venv `python -B -X utf8 -`，用 RDFLib Turtle 解析现有本地文件，按 OWL RDF 类型计数 | 0。和主设计所载 28/54/132 匹配。该项为现有 TTL 本地解析。 |
| 凭据来源 | `Test-Path` 检查常用 `.env` 和批准路径的存在性，模板/进程只列变量名，`git check-ignore` 查模块和根忽略规则 | 脚本 0。未登录、未提取凭据内容。 |
| 真实 DDL / 身份 / 图 / 链路 | 无本轮认证访问，附录 B 为后续命令 | **BLOCKED / NOT_RUN**，均无实际客户端退出码。 |
| 交付校验 | `git rev-parse HEAD`、`git diff --check`、开工与收尾 `git status` 比对、报告链接与表项检查 | 退出 0。HEAD 一致，状态差集仅本报告，66 处本地链接、32 条源/目标结构记录和 8 项人工事项校验通过。 |

本轮没有源码、契约、数据库、图、账号、授权、运行配置、容器状态或依赖变更，也没有 Git 暂存、提交或清理。正式文档无更新。交付后等 G0 审阅。

## 附录 A · 仓库 SQL 结构明细

以下为仓库定义。点击表名查看对应的列空值、默认值、字符集、表及字段注释原文。源 SQL 主要靠字段命名和相邻注释表述业务引用。目标七表 DDL 对全部列和表给出 `COMMENT`，附录保留类型及键，库上实际注释待结构验证。源、目标合计 32 条结构记录。

### A.1 原始库 25 表

| 表与定义位置 | 物理键 | 字段与类型（定义顺序） |
| --- | --- | --- |
| [customers](../../../scripts/data_setup/mysql/create-database.sql#L5) | `PRIMARY KEY (customer_id)` | `customer_id varchar(50)`、`customer_name varchar(200)`、`priority_level varchar(20)`、`credit_limit decimal(18,2)`、`penalty_threshold_days int`、`penalty_rate decimal(8,4)`、`max_penalty_cap decimal(18,2)`、`force_majeure_clause tinyint(1)`、`delivery_reliability decimal(5,4)`、`complaint_sensitivity varchar(10)`、`account_manager varchar(100)` |
| [customer_orders](../../../scripts/data_setup/mysql/create-database.sql#L44) | — | `order_id varchar(50)`、`customer_id varchar(50)`、`item_id varchar(50)`、`quantity decimal(18,4)`、`unit varchar(20)`、`requested_date date`、`committed_date date`、`order_priority int`、`order_type varchar(20)`、`special_requirements json`、`status varchar(30)`、`created_at datetime` |
| [finished_items](../../../scripts/data_setup/mysql/create-database.sql#L81) | — | `item_id varchar(50)`、`item_description varchar(200)`、`item_category varchar(20)`、`safety_stock decimal(18,4)`、`min_order_quantity decimal(18,4)`、`lot_size_rule varchar(50)`、`shelf_life_days int`、`abc_classification varchar(10)` |
| [work_centers](../../../scripts/data_setup/mysql/create-database.sql#L110) | — | `wc_id varchar(50)`、`wc_name varchar(200)`、`wc_type varchar(20)`、`plant_id varchar(50)`、`standard_capacity_per_day decimal(18,4)`、`efficiency_factor decimal(8,4)`、`overtime_capacity_per_day decimal(18,4)`、`overtime_cost_rate decimal(18,4)`、`bottleneck_flag tinyint(1)`、`utilization_target decimal(8,4)` |
| [work_center_calendar](../../../scripts/data_setup/mysql/create-database.sql#L130) | — | `calendar_id varchar(50)`、`wc_id varchar(50)`、`work_date date`、`available_hours decimal(10,2)`、`maintenance_hours decimal(10,2)`、`overtime_hours decimal(10,2)` |
| [production_orders](../../../scripts/data_setup/mysql/create-database.sql#L211) | — | `wo_id varchar(50)`、`order_id varchar(50)`、`item_id varchar(50)`、`planned_quantity decimal(18,4)`、`confirmed_quantity decimal(18,4)`、`scrap_quantity decimal(18,4)`、`planned_start datetime`、`planned_end datetime`、`actual_start datetime`、`actual_end datetime`、`forecast_end datetime`、`priority int`、`status varchar(30)`、`delay_risk_score decimal(8,4)`、`bom_snapshot json` |
| [operations](../../../scripts/data_setup/mysql/create-database.sql#L236) | — | `op_id varchar(50)`、`wo_id varchar(50)`、`op_sequence int`、`op_description varchar(200)`、`wc_id varchar(50)`、`setup_time_hours decimal(12,4)`、`process_time_per_unit_hours decimal(12,6)`、`queue_time_hours decimal(12,4)`、`move_time_hours decimal(12,4)`、`total_lead_time_hours decimal(14,4)`、`actual_setup_time decimal(12,4)`、`actual_processing_time decimal(12,4)`、`parallel_flag tinyint(1)`、`status varchar(30)`、`completion_percentage decimal(6,2)`、`quality_hold_flag tinyint(1)` |
| [operation_dependencies](../../../scripts/data_setup/mysql/create-database.sql#L270) | — | `id varchar(50)`、`op_id varchar(50)`、`predecessor_op_id varchar(50)`、`overlap_percentage decimal(6,2)` |
| [inventory](../../../scripts/data_setup/mysql/create-database.sql#L287) | — | `inventory_id varchar(50)`、`item_id varchar(50)`、`plant_id varchar(50)`、`storage_location varchar(50)`、`on_hand_qty decimal(18,4)`、`in_transit_qty decimal(18,4)`、`reserved_qty decimal(18,4)`、`available_qty decimal(18,4)`、`reorder_point decimal(18,4)`、`last_updated datetime`、`data_source varchar(30)` |
| [inventory_inbound](../../../scripts/data_setup/mysql/create-database.sql#L313) | — | `inbound_id varchar(50)`、`item_id varchar(50)`、`source_type varchar(20)`、`source_id varchar(50)`、`expected_arrival_date date`、`quantity decimal(18,4)`、`status varchar(30)` |
| [bom_headers](../../../scripts/data_setup/mysql/create-database.sql#L328) | — | `bom_id varchar(50)`、`bom_version varchar(30)`、`parent_item_id varchar(50)`、`effective_from date`、`effective_to date` |
| [bom_items](../../../scripts/data_setup/mysql/create-database.sql#L341) | — | `bom_item_id varchar(50)`、`bom_id varchar(50)`、`child_item_id varchar(50)`、`level int`、`quantity_per decimal(18,6)`、`scrap_factor decimal(10,6)`、`phantom_flag tinyint(1)`、`purchase_or_make varchar(20)` |
| [bom_alternatives](../../../scripts/data_setup/mysql/create-database.sql#L363) | — | `alt_id varchar(50)`、`bom_item_id varchar(50)`、`alt_item_id varchar(50)`、`usage_priority int`、`substitution_ratio decimal(12,6)`、`approval_status varchar(30)` |
| [suppliers](../../../scripts/data_setup/mysql/create-database.sql#L375) | — | `supplier_id varchar(50)`、`supplier_name varchar(200)`、`supplier_tier varchar(30)`、`standard_lt_days int`、`rush_lt_days int`、`lt_variability decimal(10,6)`、`moq decimal(18,4)`、`capacity_limit decimal(18,4)`、`on_time_rate decimal(8,4)`、`quality_pass_rate decimal(8,4)`、`average_delay_days decimal(10,4)`、`geo_risk_level varchar(20)`、`single_source_flag tinyint(1)` |
| [item_suppliers](../../../scripts/data_setup/mysql/create-database.sql#L398) | — | `id varchar(50)`、`item_id varchar(50)`、`supplier_id varchar(50)`、`is_primary tinyint(1)` |
| [routings](../../../scripts/data_setup/mysql/create-database.sql#L414) | — | `routing_id varchar(50)`、`item_id varchar(50)`、`routing_version varchar(30)`、`routing_type varchar(30)`、`total_lead_time_days decimal(12,4)`、`critical_path_ops json`、`bottleneck_wc_id varchar(50)`、`min_batch_size decimal(18,4)`、`max_batch_size decimal(18,4)` |
| [routing_operations](../../../scripts/data_setup/mysql/create-database.sql#L432) | — | `routing_op_id varchar(50)`、`routing_id varchar(50)`、`op_sequence int`、`wc_id varchar(50)`、`standard_setup_hours decimal(12,4)`、`standard_process_hours decimal(12,6)` |
| [routing_alternatives](../../../scripts/data_setup/mysql/create-database.sql#L456) | — | `id varchar(50)`、`routing_id varchar(50)`、`alternative_routing_id varchar(50)`、`applicability_condition varchar(1000)` |
| [atp_commitments](../../../scripts/data_setup/mysql/create-database.sql#L467) | — | `commitment_id varchar(50)`、`order_id varchar(50)`、`commitment_version int`、`committed_date date`、`commitment_type varchar(30)`、`confidence_score decimal(8,4)`、`risk_level varchar(20)`、`reason_chain_json json`、`cost_impact decimal(18,4)`、`capacity_snapshot json`、`inventory_snapshot json`、`competing_orders json`、`created_by varchar(30)`、`created_at datetime`、`actual_delivery_date date`、`deviation_days int` |
| [work_center_shifts](../../../scripts/data_setup/mysql/create-database.sql#L493) | — | `shift_id varchar(50)`、`wc_id varchar(50)`、`shift_name varchar(50)`、`start_time time`、`end_time time`、`available_days json` |
| [work_center_setup_matrix](../../../scripts/data_setup/mysql/create-database.sql#L503) | — | `setup_id varchar(50)`、`wc_id varchar(50)`、`from_item_id varchar(50)`、`to_item_id varchar(50)`、`setup_time_hours decimal(10,4)` |
| [work_center_maintenance_schedule](../../../scripts/data_setup/mysql/create-database.sql#L512) | — | `maintenance_id varchar(50)`、`wc_id varchar(50)`、`maintenance_type varchar(50)`、`start_datetime datetime`、`end_datetime datetime`、`status varchar(30)`、`description varchar(500)` |
| [component_items](../../../scripts/data_setup/mysql/create-database.sql#L523) | — | `item_id varchar(50)`、`item_description varchar(200)`、`item_category varchar(50)`、`base_unit varchar(20)`、`purchase_or_make varchar(20)` |
| [purchase_orders](../../../scripts/data_setup/mysql/create-database.sql#L542) | — | `po_id varchar(50)`、`supplier_id varchar(50)`、`item_id varchar(50)`、`ordered_quantity decimal(18,4)`、`expected_arrival_date date`、`status varchar(30)` |
| [routing_operation_dependencies](../../../scripts/data_setup/mysql/create-database.sql#L555) | — | `dependency_id varchar(50)`、`routing_op_id varchar(50)`、`predecessor_routing_op_id varchar(50)`、`overlap_percentage decimal(6,2)` |

### A.2 平台事实库七表

| 表与定义位置 | 物理键 | 字段与类型（定义顺序） |
| --- | --- | --- |
| [inventory](../../../scripts/data_prep/be04/mysql_target_schema.sql#L5) | `PRIMARY KEY (inventory_id)` | `inventory_id varchar(50)`、`item_id varchar(50)`、`plant_id varchar(50)`、`storage_location varchar(50)`、`on_hand_qty decimal(18,4)`、`in_transit_qty decimal(18,4)`、`reserved_qty decimal(18,4)`、`available_qty decimal(18,4)`、`reorder_point decimal(18,4)`、`last_updated datetime`、`data_source varchar(30)` |
| [inventory_inbound](../../../scripts/data_prep/be04/mysql_target_schema.sql#L20) | `PRIMARY KEY (inbound_id)` | `inbound_id varchar(50)`、`item_id varchar(50)`、`source_type varchar(20)`、`source_id varchar(50)`、`expected_arrival_date date`、`quantity decimal(18,4)`、`status varchar(30)` |
| [purchase_orders](../../../scripts/data_prep/be04/mysql_target_schema.sql#L31) | `PRIMARY KEY (po_id)` | `po_id varchar(50)`、`supplier_id varchar(50)`、`item_id varchar(50)`、`ordered_quantity decimal(18,4)`、`expected_arrival_date date`、`status varchar(30)` |
| [work_center_calendar](../../../scripts/data_prep/be04/mysql_target_schema.sql#L41) | `PRIMARY KEY (calendar_id)` | `calendar_id varchar(50)`、`wc_id varchar(50)`、`work_date date`、`available_hours decimal(10,2)`、`maintenance_hours decimal(10,2)`、`overtime_hours decimal(10,2)` |
| [work_center_shifts](../../../scripts/data_prep/be04/mysql_target_schema.sql#L51) | `PRIMARY KEY (shift_id)` | `shift_id varchar(50)`、`wc_id varchar(50)`、`shift_name varchar(50)`、`start_time time`、`end_time time`、`available_days json` |
| [work_center_maintenance_schedule](../../../scripts/data_prep/be04/mysql_target_schema.sql#L61) | `PRIMARY KEY (maintenance_id)` | `maintenance_id varchar(50)`、`wc_id varchar(50)`、`maintenance_type varchar(50)`、`start_datetime datetime`、`end_datetime datetime`、`status varchar(30)`、`description varchar(500)` |
| [atp_commitments](../../../scripts/data_prep/be04/mysql_target_schema.sql#L72) | `PRIMARY KEY (commitment_id)` | `commitment_id varchar(50)`、`order_id varchar(50)`、`commitment_version int`、`committed_date date`、`commitment_type varchar(30)`、`confidence_score decimal(8,4)`、`risk_level varchar(20)`、`reason_chain_json json`、`cost_impact decimal(18,4)`、`capacity_snapshot json`、`inventory_snapshot json`、`competing_orders json`、`created_by varchar(30)`、`created_at datetime`、`actual_delivery_date date`、`deviation_days int` |

## 附录 B · 待批准会话的结构核验命令

仅在 M02/M03 提到的现有批准会话执行。未执行，不能视作本轮实测。范围限定于本项目的三个 schema。`INFORMATION_SCHEMA` 依会话权限裁剪；只有具备已批准可见性的账号才能确认某个库实际不存在。库内对象获准后，可对照附录 A 和 §4 逐表执行 `SHOW CREATE TABLE` 或对视图执行 `SHOW CREATE VIEW`。仅记录结构、必要注释和权限范围，避免输出无关标识和配置值。管理员应单独核对需保护的触发器及跨库依赖。

```sql
SELECT @@version, @@port, @@lower_case_table_names,
       LEFT(SHA2(@@server_uuid, 256), 12) AS server_uuid_sha256_prefix,
       CURRENT_USER(), CURRENT_ROLE();
SHOW GRANTS FOR CURRENT_USER;

SELECT SCHEMA_NAME, DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME
FROM information_schema.SCHEMATA
WHERE LOWER(SCHEMA_NAME) IN
  ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
ORDER BY SCHEMA_NAME;

SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE, ENGINE, TABLE_COLLATION, TABLE_COMMENT
FROM information_schema.TABLES
WHERE LOWER(TABLE_SCHEMA) IN
  ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
ORDER BY TABLE_SCHEMA, TABLE_NAME;

SELECT TABLE_SCHEMA, TABLE_NAME, ORDINAL_POSITION, COLUMN_NAME, COLUMN_TYPE,
       IS_NULLABLE, COLUMN_DEFAULT, EXTRA, COLLATION_NAME, COLUMN_COMMENT
FROM information_schema.COLUMNS
WHERE LOWER(TABLE_SCHEMA) IN
  ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
ORDER BY TABLE_SCHEMA, TABLE_NAME, ORDINAL_POSITION;

SELECT TABLE_SCHEMA, TABLE_NAME, CONSTRAINT_NAME, COLUMN_NAME, ORDINAL_POSITION,
       REFERENCED_TABLE_SCHEMA, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME
FROM information_schema.KEY_COLUMN_USAGE
WHERE LOWER(TABLE_SCHEMA) IN
  ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
   OR LOWER(REFERENCED_TABLE_SCHEMA) IN
  ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
ORDER BY TABLE_SCHEMA, TABLE_NAME, CONSTRAINT_NAME, ORDINAL_POSITION;
```

## 附录 C · 开工 Git 保护清单

`git -c core.quotePath=false status --short --branch --untracked-files=all` 的开工输出。

```text
## codex/t04-abc
 M modules/ontologymodel/backend/src/cognitive_platform/abc_provider.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_model.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_service.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_validation.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_model.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_service.py
 M modules/ontologymodel/docs/00_current_project_baseline_index.md
?? docs/07-optimization/06-execution-records/T04-01_当前Worktree与本地运行环境只读盘点报告.md
?? "modules/ontologymodel/backend/resources/data initialization/T04_ABC基础数据与B知识资产初始化需求及详细设计_v1.0.md"
?? modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_fact_evidence.py
?? modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_fact_ports.py
?? modules/ontologymodel/backend/tests/contract/test_t04_c2_fact_ports.py
?? modules/ontologymodel/backend/tests/contract/test_t04_c2_result_evidence.py
?? modules/ontologymodel/backend/tests/contract/test_t04_c2_verified_facts.py
?? modules/ontologymodel/backend/tests/contract/test_t04_metric_contract.py
?? modules/ontologymodel/backend/tests/unit/test_t04_c2_fact_evidence.py
?? modules/ontologymodel/backend/tests/unit/test_t04_supply_facts.py
?? "modules/ontologymodel/docs/07-optimization/02-impact-analysis/MySQL 现状、数据结构与场景缺口记录.md"
?? "modules/ontologymodel/docs/07-optimization/02-impact-analysis/Neo4j 运行实例、BE-04 图数据与 B1 语义映射记录.md"
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_ABC详细设计与代码差异分析.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3B-R1_FactPorts接缝与本地MySQL阻塞台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3B-R2_MySQL实例与目标库核验报告.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3B-R2_Neo4j现有数据与C1-B知识权威映射盘点.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3B-R2_架构差异与方案建议.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3B-R2_环境阻塞与用户确认事项.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3_真实环境与跨模块链路验证差异报告.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3_真实组件验证结果与阻塞台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C_A5-C1-C2真实数据访问与证据契约差异分析.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C_A5-C1-C2贡献范围与事实完整性候选契约.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-ENV-01B_A05-A06-A07-B3.2真实数据覆盖矩阵.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-ENV-01B_MySQL双库结构与七表数据一致性验证报告.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-ENV-01B_Neo4j现有图投影内容复验与A5映射差异报告.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-环境-Neo4j现状与BE04图数据记录_v1.3.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/04-04A-R1_环境恢复与离线验收续执行.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-02_AB目标设计基线归档_v1.1.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-03_ABC详细设计差异分析与开发任务拆分.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04A_供应链离线验收基准实施任务_v1.1.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04B_B2.2指标定义与结果获取优化实施任务.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-1_C2通用结果直读与贡献证据核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-2_C2多事实集合完整性与共同观察核验实施任务.md
?? "modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3B-R1-ABC 内部 FactPorts 装配与本地 MySQL 开发环境就绪.md"
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3B-R2_MySQL环境核验与Neo4j数据盘点任务.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3B_真实FactPorts装配与端到端验证任务_候选.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3_真实组件与旧DF链路验证任务.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-ANALYSIS_A5-C1-C2真实数据访问与证据契约差异分析.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C_A5-C1-C2受控事实访问与证据实施任务_候选.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04_开发环境与测试数据持续授权规则_v1.0.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-01_当前Worktree与本地运行环境只读盘点报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-02_AB专题目标设计归档与模块基线索引更新报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-02_AB目标设计基线归档报告_v1.1.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-03_ABC详细设计与任务拆分报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04A-R1_环境恢复与离线验收报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04A_供应链离线验收基准执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04B_B2.2指标定义与结果获取优化执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-1_C2通用结果直读与贡献证据核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-2_C2多事实集合完整性与共同观察核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-3B-R1_AB内装配与MySQL开发环境准备执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-3B-R2_本地MySQL与Neo4j环境核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-3_真实组件与旧DF链路验证执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C_ANALYSIS_A5-C1-C2差异分析报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-ENV-01B_MySQL-Neo4j现有环境验证执行报告.md
?? modules/ontologymodel/docs/07-optimization/target-design/A模块讨论收敛与T04交接文档_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/B模块整体需求收口与认知网络设计_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/target-design-index.md
?? modules/ontologymodel/scripts/seeds/data/t04_supply_scenarios_v1.json
```
