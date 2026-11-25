# A/B/C 工程实现及跨模块架构与契约对齐说明 V0.1

> **状态** `DRAFT_FOR_CROSS_MODULE_REVIEW`
> **审查日期** 2026-11-25（北京时间）
> **评审对象** A/B/C 后端负责人、D/E 负责人、整体前端及 F/G 负责人

**审查快照。** 起始本机 `master` 与本地 `origin/master` 引用均为 `6cb8a7e90a7aef839b94361312322dcb0b4298ec`，提交标题记录 BE-01 至 BE-08。BE-09/A4、BE-10/C2、A5 D01-A/B、BE-08 消费接线及 ABC-VAL 工作台当时含未提交成果。编制期间本地 HEAD 更新为 `2e23b11ab6209bbf4e1f47d593197aac64b047e5`。终检时本地 `master` 领先本地远端跟踪引用 1 个提交，受审源码、契约及迁移与该 HEAD 一致。当前说明的完整稿包含该提交之后的文档增补。只检视本地历史和工作树，未取得其他负责人仓库工件。共同开发基线仍需三方约定可交接版本。

**证据范围。** 检视 BE-01 至 BE-10 的执行说明及子任务、对应报告、应用服务/DTO/Port/适配器、HTTP 挂载、迁移、单元/契约/真实验证测试入口及 ABC-VAL 记录。正式 D/E/F、生产 G1/G2 装配、整体产品前端的真实调用与签认材料在本快照中未查到。真实验证结论引用已有记录，本轮未联网采集项目证据、连接数据库、执行迁移、运行测试链或启停组件。

**状态读法。** **AS-IS** 代表当前代码，验证状态另列。**BASELINE** 引用当前文件中已确认方向，严守 OPEN、CANDIDATE、PROPOSED、DEFERRED、SUPERSEDED。**TO-ALIGN** 是待三方决定的对接事项。实现、验证、设计确认三列独立。隔离 MySQL/Ontop 通过、专项替身通过、正式跨组验收分别记录。编号 `BE-01` 至 `BE-10` 对应附件的 BE1—BE10。

| 权威范围 | 本次采用的基线及章节 |
| --- | --- |
| 项目规则与版本入口 | [AGENTS §§2–6、9–16](../../AGENTS.md) · [正式基线索引 §§1–2](../00_current_project_baseline_index.md) |
| 业务定位、能力与决策 | [蓝图 V1.2 §§4–7、13](../01-business-design/01_platform_blueprint_v1.2.md) · [能力目录 V1.2 §§3、8](../01-business-design/01_capability_catalog_v1.2.md) · [决策日志 V1.2 DEC-016、033–037 及跨阶段索引](../01-business-design/01_decision_log_v1.2.md) |
| 产品机制与页面边界 | [产品 V1.1 §§5–13](../02-product-design/02_platform_product_design_v1.1.md) · [H03 V1.1 §§8–11，含 ARCH-GATE 回收](../06-handoffs/H03_architecture_handoff_v1.1.md) |
| 技术边界、OPEN 和工程交接 | [架构 V0.3 §§3–8、10–12](../03-architecture/03_platform_technical_architecture_consolidated_v0.3.md) · [工程参考 V0.3 §§3.8–3.17、6、8–11](../05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md) · [基线修订指导 V0.3 §§0、8](../03-architecture/03_baseline_revision_guide_v0.3.md) · [技术交接 V0.3 §§3–6](../06-handoffs/03_technical_architecture_handoff_v0.3.md) |

业务蓝图、能力目录、决策日志支配业务定义，产品和技术文件分别在各自范围解释交互及工程机制。修订登记的 `APPLIED` 指设计文件回写。DEC-016/035 的旧逐业务 D 执行定义和 A5 绑定机制已 `SUPERSEDED`，CAP-023 编号及历史显示名保留。各 BE 任务的执行选择用于说明该项交付，ABC-VAL 场景和样例只证明特定技术路径。

## 一、开发成果与正式基线映射

前八项原任务的交接顺序与当前实现有演进。BE-02 文末曾预指 BE-05 为 A123，现行任务书确认 **BE-05 为 A5/Ontop、BE-06 为 A123**。BE-03 执行决策表属于 BE-03，BE-04 的数据准备和 BE-05 的两组 Ontop PoC 分别归其主任务。BE-08 的依赖、防漂移、固定查询与证据属于集成协调，BE-09 才实现 A4，BE-10 才实现 C2 提供方。D01-A/B 和 ABC-VAL 补齐相关链路，有独立证据。 [BE-02 逻辑交接](../../contracts/BE-02_abc_module_contracts.md) · [BE-03 决策确认](BE-03_execution_decision_confirmation.md) · [ABC-VAL-01 与 D01 附录](validation/ABC-VAL-01_scenario_baseline_and_execution_plan.md)

