# T04-05D：A5 最小 Mapping 正式登记与本机发布（AP-03）

- 版本：v1.0
- 执行模式：IMPLEMENTATION / LOCAL_REAL_VERIFICATION；以用户明确批准 AP-03 为执行授权。
- Codex 窗口：窗口2；工作树：`C:\enterprise-cognitive-platform`；模块：`modules/ontologymodel`。
- 预期分支 `codex/t04-abc`，历史 HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`，以开工实际核验为准。
- 本任务只处理一个关系型 Mapping 的真实持久化、正式发布和依赖读回，不包含 AP-04，不另附 Codex 提示词。

## 1. 目标及依据

承接原 T04-04C/04I、LOCAL-02 L02-02/P2-01 及 05B、05C、05C-R1、05C-R2。A5 是 Mapping 唯一业务权威；C1 提供获权原生结构；B1/A1/A6 提供精确模型、专业绑定、审核及有效版本；C2 后续依据正式 A5 发布派生运行配置。本轮先完成 A5 独立发布，不能通过组合发布顺带激活 C2。

必须核对当前仓库 AGENTS、模块 Index、A/B 目标设计、现有 T04-04 统一清单、05C 审批材料、05C-R1/R2 执行报告、初始化 CURRENT_STATE 和 README。以最新记录优先，CURRENT_STATE 的历史条目不视作当前状态。禁止重跑 LOCAL-01、重复审核 B1、重复激活 A6、批量装载 41 项知识资产、改 TTL 或重建数据。SC-01–08 是当前业务验收基准，不维护第二套旧场景；保留有效通用、权限、版本与错误契约回归。

R2 已确认 AP-01/02 为 `LOCAL_REAL_VERIFIED`：B1 审核修订 1 `APPROVED`；A6 生效修订 1 `EFFECTIVE`；重启读回及 A4 STANDARD 成功；临时 INSERT 已回收；487 项隔离回归通过。B1 technical_status 仍为 CANDIDATE 是现有契约，不更改。A5 owning 持久连接和正式指针目前未核验；不能假设为空或首代为 0。

## 2. 本轮拟批准的精确业务范围

执行前以当前服务读回和现有审批材料重新核验以下参数，任何关键内容变化均停止相应写入，提交差异和待确认事项，不自行替换。

| 对象 | 预期值 |
|---|---|
| B1 | `supply-chain/supply-chain@1.2.0` |
| A1 绑定 | `ce642777c51940fba9c8327f066ab6e2` |
| B1 包 SHA-256 | `00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b` |
| TTL 成员 SHA-256 | `b6eb64dd188ea771f868e604fd70d7a6a18847cceb4ed9b4fd442451a4355952` |
| 审核、A6 | 审核修订 1 APPROVED；生命周期修订 1 EFFECTIVE；重新核验实际状态 |
| 审核证明 | `local.r2.06320b808ee943969cab550989f6ce01`（须经真实 verifier 当前验证，不凭字符串认可） |
| C1 来源及资源 | `t04-facts-mysql@1` / `t04-facts-work-center-shifts@1`，HELD |
| 物理对象 | `cognitive_platform_data.work_center_shifts` |
| C1 原生指纹 | `7c0b5f47a0497b3981b9d73d530b65e6c2c6437236ab7c12358df23f7a6df60b` |
| A5 绑定摘要 | `37ecf0428a9f03eba3b645d236467b6f137db081614bb07c304ad4e3e31dde1f` |
| 候选标识 | `t04-work-center-shift-name`（PROPOSED，实际 ID 由获权目录、正式服务确定） |
| 候选名称 | `T04 ShiftDef name preflight`（以 05C 精确候选为准） |
| 候选规范 SHA-256 | `97a81510f84b387899e392d1140b0a34de65ad7318e697ada5eb2a2370b0d931`（按现有 Candidate 规范算法复算） |
| CLASS | `shift`：`urn:enterprise-cognitive-platform:supply-chain#ShiftDef`，键 `shift_id` |
| 实例 IRI 模板 | `https://example.invalid/t04/supply-chain/ShiftDef/{shift_id}`，仅本机开发，采用该模板须有用户 AP-03 批准，不作为正式平台命名空间决策 |
| DATA_PROPERTY | `shift-name`：subject `shift`，`urn:enterprise-cognitive-platform:supply-chain#shift_name`，列 `shift_name`，string / IDENTITY |

