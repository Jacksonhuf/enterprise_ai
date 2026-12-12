# T04-05E｜C1 资源就绪与 C2/Ontop 真实语义访问（AP-04）

- 版本：v1.0；阶段：IMPLEMENTATION / LOCAL_REAL_VERIFICATION（经用户在 Codex 提示词明确授权后执行）
- Codex 窗口 2；工作树 `C:\enterprise-cognitive-platform`；分支 `codex/t04-abc`（现场复核）。以下代码和文档路径相对 `modules/ontologymodel/`。
- 任务目录 `docs/07-optimization/05-codex-tasks/`；执行报告 `docs/07-optimization/06-execution-records/T04-05E_C1资源就绪与C2-Ontop真实语义访问执行报告.md`。

## 1. 目标与范围

承接 05D 已通过的 AP-03，完成第一条本机真实关系型语义查询链路：C1 获权资源与 readiness → A5 正式派生输入/B1/A6 → C2 配置准备 → 真实 Ontop 部署验证 → C2 ACTIVE → C2 受控语义 LIST/COUNT → 既有平台 MySQL 事实库。

C1 是统一持有/引用型数据和知识资源管理权威，不仅是图访问；C1 管来源、位置、资源身份/修订、结构、凭据引用、可用性，以及图/文档专业访问。C2 消费 C1 权威信息及 A5 Mapping，执行关系型语义访问，不需要 C1 转发实际查询。A4 发现与供给获权资产引用，F 组织选择，D 解析执行。本轮只完成 C1 关系资源运行就绪和 C2 关系型最小运行闭环；不新增图/文档实现，不将这条班次链路算作整个 C1/C2 或平台 E2E 完成。

不重复 LOCAL-01、B1 审核/A6 生效、AP-03 Mapping 发布、原生结构开发。新 SC-01–08 是当前业务场景基准，班次为技术切片；保留通用契约回归，不维护两套业务场景。通用实现不得依赖供应链 ID、列、固定数量或初始化包。

## 2. 基线及开工核验

读取根/模块 AGENTS、Index、正式能力目录 CAP-021/022、A/B 目标设计、初始化总体设计、原 T04-04 统一清单、IF 台账、LOCAL_HANDOFF、README/CURRENT_STATE、05B、05C 审批材料、05C-R1/R2、05D 执行报告及相关 C2 既有实现/测试。优先复用当前代码与真实服务；不得按历史摘要猜接口。

记录 Git HEAD、common dir、完整 status/diff；保护既有修改，禁止提交、推送、reset、clean、覆盖已有成果。历史 HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`，仅作对照。

| 对象 | 05D 已验证输入（开工重新获权读回） |
| --- | --- |
| B1/A1 | `supply-chain/supply-chain@1.2.0` / `ce642777c51940fba9c8327f066ab6e2` |
| 精确包/成员 SHA-256 | `00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b` / `b6eb64dd188ea771f868e604fd70d7a6a18847cceb4ed9b4fd442451a4355952` |
| B1/A6 | 审核修订 1 APPROVED；A6 修订 1 EFFECTIVE；技术字段 CANDIDATE 不是失效。R2 审核证明 `local.r2.06320b808ee943969cab550989f6ce01` |
| A5 | `t04-work-center-shift-name` 修订 1、发布代 1、PUBLISHED；`a5.release.t04-work-center-shift-name.1` |
| 候选摘要 | `97a81510f84b387899e392d1140b0a34de65ad7318e697ada5eb2a2370b0d931` |
| C1 | `t04-facts-mysql@1` / `t04-facts-work-center-shifts@1`，HELD，`cognitive_platform_data.work_center_shifts`；原始库引用仅作血缘 |
| C1 原生/ A5 绑定摘要 | `7c0b5f47a0497b3981b9d73d530b65e6c2c6437236ab7c12358df23f7a6df60b` / `37ecf0428a9f03eba3b645d236467b6f137db081614bb07c304ad4e3e31dde1f` |
| 实例和属性 | `urn:enterprise-cognitive-platform:supply-chain#ShiftDef`；键 `shift_id`；`https://example.invalid/t04/supply-chain/ShiftDef/{shift_id}`；`urn:enterprise-cognitive-platform:supply-chain#shift_name`，string/IDENTITY |

复用现有 `local_02_activation verify`、`local_02_mapping verify`、05B structure 的只读核验入口，具体参数以实际 CLI 为准。两套本机批准证明均须有效；不得用旧发布记录代替当前有效性。A5 代/精确依赖或数据结构变化时停止目标写入并报告，不擅自重发 Mapping。

