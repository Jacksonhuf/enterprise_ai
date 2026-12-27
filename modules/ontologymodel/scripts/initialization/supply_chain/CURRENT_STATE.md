# T04 ABC 当前运行状态

## 2026-12-26 ｜供应链 P2 原位升级与正式发布

当前 [2.0.0 / B1 1.3.0](package_v2/manifest.json) 已原位应用，含四月和六月样本、工单冻结和采购观察。33 张业务源表、16 张事实及结果表，Neo4j 199 节点、311 关系。C1 本版 4 来源、50 资源。31 项 A5 映射已发布，三组关系映射的 C2 均已激活。A4 按 supply-chain-p2 筛选返回 1 模型和 31 项业务资产。[本机发布记录](../../../docs/07-optimization/workbench-v0.14/supply-chain-P2-release.md) · [F/G 业务用例与期望结果 HTML](../../../docs/07-optimization/workbench-v0.14/supply-chain-P2-business-cases.html)。下方为历史记录。

## 2026-12-13（Asia/Shanghai）｜05O 受控增量及移交状态

[交付导航](../../../docs/07-optimization/T04_ABC优化成果总览与交付导航.md) · [验收与审批](../../../docs/07-optimization/06-execution-records/T04-05O_ABC优化最终收口与正式工程基线交付执行报告.md) · [操作指南](README.md) · [IF 交接](../../../docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)。受控增量已写入根架构 §15 和修订登记 §0.4。实际团队联调及 GATE2 未验。下方历史“未启动”按当时状态解释。

- 05O 独立读回三槽指针、配置摘要、工件与会话。班次 2/2，OTD 1/1，库存 1/1。C2 三次独立连接常态权限合格，角色 NONE。05N 结果、库存两份整包及四证关联摘要均匹配。未产生新业务查询，未重做实际停机、满期或共享验证。
- LOCAL-01 t04-supply-chain 1.0.0 发布清单 SHA-256 为 3d49ed209c43e513714be3bc9615c130562a9b6390facaf9d68c4d5080826125。05O 离线一致性校验通过。31 表 392 行、11 表 226 行、137 节点 227 边、17 迁移 29 表为[部署记录](../../../docs/07-optimization/06-execution-records/T04_ABC_LOCAL-01_本机初始化执行报告.md)和包基准，本次未重数全库。B1 1.2.0 包 00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b，成员 b6eb64dd188ea771f868e604fd70d7a6a18847cceb4ed9b4fd442451a4355952。
- [种子](knowledge/seeds.json)及[次序](package/knowledge/order.json)仍为 1.0.0 候选输入。按 05M 下表逐 ID 复核 15 生效、0 仅候选、18 草案、8 延期。11 个术语仅供解释，未获正式登记证明。05O 经原转换路径离线重建下列 15 项定义，摘要全部与原获批报告一致。A1、A6 事件和本机证明按各报告及受权新进程核对，离线重建不能代替审核。