保持 05C Candidate 的其余实际默认值；kind RELATIONAL、单来源、两项映射。不扩大到 wc_id、班次起止时间、JSON、其他表或图。原始 ERP 资源只作为既有血缘，不作为此 Mapping 的查询源。独立对账预期为 5 个唯一键，按 shift_id 排序的键与名称规范 JSON SHA-256 `a1e881baaecc31cd87bb85f7059c34f4aa826aa7d402e4e19932672e025c9776`。若事实内容发生变化，记录独立观测和影响；不得改数据以符合历史预期。此处只核验原始事实，不宣称 Ontop 语义读取已通过。

## 3. 执行步骤

### A. 开工及前置状态（先只读）

1. 核验工作树、HEAD、common dir、完整 Git status 和现有修改。保留用户及所有前序未提交成果，不执行 commit/push/reset/clean/stash/rebase。
2. 复用现有 `.venv`、R1 域账号及安全装配。按 R2 报告命令调用 `local_02_activation verify --confirm-local-development`；必要时按实际 README 调用 `local_02_dev verify` 和 `structure`。不调用 activation apply。
3. 确认本机管理库、实例 UUID、连接身份和角色，读取 A1/A6/B1/C1 精确状态、完整审核及生命周期记录，复验真实 `LocalReviewer` / `ReviewerAuthorizationVerifier`、`EffectiveVersions.resolve`。R2 历史证明不能延长或复制到其他账户，确认未撤销、未过期，读取所需权限齐备。保全 `.venv/t04-05a-r1/` 内原 DPAPI CurrentUser 受保护文件，不覆盖、迁移至其他用户或输出秘密。证明缺失则明确阻塞并给恢复方案，不自动重做审核。
4. 通过 C1 owning service 和真实只读连接重新确认目标资源及来源修订、物理结构、原生指纹、A5 绑定摘要，使用 A5 validate 复验精确候选和独立事实预期。
5. 当前若出现 R2 与 05C 候选不一致、授权失效、其他写者、正式状态变化等，停止有关写入。无关且独立的核验继续完成。

### B. A5 真实管理库接入及权限

1. 复用 A5 现有 owning Repository / `AbcConnections.a5` 或实际同等官方装配；通过代码和现有 17 个迁移核对真实 SQL 权限需求。不能因没有本地连接而新建元数据中心、重放迁移或直接写私表。
2. 经用户 AP-03 本机授权，优先复用适合的 A5 域账号；确实缺失，按前序 R1 规则用已获权本机管理员准备最小权限回环 A5 专用账号及安全连接。校验实例、库名、账号、有效 grants/roles、与其他域及事实账号隔离。秘密存放于项目既有受保护方式，Git 忽略且受 ACL 限定，不输出口令或管理员连接秘密。复用六个已验证账号，不重新配置无关域。
3. 常态权限先限定 A5 目录及 owning 仓储必要 SELECT。参照实际 `a5_mysql.py` 核对 `a5_mapping`、`a5_mapping_revision`、`a5_mapping_formal`；候选登记临时增加实际必需 INSERT/列级 UPDATE，正式指针发布临时增加实际必需 INSERT/CAS UPDATE。直接发布不主动授予组合操作表 `a5_publish_operation` 的写权限；若现有实现确实需要额外权利，先说明原因及范围，不能泛化授权。禁止全库写、DDL、DELETE、管理员身份执行业务。若真实 A5 repo 的行锁需要特定权限，按实际代码最小满足并验证，不绕过锁。
4. 同 R2 一样分别记录写入前、授予后、回收后的完整有效授权比较结果（报告脱敏），失败时也回收临时授权，异常退出给出先复核状态/权限的恢复说明。保留后续可复用 A5 安全读取配置。若管理员连接或合法安全凭据确需用户输入，提供本机安全操作步骤，不要求在聊天中提供密码。
5. 本机显式受信装配使用真实 A1/A6/B1/C1/A5 专业服务及 R2 已获证 verifier；默认共享宿主、G/D/E/F、生产策略不改。授权双方（USER 和 Application/Agent）所需 `a5.read/validate` 与各依赖读取权限，具体以现有接口为准；登记和发布的临时业务授权分开，限定 Mapping、候选修订、资源、精确包和批准范围。不得用全量 allow 或客户端自报身份。采用本机串行、已有文件锁/无其他写者确认及 CAS，明确跨域最后复核到提交的已知窗口，不本轮另建分布式事务机制。

