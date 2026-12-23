# 企业认知与认知服务平台——当前有效项目设计基线索引
> **文件名**：`00_current_project_baseline_index.md`  
> **发布日期**：2026-11-12  
> **状态**：CURRENT_BASELINE_INDEX（本轮正式文件集入口）  
> **使用原则**：本索引只指定各范围最新权威文件，不复制其完整内容，也不把OPEN/PROPOSED/CANDIDATE/DEFERRED升级为CONFIRMED。

## 本轮 ABC 优化交付

**[ABC 优化成果总览与交付导航](07-optimization/T04_ABC优化成果总览与交付导航.md)** · [05O 收口报告](07-optimization/06-execution-records/T04-05O_ABC优化最终收口与正式工程基线交付执行报告.md) · [初始化与复验](../scripts/initialization/supply_chain/README.md) · [运行状态](../scripts/initialization/supply_chain/CURRENT_STATE.md) · [接口交接](07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)

技术 V0.3 含 2026-12-13 T04 第 15 章增量，范围及独立验证状态见修订登记。[根索引](../../../docs/00_current_project_baseline_index.md) · [技术架构](../../../docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md) · [修订登记](../../../docs/03-architecture/03_baseline_revision_guide_v0.3.md)。模块统一入口以本节为准。下表中的 `./docs/` 从仓库根解释。下方专题及阶段报告保留当时状态。05N 已完成本机有界验收，05O 完成受控回写。真实对端、GATE2 及共享准入未通过验收。

**工作台 V0.14 专项**　[三组协作入口](../../../docs/07-optimization/asset-workbench/README.md) · [A/B/C 开发提示词](../../../docs/07-optimization/asset-workbench/02_ABC资产与资源_Codex.md) · [后端需求](07-optimization/target-design/V0.14_ABCDE后端开发与优化说明.md) · [接口与联调](07-optimization/target-design/V0.14_前后端接口与联调验收.md)。承接 T04 已交付能力，新增需求独立评审。

## 1. 当前有效文件集（后续窗口/Codex优先读取）

| 文件 | 当前有效版本 | 权威范围 | 状态 | 主要依赖 |
|---|---|---|---|---|
| `./docs/01-business-design/01_platform_blueprint_v1.2.md` | V1.2 | 正式业务定位和A—G总体业务蓝图 | CURRENT_FORMAL_BASELINE | 能力目录V1.2；决策日志V1.2；03架构V0.3 |
| `./docs/01-business-design/01_capability_catalog_v1.2.md` | V1.2 | A—G、24项二级能力、CAP-001—035与B专业类别 | CURRENT_FORMAL_BASELINE | 业务蓝图V1.2；决策日志V1.2 |
| `./docs/01-business-design/01_decision_log_v1.2.md` | V1.2 | 第一阶段DEC-001—037历史与当前业务决策有效性 | CURRENT_FORMAL_BASELINE | 业务蓝图V1.2；第三阶段技术决策V0.3 |
| `./docs/02-product-design/02_platform_product_design_v1.1.md` | V1.1 | 四个工作空间、角色、页面、流程、产品功能与MVP边界 | CURRENT_FORMAL_BASELINE | 第一阶段V1.2；修订登记V0.3；技术架构V0.3 |
| `./docs/06-handoffs/H03_architecture_handoff_v1.1.md` | H03 V1.1 | 第二阶段产品→第三阶段技术架构交接 | CURRENT_HANDOFF | 产品V1.1；业务V1.2；技术架构V0.3 |
| `./docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md` | V0.3 | 当前总体技术架构（已确认条目为有效设计） | CURRENT_REFERENCE_BASELINE | 前序业务V1.2／产品V1.1；第三阶段技术决策V0.3 |
| `./docs/05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md` | V0.3 | 技术决策、演进、DEV-REFERENCE、PoC与OPEN | CURRENT_REFERENCE_BASELINE | 总体架构V0.3；修订登记V0.3 |
| `./docs/06-handoffs/03_technical_architecture_handoff_v0.3.md` | V0.3 | 第三阶段技术→详细设计、工程实施、Codex交接 | CURRENT_HANDOFF | 最新业务、产品、架构、修订和工程参考 |

## 2. 权威与读取顺序

1. **第一阶段业务权威**：先读`01_platform_blueprint_v1.2.md`、`01_capability_catalog_v1.2.md`、`01_decision_log_v1.2.md`。保留原业务定义、24项二级能力、CAP与DEC历史。
2. **第二阶段产品权威**：再读`02_platform_product_design_v1.1.md`；按需读`H03_architecture_handoff_v1.1.md`了解产品→技术原交接与ARCH-GATE回收。
3. **第三阶段技术权威**：读`03_platform_technical_architecture_consolidated_v0.3.md`，已确认架构优先；技术来源、未冻结Schema、实例、历史替代、OPEN和PoC看`03_platform_technical_decision_and_engineering_reference_v0.3.md`。
4. **工程交接**：`03_technical_architecture_handoff_v0.3.md`是第三阶段技术→详细设计及Codex开发入口；与H03职责不同。