| 开发任务 | A/B/C 能力与 CAP | BASELINE 与设计确认状态 | AS-IS 实际内容 | 实现状态 | 验证状态与证据 | 代码证据 | 遗留问题 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [BE-01](BE-01_backend_engineering_foundation.md) | 工程底座，支撑各 CAP | 架构 §§8–9、ENG-01—10 已确认方向 | FastAPI 模块级 `app` 与统一入口，健康路由、配置、日志、MySQL 连接基础及工程约定 | 已实现最小底座 | [BE-01 工程报告](reports/BE-01_backend_engineering_report_20261119.md) 记录健康/导入/依赖通过，正式部署不在该验收 | [main.py](../../backend/src/cognitive_platform/main.py) · [health.py](../../backend/src/cognitive_platform/api/health.py) · [db.py](../../backend/src/cognitive_platform/db.py) | 生产装配、运行治理另验 |
| [BE-02](BE-02_module_boundaries_and_security_contracts.md) | A/B/C 逻辑边界，支撑 CAP-032 | 架构 §§6.7、7.7、8.3／G-SEC 已确认。认证及角色范围细节 OPEN | `SecurityContext`、直接用户与委托双身份、`AccessRequest`、`IdentityProvider`、`PolicyProvider`，`AccessControl.authorize` 默认关闭 | 已实现校验内核，生产提供方尚无证据 | [BE-02 报告](reports/BE-02_module_boundaries_and_security_contracts_report_20261119.md) 离线安全契约通过，正式认证/范围未验 | [security_context.py](../../backend/src/cognitive_platform/shared/security_context.py) · [access_control.py](../../backend/src/cognitive_platform/domains/g_governance/access_control.py) | 认证、审计、策略存储、审核时证明、可撤销范围 |
| [BE-03](BE-03_b1_business_semantic_assets.md) | B1、B1.1，CAP-007/008 | 架构 §§4.2、6.2／B1-01—06，原始 TTL 权威 CONFIRMED。SHACL 形状及 Semantica 使用 OPEN | `B1Service` 登记、不可变多成员包导入/确切读、RDFLib 解析、重建索引、术语浏览检索、独立注解及审核记录、跨领域版本化入/出引用 | 已实现本期八项，专业工具验证部分 | [BE-03 报告](reports/BE-03_b1_business_semantic_assets_report_20261120.md) 真实隔离 MySQL 事务、并发和授权范围验证通过。SHACL 未验，Semantica PoC OPEN | [b1_service.py](../../backend/src/cognitive_platform/domains/b_cognition/b1_service.py) · [b1_worker.py](../../backend/src/cognitive_platform/domains/b_cognition/b1_worker.py) · [B1 迁移](../../scripts/migrations/b1/001_create_b1_semantic_assets.sql) | 全平台 TTL 注解、形状集合、历史审核签发 |
| [BE-04](BE-04_c1_data_and_knowledge_resources.md) | C1，CAP-021 | DEC-033、产品 §7.1、ARCH-CR-023 已确认，专业 Provider 细节 OPEN | `C1Service` 登记/更新/受限读源、关系/图/Document 及派生资源元数据、来源关系、修订/CAS 和 credential_ref。独立 MySQL 数据准备与 Neo4j 选择性加载/核验 | 已实现登记；图/文档运行访问缺口 | [BE-04 执行报告](reports/BE-04_execution_report_20261120.md) 隔离仓储、真实复制和图加载复跑通过。ABC-VAL 补验合成事实登记 | [c1_service.py](../../backend/src/cognitive_platform/domains/c_resources/c1_service.py) · [c1_mysql.py](../../backend/src/cognitive_platform/domains/c_resources/c1_mysql.py) · [Neo4j 工具](../../scripts/data_prep/be04/neo4j_load.py) | 生产列结构、可用性、撤销和图授权运行接口。RAG 集成 DEFERRED |
| [BE-05](BE-05_a5_mapping_backend_and_c2_ontop_poc.md) | A5 CAP-005，验证 C2 CAP-022 | DEC-034、架构 §4.4、ARCH-CR-021 已确认；Mapping 支持矩阵 OPEN | `A5Service` 保存候选、确切修订、普通来源/引用/依赖及静态验证，关系型派生、属性图引用预留。D01-A 新增正式选择、代次及撤销，D01-B 提交与启用协调 | 关系型已实现；属性图仅结构；普通关联统一消费部分 | [BE-05 验收](reports/BE-05_s4_final_acceptance_20261121.md) A5 真库和两组组件 PoC；[ABC-VAL-02](validation/ABC-VAL-02_d01b_implementation_and_offline_report.md) 离线编排，[ABC-VAL-04](validation/ABC-VAL-04_s2_s3_real_integration_report.md) 真库正式选择与启用、负例 | [a5_service.py](../../backend/src/cognitive_platform/domains/a_assets/a5_service.py) · [编排](../../backend/src/cognitive_platform/a5_publish_enable.py) · [A5 001–003](../../scripts/migrations/a5/) | 正式意图签发、结构权威及 A4 一跳聚合；属性图导入契约 |
| [BE-06](BE-06_a1_a2_a3_unified_asset_management_backend.md) | A1/A2/A3，CAP-001/002/003 | 产品 §§5.1、5.4、架构 §6.1 已确认；主体目录细节 OPEN | `AssetService` 专业绑定/同源幂等登记、A2 多维分类及元数据、A3 Owner 与维护主体及责任历史、CAS 和原子读写；`ProfessionalSources` 读取 B1、C1 主资源、A5 | 已实现首期三种来源，B2/B3 来源未实现 | [BE-06 历次执行](reports/BE-06_s0_s1_s3_and_g2_db_request_20261121.md) 含隔离 MySQL 跨连接、唯一性并发、回滚通过，生产责任目录未验 | [a123_service.py](../../backend/src/cognitive_platform/domains/a_assets/a123_service.py) · [a123_sources.py](../../backend/src/cognitive_platform/domains/a_assets/a123_sources.py) · [A123 迁移](../../scripts/migrations/a1_a2_a3/001_create_a123_assets.sql) | B2/B3 扩展、正式责任目录；登记来源快照不具正式版本语义 |
| [BE-07](BE-07_a6_asset_lifecycle_management_backend.md) | A6，CAP-006，与 B1 CAP-007 | DEC-037、产品 §12、架构 §§4.3、7.7 已确认。跨消费者兼容标准 OPEN | `LifecycleService.activate/deactivate/history/resolve_effective`，本期 B1 审核、确切包与可信审核时证据绑定；资产状态和专业状态分离 | B1 已实现；跨类型与通用兼容部分 | [BE-07 报告](reports/BE-07_a6_b1_backend_report_20261121.md) 专项离线通过，原独立真库未执行。后续 [ABC-VAL-04](validation/ABC-VAL-04_s2_s3_real_integration_report.md) 用真实 A6 仓储走通 B1，审核及兼容为专项提供 | [a6_service.py](../../backend/src/cognitive_platform/domains/a_assets/a6_service.py) · [A6 迁移](../../scripts/migrations/a6/001_create_a6_lifecycle.sql) | B2/B3 专业审核/有效版本，通用消费者兼容证明 |
| [BE-08](BE-08_abc_cross_module_integration_and_version_dependency_backend.md) | A1/A6、B1、A5、C1/C2 的首期消费；CAP-001/005/006/007/021/022，无新增 CAP | DEC-037、架构 §§7.4、7.7、10，授权/确切版本方向已确认；D3 交接 OPEN | `IntegrationService` 拼装确切快照，兼容与授权前后核查；`C2CountQueries` 运行固定 COUNT 并绑定回执；`MySQLEvidenceStore` 追加及 `EvidenceReader` 受权读回 | 已实现专项协调；正式 D3 未在该任务实现 | [BE-08 隔离库报告](reports/BE-08_s2_db_execution_report_20261123.md) 真实证据事务，[ABC-VAL-04](validation/ABC-VAL-04_s2_s3_real_integration_report.md) 补验真实 C2 消费与证据失败保护；正式 D/G 未验 | [be08_integration.py](../../backend/src/cognitive_platform/be08_integration.py) · [be08_c2.py](../../backend/src/cognitive_platform/be08_c2.py) · [be08_evidence.py](../../backend/src/cognitive_platform/be08_evidence.py) | 通用任务、结果及证据归 D；C1、G 和兼容权威待组装 |
| [BE-09](BE-09_a4_asset_discovery_and_context_backend.md) | A4，CAP-004 | 架构 §§6.1、7.1／A-API-01—10 已确认逻辑入口；OPEN-ARCH-07 | `A4Service.discover/get_context`，三层只读裁剪、B1 确切包证明、可选关联和 BE-08 引用，最小 REST 路由 | 部分实现。当前 Discover 和 Context 明确限 B1 资产，关联 Port 与生产受信装配未完整 | [BE-09 验收](reports/BE-09_acceptance_report_20261123.md) 离线 PARTIAL。ABC-VAL-04 中 SUMMARY/STANDARD 实测，05 修复执行观察，07 记录后来工作台的真实引用冒烟，完整正式场景仍部分 | [a4_service.py](../../backend/src/cognitive_platform/domains/a_assets/a4_service.py) · [a4_rest.py](../../backend/src/cognitive_platform/domains/a_assets/a4_rest.py) · [BE-08 只读投影](../../backend/src/cognitive_platform/be08_a4.py) | B2/B3 正文，正式 Discover 范围、关联、D3 引用与生产稳定时延 |
| [BE-10](BE-10_c2_relational_semantic_virtualization_backend.md) | C2，CAP-022 | DEC-034/037、架构 §§4.3–4.4、7.6、ARCH-CR-021 已确认；OPEN-ARCH-03/08/09 | `C2Service` 确切依赖、OBDA/派生 TTL、验证/激活/失效及读状态；`execute_semantic_query` 限定类/可选一属性或单跳、LIST/COUNT、范围、分页及回执 | 已实现首期 Provider、正式 D/G 对接部分 | [BE-10 验收](reports/BE-10_acceptance_report_20261123.md) PARTIAL、真库/真 Ontop 组件。ABC-VAL-04 合成事实隔离链和 SQL 实际下推通过。D2/D3、正式 G1/G2 仍待联合证明 | [c2_service.py](../../backend/src/cognitive_platform/domains/c_resources/c2_service.py) · [编译器](../../backend/src/cognitive_platform/domains/c_resources/c2_obda.py) · [Ontop 适配器](../../backend/src/cognitive_platform/domains/c_resources/c2_ontop.py) · [C2 迁移](../../scripts/migrations/c2/001_create_c2_runtime.sql) | 提供方和 D 统一载荷匹配、生产部署、JDBC 取消/容量与跨域竞态 |
| BE 范围外后续项 | B2 CAP-009–014、B3 CAP-015–020 | 产品 §§6.3–6.4、架构 §6.2，职责已确认，专业对象/可执行 Schema OPEN | 未见 B2/B3 专业应用服务、存储或消费接线 | 尚未实现于本快照 | NOT_RUN。B1 样例、A4 通用层级和固定 COUNT 均无此覆盖 | [B 域现存目录](../../backend/src/cognitive_platform/domains/b_cognition/) · [BE-06 后续顺序](reports/BE-06_s0_s1_s3_and_g2_db_request_20261121.md) | B2/B3 内容供 F，正式指标规则供 D。WeKnora 等后置项目按正式基线 |

