# T04-05O · ABC 优化最终收口与正式工程基线交付执行报告

2026-12-13，北京时间。[模块统一入口](../../00_current_project_baseline_index.md) · [成果导航](../T04_ABC优化成果总览与交付导航.md) · [任务原件](../05-codex-tasks/T04-05O_ABC优化最终收口与正式工程基线交付任务.md) · [初始化与复验](../../../scripts/initialization/supply_chain/README.md) · [状态](../../../scripts/initialization/supply_chain/CURRENT_STATE.md) · [统一清单 §6](../05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md) · [IF 台账](../02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)。

**收口结论**　ABC 三阶段在 N-01～03 接受的本机范围内交付。用户已批准并完成架构、修订登记和索引增量。实际团队消费者、E2E 及 GATE2 没有执行。当前不具备共享发布验收结论。本文随统一提交交付，提交结果和实际 SHA 以最终 Git 回报为准，未授权推送。

## 1. 三阶段验收复核

开工逐一核对 [05N 整体报告](./T04-05N_ABC整体测试与跨模块端到端联调执行报告.md)、[两个场景输入输出](./T04-05N_两个代表性业务场景端到端设计与验证报告.md)及其正式服务、客户端、测试和读回路径。05N 结束到 05O 开工名册只新增任务原件，和下载件 SHA-256 同为 15fc34d3f6bc87b7b84678755088affe8fcb469856396bf68334a308b1bc4612。历史结论按以下层级采用。

| 阶段 | 既有实测 | 05O 实际复核 | 边界 |
|---|---|---|---|
| 一 · 专业知识与联合消费 | 05K/L/M/N 复用同一 A4 Reader，五类 B3，U-KG 按引用组织。S04 实取 9 内容 13 边，必要边齐，条件 PENDING，执行 UNKNOWN。决策单根超深，双根 16/18 COVERED | 核对 A4 和专业投影代码。由 metrics.inputs/reference 及 supply.definitions 离线重建 15 项，逐项比对 05I、05L、05M 正文摘要通过 | INTERNAL_IMPLEMENTED、CONTRACT_PASS，限定 LOCAL_REAL_VERIFIED 沿用 05N，未重新审核或全库枚举 |
| 二 · 正式事实 | 05I/M/N 获权 RESULT、FACTS 和图证据。A5 发布及 C2 激活独立，未以 SQL 替代运行取得 | 只读核对三槽指针和配置、旧回执、账号授权及绑定，未发起新的指标、库存或图业务查询 | LOCAL_DEV_AUTH_VERIFIED、REAL_COMPONENT_VERIFIED。固定范围无跨域原子性承诺 |
| 三 · 综合验收 | 05N 客户端以真实 ABC 执行两个场景，分别提供独立预期及回执 | 同一主选择器复跑，原场景逐项对照，入口与证据可追溯 | 客户端验证通过。真实对端获权和部署 BLOCKED，实际联调、E2E、GATE2 NOT_RUN |

- SC-01 的真实 ABC 输出为固定 P-N / STRATEGIC 六月承诺日 RESULT 75.00%，05N 业务读 1、回执 1、明细读 0、重算 0。3/4 是独立对账。
- SC-02 实读 M002 三集合，独立核算 120−30+70=160 EA，样板需求 180，缺 20。SC-03 为 SO-001 / BL-02 / ALT-01 / M005，真实库存及图证据，独立 48×0.5000=24 EA，四真 SATISFIED。不能据此冲销或执行替代。文案与计算断言代表预期 F/D，未调用实际对端。E 按需，无 G2/D3 或 Session/Turn 证明。
- SC-04、SC-07 真库独立核对分别缺 20/0/0 EA 和净 7 小时。完整 BOM 和其他库存覆盖、工序依赖与时段正式供给未验。SC-05 保留条件未决。SC-06 异构验证仅隔离。SC-08 区分真实服务拒绝与隔离模拟超时、失联、撤销竞争或回执失败。

## 2. 安全与复验记录

### 2.1 运行状态

既有用户受信会话下经 daily.serialized、rt.upstream、recovery.current 及 Result / Stock 的 runtime 读取指针，使用 session_for 复查配置、工件、监听和撤销标记。未执行切换或重启。三槽摘要逐项与 05N §2.2 一致。MySQL 8.4.11，Java 17.0.20.1。Ontop 5.5.0 与 Neo4j Community 5.26.32 版本沿 05N 记录。开发授权到北京时间 2027-01-11 15:53:44.696 或更早撤销。