## 3. 持续注意事项（必须写回既有权威文档）

本任务将下列事项作为持续约束，而非本轮额外大规模重构任务。开工核对、结束更新既有初始化 `README.md`（运维/恢复步骤）、`CURRENT_STATE.md`（当前限制）和 `docs/07-optimization/05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md`（待办及关闭条件），均沿用初始化工程或模块原路径。必要时在模块 Index 增加指向已有记录的链接，不另建平行长期台账；若已记录则补充而非重复登记。

### T04-RISK-01｜本机受保护证明与凭据的持久性

- 状态：OPEN（本机可用，长期恢复及迁移未验证）。R2、AP-03 证明和分域凭据位于 Windows DPAPI CurrentUser 保护的 Git 忽略受限目录（R2 报告为 `.venv/t04-05a-r1/`；以现场配置为准）。R2 审核证明期限为 2027-12-12 14:18:35、AP-03 专业批准期限为 2027-12-12 14:42:10（北京时间，均可提前撤销）；短期写入窗口已结束，不能视为持续写权限。
- 立即约束：重建/删除 `.venv`、换 Windows 用户或机器、清理目录前，先核实两套证明、域凭据、撤销标记及目录 ACL，保全原用户可用的加密工件；不要拷贝明文或输出密钥，不进入 Git。确认现行只读复验仍可运行。DPAPI 密文不能假定跨账户/跨机器可解密；恢复失败应重新获批绑定，不伪造或延长旧证据。
- 后续解决：在环境稳定后、最迟重建开发环境或团队联调前，评估把长期本机秘密/批准证据迁至独立于 `.venv` 的受保护本地目录或合适的凭据存储，保证现有引用、期限、撤销状态和 ACL；有迁移/恢复验证和回退方案才切换。本轮不擅自迁移或删除原证明。团队环境另接认可的历史授权源。

### T04-RISK-02｜跨域最终核验到提交的并发窗口

- 状态：OPEN（共享并发场景待设计）。A5 等 owning CAS 仅约束自身状态；A1/B1/A6/C1/G 最后一次核验与 A5 提交间仍可能发生上游变化。C2 自身的最后复核/提交边界亦需按现行实现检查，不能宣称跨域原子性。参考 05C-R1 §4、05C-R2 §4、05D §6。
- 当前措施：本机开发执行前确认无其他写者，复用受保护文件锁、相关 DB 会话核验、精确 CAS 与前后依赖/授权检查；失败关闭，不确定提交先读回，异常退出先核查临时 grants 再续执行。不得宣称本机串行措施解决共享并发。C2 保留独立运行门禁，不用 last-good 绕过撤销。
- 后续解决：团队共享写入/正式发布前作为必审项，按业务要求明确允许的一致性语义、撤权时效、跨域提交/失效协调；比较版本栅栏、撤销栅栏等方案和锁顺序、恢复、可观测性，针对竞争窗口实测，需用户/相关所有者批准再实施。本轮不建设分布式事务协调器。

## 4. C1 资源可用性/readiness（通用能力优先）

核查 `PublicDependencies`、`UpstreamReadiness.resource`、C1 owning service、05B `C1StructureReader` 与实际 readiness 契约；确定现有可信端口可否复用，不能只凭 HELD、TCP 通、登记成功或结构摘要就返回 READY。

从实际登记的精确来源/资源、类型、物理位置、凭据引用、当前状态/修订出发，经 C1 owning 接口复核双身份授权、来源关联、独立只读连接、原生结构与实际可达性/可读性，按既有契约提供有约束的可用性证据、观测时间、有效性/失效条件及真实引用。不得把凭据明文返回；不得让 C2 跨域读取 C1 私表。用同一通用接口证明其他资源/不同键可适配（隔离测试即可），不要写成班次专用逻辑。资源就绪不同于 A5 已发布、Ontop ACTIVE、数据范围批准及多事实共同观察。

若需实现缺口，允许 C1 owning readiness 专业端口及最小本机装配增量。优先保留已有公开签名及旧消费者兼容；出现正式契约/权限语义改变、需新增持久模型/迁移等重大设计，记录代码证据及最小方案，待 ChatGPT/用户确认。独立完成其他可执行部分。

## 5. C2 真实持久装配及本机授权