**验证口径补记。** 单元和契约用例说明边界的可测试性，包括 [BE-02](../../backend/tests/contract/test_security_contract.py)、[A4](../../backend/tests/contract/test_be09_a4_contract.py)、[C2](../../backend/tests/contract/test_be10_c2_contract.py)、[D01-B](../../backend/tests/contract/test_d01b_publish_enable.py) 和 [专项全链](../../backend/tests/contract/test_abc_val_scenario.py)。真实证据另见 [隔离仓储用例目录](../../backend/tests/integration/) 与对应报告。ABC-VAL-04 的 A4 受限状态、05 的离线修复、06 的交付门禁以及 07 的后续真实引用观察应按日期和口径并存。07 记录一次带同一 BE-08 证据 ID 的 `COMPATIBLE`，观测 135.38 ms。正式 G1 下的完整时延、容量和多种资产覆盖待验。 [ABC-VAL-03](validation/ABC-VAL-03_stage2_execution_report.md) · [ABC-VAL-05](validation/ABC-VAL-05_a4_execution_context_fix_report.md) · [ABC-VAL-06](validation/ABC-VAL-06_demo_workbench_report.md) · [ABC-VAL-07 §§4–7](validation/ABC-VAL-07_abc_storage_and_data_lineage_guide.md)

## 二、当前工程架构与跨模块关系

### 2.1 AS-IS 工程调用边界

实线是本快照已实现的调用或挂载。图内“隔离装配”填入专项身份、结构、可用性、兼容、审计与部署提供方，其中 A/B/C 服务仍为实际服务。A4 REST 已挂载，未注入受信依赖时默认不可用。图描述同进程调用和专业组件边界。

```mermaid
flowchart TB
    http["FastAPI：健康、A4 REST、内测工作台"]
    demo["ABC-VAL 隔离受信装配"]
    a4["A4Service 只读协调"]
    a["A123 / A6 应用服务"]
    b["B1Service / TTL 解析"]
    c["C1Service / 资源登记"]
    m["A5Service / 正式 Mapping"]
    p["D01-B 发布协调"]
    runtime["C2Service / 依赖观察 / 查询编译"]
    x["BE-08 固定查询与证据"]
    meta[("MySQL 元数据：各模块自有仓储")]
    ontop["Ontop 绑定与专业查询"]
    facts[("MySQL 关系事实")]
    http -->|"A4 路由依赖"| a4
    http -->|"本机专项 HTTP"| demo
    demo --> p
    demo --> x
    demo --> a4
    a4 --> a
    a4 --> b
    a4 -->|"装配后读取现有证据引用"| x
    a -->|"专业公开读口"| b
    a -->|"登记来源投影"| c
    a -->|"登记来源投影"| m
    m -->|"确切模型与资源"| b
    m --> c
    p --> m
    p --> runtime
    x -->|"固定查询适配"| runtime
    runtime -->|"公开读口：正式依赖"| a
    runtime --> m
    runtime --> b
    runtime --> c
    runtime --> ontop --> facts
    a --> meta
    b --> meta
    c --> meta
    m --> meta
    runtime --> meta
    x -->|"证据追加"| meta
```

各 Repo 只操作本域表。A123 通过 `ProfessionalSources` 读专业公共投影，B1 不依赖 A 身份才能读写自身模型。C2 的 `PublicDependencies` 使用 A6/A5/B1/C1 的公开引用与提供方 Port，A5 到 C2 的写入协调在顶层 `PublishAndEnableService`。在配置层避免把 A/C 调用关系做成服务构造或模块导入环。BE-08 是下游消费者，A4 仅以装配注入的只读证据 Port 间接引用。 [A123 专业投影](../../backend/src/cognitive_platform/domains/a_assets/a123_sources.py) · [C2 依赖](../../backend/src/cognitive_platform/domains/c_resources/c2_dependencies.py) · [主程序挂载](../../backend/src/cognitive_platform/main.py) · [验证结构与工件](validation/ABC-VAL-08_abc_data_architecture_diagrams.md)

### 2.2 数据与版本权威

```mermaid
flowchart LR
    a1["A1/A2/A3：资产 ID、通用元数据、责任"]
    a6["A6：生效事件 / AssetVersion"]
    b1["B1：原始 TTL 包、审核和索引"]
    b23["BASELINE B2/B3：正式专业知识"]
    a5["A5：候选修订与正式代次"]
    c1["C1：来源及资源定位与修订"]
    c2["C2：ConfigRef、验证和激活指针"]
    src["源系统：事实行 / 实例键"]
    ev["BE-08：固定消费证据"]
    a4["A4：授权聚合，无存储"]
    a1 -->|"同一 asset_id"| a6
    a1 -->|"专业引用"| b1
    a1 -->|"登记适用资源"| c1
    a6 -->|"确切包与审核"| b1
    a6 -.->|"BASELINE 跨专业供给"| b23
    a5 -->|"TTL 版本 / 语义 IRI"| b1
    a5 -->|"确切资源与来源"| c1
    c1 -->|"定位"| src
    c2 -->|"正式修订及代次证明"| a5
    c2 -->|"生效证明"| a6
    ev -->|"实际配置及依赖"| c2
    a4 -->|"授权后投影证据引用"| ev
    a4 --> a6
```

| 所有者 | 身份、状态和存储边界 |
| --- | --- |
| A123/A6 | `asset_id`、专业绑定、分类、责任、生命周期分别有语义。A123 写 `a1_asset`、`a2_asset_metadata`、`a3_asset_responsibility`、`a3_asset_responsibility_history`。A6 写 `a6_asset_lifecycle_event`，其生效修订引用 B1 版本/摘要/审核。 |
| B1 / B2 / B3 | B1 `(domain, model, version)` + 包和成员摘要。原始字节及模型、成员、索引、审核、跨域引用均归 B1 的七张表。B2/B3 的正式内容和就绪是 BASELINE 权威。A 保留引用及通用元数据。 |
| A5 | `mapping_id`、候选 `revision` 和正式 `generation` 含义独立。候选历史、正式选择、操作对账分别在 A5 自有表，正式选择只供当前可消费依赖。 |
| C1/C2 | C1 写 `c1_source`、`c1_resource`、`c1_resource_origin`。关系事实由来源系统写。C2 写 `c2_runtime_slot`、`c2_runtime_config`，`ConfigRef` 包括 `RuntimeKey(asset_id, mapping_id)`、配置序号和摘要。OBDA 与派生 TTL 属于运行准备，Ontop 读取关系事实。Neo4j 选择性实例图为另一路径。 |
| BE-08 / D3 / G2 | BE-08 的验证消费证据表以 `call_id` 为主键，保留引用和结果摘要。D3 的独立执行证据与 G2 关键审计事件属于各自目标权威。三者关联方式待确认。E2、E3、F3 分别拥有服务版本、渠道发布和应用版本。 |

语义类/属性 IRI、基于业务键的实例 IRI、A1 ID、C1 资源 ID 和 C2 映射项 ID 应明确类型。一个资源是否登记为统一资产取决于纳入资产体系的范围。C2 的 `ACTIVE` 要同时核验当前依赖及部署绑定。A4 聚合、正式生效、专业可执行就绪、C2 可运行和消费者有权是独立维度。 [迁移目录](../../scripts/migrations/) · [产品 §§7、12](../02-product-design/02_platform_product_design_v1.1.md) · [存储及血缘](validation/ABC-VAL-07_abc_storage_and_data_lineage_guide.md)

### 2.3 A/B/C 与 D/E/F/G 协作

实线为 AS-IS。本图带 BASELINE 的虚线表示已确认的目标职责。带 TO-ALIGN 的虚线表示具体共享契约、接线或投影仍待决定。正式 D/E/F/G 的服务实现不据此推断。

