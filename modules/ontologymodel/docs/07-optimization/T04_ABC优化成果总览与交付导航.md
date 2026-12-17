# T04 · ABC 优化成果总览与交付导航

2026-12-13 · 从[模块基线索引](../00_current_project_baseline_index.md)进入。这里按使用目的定位原件。正式设计由平台基线定义，工程状态见[收口报告](06-execution-records/T04-05O_ABC优化最终收口与正式工程基线交付执行报告.md)和[当前运行状态](../../scripts/initialization/supply_chain/CURRENT_STATE.md)。

**交付范围**　真实 ABC 供给与独立客户端在获批的本机固定范围内通过。实际 D/E/F/G、真实 E2E、GATE2 未验。共享环境仍有安全准入条件。不要把历史授权或本机端点带到其他环境。

## 从哪里开始

| 使用者 | 建议顺序 |
|---|---|
| 项目负责人 | [最终验收与审批](06-execution-records/T04-05O_ABC优化最终收口与正式工程基线交付执行报告.md) → [两场景报告](06-execution-records/T04-05N_两个代表性业务场景端到端设计与验证报告.md) → [清单 §6](05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md) |
| ABC 开发 | 下方正式依据 → [差异分析](02-impact-analysis/T04-03_ABC详细设计与代码差异分析.md) → 专业工件与实现 → [契约测试](../../backend/tests/contract) |
| 对端与前端 | [IF 台账末节及操作单](02-impact-analysis/T04-03_接口变更与跨模块协作台账.md) → 下方公共契约 → [独立客户端](../../scripts/initialization/supply_chain/local_02_acceptance.py)与场景报告。先确认对端版本和签认人 |
| 测试与运维 | [运行状态](../../scripts/initialization/supply_chain/CURRENT_STATE.md) → [已有环境与新环境指南](../../scripts/initialization/supply_chain/README.md) → [05N 结果](06-execution-records/T04-05N_ABC整体测试与跨模块端到端联调执行报告.md)。先选环境，勿直接运行一次性命令 |
| 新 Codex 会话 | [根指令](../../../../AGENTS.md) → [模块指令](../../AGENTS.md) → 根、模块索引 → 本页 → 清单与 IF。重查分支、状态、授权和精确版本，禁止从旧任务书推断当前操作授权 |

## 正式依据与验收范围

[根正式索引](../../../../docs/00_current_project_baseline_index.md) → [业务蓝图 V1.2](../../../../docs/01-business-design/01_platform_blueprint_v1.2.md) · [能力目录 V1.2](../../../../docs/01-business-design/01_capability_catalog_v1.2.md) · [决策日志 V1.2](../../../../docs/01-business-design/01_decision_log_v1.2.md) · [产品 V1.1](../../../../docs/02-product-design/02_platform_product_design_v1.1.md) · [H03 产品交接](../../../../docs/06-handoffs/H03_architecture_handoff_v1.1.md) · [架构 V0.3 第15章](../../../../docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md) · [工程参考](../../../../docs/05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md) · [技术交接](../../../../docs/06-handoffs/03_technical_architecture_handoff_v0.3.md) · [修订登记 §0.4](../../../../docs/03-architecture/03_baseline_revision_guide_v0.3.md)。

[模块专题索引](target-design/target-design-index.md) · [A 原文](target-design/A模块讨论收敛与T04交接文档_v1.0.md) · [B 原文](target-design/B模块整体需求收口与认知网络设计_v1.0.md)。专题按归档时点保留。“尚未回写”适用于归档当时，现以 ARCH-CR-027～032 为限。未确认的对端契约、技术选型和研发排期继续按原状态管理。