### C. 真实查重、登记与独立批准

1. 通过 A5 owning service 目录读口查实际候选/正式快照、ID、修订、当前发布代及对应资源。不能推断空库、未发布、generation=0；实际无指针也应有读证。若当前 ID 或语义用途存在不同内容或旧正式快照，停止自动覆盖或替换，给出差异、影响与最小处理方案。若同精确候选存在则复用；若已经正式发布完全相同的有效快照，则只读验收、不重复增加发布代。
2. 候选确实缺失时，在用户 AP-03 登记授权下走 `A5Service.create/revise` 实际适用入口并保存精确内容，读取持久化 ID、修订和摘要、绑定结构及实际发布前状态。仅批准新建/复用此候选；不得为省事改写其他历史 Mapping。登记后再验证其正式指针未被提前修改。
3. 专业批准与 `a5.publish` 权限分离。用户可担任本机开发 Mapping 批准人，但需以本机已确认真实身份、受信应用和独立批准证据落实。复用 R2 的本机交互确认、安全记录机制或已有符合契约的批准入口，确认实际 ID、修订、精确候选摘要、B1/A6、C1、预期发布代及本机实例；清楚区分候选登记授权、专业批准、发布授权。R2 的 B1 审核不是 Mapping 批准；A5 的 `approval_ref` 是正式发布代关联引用，不能冒充独立审核。若正式 A5 专业审批权威当前不支持，允许使用已明确批准的**仅本机开发**外部受保护批准证据，通过现有发布门禁执行，不新设全平台审核类型/正式契约，不宣称团队级审核已完成；若目标设计或实际接口无法安全支持这种方式，则保留候选并报告真实缺口，不伪造审批。
4. 使用本机交互确认让用户核实实际候选、发布代及操作范围（优先复用现有对话框/受信操作，不要求再次讨论语义）。完成批准后才开放精确发布权限和临时数据库写权限，时限及撤回遵循 R2 已有原则。不同 Mapping、版本、摘要、范围不得共用批准。

### D. A5 真库正式发布及重启复验

1. 通过 A5 自身 `publish`，按实际候选修订和当前代 CAS 执行；使用 05C-R1 共用的 B1 审核、A6 精确有效版本、候选、C1 结构与双身份门禁。不得绕过 owning service，不使用组合 publish-and-enable 入口执行本轮实际发布。
2. 写入前、写入后分别通过 owning service 读取正式快照、实际代、候选摘要、结构绑定、B1 版本及发布引用。无变化的合法复用不再次发布；错误或提交结果不确定先查询正式状态，不盲目重试。失败不自动 revoke 或重发旧版本，保留现有状态并按实际证据提出恢复方案。没有已核验的旧有效版本/旧正式指针不得假定可回退。
3. 回收临时权限后关闭执行进程，使用独立新进程、真实 A5 持久读取装配和 R2 审核 verifier 再次读回。复验 `get_effective_revision`、`derivation_input` 或当前代码实际提供的专业读取入口所需正式 Mapping 内容及引用一致性；如入口另需权限/依赖则按现有公开契约核实。这里仅为下游准备，不调用任何 C2 prepare/export/validate/activate，也不启动 Ontop。确认 B1 审核/A6 事件未新增、C1 资源不变。结果标记为本机正式发布真实验证，不等于 C2 READY/ACTIVE 或团队正式发布。
4. 对当前证据无法直接核验的环节标明 NOT_RUN/BLOCKED，不以 Mock 替代实际服务或持久读取。