```mermaid
flowchart LR
    u["整体前端"]
    f["F：配置、动态调用、解释"]
    e["E：稳定服务与固定步骤"]
    d["D：校验、分派、证据"]
    g["G1/G2：可信授权与审计"]
    a["A：统一发现与有效版本"]
    b["B：专业业务定义"]
    c["C：资源与专业访问"]
    t["ABC-VAL 受控驱动与 G 适配"]
    v["BE-08 固定消费"]
    u -.->|"TO-ALIGN 产品 API"| a
    u -.->|"TO-ALIGN 产品专业管理 API"| b
    u -.->|"TO-ALIGN 资源管理 API"| c
    f -.->|"BASELINE 选资产、取授权上下文"| a
    f -.->|"BASELINE 结构化单能力任务"| d
    f -.->|"BASELINE 已开放服务调用"| e
    e -.->|"BASELINE 解析服务依赖"| a
    e -.->|"BASELINE 固定步骤"| d
    d -.->|"BASELINE 执行前查权威版本"| a
    d -.->|"TO-ALIGN 正式机器可读专业定义"| b
    d -.->|"TO-ALIGN D2 任务适配到专业 Provider"| c
    a -->|"AS-IS B1 窄投影"| b
    t -->|"AS-IS 专项调用"| v
    v -->|"AS-IS C2 固定 COUNT"| c
    d -.->|"BASELINE 执行授权和关键审计"| g
    c -.->|"TO-ALIGN 正式范围和回执 Port"| g
    a -.->|"TO-ALIGN 可信身份和发现范围"| g
    f -.->|"BASELINE 应用及委托身份"| g
    e -.->|"BASELINE 服务渠道及调用授权"| g
```

**边界判断。** 现有 A4 保持统一入口方向。当前服务显式筛除非 B1 资产，即使 A123 已登记 C1 或 A5 对象。专业投影支持 B1 的目录与专项证据场景。C2 维持专业访问权威，现有 BE-08 证明 Provider 可消费及可对账。D 负责标准任务和证据，E 负责稳定固定步骤，F 据已授权能力动态组织和解释，G 独立决定权限与审计。这些目标不以专项驱动的实现取代。前端当前有 A4 最小 REST 和本机验证台。产品管理 API、访问令牌、角色、写命令及错误版本仍待对齐。内部服务直接传受信 evidence 和 DTO，HTTP 经可信身份装配、参数校验、裁剪和错误映射，内部应用服务之间不经 HTTP 回环。 [架构 §§3、6–8](../03-architecture/03_platform_technical_architecture_consolidated_v0.3.md) · [BE-02 逻辑契约](../../contracts/BE-02_abc_module_contracts.md) · [工作台契约](../../contracts/ABC-VAL-06_workbench_contract.md)

## 三、关键业务运行机制与时序

所有时序使用通用能力。消息前缀标明代码已实现、正式基线和待对齐边界。AS-IS 供给方已存在的调用仍需相应授权或受信装配。

### 3.1 认知资产建设与准备

```mermaid
sequenceDiagram
    actor U as 资产建设者
    participant C as C1 资源
    participant B as B 专业资产
    participant A as A1/A2/A3 与 A6
    U->>C: AS-IS 受权登记来源与资源
    U->>B: AS-IS B1 登记、导入确切包、记录审核
    U->>A: AS-IS 提交专业引用与责任，登记稳定资产
    A->>B: AS-IS 读取 B1 来源，复核确切版本和审核
    A->>A: AS-IS 更新通用元数据、责任和 B1 生效事件
    Note over A,B: BASELINE B2/B3 也由各自专业权威定义
    Note over C,A: TO-ALIGN B2/B3 专业登记与有效版本供给
```

资源准备可独立开展。C1 负责位置、来源和供给方式，B 保管专业原件，A 管统一发现与正式版本。审核者是否合格由可信证明支持，A3 责任和 G1 授权分别管理。 [BE-03 契约](../../contracts/BE-03_b1_business_semantic_contract.md) · [BE-06 契约](../../contracts/BE-06_a123_asset_management_contract.md) · [BE-07 契约](../../contracts/BE-07_a6_b1_lifecycle_contract.md)

### 3.2 业务语义、Mapping 与数据访问

```mermaid
sequenceDiagram
    actor U as 配置者
    participant A as A5/B1/A6/C1 公开权威
    participant P as 受信发布协调
    participant C as C2
    participant O as Ontop
    U->>A: AS-IS 保存并静态校验关系型 Mapping 草稿
    U->>P: AS-IS 专项受信发布并启用意图
    P->>A: AS-IS 比较代次并正式发布确切修订
    P->>C: AS-IS 准备候选并取得配置引用
    C->>A: AS-IS 观察正式 Mapping、有效资产、包和资源
    P->>O: AS-IS 受信 Provisioner 配置候选
    P->>C: AS-IS 验证候选及绑定
    C->>O: AS-IS 核验实例、工件及范围证明
    P->>C: AS-IS 精确一次性确认，显式切换指针
    alt 激活失败或无法确认提交
        C-->>P: AS-IS 失败后对账，区分已发布未启用或状态不明
    else 激活并读回
        C-->>P: AS-IS 当前指针和确切启用证据
    end
    Note over P,C: TO-ALIGN 正式用户意图、资源就绪和 G1/G2 供给
```

一键操作可编排多步，保存和验证各自不会改变激活指针。发布漂移或撤销后，旧绑定不得用于消费。仅同正式依赖且仍有效的旧配置可在坏候选失败时继续。C2 按受控项选择语义查询并编译 SPARQL，Ontop 转 SQL，从实际访问层限定范围。已发布但未启用须可查询。同一 `operation_id` 仅对账。 [A5 契约](../../contracts/BE-05_a5_mapping_contract.md) · [C2 契约](../../contracts/BE-10_c2_runtime_provider_contract.md) · [D01-B 报告](validation/ABC-VAL-02_d01b_implementation_and_offline_report.md)

### 3.3 F 直接消费业务认知知识

```mermaid
sequenceDiagram
    participant F as F 配置与运行
    participant A as A4
    participant B as B 专业内容
    participant G as G1
    F->>A: BASELINE 配置期发现可选资产
    A->>G: AS-IS BE-02 检查发现和独立内容权限
    A-->>F: BASELINE 有权资产引用和适用上下文
    F->>A: BASELINE 运行期按需取上下文
    A->>B: AS-IS B1 catalog、版本审核投影
    A->>B: TO-ALIGN B2/B3 授权的专业正文和关联获取
    A-->>F: BASELINE 经裁剪的正式知识和版本
    F->>F: BASELINE 术语解释、方法选取和回答组织
    Note over F,A: TO-ALIGN 上下文复用、撤销和会话时效
```

配置时可选有权资产并保存稳定引用和已确认约束。运行时在应用获准能力内按需获取当前知识，可将术语及定义、经验、分析方法与路径、判断和决策知识、行动建议作为 LLM 理解、问答及解释的上下文。知识性建议应注明来源和适用条件。正式取值、指标计算、确定性规则判断或实际数据访问需要相应专业受控链。B3 可引用 B2 已批准定义或受控函数。当前 A4 `STANDARD` 的 B1 段主要是 label、包摘要、验证及审核修订，尚未提供通用术语、公式、规则正文或 B3 内容。 [产品 §§6、10.2.2–10.2.4](../02-product-design/02_platform_product_design_v1.1.md) · [A4 实现](../../backend/src/cognitive_platform/domains/a_assets/a4_service.py)

### 3.4 F 直接调用 D，认知资产如何进入执行

```mermaid
sequenceDiagram
    actor U as 用户
    participant F as F 动态组织
    participant A as A4 / 有效版本权威
    participant D as D1 / D2 / D3
    participant B as B 正式定义
    participant C as 专业访问
    U->>F: BASELINE 请求和业务意图
    opt 缺少合适上下文或需要刷新
        F->>A: BASELINE 按需读取已授权资产上下文
    end
    F->>D: BASELINE 单能力任务与目标资产引用
    D->>A: BASELINE D1 重新核对版本、可见性和有效性
    D->>B: TO-ALIGN 对指标或规则读取确切专业定义
    D->>D: BASELINE D1 校验能力、载荷、权限、快照和限制
    D->>C: TO-ALIGN D2 把获准专业意图绑定到 Provider
    C-->>D: AS-IS C2 提供受控行、配置、范围和调用关联
    D-->>F: BASELINE D3 状态、结果、实际版本与证据
    F-->>U: BASELINE 引用业务知识解释结果
```