| 场景与原 ID | 精确版本、定义来源及审核证据 | 实际依赖与读回 |
|---|---|---|
| SC-01 otd | [metrics.inputs / reference](local_02_metrics.py) → @1 d86144c8caa436e78a63cea4755698af47858f7c8c3cbb6da4f1098550a65ee0。[05I](../../../docs/07-optimization/06-execution-records/T04-05I_B2共用专业审核与OTD真实结果直读闭环执行报告.md) | B1 CustomerOrder 等 8 项，metric_results 两侧 @1，t04-otd-result 代 1 槽 1。context verify、result readback |
| SC-02/03/04 指标规则 | [supply.definitions](local_02_supply.py) → projected-availability、alt-equivalent、cr03 @2，cert-validity、contract-allows、bom-validity、bom-demand、shortfall、stock-sufficient @1。逐项摘要、A1 与证明见 [05M §2](../../../docs/07-optimization/06-execution-records/T04-05M_ABC综合知识依赖与真实业务事实供给闭环执行报告.md) | Inventory、InTransitItem 与两侧库存表，t04-stock-facts 代 1 槽 1。t04-bom-line-alternatives 和 t04-substitution-evidence 代 1 走图访问。supply effective、collections receipts、evidence receipts。BOM 全量正式读取未验 |
| SC-05 B3 | [knowledge.candidates](local_02_knowledge.py) 的 supply-risk 与 follow-up @1，后者补 OPTIONAL 风险引用。[05L](../../../docs/07-optimization/06-execution-records/T04-05L_B3五类专业知识与U-KG执行报告.md)。supply.definitions 补 readiness-method、root-cause、select-alternative @1，见 05M | ItemSupplier、PurchaseOrder、BOMHeader 与 S04 必要闭包。决策 REQUIRED → cr03@2。knowledge verify、supply verify。条件未获证 |
| SC-07 | [班次映射](local_02_mapping.py) 引用 ShiftDef、shift_name。net-hours 未登记 | t04-work-center-shift-name 代 1 槽 2。runtime inspect、specialties verify。路由、维护与工单独立核对，不是正式产能服务 |

## 2026-12-13（Asia/Shanghai）｜05N 第三阶段本机有界验收

[整体报告](../../../docs/07-optimization/06-execution-records/T04-05N_ABC整体测试与跨模块端到端联调执行报告.md) · [场景与回执](../../../docs/07-optimization/06-execution-records/T04-05N_两个代表性业务场景端到端设计与验证报告.md) · [复验](README.md) · [接口交接](../../../docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)。下方为历史记录。N-01～03 已确认，本机受信 ABC 通过，独立客户端模拟 F/D。实际 D/E/F/G、GATE2 与 05O 未执行。

- 未重签或重发。原期限最迟北京时间 2027-01-11 15:53:44.696。C2 班次 2/2、OTD 1/1、库存 1/1，常态权限独立核对通过。库存保留原实例，统一配置级撤销标记，未实际撤销、停机或验证自然到期。05M 临时授权残留根因仍观察。
- SC-01 新读 75.00%，明细与重算均 0。SC-02 真实三集合独立核算预计 160、缺 20 EA。SC-03 独立样本四证及 24 EA，禁止冲销。SC-05 方法必要边已读，条件 PENDING。SC-06 隔离，SC-08 区分真实拒绝及隔离故障。
- N-02 持续保留专用回环只读账号 t04r1_erp_capacity_ro、t04r1_facts_capacity_ro，受信访问限本机专项。SC-04/07 真库独立对账为缺口 20/0/0 EA、净 7 小时，正式来源供给 NOT_RUN。无新增临时写权。
- 41 项仍为 15 生效、0 仅候选、18 草案、8 延期。七项持续事项、O-B03～12 未决、T04-G-01～04 和 IF 待签原门槛全部保留，05J 及 B2.4/B2.5、文档知识专题继续延期。

## 2026-12-13（Asia/Shanghai）｜05M 正式知识与事实供给

[05M 报告](../../../docs/07-optimization/06-execution-records/T04-05M_ABC综合知识依赖与真实业务事实供给闭环执行报告.md) · [复验](README.md)。第一阶段的正式知识与局部消费、第二阶段的限定事实供给已在本机获证。SC-02 预计可用 160 EA，样板缺口 20 EA。SC-03 四证真实读回，独立核算 24 EA，未证两场景同一需求。SC-05 必要边已覆盖，条件仍 PENDING。三者均未执行真实 D。未启动第三阶段、收口或团队发布。