## 4. 实施范围、测试与通用性

优先复用现有 A5 Repository、`A5Service`、`build_abc_providers`、`EffectiveVersions`、`local_02_dev` 和 `local_02_activation`。新增独立本机发布 runner（建议 `scripts/initialization/supply_chain/local_02_mapping.py`，以实际目录及最小实现为准）及相应契约测试；默认只读 preflight/verify，显式 apply 才允许按本任务授权写入。可做必要本机装配复用的窄范围修改，保护 R2 安全证明及原有入口。A5 通用生产源码原则上不新增功能；若发现阻塞性缺陷，先给出证据、目标设计、最小修复及影响，未经批准不扩展正式契约/Schema/审核权威。生产代码不能出现班次专用分支、固定业务 ID、演示 IRI、固定密码或本机批准文件路径。

必须测试：
- 真库只读/持久化正例、精确候选查重、发布代和新进程读回；真实验证发布门禁在本机装配中可用。
- 在业务写权限未开放或已回收情况下，用缺任一主体授权的真实开发入口验证拒绝，观察正式指针和发布代不变。不得在真库人为篡改 B1、A6、C1、审核或其他资产做破坏性负例。
- 隔离环境验证缺审核、A6 失效、错摘要/修订/资源、结构变化、授权过期/撤回、CAS 冲突、历史重试、异常后的权限回收。保持 05C-R1 的直接/组合门禁和 C2 独立检查，保持候选验证可在 B1 未生效时使用。通过不同语义对象/资源/复合键的现有通用测试证明非班次专用。
- 运行 R2 的 24 文件相关回归及新增测试；按实际文件定位，命令、收集/通过/失败/跳过与退出码记录，不以 487 历史数冒充本轮。环境问题按持续授权安全修复本地依赖，不降低断言或改旧契约来通过。

## 5. 范围禁止及完成边界

不执行 AP-04；不派生、加载、验证或激活 Ontop/C2 配置，不调整运行指针；不批量登记其他 Mapping、图资源或 B2/B3 知识；不修改 TTL、基础事实、Neo4j、团队 G、D/E/F、公共契约及共享部署。保留当前 `manufacturing-neo4j` 和 `romantic_dijkstra`，不进行图或历史库清理。本轮不建立新的长期兼容/历史台账；仅实际跨模块影响才更新已有 IF 台账。未获授权的共享权限、删除、迁移或正式基线修改不得实施。不得提交或推送。

AP-03 完成标准：现有 B1/A6 有效及审核证据仍可核验；A5 最小连接可复用；精确候选经实际批准、登记或复用；真库正式发布或已有完全相同有效发布的读回、实际指针及发布代、新进程复验通过；真实拒绝及隔离负例通过；临时权限回收。若仅完成候选登记或门禁未通过，分别标记 `CANDIDATE_REGISTERED` / `BLOCKED_*`，不得标记 AP-03 完成。不得将本机开发发布等同生产/团队发布。

## 6. 交付

生成 `modules/ontologymodel/docs/07-optimization/06-execution-records/T04-05D_A5最小Mapping正式登记与本机发布执行报告.md`。包括：当前 Git、实际依赖/审核证据、A5 账号权限核验及回收、真实 Mapping ID/修订/摘要、批准引用（脱敏）、发布前后指针与实际代、重启读回、失败/恢复边界、测试与命令、独立事实预期、AP-04 可执行前置条件及 Codex 下一步建议。缺信息只列具体缺口、最小人工操作和推荐方案，不推测实际状态。

按实际结果更新原 T04-04 统一清单、模块 Index、初始化 CURRENT_STATE、必要的 README（如新增本机复验入口），不重写历史记录、不另建平行总清单。下一轮 AP-04 重点为 C1 readiness、C2 owning 持久装配、A5 派生配置、Ontop 真实部署绑定、范围/审计回执及五键语义查询；只明确缺口，不在本轮执行。团队 G、真实 FactPorts 两路径、图及 SC 全部验收保持后续任务。