执行真正进入资产体系的依据是目标引用、专业语义或定义引用，以及 D1 对正式版本和能力的重新绑定，C2 还要核对 A5 Mapping、运行配置与数据权限。上下文提示可以辅助选目标和构造结构化参数。F 的缓存、已见证据及 UI 可见性都不能充当执行授权。应用已有受权上下文时，BASELINE 不要求每次先重调 A4。**TO-ALIGN** 规定配置时存什么、按用户和应用如何复用、何时刷新、失败是否继续，以及 D1 的确切解析与执行证据。对正式指标/规则缺引用、歧义或不可执行应明确失败。F 可以按授权组织多个单能力任务。 [架构 §§7.1–7.4、10](../03-architecture/03_platform_technical_architecture_consolidated_v0.3.md) · [工程参考 §§3.10、3.12](../05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md)

### 3.5 F 通过 E 调用认知服务

```mermaid
sequenceDiagram
    participant F as F
    participant E as E1/E2/E3
    participant A as A 与专业版本权威
    participant D as D1/D2/D3
    participant C as C 等 Provider
    F->>E: BASELINE 选择已开放、获准的服务并调用
    E->>A: BASELINE 解析正式有效且兼容的服务依赖快照
    A-->>E: TO-ALIGN 可校验的确切依赖引用
    loop 预设有限顺序步骤
        E->>D: BASELINE 受控字段映射后的单能力请求
        D->>D: BASELINE 校验共享依赖快照及独立执行授权
        D->>C: TO-ALIGN 通过 D2 适配专业 Provider
        C-->>D: AS-IS C2 窄 Provider 可回传实际配置和范围
        D-->>E: BASELINE D3 结果或错误、独立证据引用
    end
    E-->>F: BASELINE 返回服务结果与调用关联
```

E 每次调用解析一份一致的兼容依赖快照，内部 D 步骤共享，默认 Fail-fast，服务、执行、底层范围分别授权。E 通过 A5 与 D 专业访问间接解析 C1/C2，固定步骤的受控字段映射和有限类型转换属于 E。F 负责跨服务/任务的动态选择。场景服务首期可引用基础服务，场景服务嵌套场景服务不在首期范围。E 的服务版本与渠道发布仍各自管理。 [DEC-036/037](../01-business-design/01_decision_log_v1.2.md) · [产品 §9](../02-product-design/02_platform_product_design_v1.1.md) · [工程参考 §3.11](../05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md)

### 3.6 正式指标与规则执行

```mermaid
sequenceDiagram
    participant Caller as F 或 E
    participant D as D1/D2/D3
    participant A as A1/A6/A5
    participant B as B2.2 或 B2.3
    participant C as C 专业供给
    Caller->>D: BASELINE BASIC_METRIC 或 BASIC_RULE 与正式资产引用
    D->>A: BASELINE 解析正式有效兼容版本和资源关联
    D->>B: TO-ALIGN 取同版本业务定义、受限表达、就绪状态
    alt 正式定义可执行且已授权
        D->>C: BASELINE 受控读取事实或同口径预计算值
        D->>D: BASELINE 校验、计算或判断并封装证据
        D-->>Caller: BASELINE 状态、结果与确切定义版本引用
    else 不就绪、无权、歧义或不可执行
        D-->>Caller: BASELINE 明确失败和限制
    end
    Note over B,D: 当前无已验证的 B2 机器可读供给及 D 接线
```

B2.2 保存一种权威口径及必要的受限可执行表达，涵盖统计对象、范围、时间、维度、条件、单位与计算逻辑。B2.3 管适用条件、判断条件、结论和依据，文本规则可以未就绪。A6 正式生效和专业可执行为不同状态。读取预计算值和实时计算共享同一已核验口径。定义缺失且符合受限条件时才考虑 `AD_HOC_AGGREGATION`，无权、歧义、已存在但未就绪等情况不得降级至临时计算。D 实现受控算子及执行限制，F 使用业务知识解释，不在 D/E/F 重登记 B2 定义。BE-08 固定 COUNT 已验 C2 技术路径，其独立期望值属于专项验收。 [CAP-011/012](../01-business-design/01_capability_catalog_v1.2.md) · [产品 §§6.3.3–6.3.4、13.3](../02-product-design/02_platform_product_design_v1.1.md) · [工程参考 §§3.2–3.3、3.9](../05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md)

### 3.7 权限、版本及证据传递

```mermaid
sequenceDiagram
    participant App as F/E 调用入口
    participant G as G1
    participant D as D
    participant ABC as A/B/C 专业权威
    participant Audit as G2
    App->>G: BASELINE 可信真实用户及应用或 Agent
    App->>D: BASELINE 不透明身份链与请求关联
    D->>G: BASELINE 独立执行授权
    D->>ABC: BASELINE 解析正式版本，绑定专业访问
    ABC->>G: TO-ALIGN 查询绑定的受限范围及有效期
    ABC->>ABC: AS-IS C2 执行前实际下推，返回前观察依赖和撤销
    ABC-->>D: AS-IS Provider 返回 call_id、实际 ConfigRef 和 scope_ref
    D->>Audit: TO-ALIGN D3 独立证据与 G2 关键事件关联
    D-->>App: BASELINE 执行状态、结果、证据引用
    Note over ABC,Audit: AS-IS C2 审计 Port 和 BE-08 专项证据已接线，正式审核待验
```

配置者直接用户与受托运行双身份的模式须分别核验。服务身份仅用于连接组件。身份、目录/内容、D/E 调用、事实范围及证据披露各自授权。一次消费应保留 **实际** A6 生效修订、B 版本和专业证明、A5 正式修订/代次、C1 资源和来源、C2 配置引用及授权范围关联。D3 输出执行和证据引用，E 用服务执行关联键，F 用 Turn 关联，不复制 D3 证据。C2 的 G2 授权回执与数据库提交分属两事务，需与 C2 指针核对。由于跨权威为离散观察，并发线性化、取消与回执失败的处理仍待联合验收。 [BE-02 安全契约](../../contracts/BE-02_g1_security_contract.md) · [BE-08 消费契约](../../contracts/BE-08_abc_integration_version_consumption_contract.md) · [C2 Provider 契约](../../contracts/BE-10_c2_runtime_provider_contract.md)

## 四、跨模块接口与契约

### 4.1 契约成熟度

| 标记 | 含义 | 本快照证据 |
| --- | --- | --- |
| I · 已实现 | 可定位代码、DTO 与可调用入口。实际交付须具备相应装配 | A4 REST/Application Service、A123/B1/A5/A6/C1 公开服务、C2 QueryProvider、BE-08 证据读回、BE-02 校验内核 |
| L · 正式逻辑接口 | 正式基线确认职责、语义与不变量，具体报文可仍 OPEN | Discover/Get Context、D 五类任务、E 固定步骤和开放渠道、G1 双身份/G2 关联 |
| J · 联合正式确认 | 提供和消费负责人共同确认具体版本与约束，并有可追溯记录 | 可查 BE 阶段执行确认、内部实现契约和专项 D01 决策。在所审九类正式跨组接口中未找到三方签认或等价联合冻结证据 |
| P · 候选/待确认 | 有实际 Port 或工程参考，可作为对接起点 | C2 到 D2 载荷映射、C1 权威就绪、G1 ScopeAuthority、G2 AuditPort、A4 生产接入及 D3 引用 |
| U · 尚无详细设计证据 | 只有目标语义，缺可核对的联合接口方案 | B2/B3 通用上下文供给、B2 统一可执行表达接线、产品管理 API 完整报文、E/D 快照互认、F/E 产品报文 |