| 阶段 | 核心能力 | 证据与限制 |
|---|---|---|
| 一 | A4 发现、精确读取和多根 Bundle，共用 Reader。五类 B3、稳定局部、必要与可选依赖、U-KG 逻辑网络 | [05K](06-execution-records/T04-05K_A4统一上下文Reader与知识消费契约执行报告.md)、[05L](06-execution-records/T04-05L_B3五类专业知识与U-KG执行报告.md)、[05M §2](06-execution-records/T04-05M_ABC综合知识依赖与真实业务事实供给闭环执行报告.md)。方法 S04 9 项 13 边，条件 PENDING，执行 UNKNOWN |
| 二 | B2 正式结果或多集合规划，C1 通用资源及图访问，A5 唯一 Mapping，C2 经 Ontop 读取 | [05I](06-execution-records/T04-05I_B2共用专业审核与OTD真实结果直读闭环执行报告.md)、[05M §§3～5](06-execution-records/T04-05M_ABC综合知识依赖与真实业务事实供给闭环执行报告.md)。本机限定的来源、完整贡献与读取回执，无跨源原子保证 |
| 三 | [05N 综合回归](06-execution-records/T04-05N_ABC整体测试与跨模块端到端联调执行报告.md)、[两个场景](06-execution-records/T04-05N_两个代表性业务场景端到端设计与验证报告.md)、SC-01～08 分层验收 | 客户端模拟 F 任务和 D 断言。SC-04/07 仅真库独立核算，SC-06 异构隔离，SC-08 真实拒绝与故障注入分列 |

## 从场景定位知识和事实

- **运营指标 SC-01**　先看[指标与规则转换](../../scripts/initialization/supply_chain/knowledge/payloads.py)、[OTD 选择及贡献](../../scripts/initialization/supply_chain/local_02_metrics.py)、[专业审核](../../backend/src/cognitive_platform/domains/b_cognition/b2_reviews.py)、[结果读回](../../scripts/initialization/supply_chain/local_02_result.py)和[上下文](../../scripts/initialization/supply_chain/local_02_context.py)。otd@1 使用 B1 的 CustomerOrder 等 8 项引用及 metric_results，六月承诺日 P-N / STRATEGIC，经 t04-otd-result 代 1、槽 1 直读 75.00%。独立 3/4 不参与运行取数。
- **库存 SC-02**　[正式定义转换](../../scripts/initialization/supply_chain/local_02_supply.py)将 projected-availability@2、shortfall@1、stock-sufficient@1 连接到[库存资源与槽](../../scripts/initialization/supply_chain/local_02_stock.py)、[三集合](../../scripts/initialization/supply_chain/local_02_collections.py)。inventory 与 inventory_inbound 经 t04-stock-facts 代 1、槽 1，M002 样板 180 EA，独立核算可用 160、缺 20。
- **资格 SC-03**　[规则定义](../../backend/src/cognitive_platform/domains/b_cognition/b2_rules.py)、[受控图读取](../../scripts/initialization/supply_chain/local_02_graph.py)、[四证及关联回执](../../scripts/initialization/supply_chain/local_02_evidence.py)。alt-equivalent@2、cert-validity@1、contract-allows@1、cr03@2 对应 SO-001 / BL-02 / ALT-01 → M005。独立折合 24 EA，四证满足。与库存缺口同源未证，不可冲销。
- **联合消费 SC-05**　[经验和行动建议](../../scripts/initialization/supply_chain/local_02_knowledge.py)、[方法、判断、决策](../../scripts/initialization/supply_chain/local_02_supply.py)、[A4 Reader](../../backend/src/cognitive_platform/domains/a_assets/a4_service.py)、[联合投影](../../backend/src/cognitive_platform/domains/a_assets/a4_consumer.py)。readiness-method@1 的 S04 含 S01～03、supply、bom-validity@1、bom-demand@1 和库存知识。root-cause、select-alternative、supply-risk、follow-up 各 @1。决策单根超深，显式补 cr03@2 后 16/18 COVERED。
- **专项**　[SC-04/07 独立复核](../../scripts/initialization/supply_chain/local_02_specialties.py)对应 BOM 两级叶项缺口 20/0/0 EA 与 WC-N1 净 7 小时。班次正式 t04-work-center-shift-name 代 1、槽 2 仅覆盖班次切片。[SC-06 及专项反例](../../scripts/initialization/supply_chain/validation/test_initialization.py) · [SC-08 控制测试](../../backend/tests/contract/test_t04_local_acceptance.py)。

## 数据、资产与运行工件