| 运行槽 | current/last | 监督器 / Java | C2 新连接 | 实测 |
|---|---|---|---|---|
| 班次 | 2/2 | 32932 / 27116 | 48028 | 指针、绑定、常态权限一致 |
| 结果 | 1/1 | 28564 / 34472 | 48166 | 同上 |
| 库存 | 1/1 | 26372 / 17996 | 48362 | 同上 |

每次经 connect_runtime 和 RuntimeConnections.check 核 SHOW GRANTS，CURRENT_ROLE() 均 NONE，无临时 UPDATE(last_revision) 或配置 INSERT。05M 既有残留根因未知，不扩权复现。检查库存 activation、来源及 N-02 证明，旧监督器仍是 01:07:27 启动的实例。原配置级 activation.revoked 与 stop 仍是共用控制，单独 stock-activate 撤销不能证明进程终止。真实停机、重启和自然到期未验。未重新签发或扩大权限。

05O 复查 result.0fbecdc5daf347d69e87f85c905dcf5a 对应受保护记录摘要，核对 10edd2e13a9344a585fa466f5c9f1b72 与 10f885ab1b76406c8ea7a931199c2900 两份 facts 引用并复算 four-446d1a3a65fef7652e6b3cd7096b6f7aa14ef3eedfc985edb958ef36325636b7，与 05N 场景报告一致。05N 完整实读和贡献、页链复核沿用原证据。未使历史证明成为新授权。

### 2.2 命令与计数