实现契约中的路径和 DTO 可以作为当前提供方证据。BASELINE 的工程 JSON 或五类参考载荷仅为 `DEV-REFERENCE`。J 应记录所签接口版本、签认人、生产装配依赖与双方可复跑用例。 [工程参考 §§1.2、3.9–3.13、6](../05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md) · [BE-10 Provider 契约](../../contracts/BE-10_c2_runtime_provider_contract.md)

### 4.2 九类接口矩阵

| 调用关系、阶段和用途 | 位置、输入与输出引用 | 身份、状态和边界 | 实现与验证、共同确认人 |
| --- | --- | --- | --- |
| **前端 → A/B/C**。建设期配置及管理，运行期展示 | 已挂载 `GET /api/a4/assets`（过滤、游标、限量 → `items/next_after`），`GET /api/a4/assets/{asset_id}/context`（level/view → 分层投影）。产品写操作的真实内部门面是 A123、B1、A5、A6、C1 服务，含确切版本、CAS 和状态。工作台 `/abc-val` 及 `/api/abc-val/` 三路由是专项 | A4 需要可信装配，拒绝伪造身份。当前 A4 400/404/503，未授权在外部隐藏。产品权限矩阵、内容读和写、并发冲突与错误形状待定 | I 最小读路由及隔离工作台。产品 CRUD HTTP/PAGE 联调 U。A/B/C + 前端/G 对齐 [A4 路由](../../backend/src/cognitive_platform/domains/a_assets/a4_rest.py) · [工作台契约](../../contracts/ABC-VAL-06_workbench_contract.md) |
| **F → A**。配置期发现、运行期获取知识及版本 | I `A4Service.discover(evidence, query)`、`get_context(evidence, asset_id, level=..., view=...)`，`LifecycleService.resolve_effective` 提供正式有效版本确认。结果是资产 ID、专业引用、包版本和可选执行/关联引用 | 目录、较高层内容、责任、关系、证据各独立检查。内容可 `UNAVAILABLE`，引用可 `NOT_READY`/空 ID。消费视图须有效 | I B1 窄投影及专项证据冒烟，F 正式消费 P。A/B/C + F/G 确认内容形状、时效和稳定引用 [A4 契约](../../contracts/BE-09_a4_discovery_context_contract.md) |
| **D → A/B**。D1 校验正式资产、有效版本及可执行定义 | I `AssetService.get_asset`、`LifecycleService.resolve_effective(evidence, asset_id, dependency=...)`、`B1Service.read_package(evidence, key)` 等。`BASIC_METRIC` 和 `BASIC_RULE` 所需的 B2.2/B2.3 定义引用、结构化表达和就绪状态需新增专业供给 | 运行校验必须重新授权。无正式资产、撤销、版本不兼容、不可执行映射到 D 失败类别。调用者不可提交可信专业结论 | I A/B1 读口，D1 实际使用未证。B2→D U。A/B/C + D/G 确认资产和表达契约 [A6 契约](../../contracts/BE-07_a6_b1_lifecycle_contract.md) · [B1 契约](../../contracts/BE-03_b1_business_semantic_contract.md) |
| **D → C**。D2 专业访问 | I `C2Service.get_runtime_status(evidence, key, ref=None)` / `execute_semantic_query(evidence, QueryRequest)`。确切 `ConfigRef`、`call_id`、受控 A5 项 ID 与可选主体 IRI → RDF 行、范围、实际配置、分页。C1 有资源登记读口。图查询与文档检索仅逻辑接口 | 双身份、Provider 独立范围、SPARQL `VALUES` 和实际 SQL 下推。未激活、漂移、越权、范围不可落实、超限和组件故障明确失败。图/文档各需访问点授权 | I C2 和 C1 元数据，C2 真组件专项通过。D2 载荷桥 P，图运行授权 U，RAG 集成 DEFERRED。D/E + A/B/C + G 对齐 [C2 契约](../../contracts/BE-10_c2_runtime_provider_contract.md) · [C1 源码](../../backend/src/cognitive_platform/domains/c_resources/c1_service.py) |
| **E → A**。服务设计引用与运行依赖 | L 以服务版本的稳定资产依赖解析 A6 当前正式兼容版本；可复用公开的 A4/A6/A5 读口。单次 E 执行的统一快照报文 U | 设计时资产选择许可、服务发布和调用许可、依赖内容及执行分别检查。不可兼容或不可用应按固定步骤规则失败 | I A6 首期 B1 解析。E 实际调用未见证据。A/B/C + D/E + G 确认依赖快照、读权和漂移策略 [A6 契约](../../contracts/BE-07_a6_b1_lifecycle_contract.md) · [架构 §§6.5、7.5](../03-architecture/03_platform_technical_architecture_consolidated_v0.3.md) |
| **E → D**。调用时执行固定步骤 | L 受控字段映射，传单能力任务、服务执行关联和共享依赖，收 D3 状态、事实来源、实际版本和证据引用。具体快照入参、步骤映射和错误转换 U | 独立校验服务及 D 执行、数据权限。默认 Fail-fast。服务引用不能扩大底层范围 | 逻辑确认。实现和联合验证未见。D/E 主责，G 和 A/B/C 确认授权及版本关联 [工程参考 §§3.10–3.11](../05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md) |
| **F → D**。运行期动态组织与受控执行 | L 结构化统一请求含能力、目标、专用载荷、限制、关联与可信身份，D3 返回状态、结果、实际版本和证据。工程参考样例 P | 只允许受约束的能力，不接受自由 SQL/SPARQL/Cypher/Python。未选择正式资产或形式化定义时明确错误，合法空与拒绝分离 | L/P。现有 BE-08 固定用例不能接收通用任务。D/E 与 F/G 确认报文，A/B/C 确认目标引用、专业边界 [架构 §§7.2–7.4](../03-architecture/03_platform_technical_architecture_consolidated_v0.3.md) |
| **F → E**。配置期选服务，运行期消费 | L 服务目录与渠道、实际发布服务版本和输入映射、响应和服务执行关联。正式目录/调用协议与服务错误字典 U | 渠道开放、服务使用、D 执行和数据范围分层。服务下线、版本不合、执行失败对 F 可辨 | 正式逻辑确认，实际签认和 E/F 代码未见。D/E + F/G 对齐 [产品 §§9、10.2](../02-product-design/02_platform_product_design_v1.1.md) |
| **A/B/C → G**。管理、查询、审计 | I `IdentityProvider.authenticate`、`PolicyProvider.grant` 和 `AccessControl.authorize`，C2 `ScopeAuthority.resolve`、`AuditPort.record`，另有审核时证明与发现范围 Port。证据关联主体、动作、资源、请求/范围、时间及审计引用 | 默认拒绝，双身份交集，执行前下推、返回前复核。凭据引用仅供受信组件。G2 事件与 D3 或 C2 指针按关联对账；事件不证明数据库已提交 | I 校验及 Port，隔离重复和负例有证。正式提供方、撤销传播、审计留存和失败处置 P。G 主责，A/B/C 与 D/E 确认 [BE-02 G1 契约](../../contracts/BE-02_g1_security_contract.md) · [C2 契约](../../contracts/BE-10_c2_runtime_provider_contract.md) |

### 4.3 A4 → D → C2 对接的最小语义