| 读取对象 | 实际文件及用途 |
|---|---|
| 初始化版本与基准 | [输入清单](../../scripts/initialization/supply_chain/manifest.json) · [包清单](../../scripts/initialization/supply_chain/package/manifest.json) · [生成入口](../../scripts/initialization/supply_chain/initialize.py) · [变更记录](../../scripts/initialization/supply_chain/CHANGELOG.md) · [标准工程报告](06-execution-records/T04_ABC_标准初始化工程建设执行报告_v1.1.md) |
| B1 语义 | [原 V1.1](../../backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl) → [转换](../../scripts/initialization/supply_chain/ontology/v1_2.py) → [1.2.0 TTL](../../scripts/initialization/supply_chain/package/ontology/B1_supply_chain_ontology_v1.2.0.ttl) · [REVIEW](../../scripts/initialization/supply_chain/ontology/REVIEW.md) · [校验](../../scripts/initialization/supply_chain/package/ontology/validation.json) · [语义开放项](02-impact-analysis/T04-05C_B1精确包审核与A5最小Mapping审批材料.md)。IRI 前缀 `urn:enterprise-cognitive-platform:supply-chain#`。TTL、知识引用和图实例各有权威 |
| ERP 与持有事实 | [数据字典](../../scripts/initialization/supply_chain/business_data/schema.py) · [单一生成源](../../scripts/initialization/supply_chain/business_data/seed.py) · [覆盖与键摘要](../../scripts/initialization/supply_chain/package/business_data/coverage.json) · [空库](../../scripts/initialization/supply_chain/package/business_data/00-create-empty-schemas.sql) · ERP [结构](../../scripts/initialization/supply_chain/package/business_data/01-source-schema.sql) / [种子](../../scripts/initialization/supply_chain/package/business_data/02-source-seed.sql) · 事实 [结构](../../scripts/initialization/supply_chain/package/business_data/03-facts-schema.sql) / [种子](../../scripts/initialization/supply_chain/package/business_data/04-facts-seed.sql)。持有行按原始来源投影，禁止再次计入贡献 |
| Neo4j | [投影定义](../../scripts/initialization/supply_chain/graph_data/projection.py) · [同源投影](../../scripts/initialization/supply_chain/package/graph_data/projection.json) · [约束与参数](../../scripts/initialization/supply_chain/package/graph_data/neo4j-parameters.json) · [装载前检查](../../scripts/initialization/supply_chain/validation/LOCAL-01_neo4j_preflight.cypher)。只存关系分析所需切片 |
| 管理库 | [方案](../../scripts/initialization/supply_chain/metadata/PLAN.md) · [迁移源](../../scripts/migrations) · [顺序](../../scripts/initialization/supply_chain/package/metadata/plan.json) · [建库](../../scripts/initialization/supply_chain/package/metadata/01-create-target.sql) · [复用迁移](../../scripts/initialization/supply_chain/package/metadata/02-reused-migrations.sql) · [服务计划](../../scripts/initialization/supply_chain/package/metadata/services.json) · [资产](../../scripts/initialization/supply_chain/package/metadata/assets.json) · [资源](../../scripts/initialization/supply_chain/package/metadata/resources.json) |
| 专业资产 | [原种子](../../scripts/initialization/supply_chain/knowledge/seeds.json) · [包种子](../../scripts/initialization/supply_chain/package/knowledge/seeds.json) · [顺序](../../scripts/initialization/supply_chain/package/knowledge/order.json) · [精确生效版本和证据](../../scripts/initialization/supply_chain/CURRENT_STATE.md) · [B1 审核与 A6](../../scripts/initialization/supply_chain/local_02_activation.py) · [B2](../../backend/src/cognitive_platform/domains/b_cognition/b2_service.py) · [B3](../../backend/src/cognitive_platform/domains/b_cognition/b32_service.py)。种子 PENDING 不能代替实库正文 |
| Mapping 与访问 | [离线候选](../../scripts/initialization/supply_chain/package/mappings/catalog.json) · [C1 原生结构](../../backend/src/cognitive_platform/domains/c_resources/c1_structure.py) · [图访问](../../backend/src/cognitive_platform/domains/c_resources/c1_graph_access.py) · [A5 发布](../../backend/src/cognitive_platform/domains/a_assets/a5_service.py) · [C2 服务](../../backend/src/cognitive_platform/domains/c_resources/c2_service.py) · [FactPorts](../../backend/src/cognitive_platform/domains/c_resources/c2_fact_ports.py) · [受审投影](../../backend/src/cognitive_platform/domains/c_resources/c2_reviewed.py) |
| 运行与授权 | [日常授权](../../scripts/initialization/supply_chain/local_02_daily.py) · [班次映射](../../scripts/initialization/supply_chain/local_02_mapping.py) · [派生与运行](../../scripts/initialization/supply_chain/local_02_runtime.py) · [Ontop 绑定](../../scripts/initialization/supply_chain/local_02_ontop.py) · [班次恢复](../../scripts/initialization/supply_chain/local_02_recovery.py)。本机私有证明、凭据与进程不随 Git 迁移 |
| 环境与验收 | [依赖](../../requirements.txt) · [环境模板](../../.env.example) · [域配置模板](../../scripts/initialization/supply_chain/metadata/local.env.example) · [人工交接](../../scripts/initialization/supply_chain/validation/LOCAL_HANDOFF.md) · [原审批](../../scripts/initialization/supply_chain/validation/LOCAL-01_APPROVAL.md) · [LOCAL-01 报告](06-execution-records/T04_ABC_LOCAL-01_本机初始化执行报告.md) · [已验证证据](06-execution-records/T04_ABC_LOCAL-01_已验证证据.json) · [核验](../../scripts/initialization/supply_chain/validation/local_verify.py) |
| 验收数据 | [场景输入](../../scripts/initialization/supply_chain/scenarios/scenarios.json) · [独立预期](../../scripts/initialization/supply_chain/scenarios/oracle.json) · [发布包输入](../../scripts/initialization/supply_chain/package/scenarios/scenarios.json) · [发布包预期](../../scripts/initialization/supply_chain/package/scenarios/independent-oracle.json) · [核算代码](../../scripts/initialization/supply_chain/validation/scenarios.py) |