- 12 项精确专业版本本机审核、A1 绑定和 A6 事件 1 已读回。A4 正式 S04 为 9 内容 / 13 关系，含 S01–04、supply 和全部必要依赖。决策加 cr03@2 为 16 / 18、COVERED。执行 UNKNOWN。
- C1 库存、在途两侧四资源均 @1。A5 t04-stock-facts、t04-substitution-evidence 均修订 1、代 1。库存独立 C2 1/1 ACTIVE。班次 2/2、OTD 1/1 和 05F 原图配置保留。固定 t04-sc-20260601-v1 的三集合、七项图关系及持久回执独立核实。原双身份期限不延长。
- 本次 B2 写入分项回收及独立连接比对通过。首次 C2 prepare 授权异常已核回常态，根因未证，OBSERVATION 不关闭。七项持续事项、O-B03–12 未决、T04-G-01～04、未签 IF、05J 与文档联合专题延期沿用[统一清单](../../../docs/07-optimization/05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md)。下方历次记录按当时状态保留。

按 knowledge/seeds.json 的原 ID 和 order.json 对账。41 项均保留源版本 1.0.0、PENDING。以下按本机已获证的最高阶段归类，种子版本、专业修订与 A6 事件修订分开计。

| 类别 | 本机阶段 | 去重 ID |
|---|---|---|
| B2.1 | 草案，未获登记证据 | otd-term、atp-term、bom-term、readiness-term、customer-grade、on-hand-term、reservation-term、inbound-term、available-term、safety-stock、bottleneck |
| B2.2 | 已登记、已审核、已生效 | otd、projected-availability、alt-equivalent、shortfall、bom-demand |
| B2.2 | 草案 | delivery-deviation、on-hand、reserved、effective-inbound、current-availability、net-hours |
| B2.3 | 已登记、已审核、已生效 | cr03、cert-validity、contract-allows、stock-sufficient、bom-validity |
| B2.3 | 草案 | delivery-exception |
| B2.4 | DEFERRED | order-process、purchase-process、substitution-process、readiness-process |
| B2.5 | DEFERRED | delivery-policy、stock-policy、quality-policy、substitution-policy |
| B3.1 / B3.5 | 已登记、已审核、已生效 | supply-risk、follow-up |
| B3.2 / B3.3 / B3.4 | 已登记、已审核、已生效 | readiness-method、root-cause、select-alternative |

已登记有证 15 项，均有本机生效版本，0 项仅候选。另有延期 8 项、草案 18 项。projected-availability、alt-equivalent、cr03 取 @2，历史 @1 保留且不重复计数。B1 另计。计数用于核对清单，查重范围限获权目录及目标键，未对库中其他主体资产作不存在断言。

## 2026-12-13（Asia/Shanghai）｜05L B3 整项联合读回 LOCAL_REAL_VERIFIED

[05L 报告](../../../docs/07-optimization/06-execution-records/T04-05L_B3五类专业知识与U-KG执行报告.md)。原双身份下 supply-risk@1、follow-up@1 的专业审核和 A6 均为修订 1，A1 分别为 `902f18d39099498eb52ed29e4f1c46b8`、`e423bdbd127647429b1d4e7ba5dedb74`。前者必要引用 B1 ItemSupplier，后者必要引用 PurchaseOrder。经批准在后者 risks 增加前者的可选精确引用，未改原种子。单根默认各 2 内容 1 关系，按需联合 4 内容 3 关系，AUTHORIZED_ONLY / COVERED / UNKNOWN。分别缺失任一主体的必要引用授权均拒绝。仅 DEV_ONLY 知识阅读，无行动权。临时 B3、A6 INSERT 已独立读回确认回收，未发生 B2 写入。

按 knowledge/seeds.json 的原 ID 和 order.json 对账。41 项均保留源版本 1.0.0、PENDING。以下按本机已获证的最高阶段归类，种子版本、专业修订与 A6 事件修订分开计。