| 环节 | 当前可用信息 | 必须显式补齐的合同 |
| --- | --- | --- |
| A4 Discover | 授权范围枚举及分页，稳定 `asset_id`。当前最大 32 个候选、单页 20。范围不可完整表达可失败 | 生产 G1 枚举与可分页策略，目录“可发现”与“可读/可执行”的提示语义。前端不应把范围上限当通用目录协议 |
| A4 Get Context | `SUMMARY` 资产/专业引用/生效修订，`STANDARD` 加 B1 专业元信息和可选关联，`EXECUTION_CONTEXT` 加窄 `be08.query` 兼容/证据引用。可选关联在现有 Demo 无提供方 | 由 B 的正式专业接口供给可选知识正文和技术使用提示。F 到 D 的目标引用如何携带专业类型、已解析版本与一致预期。D 不以 A4 证据引用替代授权和版本读取 |
| D1 到 D2（目标） | BASELINE 统一任务外壳及五类逻辑载荷。当前未见 D 工程提供实际目标解析和路由 | 确认资产→Mapping 选择规则、IRI/语义名→映射项 ID 的权威翻译、支持矩阵、多个匹配错误、版本冲突、时间预算及关联 ID。拒绝无明确映射或超出 C2 能力的请求 |
| C2 Provider | 当前 `QueryRequest(config, call_id, query)`。Query 包含 `object_item`、可选 `field_item/subject`、LIST/COUNT 及稳定分页。COUNT 是单类去重计数 | D 总任务可能含更丰富语义。双方确认 C2 首批 IR 子集以及不支持时的可辨错误。共享过滤、组合或正式指标表达需独立设计。单跳结果不能推定多跳、跨库、多维公式能力 |
| D3 回执（目标） | C2 `QueryResult` 可提供 scope_ref、实际配置、RDF URI/字面值和分页。无行可为成功空结果。`BE-08` 有专项证据，不同状态词表 | D3 需确认 `SUCCESS/EMPTY/PARTIAL/FAILED` 与 C2 错误映射、原关联保留、证据失败后的对账、空与拒绝的业务处理。A4 只读可见引用与 G2 关键事件随后使用同一链路 |

参考调用仅复述已存在的内部 Provider 形态。它要求调用进程已经通过正式依赖和权限得到确切 `active_ref`、映射项 ID 与不透明证据。它没有声明 D 或外部 HTTP Schema。

```python
from cognitive_platform.domains.c_resources.c2_model import Query, QueryRequest

request = QueryRequest(
    config=active_ref,
    call_id=call_id,
    query=Query(object_item=approved_object_item, operation="LIST"),
)
result = c2.execute_semantic_query(trusted_evidence, request)
```

实际签名和 Request 约束见 [c2_model.py](../../backend/src/cognitive_platform/domains/c_resources/c2_model.py) 与 [c2_service.py](../../backend/src/cognitive_platform/domains/c_resources/c2_service.py)。A4 的执行层只接受特定 BE-08 依赖形态，相关源码见 [a4_service.py](../../backend/src/cognitive_platform/domains/a_assets/a4_service.py) 和 [be08_a4.py](../../backend/src/cognitive_platform/be08_a4.py)。

## 五、基线偏差、跨模块风险与待决事项

### 5.1 差异分析

P0 影响共享身份或威胁业务执行的正确性，需在正式跨组接线前决定。P1 影响产品覆盖、使用体验或运行验收，需在相应交付前决定。P2 可按正式后置安排管理。分类评估仓库证据及已确认机制，对其他负责人未提供的实现维持待核实。

| 差异编号 | 涉及模块 | BASELINE 来源 | AS-IS | 分类 | 原因及合理性 | 跨模块影响 | 建议处理 | 涉及负责人 | 优先级 | 确认状态 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Δ01 | A/B/C | 架构 §§3、8/AGENTS §4 | 单体、公开服务、分域 Repo；顶层协调组合 A5/C2，C2 读 A/B/C 权威 | CONSISTENT | 维护写入职责与专业读取 | D/E/F 可通过进程内应用 Port 集成 | 保留分域与独立 DTO | 全部 | P1 | 方向 CONFIRMED |
| Δ02 | A4/B/F/前端 | A-API、ARCH-CR-001/015 | 三层接口和 B1 元信息，Discover 小范围，A5 关联未完整装配，无 B2/B3 正文 | GAP | BE-09 首期范围和安全先行，产品能力尚未覆盖 | F 只能以现有投影完成有限选取，难以稳妥组织通用 D 任务 | 定义 A4 分层专业投影、权威正文、字段最小集、合适来源与更新边界 | A/B/C、前端/F/G、D/E | P0 | OPEN，Q01/Q02 |
| Δ03 | A6/F/D/E | DEC-037、架构 §§7.7、10 | B1 有激活、审核、当下版本核验；BE-08 精确兼容登记；无多专业通用策略 | REFINEMENT / GAP | 确切证明先保障单路径，无跨域统一租约 | F 复用上下文可能过时，E 固定步骤可能读到失配版本 | 确认各阶段重新解析点与可传播的确切快照，处理撤销/不兼容 | 全部 | P0 | 方向已确认，算法 OPEN，Q02/Q03 |
| Δ04 | A5/C2/G/前端 | DEC-034、ARCH-CR-021、架构 §4.4 | 草稿与正式分开，可信发布显式激活，操作 ID 对账，支持已发布未启用 | REFINEMENT | 减少误切换，尊重独立提交。拒绝标志与实际指针按权威显示 | 页面需呈现两层状态和重新授权路径 | 接入正式意图、G2、部署绑定，保持候选不能自行激活 | A/B/C、前端/F/G | P0 | 专项语义已确认，正式接入 OPEN，Q05/Q07 |
| Δ05 | C2/D/E | 架构 §§7.2、7.6 / D-API | BE-10 是关系型 Provider，不含 D1/D3，QueryRequest 用确切配置和窄 IR。真 SQL 范围已有专项证据 | GAP | 支持首期安全子集，通用任务属于 D | F/E 不能用 Provider 或工作台代替 D；复杂载荷无受控落点 | 联合确定支持矩阵、映射项解析、错误、超时/取消和回执 | A/B/C、D/E、G | P0 | OPEN，Q02/Q03 |
| Δ06 | C1/C2/A5/G | DEC-033、OPEN-ARCH-03/08 | C1 元数据和修订可真实读；列类型、资源可用/撤销、部署范围证明在专项由适配交付 | GAP | 避免 C2 或 A5 猜列型/接管资源权威 | 缺真实提供方时不得建立正式派生或继续消费 | 确认结构指纹、来源/资源可用、授权 scope 过期与撤销中的责任 | A/B/C、前端/F/G、D/E | P0 | OPEN，Q05 |
| Δ07 | B2/B3/A/D/F | CAP-009–020、B2D、ARCH-CR-003/004 | 无专业服务/就绪/正式指标规则表达。仅有首期受控聚合 | GAP | BE-01—10 先打通关系访问。初期口径不可泛化 | 口径可能在 F 提示词、D 算子或预计算配置重复 | B 保留权威定义，A 关联/版本，D 消费受限表达。共同约定精度、NULL、时间、规则未知/就绪和预计算绑定 | A/B/C、D/E、F | P0 | 目标确认，Schema OPEN，Q04 |
| Δ08 | D3/G2/BE-08/A4 | §7.4、G-SEC、OPEN-ARCH-10 | BE-08 独立证据、C2 审计回执和 A4 窄读取已有。D3 证据未联合验收 | GAP | 隔离实验先对账，生产审计仍独立 | 执行 ID 与证据 ID 误同一化、重复执行或无权披露 | 定义执行/服务/Turn/审计/专业调用关联、写失败与权限截面 | 全部 | P0 | OPEN，Q05/Q06 |
| Δ09 | E/F/D/A | 产品 §§9–10、DEC-036 | 正式 E/F 实现和调用方材料缺失，A 内部公开入口已存在 | OPEN | 当前仓库侧重 A/B/C | 固定步骤接入、应用上下文缓存及服务发布无法推定 | 交换接口、消费方版本、部署与验证工件，明确流程和错误行为 | D/E、前端/F/G、A/B/C | P1 | 未取证，Q03/Q08 |
| Δ10 | 前端/A/B/C | 产品 §§5–7、§14、OPEN-TECH-C2-UX | 正式读写产品 API 缺口，A4 最小 REST 和专项工具在工作区 | GAP | 专项界面便于验证，正式页面/契约需协作 | 工作台 DTO、场景和本地鉴权若外推会固化错误模型 | 先定产品对象、角色、命令、HTTP 错误、列表和版本表述 | 前端/F/G、A/B/C | P1 | OPEN，Q07 |
| Δ11 | 产品文档/B2/D/A5 | 产品 §6.3.3 残留“执行定义等引用”“D匹配已定义执行实现”，与产品 §§8、13.3、DEC-016/035 最新索引及 ARCH-CR-017/018 交叉 | A/B/C 代码使用专业引用与受控 Provider，未见恢复旧 D 对象证据 | CONFLICT（文档表述） | 产品局部旧措辞可被解读为恢复逐业务 D 配置。有效状态已由 V1.2/V0.3 明确替代 | 团队可能实现两套指标/执行定义或错误生成页面 | 三方按当前通用受控执行机制解释，正式文件订正单独审批 | 全部 | P1 | 机制 SUPERSEDED 已确认，文本清理待确认，Q04 |
| Δ12 | A4/C2/BE-08 | DEC-037、A-API、架构 §9.4 | A4 专项观察优化减少重复派生读取，保留证据授权和返回前复核；真实冒烟带证据引用 | IMPROVEMENT | 减少 I/O 且未改两秒观察预算 | 生产 G1、并发、冷启动和同步 I/O 需有各自时限，单次冒烟不能当 SLO | 联合指定容量、预算、降级和可观察证据 | A/B/C、前端/F/G | P1 | 专项成立，生产 OPEN，Q01/Q05 |
| Δ13 | C1/F/D/G | 架构 §§4.5–4.6、11、技术交接 §5.5 | Neo4j 有独立加载和来源证据，正式图访问暂无；文档/派生元数据已有 | DEFERRED（RAG/复杂治理）；GAP（受控图访问） | 组件数据 PoC 与正式运行权限属于不同任务 | C2 能力不能泛化到图和 RAG | 图访问按另项接口、G1 范围验证推进。WeKnora、完整 G3 与复杂 ABAC 维持后置 | 全部 | P2 | 后置已确认，图接口 OPEN |