## 交接与历史定位

[发现](../../contracts/BE-12_a4_asset_discovery_contract.md) · [上下文](../../contracts/BE-09_a4_discovery_context_contract.md) · [Bundle v1](../../contracts/a4.context-bundle.consumer.v1.md) / [Schema](../../contracts/a4.context-bundle.consumer.v1.schema.json) · [A5](../../contracts/BE-05_a5_mapping_contract.md) · [A6](../../contracts/BE-07_a6_b1_lifecycle_contract.md) · [B2](../../contracts/BE-11_cognitive_asset_contract.md) · [B3](../../contracts/BE-13-1_b3_professional_asset_contract.md) · [C2](../../contracts/BE-10_c2_runtime_provider_contract.md) · [组合入口](../../contracts/INT-02_abc_provider_composition_contract.md) · [G1](../../contracts/BE-02_g1_security_contract.md)。

[IF-001～013](02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)保留正式与候选差异。[统一任务清单](05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md)维护共享准入、七项持续事项、角色、未决项和下一轮专题。共享前先核证据迁移、撤权一致性、图隔离和团队授权。05J、B2.4/B2.5 与文档知识联合消费延期。早期材料中的旧订单、SQLite、V1.1 TTL 或早期路径仅作追溯。当前数据和运行按本页工件定位。05F 原任务补存下载原件，散列与原件相同。