| 类别 | 本机阶段 | 去重 ID |
|---|---|---|
| B2.1 | 草案，未获登记证据 | otd-term、atp-term、bom-term、readiness-term、customer-grade、on-hand-term、reservation-term、inbound-term、available-term、safety-stock、bottleneck |
| B2.2 | 已登记、已审核、已生效 | otd |
| B2.2 | 已登记，未就绪 | projected-availability、alt-equivalent |
| B2.2 | 草案 | delivery-deviation、on-hand、reserved、effective-inbound、current-availability、shortfall、bom-demand、net-hours |
| B2.3 | 已登记，未就绪 | cr03、cert-validity、contract-allows |
| B2.3 | 草案 | stock-sufficient、delivery-exception、bom-validity |
| B2.4 | DEFERRED | order-process、purchase-process、substitution-process、readiness-process |
| B2.5 | DEFERRED | delivery-policy、stock-policy、quality-policy、substitution-policy |
| B3.1 / B3.5 | 已登记、已审核、已生效 | supply-risk、follow-up |
| B3.2 / B3.3 / B3.4 | 草案，依赖或定义未齐 | readiness-method、root-cause、select-alternative |

已登记有证 8 项，其中 3 项生效，5 项仅候选。另有延期 8 项、草案 25 项。计数用于核对清单，查重范围限获权目录及目标键，未对库中其他主体资产作不存在断言。

SC-05 的 readiness-method 需补 bom-validity、bom-demand、shortfall、stock-sufficient，并使 projected-availability 获证生效。条件 cr03 未就绪。root-cause 也缺有效 projected-availability。select-alternative 的硬约束未显式绑定。正式局部 BLOCKED，五类隔离 CONTRACT_PASS。保留 05J 延期、T04-G-01～04、七项持续事项、O-B03–12 未决项及 IF-003/005/008/009 等外部差异。05H 权限观察待下次获批 B2 SQL 写入。复验及撤销见 [README](README.md)。

## 前序记录


2026-12-12（Asia/Shanghai）｜T04-05K **A4 获权单根及多根读回 LOCAL_REAL_VERIFIED**

原双身份只读发现 B1 1.2.0 和 otd@1，完整 8 项 B1 引用，局部邻居受限，执行就绪未知。CR-03 仅候选内部投影。外部 decimal/v2 及 D 消费兼容仍待 IF-005/009。05I 仅 SC-01 固定 RESULT 实测通过，FACTS、多集合、其他切片、团队 G2/D3 及真实 D 未验。本轮未查询业务结果、写库、发布或重启。

05J 暂缓，B2.4/2.5 保留 CAP-013/014、原设计和种子，文档治理、知识关联、运行态联合消费与版本来源专题 DEFERRED。仍按原 41 项及必要依赖分批对账。T04-G-01～04 留作角色、权限模板、配置便利化及专项联调验收候选。七项持续事项、共享审核和来源权威、O-B03–06 未决部分沿用[统一清单第 6 节](../../../docs/07-optimization/05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md)。详见[05K 报告](../../../docs/07-optimization/06-execution-records/T04-05K_A4统一上下文Reader与知识消费契约执行报告.md)和[复验命令](README.md)。

### T04-05I **SC-01 限定 RESULT 本机闭环 LOCAL_REAL_VERIFIED**

`otd@1` 复用原定义，DEV_ONLY 审核 1，A1 `fd4cfb73eb684a2098de8ee6d37f53e1`，A6 生效 1。其余五项仍未绑定、未审核。原两份 05G 来源草案未变。新来源只覆盖 P-N / STRATEGIC 的 2026 年 6 月承诺日和获批固定批次，四笔贡献须同时获权。运行实测 75.00%，一次读取、一份回执、零明细、零重算，独立进程已核验。

C1 两项结果资源修订 1，`t04-otd-result` A5 代 1，独立 C2 当前/末修订 1/1。班次 2/2 复验通过。授权至北京时间 2027-01-11 15:53:44.696，上游撤销或会话离线即关闭，未续期。B2 SQL 始终只读，05H 列权限回收实测归入 05F 恢复观察，待下一次真实获批 B2 SQL 写入。七项持续事项及 IF-005/009 原门槛保留。见 [05I 执行报告](../../../docs/07-optimization/06-execution-records/T04-05I_B2共用专业审核与OTD真实结果直读闭环执行报告.md) 和 [复验说明](README.md)。