### 5.2 三方协作问题清单

| 问题编号 | 对齐议题 | A/B/C 当前实现或假设 | 正式基线要求 | D/E 方需确认 | 前端/F/G 方需确认 | 建议方案 | 优先级 | 最终决策 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Q01 | F 的认知上下文最小面 | A4 三层、B1 窄投影和受限发现，普通关联接线不足 | A 统一授权，B 保专业权威，有权知识可直接消费 | D1 与 F 的字段需求，D 依赖哪些正式权威 | F 配置/运行读什么，G 枚举和内容裁剪，前端失败状态 | 先确认发现、正文摘要、版本提示和权限，分别做配置/运行消费契约 | P0 | 待确认 |
| Q02 | 资产化任务与 D2↔C2 | A6/B1、A5 正式依赖和 C2 QueryRequest 可核验 | D 单能力、重新查权和版本，C2 执行专用 IR | 提供任务、D1 绑定和 D2 映射草案，标明支持形状及错误 | F 生成任务所需目标与语义，能否接受参数限制和可辨失败 | 首批限定已证明的关系型 IR。定义资产选择、ConfigRef 与拒绝规则，复跑跨组契约用例 | P0 | 待确认 |
| Q03 | E/D/F 版本快照与上下文复用 | 有确切依赖复核，通用 E 快照与 F 请求复用未定 | 相容跟随、执行时再校验，E 每调用统一快照 | 多步骤共享、处理中漂移、失败与对账的使用方式 | F 保存稳定引用与何时刷新，G 撤销传播 | 冻结运行语义后再定字段，验证配置引用、数据范围与实际使用版本 | P0 | 待确认 |
| Q04 | B2 正式指标和规则 | 暂无专业定义/表达供给。BE-08 只做固定计数 | 一种正式口径，专业就绪独立，禁恢复逐业务 D 定义 | 表达白名单、精度/时间/NULL、预计算/临时聚合处理 | 指标选择、知识解释和正式结果区分、无权提示 | 以一项正式指标和一项规则共同验收权威引用，旧术语以现行基线解释 | P0 | 待确认 |
| Q05 | G1/G2 与 C1 就绪、C2 激活 | 校验内核与专项提供方齐备，生产身份/回执/资源证明未证 | 双身份、实际范围、最小权限、独立审计和明确激活 | D 调用关联及审计失败处理，哪些范围能执行 | 可信委托、审核时证明、G1 范围/撤销、G2 回执与发布签发 | 提供真实契约和样例，按数据访问层验证范围和撤销，确认 G2 与指针对账 | P0 | 待确认 |
| Q06 | D3/A4/G2 证据链 | BE-08 证据可读，A4 仅接当前固定查询引用 | 执行证据归 D3，审计归 G2，F Turn 保存引用 | D3 协议、关联 ID、按权读回及写失败重试/对账 | G2 事件与留存、证据 UI/Turn 权限 | 确立证据引用与审计引用的可追溯关系、独立披露和错误行为 | P0 | 待确认 |
| Q07 | 前端真实管理 API | A4 读路由及隐式 Demo 挂载，后台服务支持多域命令 | 依既有工作空间、角色和 A5 唯一入口 | 定义 D、E 页/API 与 A/B/C 资产链接，避免旧 D 页复活 | 定义 DTO、状态、错误、鉴权、CAS、渲染与证据展示 | 优先共同审查业务 API 和诊断入口。保留 Demo 接口专项身份 | P1 | 待确认 |
| Q08 | E 服务目录、开放与 F 调用 | 无本快照正式 E/F 调用证据，A 有稳定资产 ID | E 稳定契约，E2/E3 分开，F 动态组织 | 提供服务引用、渠道、调用结果、错误和版本 | F 选择/调用与权限、应用版本能否引用稳定服务身份 | 先沿 E 一项固定服务签定逻辑边界和消费验收 | P1 | 待确认 |
| Q09 | 联合交付证据和快照 | A/B/C 已核查本地提交，三方尚未提供同一评审快照 | 各域自有权威，契约改动与验证可追溯 | 提供 D/E 实现路径、版本、测试及签认 | 提供产品前端、F、G1/G2 实际装配与测试材料 | 约定共同审查快照和每条跨域承诺的正反例、签认人及状态 | P0 | 待确认 |

### 5.3 工程结论与后续联合审查

**当前工程结论。** 已形成 A/B/C 模块化运行底座。资产身份、B1 包、A6 生效、A5 正式选择、C1 资源、C2 技术配置和 BE-08 证据都有可定位的边界。关系型隔离技术链有真库、真实 Ontop、范围下推和证据读回支持。A4 当前可提供有限的资产发现、B1 上下文和专项授权证据引用。正式 D/E/F/G 联调、B2/B3 专业内容及产品前端均应由各方证据独立评判。 [真实技术链报告](validation/ABC-VAL-04_s2_s3_real_integration_report.md) · [上下文与工作台观察](validation/ABC-VAL-07_abc_storage_and_data_lineage_guide.md)

**优先确认。** 先确认 Q09 的三方评审快照。以 Q01/Q02 决定 F 如何通过 A4 与正式资产引用发出 D 任务、D 怎样衔接窄 C2。并行完成 Q03/Q05/Q06 的一致版本、双身份、范围和证据权责。开展正式指标规则前先签 Q04。

**建议暂缓。** 等待相应接口签认再固化 D 统一报文对外发布、F 通用任务生成、E 跨步骤快照与失败规则、生产 G1/G2 接入、正式写 API 和证据页面。超出第一期 Provider 的多跳/跨库、B2 泛用表达及图/RAG 对接遵循现有设计和联合优先级。已后置项继续依原状态处理。

**可独立推进。** 在单独任务授权下，A/B/C 可继续维护现有公开接口的可复跑证据，细化 B2/B3 专业内容与 A 通用资产绑定设计、C1 结构/可用性的提供方候选契约、A4 授权裁剪及降级覆盖、C2 有界查询与确切部署证据。与 D/E/F/G 共享的字段最终由双方确认。保持已有 BE 与 ABC-VAL 记录可复核。

**联合审查建议。** 三位负责人先交换版本化实际入口、DTO、权限来源和验收证据。按“配置选资产 → F 授权知识 → D1 资产绑定 → D2 窄专业访问 → D3/G2 执行证据”审查一条正式候选链，再审查 E 固定服务与 B2 专业资产。最小联合验收应包含合法空结果、越权及撤销、版本漂移、不可执行正式定义、组件不可用和证据写失败。确认后按现有变更流程更新相应契约与正式文件。当前各项最终决策保持待确认。