## 3. T04 模块级目标设计

[T04 A/B 模块级目标设计基线](07-optimization/target-design/target-design-index.md) 收录用户确认的 A/B 专题原文，供 A/B/C 的 T04 详细设计和优化使用。

平台正式基线继续按第 1、2 节管理。专题条目保留原文状态，API 与 Schema 冻结、代码实现和技术验证分别核查。

## 4. T04 供应链初始化工程与实际状态

| 对象 | 设计或候选 | 已部署 / 已生效 |
| --- | --- | --- |
| 初始化工程 1.0.0、B1 V1.2.0 | G1–G4 离线工件已审核。用户确认 V1.2.0 为本机开发初始正式语义设计，接受已知语义开放项，后续按场景增量修订。 | 1.0.0 的本机基础数据已部署和验证。2026-12-12 本机专业审核修订 1 `APPROVED`，A6 修订 1 `EFFECTIVE`。AP-01/AP-02 `LOCAL_REAL_VERIFIED`。 [R2 执行记录](07-optimization/06-execution-records/T04-05C-R2_B1专业审核与A6本机生效执行报告.md) |
| 原始和平台事实 MySQL、管理库、Neo4j | 候选结构和数据范围见初始化清单。 | LOCAL-01 `PASS`。源 31 表/392 行、事实 11 表/226 行、管理库 29 表、专用图 137 节点/227 关系通过读回。T04-05A-R1 以分域账号验证真实管理库 `REAL_COMPONENT_VERIFIED`，开发双身份 `LOCAL_DEV_AUTH_VERIFIED`。 |
| B1/C1 最小登记、B2/B3、A4/C2、Ontop、FactPorts | B1 V1.2.0 在本机生效，C1 两项关系资源已候选登记。其余候选知识与接口纳入 T04-04 收口。 | A4 本机 STANDARD 读取已核验，团队 G 联调 `NOT_RUN`。Neo4j 图读取为 `DEV_READ_PATH_ONLY`，图资源登记待 17 项来源引用。 |
| C1 原生结构 → A5 `StructureReader` | T04-05B 用两项真实班次资源验证原生结构、修订及双身份，A5 两项只读候选静态校验通过。 | `REAL_COMPONENT_VERIFIED`、`LOCAL_DEV_AUTH_VERIFIED`。B1 生效、Mapping 持久化/发布和 C2/Ontop `NOT_RUN`。 [执行记录](07-optimization/06-execution-records/T04-05B_C1原生结构供给与A5对接执行报告.md) |
| A5 正式发布门禁 | T04-05C-R1 在 A5 写正式指针前复核双身份、B1 精确包及审核、A6 当前有效状态和 C1 精确结构。 | `INTERNAL_IMPLEMENTED`，隔离 `CONTRACT_PASS`。已在 T04-05D 本机发布中验证。 [门禁执行记录](07-optimization/06-execution-records/T04-05C-R1_A5发布门禁完善执行报告.md) |
| T04-05D 班次最小 Mapping | `t04-work-center-shift-name` 将事实库班次键和名称映射至 ShiftDef 与 shift_name。本机演示 IRI 使用 example.invalid。 | AP-03 `LOCAL_REAL_VERIFIED`。修订 1、发布代 1、`PUBLISHED`，独立进程读回一致。AP-04 `NOT_RUN`。 [执行记录](07-optimization/06-execution-records/T04-05D_A5最小Mapping正式登记与本机发布执行报告.md) |
| T04-05E 班次关系型语义访问 | C1 实时可读性复核，A5 正式派生输入 → C2 配置修订 1 → Ontop 5.5.0 → 既有 MySQL 事实库。 | AP-04 `LOCAL_REAL_VERIFIED`。ACTIVE 指针、五键与两键 LIST/COUNT、越权拒绝和新进程复验通过。运行期限与 T04-RISK-01/02 见[维护说明](../scripts/initialization/supply_chain/README.md)及[执行记录](07-optimization/06-execution-records/T04-05E_C1资源就绪与C2-Ontop真实语义访问执行报告.md)。 |
| T04-05F 本机恢复与 C1 图访问 | 独立 30 天开发授权。班次 C2 修订 2 ACTIVE。C1 17 项来源及图资源修订 1，A5 图清单代 1。 | 本机班次与 SC-03 限定图切片 `LOCAL_REAL_VERIFIED`。IF-010 对外协作仍 OPEN。[05F 执行报告](07-optimization/06-execution-records/T04-05F_C1通用图资源访问与本机开发运行授权续期执行报告.md) · [日常操作](../scripts/initialization/supply_chain/README.md) |
| T04-05I 共用审核与 OTD 直读 | otd@1 已审核并经 A1/A6 生效，独立结果资源、A5 代 1 和 C2 修订 1 已验证。 | SC-01 限定 RESULT 本机闭环 `LOCAL_REAL_VERIFIED`，75.00%，明细和重算为零。团队审核、回执及多集合仍待验。[05I 执行报告](07-optimization/06-execution-records/T04-05I_B2共用专业审核与OTD真实结果直读闭环执行报告.md) |
| T04-05J 暂缓 / 05K 统一上下文 | CAP-013/014 和原种子保留，B2.4/2.5 与文档治理及联合消费专题 DEFERRED。统一 Reader 已验证 B1、otd@1 与 8 项引用。 | [05K 报告](07-optimization/06-execution-records/T04-05K_A4统一上下文Reader与知识消费契约执行报告.md)。SC-01 仅固定 RESULT 已实测。FACTS、共享权威、decimal/v2 外部兼容及 D/E/F/G 联调未完成。T04-G-01～04 为候选待办，41 项及七项持续事项原门槛保留。 |
| T04-05L B3 五类与 U-KG | [任务书](07-optimization/05-codex-tasks/T04-05L_B3五类专业知识与U-KG实施任务.md)。五类历史与精确局部引用 CONTRACT_PASS。supply-risk、follow-up 修订 1 本机审核、生效及 A4 跨类整项读取 LOCAL_REAL_VERIFIED。 | [执行报告](07-optimization/06-execution-records/T04-05L_B3五类专业知识与U-KG执行报告.md)。SC-05 正式局部仍缺必要 B2 版本。B3.3/3.4、团队审核及对端消费未验。05J、七项持续事项和未决 IF 沿用原门槛。 |
| T04-05M 综合知识与真实事实 | [任务书](07-optimization/05-codex-tasks/T04-05M_ABC综合知识依赖与真实业务事实供给闭环实施任务.md)。本机 15 项知识生效，SC-05 正式方法局部必要边已读，条件 PENDING。 | [执行报告](07-optimization/06-execution-records/T04-05M_ABC综合知识依赖与真实业务事实供给闭环执行报告.md)。SC-02 FACTS 与 SC-03 四证限定供给及回执 LOCAL_REAL_VERIFIED。未证需求同源，D 执行、真实消费者与 GATE2 未验。05N/05O 未启动。 |
| T04-05N 第三阶段综合验收 | [任务书](07-optimization/05-codex-tasks/T04-05N_ABC整体测试与跨模块端到端联调实施任务.md)。[整体报告](07-optimization/06-execution-records/T04-05N_ABC整体测试与跨模块端到端联调执行报告.md)。本机 ABC 有界验收，三槽状态和常态授权获证。 | [两个场景](07-optimization/06-execution-records/T04-05N_两个代表性业务场景端到端设计与验证报告.md)。SC-04/07 独立真库对账通过，正式供给未验。真实对端、GATE2、05O 未执行。 |
| T04-05H 通用业务规则 | B2.3 v2 内部契约及静态校验已实现。三项 HARD 规则与一项知识指标已登记、独立读回，均 NOT_READY。 | SC-03 对账与隔离证据政策已验证。B2 共用审核、A1/A6、完整事实、A4/D 对接仍缺。[05H 执行报告](07-optimization/06-execution-records/T04-05H_B2.3业务规则通用能力执行报告.md) |
| T04-05G 指标来源与规则现状 | B2.2 两项 DEMO 候选修订 1 已登记，来源需求独立存证。SC-01/02/03 已独立对账。 | 候选读回及未授权拒绝 `LOCAL_REAL_VERIFIED`。专业审核、A1/A6 和真实获准来源仍缺，正式成功规划 `BLOCKED`，B2.3 正式执行 `NOT_RUN`。[05G 执行报告](07-optimization/06-execution-records/T04-05G_B2.2正式指标来源与真实获取规划执行报告.md) |

[初始化工程](../scripts/initialization/supply_chain/README.md) · [实际运行状态](../scripts/initialization/supply_chain/CURRENT_STATE.md) · [LOCAL-01 执行记录](07-optimization/06-execution-records/T04_ABC_LOCAL-01_本机初始化执行报告.md) · [T04-04 统一任务清单](07-optimization/05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md) · [T04-05A 执行记录](07-optimization/06-execution-records/T04-05A_ABC统一任务收口与管理库基础接入执行报告.md) · [T04-05A-R1 执行记录](07-optimization/06-execution-records/T04-05A-R1_本机域账号与开发G1真实管理库接入执行报告.md)