### 05H、05G 阶段记录（otd 的现状以上述 05I 为准）

2026-12-12（Asia/Shanghai）｜T04-05H **候选及拒绝 LOCAL_REAL_VERIFIED，规则内部判断 CONTRACT_PASS，真实 D 执行 NOT_RUN**

新增 `alt-equivalent@1` 知识指标和 `cert-validity@1`、`contract-allows@1`、`cr03@1` v2 规则。六项 B2 候选均无 A1 绑定、未审核、未生效，均 NOT_READY。HARD 和默认 Strong Kleene 限候选。SC-03 独立对账 48 × 0.5 = 24 EA ≥ 20，四类事实匹配。图切片仅证明替代关系。正式执行仍缺共用审核、完整来源、A4 参数兼容及 D 状态与回执签认。

首次清理后发现 B2 列级锁权限残留，已单独处置。新连接确认 USAGE 及两表 SELECT。保留 05H 受保护读取记录，日常授权未延长。不得以读回成功替代正式审批。见 [05H 执行报告](../../../docs/07-optimization/06-execution-records/T04-05H_B2.3业务规则通用能力执行报告.md) 和 [只读复验](README.md)。

2026-12-12（Asia/Shanghai）｜T04-05G **候选及拒绝 LOCAL_REAL_VERIFIED，正式获准规划 BLOCKED**

`otd@1` 与 `projected-availability@1` 已按种子 1.0.0 登记为 B2 DEMO 候选。独立进程读回两项定义、未绑定来源需求及双主体拒绝。临时权限已收回。未审核、未绑定 A1、未获 A6 生效。SC-01/02/03 实库独立对账通过，真实指标执行和 CR-03 正式判断 NOT_RUN。[05G 执行报告](../../../docs/07-optimization/06-execution-records/T04-05G_B2.2正式指标来源与真实获取规划执行报告.md) · [复查说明](README.md)

前序处理沿用[统一清单的持续事项及关闭条件](../../../docs/07-optimization/05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md)与 [05F §2.1、§3](../../../docs/07-optimization/06-execution-records/T04-05F_C1通用图资源访问与本机开发运行授权续期执行报告.md)。A5 显式图项、C1 文档检索及扩大图消费 DEFERRED，按实际消费需要启动。Neo4j 账号级只读 OPEN，阻塞共享开放。首次恢复异常 OBSERVATION，复现时先查权限、指针和回执。系统重启或真实授权到期恢复 NOT_RUN，到实际事件时按 README 验证。

### 仍在使用的 05F 本机基线

日常授权从 2026-12-12 15:53:44.696 至 2027-01-11 15:53:44.696，可撤销，不自动延长。图读经独立确认并同日截止。原 Ontop 已受控停止，C2 当前及最后修订均为 2，独立批准激活。新进程复验班次 LIST/COUNT 各 5 和 2，9 项拒绝。B1/A6 和班次 A5 均保持修订 1。

C1 新登记 2 个来源、17 个 ERP 引用资源及 `t04-supply-chain-graph@1`。A5 `t04-bom-line-alternatives` 正式发布修订 1、代 1。SC-03 真实图查询 3 节点 2 边、反向 1 边，11 项拒绝。Community 仅受控固定读取，未实现数据库角色级只读。没有重载数据、写图或执行完整场景联调。[运行核查与撤销](README.md) · [05F 执行报告](../../../docs/07-optimization/06-execution-records/T04-05F_C1通用图资源访问与本机开发运行授权续期执行报告.md)

- **T04-RISK-01 OPEN** · 现有 DPAPI 凭据与证明仍依赖原 Windows 用户及受限 .venv 目录。清理、重建或换机前须核实并保全，长期迁移及恢复未验证。
- **T04-RISK-02 OPEN** · A5/C2 最后复核至提交仍有上游变化窗口。本机串行与 CAS 不能保证跨域原子性，团队共享写入前必审。