复用现有 `C2Service`、`PublicDependencies`、`c2_mysql.py`、`c2_ontop.py`、OBDA 生成器和已批准本机 G1 双身份模式。核对 C2 owning Repository 需要的真实表、列、运行槽事务、CAS、审计操作；在已确认的 `cognitive_platform_metadata` 现有 schema 上复用/创建专用本机回环 C2 账号，先查重和最小授权；本轮获批必要运行写入（准备/验证/激活/状态/审计以及查询可能产生的运行槽更新）。事实库继续使用 `t04r1_facts_ro` 等实证合格的独立 SELECT 身份，禁止管理员/元数据账号访问业务事实。按阶段回收临时权限；需要保留的日常最小运行权限必须按实际使用说明并验证，不能回收后仍宣称查询可复用。既有域账号与权限不扩大，密码只通过现行本机安全入口配置。

本机受信装配显式启用、默认关闭、绑定回环目标和真实 Windows 开发 USER/Application。按现有 G1 精确动作及范围授予 C2 专业操作和上游读取，区分配置管理、实际数据查询、结果范围及审计授权。禁止请求自带 ALLOW 或 scope proof 即获权。确认、部署绑定、数据范围证明、审计回执必须从已有受信权威或实际本机开发专用适配获得，明确证据作用域；真实持久的本机审计证据只计 LOCAL_DEV，不冒充团队 G2/D3 或新 FactPorts 原子整包回执。缺少必要证据端口时先补可获准的本机最小真实装配（不是 Mock 或恒真返回），涉及全平台契约/新存储权威则另审，失败关闭。

## 6. Ontop 真实部署与激活

复核 `C:\ontop` 已有安装、Java/JDBC 兼容、实际版本、监听/端点归属、配置加载方式。优先使用现有安装及现行部署接缝，可按本机持续授权安全修复开发依赖、配置和启动所需独立的回环 Ontop 实例；不得替换共享服务、修改系统权限或盲重启其他进程。记录真实命令、工件/连接引用摘要、监听、健康、装载及运行实例，不输出秘密。配置/属性文件若含密码，仅放 ACL 保护、Git 忽略的本机目录，确保执行权限、日志脱敏和退出处理。

按当前真实契约顺序实施：
1. 读现有 C2 runtime slot、配置历史与当前指针；`RuntimeKey` 以 B1 A1 资产和 Mapping ID 为准，不能用 B2 指标 ID。无证据不得假定指针为空；冲突停止，不覆盖。
2. 通过 `prepare_runtime_config`/`export_candidate` 或当前等价正式服务从 A5 发布快照、精确 B1/A6、C1 readiness 派生 TTL/OBDA。由 C2 生成，禁止人工维护第二套 Mapping 或直接编写固定 SPARQL/OBDA 冒充派生。
3. 在独立本机部署真实候选，核对实际 Ontop 加载的工件、连接及实例；通过真实组件验证进入 VALIDATED。需要的具体部署启动方式以源码/实际安装为准；不能以 HTTP 200 或健康检查代替装载和语义验证。
4. 核验可信确认、实际 expected-current、精确配置、真实范围与持久审计回执；在上游复核仍有效时执行 C2 激活，读回 ACTIVE 指针、运行配置及部署绑定。审批使用本机安全交互；AP-04 本轮授权仅限此单 Mapping 和本机运行，非共享/团队上线。
5. 失败时按现有 owning 服务/部署机制保留仍有效的 last-good 或关闭不可用入口；本机尚无已知旧配置，不能假设可回切。停止本轮新建实例前确认影响，记录如何恢复。未知提交先读回，禁止盲重试；不撤销原 B1/A5 资产来制造失败。

## 7. 实际语义查询与验收

必须走真实 C2 受控入口（现行 LIST/COUNT 等已支持能力）→ 实际 Ontop → 实际事实库；禁止用直接 SQL 或 Ontop 独立 SPARQL 替代 C2 验收。独立 SQL 仅作预期对照。