| 阶段 | 用途 | 任务与证据 |
|---|---|---|
| 05A | 统一任务与管理库 | [原文](05-codex-tasks/T04-05A-ABC统一任务收口与管理库基础接入.md) · [记录](06-execution-records/T04-05A_ABC统一任务收口与管理库基础接入执行报告.md) |
| 05A-R1 | 域账号、DEV_ONLY 双身份 | [原文](05-codex-tasks/T04-05A-R1-本机域账号、开发%20G1%20绑定与真实管理库接入.md) · [记录](06-execution-records/T04-05A-R1_本机域账号与开发G1真实管理库接入执行报告.md) |
| 05B | 原生结构 Port | [原文](05-codex-tasks/T04-05B-C1%20原生结构供给与%20A5%20StructureReader%20对接.md) · [记录](06-execution-records/T04-05B_C1原生结构供给与A5对接执行报告.md) |
| 05C | 精确包与候选预检 | [原文](05-codex-tasks/T04-05C-B1%20V1.2.0%20专业审核与%20A5%20最小%20Mapping%20发布前验证.md) · [记录](06-execution-records/T04-05C_B1专业审核与A5最小Mapping发布前验证执行报告.md) |
| 05C-R1 | 发布门禁 | [原文](05-codex-tasks/T04-05C-R1_A5正式发布前B1审核与A6生效门禁实施任务.md) · [记录](06-execution-records/T04-05C-R1_A5发布门禁完善执行报告.md) |
| 05C-R2 | 审核、A6 生效 | [原文](05-codex-tasks/T04-05C-R2-B1%20精确包专业审核与%20A6%20本机生效.md) · [记录](06-execution-records/T04-05C-R2_B1专业审核与A6本机生效执行报告.md) |
| 05D | 班次正式 Mapping | [原文](05-codex-tasks/T04-05D-A5%20最小%20Mapping%20正式登记与本机发布.md) · [记录](06-execution-records/T04-05D_A5最小Mapping正式登记与本机发布执行报告.md) |
| 05E | C2 与 Ontop | [原文](05-codex-tasks/T04-05E-C1%20资源就绪与%20C2Ontop%20真实语义访问.md) · [记录](06-execution-records/T04-05E_C1资源就绪与C2-Ontop真实语义访问执行报告.md) |
| 05F | 图资源与授权续期 | [原文](05-codex-tasks/T04-05F%20-%20C1%20通用图资源访问与本机开发运行授权续期.md) · [记录](06-execution-records/T04-05F_C1通用图资源访问与本机开发运行授权续期执行报告.md) |
| 05G | 正式指标来源规划 | [原文](05-codex-tasks/T04-05G_B2.2正式指标来源与真实获取规划实施任务_v1.1.md) · [记录](06-execution-records/T04-05G_B2.2正式指标来源与真实获取规划执行报告.md) |
| 05H | 通用业务规则 | [原文](05-codex-tasks/T04-05H_B2.3业务规则通用能力实施任务.md) · [记录](06-execution-records/T04-05H_B2.3业务规则通用能力执行报告.md) |
| 05I | 专业审核与 RESULT | [原文](05-codex-tasks/T04-05I_B2共用专业审核与OTD真实结果直读闭环实施任务.md) · [记录](06-execution-records/T04-05I_B2共用专业审核与OTD真实结果直读闭环执行报告.md) |
| 05K | 统一 Reader | [原文](05-codex-tasks/T04-05K_A4统一上下文Reader与知识消费契约实施任务.md) · [记录](06-execution-records/T04-05K_A4统一上下文Reader与知识消费契约执行报告.md) |
| 05L | B3 与 U-KG | [原文](05-codex-tasks/T04-05L_B3五类专业知识与U-KG实施任务.md) · [记录](06-execution-records/T04-05L_B3五类专业知识与U-KG执行报告.md) |
| 05M | 正式依赖、FACTS、四证 | [原文](05-codex-tasks/T04-05M_ABC综合知识依赖与真实业务事实供给闭环实施任务.md) · [记录](06-execution-records/T04-05M_ABC综合知识依赖与真实业务事实供给闭环执行报告.md) |
| 05N | 综合验收与交接 | [原文](05-codex-tasks/T04-05N_ABC整体测试与跨模块端到端联调实施任务.md) · [记录](06-execution-records/T04-05N_ABC整体测试与跨模块端到端联调执行报告.md) |
| 05O | 最终收口与基线 | [原文](05-codex-tasks/T04-05O_ABC优化最终收口与正式工程基线交付任务.md) · [记录](06-execution-records/T04-05O_ABC优化最终收口与正式工程基线交付执行报告.md) |

### 旧位置如何追溯

模块副本 T04-01 保留根目录时期的相对路径。原 `../../../modules/ontologymodel/` 从本页改读[模块说明](../../README.md)、[依赖](../../requirements.txt)、[配置](../../backend/src/cognitive_platform/config.py)、[受信宿主](../../backend/src/cognitive_platform/trusted_host.py)、[BE-04 报告](../../docs/development/reports/BE-04_execution_report_20261120.md)。根工程项见 [Makefile](../../../../Makefile)、[预生产历史记录](../../../../docs/development/test-report-c2-preprod-execution-20261205.md)、[FG 联调说明](../../../../docs/development/fg-abc-de-ops.md)、[执行契约评审](../../../../docs/development/issue-391-abc-execution-contract-review-report.md)。其 T04-00B 链接指向仓外旧工作树，不作为本次交付依赖，当前基点与范围见 [05O](../../docs/07-optimization/06-execution-records/T04-05O_ABC优化最终收口与正式工程基线交付执行报告.md)。PRE-01 的旧 data initialization 文档现位于[初始化工程](../../scripts/initialization/supply_chain/T04_ABC基础数据与B知识资产初始化需求及详细设计_v1.0.md)。历史源码行号仅供定位原时点，当前以符号及契约为准。