## 历史运行记录

2026-12-12（Asia/Shanghai）｜T04-05E **AP-04 LOCAL_REAL_VERIFIED**

本机 C1 关系资源实时可读，B1/A6、A5 原审核、生命周期和发布代均保持 1。C2 配置修订 1 已 VALIDATED → ACTIVE，Ontop 5.5.0 私有回环实例经两次独立进程读回。五键及 N1/N2 子集的 LIST、COUNT 和原始事实一致，8 个拒绝场景通过。配置创建授权已回收，运行槽锁定和失效处理权限保留。现有开发会话截至北京时间 2026-12-12 22:55:58，届时专用实例按设计自动停止。指针持久化不保证端点继续在线。仅普通受控查询完成，结果直读、多事实、图文、团队与场景 E2E 待办。 [运行核查及恢复](README.md) · [05E 执行报告](../../../docs/07-optimization/06-execution-records/T04-05E_C1资源就绪与C2-Ontop真实语义访问执行报告.md)

2026-12-12（Asia/Shanghai）｜T04-05D **AP-03 LOCAL_REAL_VERIFIED**

本机已登记、独立批准并正式发布 `t04-work-center-shift-name`，修订 1、发布代 1、`PUBLISHED`，引用 `a5.release.t04-work-center-shift-name.1`。来源为 `t04-facts-mysql@1`，资源为 `t04-facts-work-center-shifts@1`。新进程读回正式快照和 A5 派生输入，B1 审核和 A6 事件各一条。A5 常态三表只读，临时写权限已回收。五键事实对账通过。AP-04、C2/Ontop 运行、团队 G 联调和全场景验收 `NOT_RUN`。 [本机只读复验](README.md) · [T04-05D 执行报告](../../../docs/07-optimization/06-execution-records/T04-05D_A5最小Mapping正式登记与本机发布执行报告.md)

2026-12-12（Asia/Shanghai）｜T04-05C-R2 **AP-01 / AP-02 LOCAL_REAL_VERIFIED**

本机开发环境已通过专业服务将 `supply-chain/supply-chain@1.2.0` 审核为 `APPROVED`（修订 1），并在 A6 生效为 `EFFECTIVE`（修订 1）。新进程确认审核记录和事件各一条，A4 STANDARD 读取一致。B1 的技术状态字段仍按服务契约返回 `CANDIDATE`。证明引用 `local.r2.06320b808ee943969cab550989f6ce01`，有效至 2027-12-12 14:18:35（北京时间），可提前撤销。两项临时 INSERT 已回收。A5 正式指针未核验，AP-03、AP-04 与团队 G 联调 `NOT_RUN`。 [本机复验方式](README.md) · [R2 执行报告](../../../docs/07-optimization/06-execution-records/T04-05C-R2_B1专业审核与A6本机生效执行报告.md)

2026-12-11 17:14:13（Asia/Shanghai）｜LOCAL-01 **VERIFIED / PASS**

| 对象 | 候选 | 已部署 | 已生效 |
| --- | --- | --- | --- |
| 初始化工程 1.0.0 | 离线工件已审核，22 个文件核对一致 | 已按白名单在本机装载并验收 | 数据已通过读回，正式服务切换待 LOCAL-02 |
| MySQL 业务及平台事实 | 31 表/392 行、11 表/226 行 | **VERIFIED**，两库实际计数、列、键和内容通过 | 应用接入和真实 C2 查询待 LOCAL-02 |
| 正式管理库 | `cognitive_platform_metadata`，17 个现有迁移/29 个表定义 | **REUSED_VERIFIED**，29 表、166 列、19 个 `CHECK` 及实际主键/外键通过 | 应用接入 **NOT_RUN** |
| Neo4j 专用图 | 137 个新版节点、227 条关系 | **VERIFIED**，本机 `neo4j` 已替换指定旧批次并核验新版图 | 实际 C1 受控图查询待 LOCAL-02 |
| B1/B2/B3、A/C | B1 V1.2.0、41 个知识候选和资源 Mapping 计划 | 正式登记/发布待 LOCAL-02 | **NOT_RUN** |
| Ontop / FactPorts / D/E/F/G | 接口方案及跨模块交接 | **BLOCKED**，待专业所有者和真实接线 | **NOT_RUN** |