- 完整授权范围：`SHIFT-WC-N1`、`SHIFT-WC-N2`、`SHIFT-WC-N3`、`SHIFT-WC-S1`、`SHIFT-WC-S2`，5 个键，05D 按 `shift_id` 排序的键/名称规范 JSON（UTF-8，末尾换行）SHA-256 `a1e881baaecc31cd87bb85f7059c34f4aa826aa7d402e4e19932672e025c9776`。开工用现有事实只读身份独立复核；若事实变化，说明原因，不改数据或断言凑数。对实际返回的实例 IRI、类型/名称逐项比较，确认 LIST 完整范围为 5、COUNT 为 5（以支持的 COUNT 语义正确构造），并证明实际所用配置、发布代、资源版本和双主体。
- 范围负例：可信策略签发受限子集（例如从获准五键选择实际两个），独立确认预期；LIST/COUNT 仅返回授权子集。明确请求越权对象、用户或应用任一缺权、错配置/版本、过期/撤销等按现行契约拒绝；禁止仅取全量数据后在客户端过滤，核验受控范围下推。真实本机负例与隔离故障模拟分列，不能为了测试而修改正式审核、C1/A5 或破坏既有运行数据。
- 确认重新启动验证进程后真实 C2 配置指针、部署身份及语义查询仍可复验；如确需重启本轮专用 Ontop，使用已验证不可变工件恢复并重新核验实际绑定，不能宣称未做过的服务重启通过。
- 证据包含实际调用号、查询类型、配置引用/摘要、Mapping 代、资源修订、实际授权范围、结果摘要、读回审计、异常/拒绝及回退验证。区分普通受控 LIST/COUNT、经审核结果直读、多事实集合完整性/共同观察三类能力；本轮只完成第一类，不能把 5 键对账宣称为真实 `reviewed_results`、`FactPorts`、多集合来源证明或跨团队 E2E。

## 8. 变更边界与回归

优先使用本机独立运行器（例如新增 `scripts/initialization/supply_chain/local_02_runtime.py`，名称以实际工程惯例为准）、现有 C1/C2/A5/A6/B1 owning services。允许最小增量范围：`backend/src/cognitive_platform/domains/c_resources/` 内实际所需 C1 readiness/C2 依赖、运行或 Ontop 适配文件；`abc_provider.py`/相关 ABC 本机 composition 的显式可选装配；相应测试（如 `test_t04_local_runtime.py`、C1 readiness 及 C2 通用契约）；初始化本机 runner 及已有文档。列出确切修改文件与原因。禁止重构无关域、引入通用自由 SQL/SPARQL 入口、硬编码场景、改变正式公共契约、直接跨域读写 Repository/ORM/表。未获批准的 migration、新正式审计权威、共享宿主和 D/E/F/G 修改不得实施。

现有 517 项是 05D 定向基线，不与本轮简单相加；重跑受影响的既有 A1/A4/A5/B1/A6/C1/C2、组合发布、运行槽/授权、Ontop 及旧接口回归，补 C1 readiness、真实绑定、精确依赖、失败不激活、合法激活/重试、LIST/COUNT 受限范围、撤销、漂移、不可用等测试。使用至少一种不同逻辑 ID/资源结构的隔离用例证明通用性。测试替身不能冒充真实端到端。不得重跑基础初始化、旧真实 seed、批量发布剩余 Mapping 或 41 项知识；不改 `manufacturing-neo4j` 或 `romantic_dijkstra`，不触及历史库及 ONTOEXEC 样板。按需检查历史兼容，不另立全面历史台账。

## 9. 报告与完成门槛

提交本任务顶部指定 Markdown 执行报告（保留未提交状态）；更新现有统一任务清单、模块 Index、初始化 README/CURRENT_STATE（必要时 CHANGELOG），落实第 3 节两个 OPEN 事项及后续关闭门槛。不要创建平行设计总文档。

报告包括实际 Git 状态、实现/复用文件及证据、C1 readiness、账号/grants、真实 C2 配置历史及指针、Ontop 实际版本/运行及工件绑定、实际审批/授权及审计引用（脱敏）、独立 SQL 与语义 LIST/COUNT 对账、真实正负例、重启复验、回退及测试统计/退出码。若遇阻塞，列明具体缺失的字段/权限/配置/权威接口、证据、责任与最小下一步；需要用户确认时只问必要信息，不猜测。

分别标记 `INTERNAL_IMPLEMENTED`、`LOCAL_DEV_AUTH_VERIFIED`、`REAL_COMPONENT_VERIFIED`、`LOCAL_REAL_VERIFIED`、`BLOCKED_*`/`NOT_RUN`。只有真库 C1 readiness、实际 C2 持久装配、真实 Ontop VALIDATED/ACTIVE、五键语义对账、范围正负例及新进程读回均通过，才能宣称 AP-04 本机真实链路完成。新 FactPorts、C1 通用图/文档、B2/B3/A4 剩余优化、41 项初始化、团队 G 与 F/D/E/前端 E2E 仍分别待办。下一步由 ChatGPT 结合报告判断，不自动继续派发后续任务。