模块根，Windows PowerShell，Python 3.13.8，基点见 §5，含未提交实现。以下主组与 05N 相同。05M 的 1222/1226 仅作历史参照。05N 与 05O 各自为 1290 收集、1286 通过、4 跳过、0 失败，05O 用时 125.46 秒。57 个文件另有 5 个选择器。BE-11 跳过 4 项。BE-13/13-1 另跳过 25 项。未配置专用隔离 runner，不使用业务库替代。SC-06 另跑 1 通过。初始化 validation 目录 20 通过，含重叠项，不合并数字。上述命令退出码均 0。Starlette TestClient 的 httpx 弃用提示保留。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
$tests = rg --files backend/tests | rg 'test_(b1_contract|be07_a6_service|be07_a6_contract|a5_contract|a5_mapping|d01b_publish_enable|t04_c1_a5_structure|t04_a5_publish_gate|be10_c2_contract|be10_c2_runtime|int02_abc_provider|weknora_preprod_host|preprod_c2|trusted_host|opt03_trusted_a4_fixture|abc_val_(a4_context|scenario|workbench)|be08_integration_contract|t04_b1_local_activation|t04_metadata_foundation|be06_a123_contract|be06_a123_service|be09_a4_contract|t04_local_mapping|t04_local_runtime|t04_cr03_contract|t04_result_local|t04_metric_contract|t04_b2_metric_source|t04_b2_rule_readiness|be11_contract|be11_mysql|be12_discovery_contract|t04_local_daily|t04_c1_graph_access|c1_contract|c1_metadata|b1_semantics|be09_a4_service|a5_ontop_poc|t04_c2_fact_evidence|t04_c2_verified_facts|t04_c2_result_evidence|t04_c2_fact_ports|opt04_a5_read_connection|opt04_a4_provider|a4_consumer_bundle|t04_a4_shared_read|be13_context_contract|be131_b3_contract|b32_definition|a1_minimum_seed_a4|t04_b3_local_context|t04_integrated_supply|t04_local_acceptance|t04_supply_facts)\.py$'
if (Test-Path Env:BE11_DB_RUN) {throw 'Disposable runner unexpectedly enabled'}
$tests.Count
./.venv/Scripts/python.exe -B -m pytest -q -rs --tb=short -p no:cacheprovider $tests scripts/initialization/supply_chain/validation/test_initialization.py::test_otd_scope_before_output_and_no_eligible scripts/initialization/supply_chain/validation/test_initialization.py::test_stock_collections_and_bad_join scripts/initialization/supply_chain/validation/test_initialization.py::test_cr03_four_way_evidence_and_policies scripts/initialization/supply_chain/validation/test_initialization.py::test_professional_shapes_and_local_context scripts/initialization/supply_chain/validation/test_initialization.py::test_material_readiness_and_capacity_negative_cases
if ((Test-Path Env:BE13_DB_RUN) -or (Test-Path Env:BE131_MODE)) {throw 'Unexpected runner'}
./.venv/Scripts/python.exe -B -m pytest -q -rs -p no:cacheprovider backend/tests/integration/test_be13_mysql.py backend/tests/integration/test_be131_mysql.py
./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider scripts/initialization/supply_chain/validation/test_initialization.py::test_unrelated_ttl_import_without_supply_chain_package
./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider scripts/initialization/supply_chain/validation
```

另在模块环境执行 `python -B -m pip check`，按操作指南执行 initialize 的 check、plan、check --output scripts/initialization/supply_chain/package，local_02_foundation dry-run，19 个命令入口逐个 --help，均退出 0。帮助核验首次对 PowerShell 多行数组误判，合并文本判断后通过。没有执行 prepare、LOCAL-01 装载或业务运行回放。包规模、原脚本和版本范围见运行状态。

## 3. 正式基线修订矩阵与获批正文

依据[根索引](../../../../../docs/00_current_project_baseline_index.md)、[修订登记 §0、§8.3](../../../../../docs/03-architecture/03_baseline_revision_guide_v0.3.md)、[A/B 专题索引](../target-design/target-design-index.md)及用户确认的 05C-R1、05I、05K、05L、05M、05N 范围。ARCH-CR-026 为现有末号。以下续号由 O-AP2 批准后登记为 APPLIED，设计、回写、验证分栏判断。无新增 CAP、DEC、页面、角色、公共版本或其他模块实施承诺。

**O-AP2 版本方案**　保留业务 V1.2、产品 V1.1、技术 V0.3、H03 V1.1。以 2026-12-13 T04 受控增量方式，只在[架构 V0.3](../../../../../docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md)末尾追加第 15 章「T04 ABC 专业接口与职责补充」，按下表 027～032 逐项写入“获批正文”列，分别对应 §15.1～15.6，原章节及历史结论按原日期保留。登记文件 §0.4 追加本表编号、对象、状态与章节对照，§8.2 原 OPEN 全保留。根索引 §1 表后与模块入口同步注明“技术 V0.3 含 2026-12-13 T04 第 15 章增量，范围及独立验证状态见修订登记”，链接架构、登记。专题保留为来源。AGENTS 引用不失效，不改。仅以上三份根文件和模块索引。产品、业务、工程参考、交接正文无须升版。

| 预留 ARCH-CR | 原条目与原义 | 依据 / 变更类型 | 获批正文 | 设计 / 独立验证 | 跨模块影响 |
|---|---|---|---|---|---|
| 027 | CAP-004，DEC-004/005/037，产品 §5.2，架构 §6.1 已有目录与按需聚合 | A §2.2～2.7，05K/N，CLARIFY | Discover 发现候选，Get Context 按需读取，Context Bundle 可显式组织一个或多个精确根。单项与联合读取复用同一 Reader，按局部、授权及预算裁剪，分别表达授权投影、依赖覆盖与执行就绪。历史层级仅作兼容，不能保真时拒绝。 | 目标 CONFIRMED，内部 LOCAL_REAL_VERIFIED | Go 多根消费及外部字段 OPEN，默认预算不变 |
| 028 | CAP-005～008，DEC-006/034/037，产品 §5.3、6.2，架构 §4.2～4.4 已分离模型、映射和运行 | 05B/C-R1/D/E，CLARIFY | B1 以精确 TTL 模型包为语义权威。A5 是 Mapping 唯一业务配置权威，正式发布核验精确版本、专业审核、A6 生效与权限。C1 供原生结构，C2 按正式发布派生并独立验证和激活。 | CONFIRMED，本机三槽 REAL_COMPONENT_VERIFIED | 不放宽组合发布、重试和运行门禁。共享并发 OPEN |
| 029 | CAP-009/011/012，DEC-008，产品 §6.3，架构 §6.2 已要求正式定义和验证 | B 专题、05G/H/I/M，ADD | B2 对指标声明口径与合法取得方式。RESULT 核完整贡献后直读，FACTS 按独立集合核范围、单位、共同观察、覆盖与终页，禁止静默回退。规则区分硬软、适用与判断、缺证与技术失败。默认 Strong Kleene，可显式要求 REQUIRE_COMPLETE。定点量、单位、尺度和有限数量运算属于专业定义，执行归 D。 | 目标 CONFIRMED，固定供给 LOCAL_REAL_VERIFIED，规则策略 CONTRACT_PASS | decimal、v2、QuantityCalculation 外部表达和 D 状态 OPEN |
| 030 | CAP-015～020，DEC-009，产品 §6.4，架构 §6.2 五类知识 | B §1～7、05L/M，CLARIFY | B3 五类独立管理，复用公共组织、稳定局部引用和资产级约束。专业版本声明 REQUIRED、CONDITIONAL、OPTIONAL，条件未获可信判定时保持未决。U-KG 统一逻辑引用，保留专业存储。B3 不引用 E。 | CONFIRMED，局部 LOCAL_REAL_VERIFIED，条件 PENDING | F/D/E 的条件来源、历史兼容与执行 OPEN |
| 031 | CAP-021/022，DEC-010～012/033/034，产品 §7，架构 §4.4～4.5、6.3 已区分持有、引用与虚拟访问 | A §2.8、05F/I/M/N，CLARIFY | C1 管理通用数据与知识资源、来源和受控图事实。关系语义访问由 C2 经 Ontop 完成。实际供给须校验精确范围和双主体授权，保留可复核的读取证据。共同批次不保证跨系统原子性。 | CONFIRMED，本机限定 REAL_COMPONENT_VERIFIED | 共享来源、图账号级只读、G2/D3 关联 OPEN |
| 032 | CAP-013/014，DEC-014/015/019/022/027～029/031，产品 §§2～3、8～11、17，架构 §§6.4～6.7 | 05K～O 延期决定及原职责，NO_CHANGE | F 管理任务和会话，D 校验并执行结构化单能力，E 按需参与，G 负责双身份授权与审计。十角色及原职责不变。联调模板仅为候选。B2.4/B2.5 保留正式定义，流程规范、制度与文档知识联合消费本轮延期。 | 原职责 CONFIRMED，专题 DEFERRED，模板 PROPOSED，真实对端 NOT_RUN | 不替对端签认，不指定知识库存储和产品 |

未签 IF、O-B03～12、公开 v2、共享审核和来源、D/E/F/G 实现、迁移及撤权时效均不随回写升级。原技术决策编号冲突仍按原登记处理。

## 4. 集中审批与文件白名单

- O-AP1 沿用 N-01～03 已确认的本机有界交付。O-AP3 执行零删除、零移动，原始旧基线、05A～N、ONTOEXEC 旧订单、SQLite 样板及测试均保留。根 docs/07-optimization/06-execution-records 的 T04-01 与模块同名文件 SHA-256 均为 c22ae15e6990be7108d77a67eadba7b8ed99dcc8029352847029ffdaa84ad558，根副本保留在工作树，不提交。
- O-AP2 已按 §3 回写。
- O-AP4 已批准并执行前置处理，仅在模块 scripts/initialization/supply_chain/.gitattributes 新增一行 `package/** text eol=lf`。根规则仅保护旧 V1.1 TTL。当前 core.autocrlf=true，包内 22 个文件全为 LF，发布清单实际摘要为 3d49ed209c43e513714be3bc9615c130562a9b6390facaf9d68c4d5080826125，模拟 CRLF 后 manifest 摘要变为 f48ec8541232821090ad576c7a735e3b1bc53d55eb692c48730c56ed10d19cb5，会使原始字节校验失败。不得重算签发清单来消除差异。
- 同一前置处理已在 02-impact-analysis 的《MySQL 现状、数据结构与场景缺口记录》21 行、06-execution-records 的 T04-ENV-01B_MySQL-Neo4j 报告 212 行各替换服务器 UUID 为脱敏占位，在 T04-04A 离线验收报告 44 行替换用户目录为占位。仅隐去实例及身份，保留结论。validation/local_apply.py 第 27 行的个人主目录前缀改为 `Path.home()`，保留相对目录、备份摘要、目标核验与原审批限制，不执行该脚本。其余 UUID 命中为历史批次，不作凭据。没有批准不得带原个人路径和实例标识提交。
- O-AP4 已批准按本表复核后统一一次提交，说明 `交付 T04 ABC 优化、供应链初始化与本机分层验收基线`。下列路径均相对 modules/ontologymodel，按目录与所列文件逐一组合，非目录通配。另含上述 .gitattributes，按 O-AP2 加入根目录下的 `docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md`、`docs/03-architecture/03_baseline_revision_guide_v0.3.md`、`docs/00_current_project_baseline_index.md`。禁止全量暂存。若清单外有变化须先核归属。
- O-AP5 用户明确暂不推送。未设置上游，不合并主干，不部署或发布。

### 模块清单（226 项，另计前述条件文件）

- `backend/src/cognitive_platform/`（2） `a5_publish_enable.py`、`abc_provider.py`
- `backend/src/cognitive_platform/domains/a_assets/`（7） `a4_bundle.py`、`a4_consumer.py`、`a4_model.py`、`a4_service.py`、`a5_service.py`、`a5_validation.py`、`be13_professional.py`
- `backend/src/cognitive_platform/domains/b_cognition/`（7） `b2_model.py`、`b2_reviews.py`、`b2_rules.py`、`b2_service.py`、`b2_validation.py`、`b32_model.py`、`b32_service.py`
- `backend/src/cognitive_platform/domains/c_resources/`（9） `c1_graph_access.py`、`c1_service.py`、`c1_structure.py`、`c2_dependencies.py`、`c2_fact_evidence.py`、`c2_fact_ports.py`、`c2_model.py`、`c2_reviewed.py`、`c2_service.py`
- `backend/tests/contract/`（25） `test_a5_contract.py`、`test_be08_integration_contract.py`、`test_be10_c2_contract.py`、`test_d01b_publish_enable.py`、`test_int02_abc_provider.py`、`test_t04_a4_shared_read.py`、`test_t04_a5_publish_gate.py`、`test_t04_b1_local_activation.py`、`test_t04_b2_metric_source.py`、`test_t04_b2_rule_readiness.py`、`test_t04_b3_local_context.py`、`test_t04_c1_a5_structure.py`、`test_t04_c1_graph_access.py`、`test_t04_c2_fact_ports.py`、`test_t04_c2_result_evidence.py`、`test_t04_c2_verified_facts.py`、`test_t04_cr03_contract.py`、`test_t04_integrated_supply.py`、`test_t04_local_acceptance.py`、`test_t04_local_daily.py`、`test_t04_local_mapping.py`、`test_t04_local_runtime.py`、`test_t04_metadata_foundation.py`、`test_t04_metric_contract.py`、`test_t04_result_local.py`
- `backend/tests/fixtures/`（1） `abc_val.py`
- `backend/tests/unit/`（3） `test_a5_mapping.py`、`test_t04_c2_fact_evidence.py`、`test_t04_supply_facts.py`
- `docs/`（1） `00_current_project_baseline_index.md`
- `docs/07-optimization/02-impact-analysis/`（18） `MySQL 现状、数据结构与场景缺口记录.md`、`Neo4j 运行实例、BE-04 图数据与 B1 语义映射记录.md`、`T04-03_ABC详细设计与代码差异分析.md`、`T04-03_接口变更与跨模块协作台账.md`、`T04-04C-3B-R1_FactPorts接缝与本地MySQL阻塞台账.md`、`T04-04C-3B-R2_MySQL实例与目标库核验报告.md`、`T04-04C-3B-R2_Neo4j现有数据与C1-B知识权威映射盘点.md`、`T04-04C-3B-R2_架构差异与方案建议.md`、`T04-04C-3B-R2_环境阻塞与用户确认事项.md`、`T04-04C-3_真实环境与跨模块链路验证差异报告.md`、`T04-04C-3_真实组件验证结果与阻塞台账.md`、`T04-04C_A5-C1-C2真实数据访问与证据契约差异分析.md`、`T04-04C_A5-C1-C2贡献范围与事实完整性候选契约.md`、`T04-05C_B1精确包审核与A5最小Mapping审批材料.md`、`T04-ENV-01B_A05-A06-A07-B3.2真实数据覆盖矩阵.md`、`T04-ENV-01B_MySQL双库结构与七表数据一致性验证报告.md`、`T04-ENV-01B_Neo4j现有图投影内容复验与A5映射差异报告.md`、`T04-环境-Neo4j现状与BE04图数据记录_v1.3.md`
- `docs/07-optimization/05-codex-tasks/`（36） `04-04A-R1_环境恢复与离线验收续执行.md`、`T04-02_AB目标设计基线归档_v1.1.md`、`T04-03_ABC详细设计差异分析与开发任务拆分.md`、`T04-04A_供应链离线验收基准实施任务_v1.1.md`、`T04-04B_B2.2指标定义与结果获取优化实施任务.md`、`T04-04C-1_C2通用结果直读与贡献证据核验执行报告.md`、`T04-04C-2_C2多事实集合完整性与共同观察核验实施任务.md`、`T04-04C-3B-R1-ABC 内部 FactPorts 装配与本地 MySQL 开发环境就绪.md`、`T04-04C-3B-R2_MySQL环境核验与Neo4j数据盘点任务.md`、`T04-04C-3B_真实FactPorts装配与端到端验证任务_候选.md`、`T04-04C-3_真实组件与旧DF链路验证任务.md`、`T04-04C-ANALYSIS_A5-C1-C2真实数据访问与证据契约差异分析.md`、`T04-04C_A5-C1-C2受控事实访问与证据实施任务_候选.md`、`T04-04_ABC增量开发任务与场景验收清单_候选.md`、`T04-05A-ABC统一任务收口与管理库基础接入.md`、`T04-05A-R1-本机域账号、开发 G1 绑定与真实管理库接入.md`、`T04-05B-C1 原生结构供给与 A5 StructureReader 对接.md`、`T04-05C-B1 V1.2.0 专业审核与 A5 最小 Mapping 发布前验证.md`、`T04-05C-R1_A5正式发布前B1审核与A6生效门禁实施任务.md`、`T04-05C-R2-B1 精确包专业审核与 A6 本机生效.md`、`T04-05D-A5 最小 Mapping 正式登记与本机发布.md`、`T04-05E-C1 资源就绪与 C2Ontop 真实语义访问.md`、`T04-05F - C1 通用图资源访问与本机开发运行授权续期.md`、`T04-05G_B2.2正式指标来源与真实获取规划实施任务_v1.1.md`、`T04-05H_B2.3业务规则通用能力实施任务.md`、`T04-05I_B2共用专业审核与OTD真实结果直读闭环实施任务.md`、`T04-05K_A4统一上下文Reader与知识消费契约实施任务.md`、`T04-05L_B3五类专业知识与U-KG实施任务.md`、`T04-05M_ABC综合知识依赖与真实业务事实供给闭环实施任务.md`、`T04-05N_ABC整体测试与跨模块端到端联调实施任务.md`、`T04-05O_ABC优化最终收口与正式工程基线交付任务.md`、`T04_ABC_LOCAL-02_平台通用能力及知识初始化任务.md`、`T04_ABC_PRE-01专项只读核查与人工准备_Codex任务单_v1.0.md`、`T04_ABC标准初始化工程建设_Codex实施任务单_v1.0.md`、`T04_ABC标准初始化工程建设_Codex实施任务单_v1.1.md`、`T04_开发环境与测试数据持续授权规则_v1.0.md`
- `docs/07-optimization/06-execution-records/`（36） `PRE-01_只读核查与实施准入报告.md`、`T04-01_当前Worktree与本地运行环境只读盘点报告.md`、`T04-02_AB专题目标设计归档与模块基线索引更新报告.md`、`T04-02_AB目标设计基线归档报告_v1.1.md`、`T04-03_ABC详细设计与任务拆分报告.md`、`T04-04A-R1_环境恢复与离线验收报告.md`、`T04-04A_供应链离线验收基准执行报告.md`、`T04-04B_B2.2指标定义与结果获取优化执行报告.md`、`T04-04C-1_C2通用结果直读与贡献证据核验执行报告.md`、`T04-04C-2_C2多事实集合完整性与共同观察核验执行报告.md`、`T04-04C-3B-R1_AB内装配与MySQL开发环境准备执行报告.md`、`T04-04C-3B-R2_本地MySQL与Neo4j环境核验执行报告.md`、`T04-04C-3_真实组件与旧DF链路验证执行报告.md`、`T04-04C_ANALYSIS_A5-C1-C2差异分析报告.md`、`T04-05A-R1_本机域账号与开发G1真实管理库接入执行报告.md`、`T04-05A_ABC统一任务收口与管理库基础接入执行报告.md`、`T04-05B_C1原生结构供给与A5对接执行报告.md`、`T04-05C-R1_A5发布门禁完善执行报告.md`、`T04-05C-R2_B1专业审核与A6本机生效执行报告.md`、`T04-05C_B1专业审核与A5最小Mapping发布前验证执行报告.md`、`T04-05D_A5最小Mapping正式登记与本机发布执行报告.md`、`T04-05E_C1资源就绪与C2-Ontop真实语义访问执行报告.md`、`T04-05F_C1通用图资源访问与本机开发运行授权续期执行报告.md`、`T04-05G_B2.2正式指标来源与真实获取规划执行报告.md`、`T04-05H_B2.3业务规则通用能力执行报告.md`、`T04-05I_B2共用专业审核与OTD真实结果直读闭环执行报告.md`、`T04-05K_A4统一上下文Reader与知识消费契约执行报告.md`、`T04-05L_B3五类专业知识与U-KG执行报告.md`、`T04-05M_ABC综合知识依赖与真实业务事实供给闭环执行报告.md`、`T04-05N_ABC整体测试与跨模块端到端联调执行报告.md`、`T04-05N_两个代表性业务场景端到端设计与验证报告.md`、`T04-05O_ABC优化最终收口与正式工程基线交付执行报告.md`、`T04-ENV-01B_MySQL-Neo4j现有环境验证执行报告.md`、`T04_ABC_LOCAL-01_已验证证据.json`、`T04_ABC_LOCAL-01_本机初始化执行报告.md`、`T04_ABC_标准初始化工程建设执行报告_v1.1.md`
- `docs/07-optimization/`（1） `T04_ABC优化成果总览与交付导航.md`
- `docs/07-optimization/target-design/`（3） `A模块讨论收敛与T04交接文档_v1.0.md`、`B模块整体需求收口与认知网络设计_v1.0.md`、`target-design-index.md`
- `scripts/initialization/supply_chain/`（26） `CHANGELOG.md`、`CURRENT_STATE.md`、`README.md`、`T04_ABC基础数据与B知识资产初始化需求及详细设计_v1.0.md`、`initialize.py`、`local_02_acceptance.py`、`local_02_accounts.py`、`local_02_activation.py`、`local_02_collections.py`、`local_02_context.py`、`local_02_daily.py`、`local_02_dev.py`、`local_02_evidence.py`、`local_02_foundation.py`、`local_02_graph.py`、`local_02_knowledge.py`、`local_02_mapping.py`、`local_02_metrics.py`、`local_02_ontop.py`、`local_02_recovery.py`、`local_02_result.py`、`local_02_runtime.py`、`local_02_specialties.py`、`local_02_stock.py`、`local_02_supply.py`、`manifest.json`
- `scripts/initialization/supply_chain/business_data/`（3） `schema.py`、`seed.py`、`sql.py`
- `scripts/initialization/supply_chain/graph_data/`（1） `projection.py`
- `scripts/initialization/supply_chain/knowledge/`（2） `payloads.py`、`seeds.json`
- `scripts/initialization/supply_chain/mappings/`（1） `catalog.py`
- `scripts/initialization/supply_chain/metadata/`（4） `PLAN.md`、`calls.py`、`local.env.example`、`migrations.py`
- `scripts/initialization/supply_chain/ontology/`（2） `REVIEW.md`、`v1_2.py`
- `scripts/initialization/supply_chain/package/business_data/`（6） `00-create-empty-schemas.sql`、`01-source-schema.sql`、`02-source-seed.sql`、`03-facts-schema.sql`、`04-facts-seed.sql`、`coverage.json`
- `scripts/initialization/supply_chain/package/graph_data/`（2） `neo4j-parameters.json`、`projection.json`
- `scripts/initialization/supply_chain/package/knowledge/`（2） `order.json`、`seeds.json`
- `scripts/initialization/supply_chain/package/`（1） `manifest.json`
- `scripts/initialization/supply_chain/package/mappings/`（1） `catalog.json`
- `scripts/initialization/supply_chain/package/metadata/`（6） `01-create-target.sql`、`02-reused-migrations.sql`、`assets.json`、`plan.json`、`resources.json`、`services.json`
- `scripts/initialization/supply_chain/package/ontology/`（2） `B1_supply_chain_ontology_v1.2.0.ttl`、`validation.json`
- `scripts/initialization/supply_chain/package/scenarios/`（2） `independent-oracle.json`、`scenarios.json`
- `scripts/initialization/supply_chain/scenarios/`（2） `oracle.json`、`scenarios.json`
- `scripts/initialization/supply_chain/validation/`（13） `LOCAL-01_APPROVAL.md`、`LOCAL-01_CLEANUP_CANDIDATES.md`、`LOCAL-01_SCHEMA_DELTA.md`、`LOCAL-01_SCOPE.json`、`LOCAL-01_mysql_preflight.sql`、`LOCAL-01_neo4j_preflight.cypher`、`LOCAL_HANDOFF.md`、`checks.py`、`local_apply.py`、`local_preflight_dialog.py`、`local_verify.py`、`scenarios.py`、`test_initialization.py`
- `scripts/seeds/data/`（1） `t04_supply_scenarios_v1.json`

## 5. 工程审计与退出

- 工作树 C:/enterprise-cognitive-platform，模块 modules/ontologymodel，分支 codex/t04-abc，起始 864aaa7da24b1bcc665bca649336354cd75dcd06，共用目录 C:/team-project/.git。origin 指向 Jacksonhuf/enterprise_ai，my-ontology 指向 rasuhj/enterprise-cognitive-platform。只核本地配置，不推断远端当前状态。
- 开工 26 M、198 未跟踪，跟踪差异 +1779/−178，暂存区空。补存遗漏的 05F 下载任务原件，SHA-256 95b8746831a5f388acfd0a238ab8a861b24b6117ebe3e40df43e1069fa0410a4。另新增导航、报告及 LF 规则。根三份修改前均为干净状态。暂存前 29 M、202 未跟踪。白名单 230 项，根正式文件 3，模块 backend 54、scripts 78、docs 95。按仓库根相对路径升序、UTF-8、每项 NUL 结尾的清单摘要 752b5803eb97015bacd76501de09c1a2b6ae80dd2c1812eb93b50535b8d36e8c。包含代码、契约回归、归档依据及数据工件，不含其他团队实现、私有运行目录或重复副本。
- 对跟踪和未跟踪文件联合枚举，核 90 个 Python AST、21 个 JSON、数据清单与目标设计原件摘要。敏感模式覆盖密钥、凭据、连接串、令牌、个人路径、SID 与 UUID。脱敏后剩余命中为类型标注、组件版本与历史图批次。未发现真实凭据。模块 .env、.venv 已忽略，目录外任意 DPAPI 不依赖忽略规则，按白名单拒绝。未清理、导出或迁移私有证明。Git 的自动换行提示仍适用于包外文件。核归档目标原件摘要时应使用 Git blob 字节，避免不同平台的工作区换行差异。
- Markdown 检查覆盖 107 份，核对 1029 个仓库相对链接、Git 路径大小写、中文空格解码与 182 个锚点或行段。当前入口无失效目标。历史 T04-01 的 10 处和 PRE-01 的 1 处原位保留，导航末尾给出 10 处现行替代位置，T04-00B 属仓外旧记录。6 个外部 URL 未做网络可用性检查。行号范围有效不等于当前代码语义未变。
- 暂存审查已逐项比对白名单、Git 索引内容与敏感模式、正式矩阵及差异。230 项完全匹配，22 个包文件工作区、索引及 git cat-file --filters 检出字节一致。全量 git diff --cached --check 退出 2，仅以下六份原件共 14 处空白提示，排除这六份的其余 224 项同一检查退出 0。原始 A/B 专题、T04-01、04C-2 保留行末空格，已签 schema SQL 两文件保留末尾空行。不能靠格式化改变原件或签发摘要。任何新增实质差异先停。
- 清单 §6 继续维护未验项、七项持续事项、O-B03～12 与 T04-G-01～04。团队共享前须另验迁移恢复、跨域撤权、共享审核与来源、图账号与网络隔离、真实授权与审计。跨模块签认和执行证据由原 IF 台账承接。B2.4/B2.5 与文档联合消费整体延期，未新开开发任务。