最后一次续跑复用已建并验证的正式管理库，替换两个 MySQL 业务库和获准的 Neo4j 旧批次。首轮备份、恢复记录及续跑备份均保留。历史测试库、ONTOEXEC 旧订单和 SQLite 样板未改。 [审批与恢复步骤](validation/LOCAL-01_APPROVAL.md) · [LOCAL-01 执行记录](../../../docs/07-optimization/06-execution-records/T04_ABC_LOCAL-01_本机初始化执行报告.md)

### T04-05A 核验（2026-12-11）

`t04-supply-chain 1.0.0` 的 22 个工件与 LOCAL-01 发布清单一致。SC-01–08 为当前供应链业务验收基准。管理员只读核对管理库物理结构 `REAL_COMPONENT_VERIFIED`，29 表、166 列、19 个 CHECK 及主外键匹配。B1 `supply-chain/supply-chain@1.2.0` 以及 C1 `facts.work_center_shifts`、`graph.supply-chain` 的隔离配置链路通过。正式服务缺可复用的最小权限域账号和受信 G 授权，owning service 正式读回、越权及候选登记 `NOT_RUN`，正式接入 `BLOCKED`。 [T04-05A 执行记录](../../../docs/07-optimization/06-execution-records/T04-05A_ABC统一任务收口与管理库基础接入执行报告.md)

### T04-05A-R1 本机开发接入（2026-12-11）

管理库中已通过 B1/A1/A6/C1 owning service 真实写入或读回。B1 `supply-chain/supply-chain@1.2.0` 与原始/事实 `work_center_shifts` 资源为 `REGISTERED` 候选。运行由独立开发双身份和分域最小权限账号验证，团队 G、B1 审核/生效和全栈验收 `NOT_RUN`。Neo4j 5.26.32 Community 的固定查询复核 137 节点/227 关系，标记 `DEV_READ_PATH_ONLY`。图资源待 17 项实际 C1 来源引用。 [T04-05A-R1 执行记录](../../../docs/07-optimization/06-execution-records/T04-05A-R1_本机域账号与开发G1真实管理库接入执行报告.md)

### T04-05B 原生关系结构（2026-12-11）

原始库和事实库 `work_center_shifts` 的 C1 来源与资源修订均为 1。两套只读身份分别验证真实列、类型、主键和原生结构摘要，再通过 A5 `StructureReader` 运行只读候选校验。独立进程复验通过。B1 仍为候选，A5 未保存 Mapping。正式 Mapping、Ontop 与图资源状态沿用原审批边界。 [T04-05B 执行记录](../../../docs/07-optimization/06-execution-records/T04-05B_C1原生结构供给与A5对接执行报告.md)

### T04-05C-R1 本机设计决定与真实状态（2026-12-12）

本机开发设计采用 B1 `supply-chain/supply-chain@1.2.0` 作为初始正式语义模型，接受已知语义开放项。管理库只读复核仍为 `CANDIDATE`、审核 0、A6 `NO_EVENT`，两项 C1 来源与资源修订均为 1。A5 发布门禁已通过隔离契约，实际 A5 正式指针未核验，真库审核、生效、Mapping 登记和发布以及 Ontop 派生和激活 `NOT_RUN`。 [T04-05C-R1 执行报告](../../../docs/07-optimization/06-execution-records/T04-05C-R1_A5发布门禁完善执行报告.md)
