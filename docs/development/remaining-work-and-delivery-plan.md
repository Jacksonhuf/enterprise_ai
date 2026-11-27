# F/G 剩余任务与开发测试计划

版本：1.4；日期：2026-11-24（北京时间）。本轮代码基线：main 含 D/E `fg_api` 内部路由与 `fg_de_smoke` 双进程烟测。D/E 真实联调执行队列见 [fg-de-integration-roadmap.md](./fg-de-integration-roadmap.md)。本文件是后续迭代的任务入口；每轮同步状态、测试证据和下一项任务。

## 1. 范围与现状

只负责统一前端中的应用构建、应用使用、横向治理，以及 `backend/platform/` Go 服务。A–E 专业建模、图谱、数据执行与语义服务由对应团队负责；这里承担调用适配、权限协作、契约和验收，不替代他们开发。统一前端 + Go 平台服务 + A–E 认知服务的交付边界不变。不新增 F/G 独立前端、独立 Runtime 或模型网关。

依据：当前《FG_Service_and_Repository_Architecture_v1.2》《FG_API_Inventory_and_Parameters_v0.3》《FG_AE_Interaction_Contracts_v0.3》《Enterprise_Cognitive_Platform_Page_Inventory_v1.2》与现有仓库。设计中的候选页面不自动成为必须独立建设的路由；129 个 Figma 帧不是129个正式页面。实际 UI 不展示架构字母编号。

已有：应用/模板、草稿 CAS、不可变发布与历史恢复为草稿、受控 Go Agent 工具、聊天和 SSE、完成结果重放、授权/撤销、审计、异常状态处理、基础用量、个人偏好、模型适配和存储迁移验证。供应链场景可通过 **`ontoexec/app.fg_api`（D/E）** 与 `--cognitive-url` 走真实内部契约；本地默认联调目标已从 Mock A–E 切换为 D/E（`mockae` 保留为契约对照）。用户组/角色和浏览器身份仍是验证实现；部分连接配置仅有只读占位。

MySQL 是生产目标；目前仍以聚合状态 JSON 为主，审计已拆表，部分读取/更新有投影优化。这不等于完整关系模型或多实例生产就绪。PostgreSQL/SQLite/JSON 保留为兼容及验证适配器，不改变目标选型。

## 2. 状态与完成口径

- 待开发：当前尚未满足该项验收；已有局部实现不能替代整项完成。
- 开发中：有本轮实现，但相关测试或集成验收尚未完成。
- 待外部联调：可先完成适配与 Mock 回归；没有真实提供方时保持未验收。
- 实现完成：代码与本地专项已交付，完整集成门禁的实时状态跟踪关联PR；尚不自动计为已验收。
- 已验收：实现、相应自动测试及证据齐备；标明范围，生产验收另计。
- 后置：有明确范围决策才进入，不计入首期必交项。

不按代码行、测试数、页面帧数推导百分比。此前“完整功能65%–70%、Mock闭环约80%、生产准备约55%”仅为历史工程估计，不是本计划的加权验收率。后续报告采用任务状态、阶段门和阻塞项；不得把 A–E 完成度外推为整个平台进度。任务粒度不同，不以“完成项/总项”冒充产品完成百分比。

## 3. 剩余任务台账

P0：影响生产正确性或安全；P1：首期完整体验及可运营性；P2：启用后才需要的扩展。工作量为单人有效开发测试工作日粗估，不含外部等待、业务评审或新增范围。每个大项可以拆多个 PR，验收条件全部满足才关闭。

| ID | 优先级 | 剩余任务/当前缺口 | 验收标准 | 前置/责任 | 粗估 | 当前状态 |
|---|---|---|---|---|---:|---|
| R01 | P1 | 公共配置列表仍返回固定值 | 使用已保存的本企业公告；保存/刷新/重启/清空一致；旧版本冲突不覆盖；无权拒绝；HTML按文本展示；数据库失败不伪报成功 | F/G，现有settings接口 | 1 | 专项已验收：PR #40最终head完整CI通过；不含全用户公告投放 |
| R02 | P1 | 完整页面与API验收映射 | 对本节后的每个F/G设计条目、启用配置页及既有API登记源码、测试、截图或缺口；路由/Tab/Drawer不重复计数；逐项给出Mock/真实状态 | F/G，冻结现有范围 | 2–3 | 部分实现：v1.43 全 17 条目 matrix+CI；API 证据链 v0.85+；字段截图/Figma 仍待 |
| R03 | P0 | 偶发UI生命周期异常根因未确认 | 保留pageerror失败门禁；复现时记录调用栈并修复；抽屉/Tab/后退/快速导航回归；不能仅因一次通过宣称根治 | F/G；PR39诊断保留 | 1–3 | 部分完成：PR40修复RadioGroup卸载后测量且最终CI通过；其他UI路径仍待R02/R18验收 |
| R04 | P0 | MySQL业务关系模型与迁移设计 | 应用、草稿、发布、授权、会话、消息、异常、用量、设置逐表说明租户键/索引/CAS/事务；明确审计原子性、导入导出、旧格式升级、回退策略；兼容原API | F/G；现有schema1/2 | 2–3 | 设计完成：见关系模型设计；后续实施与迁移门禁分别验收 |
| R05 | P0 | 应用/草稿/发布/检查拆表 | 真实MySQL升级和重启；不可变快照、检查版本绑定、并发草稿409、发布原子性与租户隔离；旧快照迁移前后API等价 | R04，F/G | 3–5 | 实现完成（代码）：A–D与apply后重启/双连接CAS/编译态GET等价已专项；整项待生产运维apply与R20多实例门禁登记已验收 |
| R06 | P0 | 授权与租户范围拆表 | 主体/资源/操作/范围索引；创建去重、撤销幂等；并发授权与撤销正确；事务失败无部分审计/授权 | R04，F/G | 2–4 | 实现完成（代码）：schema4 迁移/读/写/快照；R20 多实例并发另验 |
| R07 | P0 | 会话/消息/Turn拆表 | 按租户/应用/用户/会话分页；重启完成结果重放；撤权后脱敏；并发写无丢失；迁移对账 | R04，F/G | 3–5 | 实现完成（代码）：schema5 迁移/读/写/快照；schema8 治理 usage 分页与撤权脱敏 MySQL 验收（v0.81） |
| R08 | P1 | 异常/用量/设置拆表及锁收敛 | 筛选分页、异常CAS、配置CAS、用量去重等价；移除对应聚合整段更新；真实MySQL多进程并发及慢查询证据 | R04–R07，F/G | 3–5 | 实现完成（代码）：settings/exceptions/usage schema6–8 迁移/读/写/快照；R20 并发与生产 apply 另验 |
| R09 | P0 | 共享生产身份方案与接入点 | 与团队明确SSO/JWT发行方、audience、租户/角色映射、撤销及密钥轮换；验证身份只能显式demo启用；缺失配置默认拒绝 | F/G实现端口；共享身份团队提供约定 | 2–3 | 部分实现：服务认证缺配置默认拒绝、演示身份显式启用（2026-11-26）；共享SSO/JWT提供方、真实撤销/轮换仍待对齐 |
| R10 | P0 | 真实登录/用户/组/角色接入 | 使用共享身份源；过期/错aud/跨租户/撤销拒绝；组变化影响授权；UI不把演示固定列表当真实身份；退出清理 | R09，身份团队+F/G | 3–5 | 待外部联调；可先适配Mock |
| R11 | P0 | A–E契约与输出Schema冻结 | 逐操作核对当前契约、错误码、分页、版本、幂等、超时与输出字段；拒绝未知能力；变更需版本化；维护HTTP捕获验证 | F/G+D/E；以 fg_api 为联调基线 | 2–3 | **开发中**：主路径已由 D/E 实现；capture 扩展与 FGX 差异冻结见 roadmap R11-β |
| R12 | P0 | 真实A–E调用与权限链验收 | 目录→配置引用→发布→会话→执行→证据追溯完整真实链；双身份和权限/范围；403/撤权/退役/超时/不可用；不用Mock替代真实通过 | demo 身份可启 R12-α；生产身份仍依赖 R09 | 3–5 | **开发中**：双进程烟测+CI；全链 HTTP 验收见 roadmap R12-β–δ |
| R13 | P0 | 关键事件持久待发送与有限重试 | 业务提交与outbox同事务；幂等事件ID；可恢复重试、退避上限、失败可查；成功业务不因投递失败伪报回滚；接收方回执区分本地入库 | R04及R11；F/G发送端，A–E接收端协作 | 3–5 | **开发中**：schema9 co-commit + worker 端到端专项（v1.124–125）；D/E 生产回执与运维 SLO 仍待 |
| R14 | P0 | 运行中断恢复与取消语义 | Turn状态持久化；进程中断后可识别未完成状态；明确续执行/失败恢复策略，禁止盲重放有副作用调用；停止接收与远端取消区分；重复取消幂等 | R07、R11；复用Go Runtime | 3–5 | **开发中**：恢复/取消归属与撤权、异步中断识别已补；Go Turn重启与生产原子恢复仍待 |
| R15 | P0 | 上游Go主宿主集成验证 | 将当前平台适配器接入正式容器/Session/消息/路由装配；必要编译和回归通过；无效应用上下文不降级普通问答；不复制第二套Runtime | R05、R07、R09，F/G | 3–5 | 待开发 |
| R16 | P0 | 真实模型与秘密配置验收 | 配置一个选定商业模型的真实凭据引用；连接/流式/取消/超时/限流/失败真实测试；秘密不返回前端与日志；供应商用量缺失时明确未知 | F/G；有效模型端点/凭据 | 2–3 | 待外部联调；协议测试已有 |
| R17 | P1 | 启用能力的Go组件接入 | 逐项选择MCP/网页搜索/文档读取/存储/向量/队列/Skills中首期实际需要项；复用Go组件；有权才执行、参数校验、超时、脱敏、真实连接；未启用保持明确禁用 | R09、R16；每个提供方单独验收 | 每项2–4 | 待范围确认，不能承诺全部移植 |
| R18 | P1 | 全页面视觉与交互验收 | 逐页对照当前Figma/UI规范；角色导航、蓝色主题、字体/间距/密度、左下账户、无架构编号；空/错/加载/拒绝/窄屏/键盘；截图差异闭环 | R02，F/G；当前设计文件 | 3–5 | 开发中：38 抽页 CI+缺口清单 v1.43；Figma/键盘关项仍开放 |
| R19 | P1 | 供应链验证数据扩展 | 增加无缺口/多物料/无权限/退役版本/缺数据等可重复夹具；记录来源、脱敏与预期值；规则计算正确，模型不编数字；真实数据与合成数据分开 | R11；D/E `rules` 模式 | 2–3 | **开发中**：SO1002 四物料表 + 无缺口/非法订单；SO1003独立SQL回归已补；缺数据仍待 |
| R20 | P0 | 多实例、容量与故障测试 | 两个Go实例共享MySQL；并发CAS/幂等/撤销一致；压力、连接池、SSE中断和依赖故障；记录测量值，与团队约定SLO对照；未约定不编造达标 | R05–R08、R13–R16 | 3–5 | 开发中：双 HTTP 矩阵 + continue-stream 重放 + /ready 轻量探测；正式压力/SSE断连/SLO 另验 |
| R21 | P0 | 生产部署/备份/恢复/可观测性 | 常规容器+入口/MySQL方案；健康/就绪、指标、日志关联、配置校验；数据库备份还原演练、升级失败演练、运维说明；RPO/RTO待团队定标后实测 | R08、R13、R20；运维协作 | 3–5 | 部分实现：容器/运维材料、worker退出与租约清理已有本地验证；真实备份还原/升级回退/SLO及生产验收待，Cloudflare继续暂停 |
| R22 | P0 | 联合UAT与发布关闭 | 业务用户/应用开发者/管理员真实端到端验收；安全隔离、性能和恢复证据；P0缺陷清零；已知限制与回退版本登记；完整范围才称生产可用 | R10、R12、R15–R21 | 2–3 | 待开发，依赖联合环境 |

G3跨域依赖影响治理、完整收费账单、完整国际化、停用/撤回/直接线上回滚、Python技能沙箱不在当前默认首期范围。需要时先补需求和契约；“历史恢复为草稿”不代表已有线上回滚。企业公告本轮只供管理页查看，不代表全用户公告分发。

## 4. 页面/API验收矩阵的建立范围（R02）

| 设计条目 | 当前实现入口 | 已有能力 | 尚需验收/补齐 |
|---|---|---|---|
| PAGE-001 / PAGE-002 | `/apps`；`/apps/:id/chat/:session?` | 已授权应用、聊天/历史/证据投影 | 真实模型/A–E、异常/窄屏/视觉全态 |
| PAGE-F2-01 / PAGE-F2-02 | `/build/apps`；`/build/apps/:id/edit` | 模板/空白创建、四组配置与CAS | 全字段设计核对、真实引用与提供方 |
| CAND-05 / CAND-06 / CAND-07 | `/build/apps`；`/build/apps/:id`及发布Tab | 管理、详情、发布历史、恢复为草稿 | 完整视觉交互；不默认补停用/撤回 |
| CAND-08 / CAND-09 / CAND-11 | `/governance/access?tab=users/groups/roles` | 演示列表及详情 | 真实身份源、成员/角色的只读或写入职责确认 |
| CAND-10 / CAND-12 | 同上`clients/grants` Tab | 应用身份、授权审阅、创建/撤销 | 真实主体、范围语义、多租户 |
| CAND-13 | `/governance/audit` | 筛选分页、详情、异常请求关联 | 真实跨服务事件送达、投递回执 |
| CAND-14 / CAND-15 / CAND-16 | `/governance/operations`各Tab | 状态、异常CAS、基础用量 | 真实采样、完整统计口径；用量不是账单 |
| CAND-17 | 同上`settings`；`/settings/public` | 公告保存；本轮补公共列表一致性 | 全页设计验收；不宣称公告分发 |
| Go支撑配置设计子视图 | `/settings/:section` | 模型目录/协议适配；部分明确禁用 | 按R17逐项启用，不能把只读占位算已实现 |
| PANEL/CMP及工程态 | 随所属页Drawer/Dialog；登录/拒绝/不存在 | 已有若干确认/详情与拒绝态 | 逐个挂靠业务条目验收；认证方式由共享身份决定 |

17个F/G主设计条目按页面清单中的2个门户PAGE、2个F2 PAGE、CAND-05—17统计，只是映射范围，不是17个独立路由；A–E的其他条目不由本计划代建。R02需进一步为每项挂实际源码、用例和截图，目前本表是范围矩阵，不能冒称完成了逐字段验收。API以现有OpenAPI和HTTP捕获验证为基准；不为计划另造接口数量。

## 5. 开发顺序与阶段门

| 阶段 | 任务 | 退出条件 | 排期方式 |
|---|---|---|---|
| S0 计划与基线 | R01–R03 | 配置问题闭环；覆盖矩阵形成；UI风险有证据与处理结论 | 本轮R01；后续先做R04，再在各页回归中推进R02/R03 |
| S1 生产数据基础 | R04–R08 | 真实MySQL迁移/并发/租户隔离/恢复通过，API行为兼容 | R04→R05→R06→R07→R08；每个小PR独立迁移门禁 |
| S2 可信接入 | R09–R12、R16 | 真实身份、模型、A–E业务调用至少一条端到端验收 | **R12-β/γ 在 D/E 下通过即可过 S2 业务门**；R09/R10/R16 可仍 demo；不阻塞 S1 |
| S3 可靠运行 | R13–R15 | 事件不丢、执行中断可识别与恢复、正式Go宿主可用 | S1数据基础先完成；按契约隔离外部取消能力 |
| S4 产品验收 | R17–R19 | 已启用能力真实可用；全部范围页面和供应链场景验收 | 随每轮增量进行；首期能力冻结后重新估时 |
| S5 生产发布 | R20–R22 | 联合安全/压力/故障/恢复/UAT全部达标 | 外部环境、模型和身份齐备后执行 |

以上是依赖顺序，不代表每阶段完全串行。当前粗估仅用于拆分，单人按完整首期范围推进约11–18周有效工作量（未含R17按项增加）；提供方数量、上游集成差异与迁移反馈可能改变估算，外部等待另计。多人大幅并行须先按数据/身份/契约/前端任务边界分工，不能直接将工期除人数。每轮完成后依据实际耗时重新估算，不承诺自动后台无限执行。

## 6. 每轮开发—测试循环

1. 从就绪队列取一个可闭环范围，记录任务ID、依赖、原问题与验收；先读已有Go/前端组件，优先复用。
2. 实现最小可审阅改动；保持当前UI/API。必要契约变更先更新规范与兼容方案；任何无真实服务的能力明确标注Mock/未连接。
3. 执行与风险匹配的专项测试；修复失败后重跑受影响测试。涉及持久化必须包含重启、迁移/事务或并发；涉及UI须包括真实生产构建浏览器流程。
4. 运行现有门禁：平台Go竞态回归、HTTP契约捕获校验、真实MySQL/兼容存储运行测试、前端单元测试、专用类型检查、构建及包预算、Chromium smoke。数据库不可用时本地跳过必须写明，由CI提供真实数据库证据。
5. 提交PR到main；记录准确head和CI结果。CI失败继续修复，未通过不得登记“已验收”；不得屏蔽非预期pageerror。合并前再次核对同一head检查及评审；已有授权范围内继续执行。
6. 更新本台账、当轮测试报告及进度快照，给出已完成/仍阻塞/下一项。Mock通过、真实联调、生产UAT分别记录。

测试数量只用于回归规模，不替代覆盖判断。当前PR39基线为134个Go顶层测试定义、97项前端测试及205组内部HTTP契约，完整CI证据见 [PR39](https://github.com/Jacksonhuf/enterprise_ai/pull/39)。UI的querySelector错误本轮再现并定位到TDesign RadioGroup卸载后异步DOM测量，已加版本受控补丁和4项确定性测试、8次抽屉/resize/SPA卸载回归。准确完整CI结果见PR40；R03其他UI路径与R18逐页验收继续开放。

## 7. 当前轮与下一轮

当前基线为PR190/main@d1f09d5；R01专项已验收、R04设计完成，R05—R08代码完成待生产验收。R14已补异步中断识别，本轮推进模型工具调用的持久恢复检查点。剩余工作顺序、依赖和关项标准统一见[2026-11-24执行计划](remaining-delivery-execution-plan-20261124.md)。以下R05 A—D队列和旧快照保留为历史记录，不作为当前执行顺序。

R05后续必须按以下顺序闭环，而不是继续将演练等同正式切换：

| 子项 | 下一步交付 | 退出检查 |
|---|---|---|
| R05-A | schema3一致性读取、State根+关系域重组、旧查询版本分支 | 不接受双权威、不默认空数据、不开放外部激活 |
| R05-B | 事务writer与旧定向写入适配 | 草稿CAS/检查绑定/发布不可变/租户隔离/同事务审计 |
| R05-C | 原文关系布局无损快照导入导出与恢复 | 隔离库重启/恢复、原文数值与扩展保真、失败无部分提交 |
| R05-D | 显式apply与版本原子切换 | A–C先通过；旧writer拒绝、API等价、多实例/重启/故障验证 |

A–D是R05拆分实施队列，不新增四个总体任务。v2恢复桥接保留兼容用途，不替代C。R05原3–5日粗估需重新校准；原总工期为历史工作量参考，不作为当前剩余承诺。

继续R06→R07→R08；R02/R03与页面回归同步。R11/R12 **以 D/E fg_api 为默认联调对象**（见 fg-de-integration-roadmap）；mockae 不作 R12 验收依据。R09 生产身份缺失不妨碍 R12-α/β，但不能登记 R10/R22 生产验收。

### 第46轮增量

R05新增内部SQL复制/投影核对事务演练；成功也回滚。尚未完成形态元数据持久化和原始JSON完整重组，公共命令继续只读。下一步完成持久化布局与无损重组后，才实施正式apply与schema3运行时切换。证据见test-report-v0.46.md及关联PR。

### 第47轮增量

PR43已合并。R05补原文LONGBLOB、根封套与checks形态持久化、独立数据库重载及严格源对账。验证范围包括隔离库提交/断开/重开、形态组合和损坏拒绝；运行时仍schema1/2，公共命令只读，不登记R05整项已验收。新增封套表属于内部迁移布局，正式接线必须避免剩余根聚合域出现双写权威。下一步正式apply前先完成schema3根归属、reader/writer及旧投影/快照接线，然后整体切换门禁。证据见test-report-v0.47.md与PR最终head CI。

### 第48轮增量

PR44已合并。R05内部演练接实际schema2源：事务锁定State屏障后重读版本和body、核对审计并复制/重组；不接受调用方旧快照，成功仍回滚。新增独立连接锁阻挡、最新源读取及中途故障回滚测试，证据见test-report-v0.48.md及PR。正式运行时/快照接线前仍不开apply，R05保持开发中。

### 第49轮增量

PR45已合并。R05内部关系布局→既有v2快照恢复桥接交付，新增独立空库导入/再导出及损坏/取消拒绝回归。v2目标使用原生JSON，数值归一化边界明确登记，不算schema3无损恢复已验收；原文关系布局的正式恢复仍待开发。见test-report-v0.49.md和关联PR最终CI。

### 第50轮增量

PR46已合并。R05确定剩余聚合域继续由State.body单一持有，新增移除apps/checks、清空封套根及State根+关系原文重组的内部回滚交接演练。拒绝重复根权威，验证根更新可见、成功/中途失败均完整回滚。设计第10节及test-report-v0.50.md登记边界。下一步接schema3正式读写、原投影与无损快照，全部通过再开放版本切换；当前schema2中间态禁止提交。

### 第51轮增量

PR48文档基线已合并。R05-A新增内部schema3一致性读取器（返回State及原文），验证隔离重开、可选审计、并发根更新的一致性快照、双权威拒绝和旧writer/普通启动继续阻断。A仍需全量旧定向读取版本接线，B–D未完成；不开放运行时schema3。证据见test-report-v0.51.md及PR最新head CI。

### 第52轮增量

PR49已合并。R05-A推进设置只读、异常/用量分页与审计查询的schema3接线；同事务验证关系状态、拒绝歧义别名，写入与普通启动继续关闭。专项验证v2/v3结果等价及损坏拒绝。A仍需全量入口/健康/快照核对；B–D尚未完成，禁止提前激活。schema3查询当前有完整关系校验成本，性能另验收。见test-report-v0.52.md及PR最终CI。

### 第53轮增量

PR50已合并。R05-A通用State与operational读取接schema3，Check复用关系验证；启动同快照只允许1/2，locking读取及旧审计/异常/设置writer仍拒绝3。旧快照导出明确拒绝且不产文件，待C实现。下一步进入B的事务writer及原文扩展保留，配合C无损快照后再考虑D激活；不因只读已接通开放schema3。证据见test-report-v0.53.md及PR最终CI。

### 第54轮增量

PR51已合并。R05-B首条内部草稿保存事务交付：租户+revision CAS、原文对象扩展保留、头/草稿/审计原子更新；验证双连接仅一成功、外租户拒绝、审计故障回滚与重开。数组显式变更整字段替换；仍保留State锁。下一步创建/检查/发布和通用业务writer接线，C/D未完成，不开放HTTP或schema3启动。见test-report-v0.54.md与PR最终CI。

### 第55轮增量

PR52已合并。R05-B新增内部应用创建事务，模板租户/预览版本绑定、原文复制与新身份、空白创建、原子审计、故障回滚/重开专项；无跨重试创建幂等承诺。下一步检查/发布及通用业务写入，C/D仍未完成，生产schema3未开放。见test-report-v0.55.md及PR最终CI。

### 第56轮增量

PR53已合并。R05-B新增内部发布检查与发布事务：检查绑定租户/操作人/锁定草稿revision/有效期；发布校验检查与当前发布CAS，以草稿原文追加不可变快照，同事务消费检查并写审计。验证同一检查并发仅一次发布、过期/旧草稿拒绝、审计故障整体回滚及重开。无跨重试幂等承诺；未接HTTP/启动。下一步其余业务writer（授权、会话、设置等仍经聚合State）与旧投影写入适配，再进入C/D。见test-report-v0.56.md及PR最终CI。

### 第57轮增量

PR54已合并。R05-B新增内部schema3根域通用writer：锁定State并经关系读取器重建，回调仅可修改会话、授权、设置、用量、回执与异常等根域；改动应用或检查即拒绝；审计沿用只追加/不可变规则；保留未知根字段。验证并发无丢失更新（含与专用草稿writer并发）、审计故障回滚及重开。未接HTTP/启动。下一步业务入口按域切换到关系/根writer的适配层，再进入C/D。见test-report-v0.57.md及PR最终CI。

### 第58轮增量

PR55已合并。R05-B将现有业务写入入口在schema3下接到关系/根路径：通用Store更新走根域事务，设置、异常状态及审计/失败异常追加定向writer允许schema3并在写前写后做关系完整性校验；根写回保留未变子树原文、未知键及大整数精度。通用入口改应用/检查仍拒绝。验证四路并发无丢失、审计故障回滚、损坏拒绝不调用回调及六项变异捕获。启动仍拒绝schema3。下一步应用/检查/发布HTTP入口接专用writer，再进入C/D。见test-report-v0.58.md及PR最终CI。

### 第59轮增量

PR56已合并。R05-B应用链路HTTP入口在schema3下接专用writer：Store层Try*探测，create/saveDraft/checkRelease/release优先走关系事务；v2路径不变；创建避免重复审计；草稿审计带client/request。验证完整创建→发布序列、通用Store仍拒改应用、并发CAS与故障回滚。R05-B写入适配收口。下一步C无损快照、D显式apply。见test-report-v0.59.md及PR最终CI。

### 第60轮增量

PR57已合并。R05-C实现schema3无损快照：`ExportMySQLSnapshot`/`ImportMySQLSnapshot`支持schema_version=3，封装state_root、关系表原文与审计payload；抽取`applyMySQLApplicationLayout`与`scanMySQLApplicationLayout`。验证导出→空库导入→再导出保真、损坏拒绝、启动仍拒schema3。v2桥接不替代。下一步R05-D显式apply与版本切换门禁。见test-report-v0.60.md及PR最终CI。

### 第61轮增量

PR58已合并基线。R05-D：`ApplyMySQLApplications`+CLI `--apply --expect-sha256`；`OpenMySQL`在合法schema3 handoff后启动。验证 plan/apply/导出、错 checksum、非法 version 拒绝及原 v3 回归。R05 主项待生产切换演练与多实例重启收口。见 test-report-v0.61.md 及 PR 最终 CI。

### 第62轮增量

PR59已合并基线。R05收口：`Apply`后重启保状态、双Store草稿CAS、编译态HTTP只读等价、双主机会话409。代码侧A–D闭环；下一步主队列 R06 授权拆表，R20承担正式多实例。见 test-report-v0.62.md 及 PR CI。

### 第63轮增量

PR60已合并基线。R06首轮：grants 目标表DDL、`PlanMySQLGrants`/`cognara-migrate-grants --check`、根域 grants 拆装与内部复制彩排。要求 schema3；目标 schema4 仅在计划中登记。下一步关系读写与显式 apply。见 test-report-v0.63.md 及 PR CI。

### 第64轮增量

PR61之后延续。R06 apply：`ApplyMySQLGrants`+CLI `--apply`；`OpenMySQL`/Store 在 schema4 从表重组 grants；根 writer 禁止经 body 改 grants。下一步 grants 关系 writer 与撤销幂等。见 test-report-v0.64.md 及 PR CI。

### 第65轮增量

R06 writer：`TryMutateGrantsV4` 与治理 grant HTTP；创建去重、撤销幂等与审计同事务。下一步 schema4 快照与 R20 多实例 grant 并发。见 test-report-v0.65.md 及 PR CI。

### 第66轮增量

R06 快照：schema4 export/import 与 grant 表原文保真。代码侧 R06 闭环；生产迁移与 R20 并发另计。见 test-report-v0.66.md 及 PR CI。

### 第67轮增量

R07 首轮：sessions/messages 目标表 DDL、`PlanMySQLSessions`/`cognara-migrate-sessions --check`、根域 sessions 拆装与内部复制彩排。见 test-report-v0.67.md 及 PR CI。

### 第68轮增量

R07 apply：`ApplyMySQLSessions`+CLI `--apply`；`OpenMySQL`/Store 在 schema5 从表重组 sessions；根 writer 禁止经 body 改 sessions。下一步 session 关系 writer 与 schema5 快照。见 test-report-v0.68.md 及 PR CI。

### 第69轮增量

R07 writer：`UpdateOperationalContext`/`TryMutateSessionsV5` 关系写；schema5 grant 读路径修复。下一步 schema5 快照与分页/脱敏专项。见 test-report-v0.69.md 及 PR CI。

### 第70轮增量

R07 快照：schema5 export/import 与会话/消息表原文保真。代码侧 R07 闭环；分页/脱敏/生产迁移与 R20 另计。见 test-report-v0.70.md 及 PR CI。

### 第71轮增量

### 第76轮增量

R08：schema7 快照 export/import 与 exceptions 表原文保真。代码侧 settings+exceptions 快照闭环；usage 域与 R20 另计。见 test-report-v0.76.md 及 PR CI。

### 第77轮增量

R08：usage plan + `cognara_fg_usage` DDL 与拆装彩排。下一步 usage apply+读（schema8）与 schema8 快照。见 test-report-v0.77.md 及 PR CI。

### 第78轮增量

R08：usage apply+读（schema8）与治理列表关系化。下一步 schema8 快照；R20 另计。见 test-report-v0.78.md 及 PR CI。

### 第79轮增量

R08：schema8 快照 export/import；settings+exceptions+usage 代码闭环。R20 / R07 分页脱敏 / 生产运维 apply 另计。见 test-report-v0.79.md 及 PR CI。

### 第80轮增量

R20：schema8 双 `OpenMySQL` 并发专项（草稿 CAS、usage 追加、异常状态）。下一步双 HTTP 主机与压力/SSE。见 test-report-v0.80.md 及 PR CI。

### 第81轮增量

R20：schema8 双 HTTP 主机会话重命名 CAS。R07：schema8 治理 usage 分页与撤权消息脱敏。修复 schema8 会话根写入与 grant writer。下一步 R20 压力/SSE/SLO。见 test-report-v0.81.md 及 PR CI。

### 第82轮增量

R20：schema8 双 HTTP 并发 grant 与 settings profile CAS；settings v7–8 关系化写修复。下一步压力/SSE/SLO。见 test-report-v0.82.md 及 PR CI。

### 第83轮增量

R20：schema8 双 HTTP continue-stream 完成重放（不重跑业务）与 /ready 并发探测。下一步正式压力、SSE 中断与 SLO。见 test-report-v0.83.md 及 PR CI。

### 第84轮增量

R20：schema8 治理 usage / 消息 load 只读并发；schema8 生产 apply 运维登记模板。下一步运维实填与正式压力/SLO。见 test-report-v0.84.md 及 PR CI。

### 第85轮增量

R20：agent-chat 取消/短 deadline、快照 import 彩排；R02：`r02-mysql-api-evidence-v0.85.md`。见 test-report-v0.85.md 及 PR CI。

### 第86轮增量

R20：治理 audit/exceptions 只读并发；schema8 exceptions 列表关系化修复；R02 证据 v0.86。见 test-report-v0.86.md 及 PR CI。

### 第87轮增量

R20：治理 grants 只读并发；双 HTTP 异常状态 CAS、应用草稿 CAS（PAGE-F2）；R02 证据 v0.87。见 test-report-v0.87.md 及 PR CI。

**建议下一轮（v0.88+）**：发布检查/发布 CAS 双 HTTP；治理 grants 变更并发（POST/DELETE）；正式压力/SLO 与运维登记表实填。

### 第88轮增量

R20：release-checks 陈旧修订、双主机发布 CAS、grant 并发撤权；R02 证据 v0.88。见 test-report-v0.88.md 及 PR CI。

**建议下一轮（v0.89+）**：模板创建应用双主机 CAS；治理 POST grant 与撤权交叉并发；正式压力/SLO 与运维登记表实填。

### 第89轮增量

R20：模板复制陈旧修订 CAS、双主机并发合法复制、grant 授撤交叉；R02 证据 v0.89。见 test-report-v0.89.md 及 PR CI。

**建议下一轮（v0.90+）**：会话创建/续聊双主机探测；正式压力/SLO；运维 runbook 登记表实填与慢查询证据。

### 第90轮增量

R20：peer 主机会话创建、会话列表并发读、跨主机 chat/load；治理 EXPLAIN 烟测与慢查询清单。见 test-report-v0.90.md 及 PR CI。

**建议下一轮（v0.91+）**：多会话连续写入专项（或 session writer 入口）；正式压力/SLO；runbook 登记表生产实填。

### 第91轮增量

R20/schema8：会话关系化 writer 挂接 HTTP、连续创建修复、`sessionsRelationalEqual`。见 test-report-v0.91.md 及 PR CI。

**建议下一轮（v0.92+）**：renameSession 等其余会话突变走 V5 writer；正式压力/SLO；runbook 生产登记表实填。

### 第92轮增量

R20：会话 rename/agent-chat 走 V5 writer；双轮 agent-chat 关系化验收。见 test-report-v0.92.md 及 PR CI。

**建议下一轮（v0.93+）**：轻量并发 agent-chat 只读重放（continue-stream）；正式压力/SLO；runbook 生产登记表实填。

### 第93轮增量

R20：`continue-stream` 32 路并发重放；SLO 探针基线表。见 test-report-v0.93.md 及 PR CI。

**建议下一轮（v0.94+）**：治理/消息 load 更高并发阶梯（记录耗时）；R21 正式 SLO 定标；runbook 生产登记表团队实填。

### 第94轮增量

R20：治理 `usage` 与消息 `load` 32→64 读阶梯（墙钟登记）；R21 SLO 定标草案；runbook 生产实填表。见 test-report-v0.94.md 及 PR CI。

**建议下一轮（v0.95+）**：多路径混合只读烟雾（单测编排）；R21 签核后同步告警；生产 runbook 首条实填验收。

### 第95轮增量

R20：混合只读烟雾单测编排；R21 告警 handoff；runbook 首条实填清单。见 test-report-v0.95.md 及 PR CI。

**建议下一轮（v0.96+）**：settings/public 双主机读并发；SSE 断连恢复探测；runbook 首条生产实填（团队）。

### 第96轮增量

R20/R01：governance 公共列表与 settings/public 双主机读并发；SSE 断连后重放。见 test-report-v0.96.md 及 PR CI。

**建议下一轮（v0.97+）**：治理 settings 写路径双主机 probe；agent-chat 进行中 turn 断连语义；runbook 首条生产实填（团队）。

### 第97轮增量

R20/R01/R14探针：settings/public 双主机写 CAS；进行中 turn 不可重放与断连语义文档。见 test-report-v0.97.md 及 PR CI。

**建议下一轮（v0.98+）**：general/profile settings 双主机写矩阵补全；混合烟雾纳入 public 写后读；runbook 首条生产实填（团队）。

### 第98轮增量

R20/R01：profile/general 双主机写 CAS；public 写后混合烟雾。见 test-report-v0.98.md 及 PR CI。

**建议下一轮（v0.99+）**：settings 写矩阵纳入混合烟雾写阶段；R21 签核试点填表；runbook 首条生产实填（团队）。

### 第99轮增量

R20/R01/R21：混合烟雾写+读编排；SLO 签核试点表。见 test-report-v0.99.md 及 PR CI。

**建议下一轮（v1.00+）**：完整写读烟雾纳入 runbook 默认命令；R21 正式签核；生产 runbook 首条实填（团队）。

### 第100轮增量（v1.00）

R20/R21：runbook 默认烟雾单测门与命令文档；R21 正式签核记录表。见 test-report-v1.00.md 及 PR CI。

**建议下一轮（v1.01+）**：默认门纳入 CI 可选 job；签核记录团队实签；生产 runbook 首条实填验收。

### 第101轮增量（v1.01）

R20/R21：GitHub Actions 默认烟雾 workflow；首条实填与签核指引。见 test-report-v1.01.md 及 PR CI。

**建议下一轮（v1.02+）**：validation 内拆 runbook job 摘要 artifact；团队完成 signoff-record 首条签字；生产 checklist 首条勾选。

### 第102轮增量（v1.02）

R20/R21：validation 与 runbook workflow 上传烟雾摘要 artifact；进度补充 `progress-snapshot-2026-11-18-r20.md`。见 test-report-v1.02.md 及 PR CI。

**建议下一轮（v1.03+）**：签核记录首条工程+运维签字；生产 checklist 首条实填；R02 进度快照与 R18 抽页回归。

### 第103轮增量（v1.03）

R18/R02/R21：浏览器抽页回归；R02 进度快照；工程彩排台账与 checklist 彩排子表。见 test-report-v1.03.md 及 PR CI。

**建议下一轮（v1.04+）**：台账两方彩排签字；生产 §3 首条实填；R18 截图基线或扩大抽页集合。

### 第104轮增量（v1.04）

R18/R02/R21：抽页扩展 + CI 截图 artifact；彩排 §3 模板与台账确认最小集。见 test-report-v1.04.md 及 PR CI。

**建议下一轮（v1.05+）**：台账实签；生产 §3 首条实填；R18 像素 diff 或 Playwright 快照门。

### 第105轮增量（v1.05）

R18：提交 PNG 基线 + CI 像素对比门；R21：团队签核提请单。见 test-report-v1.05.md 及 PR CI。

**建议下一轮（v1.06+）**：台账与 SLO 实签；生产 §3 首条实填入账；R18 扩大抽页或降低 flake 阈值评审。

### 第106轮增量（v1.06）

R18 扩至 10 抽页；彩排 JSON 校验与签核就绪门。见 test-report-v1.06.md 及 PR CI。

**建议下一轮（v1.07+）**：团队实签与生产 §3 入账；R18 聊天/编辑抽页；正式压测或 R21 告警 dry-run。

### 第107轮增量（v1.07）

R18 聊天/编辑抽页；R21 告警 dry-run JSON 与校验。见 test-report-v1.07.md 及 PR CI。

**建议下一轮（v1.08+）**：团队实签与生产 §3 真仓入账；R18 发布审阅抽页；压测 harness 或告警规则首次导入 staging。

### 第108轮增量（v1.08）

R18 发布审阅抽页；R21 staging 告警 Prom 渲染 artifact；生产 §3 形状样例。见 test-report-v1.08.md 及 PR CI。

**建议下一轮（v1.09+）**：生产 §3 真值入账与 SLO 实签；staging 告警人工导入验收；R18 应用详情/会话列表抽页。

### 第109轮增量（v1.09）

R18 应用详情与会话侧栏抽页；staging 告警渲染校验与导入验收清单。见 test-report-v1.09.md 及 PR CI。

**建议下一轮（v1.10+）**：生产 §3/SLO 实签入账；staging 告警 import 工单闭环；R18 发布历史/用量页抽页。

### 第110轮增量（v1.10）

R18 发布历史与治理用量抽页；staging import 工单 JSON 校验。见 test-report-v1.10.md 及 PR CI。

**建议下一轮（v1.11+）**：工单 CLOSED 实填；生产 §3/SLO 实签；R18 异常/审计 Tab 抽页或压测 harness 起步。

### 第111轮增量（v1.11）

R18 运营异常/审计 Tab；staging CLOSED 形状样例；SLO 待签 JSON；R09 ready probe harness。见 test-report-v1.11.md 及 PR CI。

**建议下一轮（v1.12+）**：团队真 CLOSED/SIGNED 入账；message load SLO 阶梯扩面；R18  grants Tab 或治理窄屏第二组。

### 第112轮增量（v1.12）

message load **96w** 阶梯 harness；治理窄屏 R18；SLO SIGNED 形状 JSON。见 test-report-v1.12.md 及 PR CI。

**建议下一轮（v1.13+）**：团队真实 SIGNED/CLOSED；usage 96w 阶梯；R18 服务/资产窄屏或 SLO 门槛写入告警 dry-run。

### 第113轮增量（v1.13）

usage 96w；告警 dry-run 6 规则（含 tier96）；服务/资产窄屏 R18。见 test-report-v1.13.md 及 PR CI。

**建议下一轮（v1.14+）**：团队真实台账入账；Prom 规则与监控指标接线草案；R18 build 窄屏或 chat 窄屏。

### 第114轮增量（v1.14）

指标接线草案；生产台账 PENDING 模板；build/chat 窄屏 R18。见 test-report-v1.14.md 及 PR CI。

**建议下一轮（v1.15+）**：台账 ENTERED 实填；exporter 骨架或 recording rule 样例文件；R18 设置/租户窄屏第二组。

### 第115轮增量（v1.15）

ENTERED 台账形状；recording rule YAML 样例；设置窄屏 R18。见 test-report-v1.15.md 及 PR CI。

**建议下一轮（v1.16+）**：团队真 ENTERED；exporter OpenMetrics 样例 endpoint 文档；R18 登录/禁止页窄屏或 CI 摘要 tier 日志 artifact。

### 第116轮增量（v1.16）

R09 tier JSON artifact；OpenMetrics exporter 样例；登录/禁止窄屏 R18。见 test-report-v1.16.md 及 PR CI。

**建议下一轮（v1.17+）**：真 ENTERED 与 exporter 上线；tier 摘要入账 runbook；R18 编辑器/发布窄屏或 mixed-read 告警绑定。

### 第117轮增量（v1.17）

tier 摘要校验与彩排打包 JSON；编辑器/发布窄屏 R18。见 test-report-v1.17.md 及 PR CI。

**建议下一轮（v1.18+）**：bundle CONFIRMED 实填；最小 exporter 只读端点 mock；R18 app-detail / session 窄屏。

### 第118轮增量（v1.18）

CONFIRMED 彩排形状；OpenMetrics loopback mock；detail/session 窄屏 R18。见 test-report-v1.18.md 及 PR CI。

**建议下一轮（v1.19+）**：团队真 CONFIRMED/ENTERED；mock 与 tier 摘要数值联动；R18 build-releases 窄屏或 governance-usage 窄屏。

### 第119轮增量（v1.19）

tier→OpenMetrics 渲染与校验；build-releases/governance-usage 窄屏。见 test-report-v1.19.md 及 PR CI。

**建议下一轮（v1.20+）**：真 CONFIRMED/ENTERED；runbook 读阶段写入 mock；R18 governance-audit/ops 窄屏补齐。

### 第120轮增量（v1.20）

runbook read→OpenMetrics CI snapshot；治理 audit/ops 窄屏 R18。见 test-report-v1.20.md 及 PR CI。

**建议下一轮（v1.21+）**：mixed-read 写入 snapshot；团队真台账；R18 全站窄屏覆盖率盘点或阈值收紧。

### 第121轮增量（v1.21）

mixed-read→OpenMetrics；窄屏覆盖率 JSON；bundle 含 snapshot artifact。见 test-report-v1.21.md 及 PR CI。

**建议下一轮（v1.22+）**：snapshot 全 6 指标 CI 联动验收；团队真 CONFIRMED；R18 阈值审计收紧（删冗余容差）。

### 第122轮增量（v1.22）

OpenMetrics CI snapshot 全 6 指标联动验收；R18 像素容差审计 artifact；bundle `openmetrics_linked_metric_count`。见 test-report-v1.22.md 及 PR CI。

**建议下一轮（v1.23+）**：在绿 CI 下逐步下调窄屏容差；团队真 CONFIRMED/ENTERED；生产 exporter 只读上线草案评审。

### 第123轮增量（v1.23）

治理窄屏容差收紧；生产 exporter 只读评审清单。见 test-report-v1.23.md 及 PR CI。

**建议下一轮（v1.24+）**：第二轮容差收紧（login/assets 等）；评审清单签字列实填；R18 manifest 与 spot 数自动对账。

### 第124轮增量（v1.24）

第二轮窄屏容差；exporter 评审签字形状；R18 manifest↔smoke↔PNG 对账（38）。见 test-report-v1.24.md 及 PR CI。

**建议下一轮（v1.25+）**：团队 APPROVED/真 CONFIRMED；CI 后第三轮容差；manifest 对账进 release 门禁文档。

### 第125轮增量（v1.25）

第三轮窄屏容差；APPROVED 形状 JSON；release 门禁 R18 manifest。见 test-report-v1.25.md 及 PR CI。

**建议下一轮（v1.26+）**：绿 CI 后第四轮容差（chat/editor）；团队真 APPROVED；release 门禁写入 runbook §4 勾选项。

### 第126轮增量（v1.26）

第四轮 chat/editor 窄屏容差；runbook §4 G1–G4 发版勾选与彩排 C4。见 test-report-v1.26.md 及 PR CI。

**建议下一轮（v1.27+）**：第五轮容差（session/publish 窄屏）；团队真 APPROVED/ENTERED；G4 与生产 §3 实填联动验收。

### 第127轮增量（v1.27）

第五轮 session/publish 窄屏容差；§3↔G4 联动文档与清单 #7/C5。见 test-report-v1.27.md 及 PR CI。

**建议下一轮（v1.28+）**：第六轮容差（app-detail/forbidden 窄屏）；台账 ENTERED 真值；G4 artifact SHA256 写入 exporter 评审附录。

### 第128轮增量（v1.28）

第六轮 app-detail/forbidden 窄屏；ENTERED 台账 G4 SHA256 字段；exporter 附录 A。见 test-report-v1.28.md 及 PR CI。

**建议下一轮（v1.29+）**：第七轮容差（build-apps/services 窄屏）；团队真 ENTERED/exporter APPROVED；staging 告警工单形状 CLOSED 样例（非真关闭）。

### 第129轮增量（v1.29）

第七轮 build-apps 窄屏（services 保持）；staging **`CLOSED_SHAPE_ONLY`**；真 CLOSED 拒 PLACEHOLDER。见 test-report-v1.29.md 及 PR CI。

**建议下一轮（v1.30+）**：第八轮容差（assets/settings 窄屏）；工单真 CLOSED 与 ENTERED/APPROVED 真签；bundle 挂工单号形状字段。

### 第130轮增量（v1.30）

第八轮 settings 窄屏（assets 保持）；bundle `staging_import_ticket_ref`；`CONFIRMED_SHAPE_ONLY`。见 test-report-v1.30.md 及 PR CI。

**建议下一轮（v1.31+）**：第九轮容差（governance-ops 窄屏）；bundle 真 CONFIRMED 与台账 ENTERED 同工单号校验脚本。

### 第131轮增量（v1.31）

第九轮 governance-ops 窄屏；`apply_change_ticket_ref` 对账脚本。见 test-report-v1.31.md 及 PR CI。

**建议下一轮（v1.32+）**：R18 容差 v1.31 收口盘点 artifact；三证同工单（bundle/ledger/staging）可选强化；真 ENTERED 与 exporter APPROVED 联席形状。

### 第132轮增量（v1.32）

容差 rollup artifact；三证工单校验；ENTERED↔exporter 联席形状。见 test-report-v1.32.md 及 PR CI。

**建议下一轮（v1.33+）**：第十轮容差（仅新 slug 或 JSON 基线刷新）；真签三联验收 runbook 实填挂钩。

### 第133轮增量（v1.33）

`governance-grants-narrow` 显式容差；三联 runbook 门 C6/#8。见 test-report-v1.33.md 及 PR CI。

**建议下一轮（v1.34+）**：services 窄屏显式比率（待定 CI）；rollup 分段归档策略；真签 bundle 写入变更单号 shape 交叉表。

### 第134轮增量（v1.34）

services-narrow 锁定清单；rollup 分段；变更单交叉表形状。见 test-report-v1.34.md 及 PR CI。

**建议下一轮（v1.35+）**：apps-narrow 等新 slug 编目；真签交叉表入库工单模板；R18 全 elevated spot 与 CI 差值对照 artifact。

### 第135轮增量（v1.35）

apps / ops-exceptions-narrow 编目；像素门 measured + headroom artifact；交叉表入库模板。见 test-report-v1.35.md 及 PR CI。

### 第136轮增量（v1.36）

batch-1 implicit-default 编目；headroom 阈值门；交叉表 `FILLED_SHAPE_ONLY`。见 test-report-v1.36.md 及 PR CI。

### 第137轮增量（v1.37）

batch-2 编目完成；headroom↔SLO 联动；`WAREHOUSE_TICKET_SHAPE_ONLY`。见 test-report-v1.37.md 及 PR CI。

### 第138轮增量（v1.38）

收紧候选 artifact；headroom 团队 enforce 开关；crossref-bundle 联席。见 test-report-v1.38.md 及 PR CI。

### 第139轮增量（v1.39）

publish-review headroom；services-narrow v1.34 推迟说明；enforce workflow；CONFIRMED 联席。见 test-report-v1.39.md 及 PR CI。

### 第140轮增量（v1.40）

chat-user 容差；headroom 子集 enforce；签字名形状 bundle。见 test-report-v1.40.md 及 PR CI。

### 第141轮增量（v1.41）

build-apps-narrow defer；subset + CONFIRMED bundle（无新容差 ratio）。见 test-report-v1.41.md 及 PR CI。

### 第142轮增量（v1.42）

publish-review defer；narrow subset；ENTERED/CONFIRMED 同桌。见 test-report-v1.42.md 及 PR CI。

### 第143轮增量（v1.43）

R02：17 条目页面/API matrix + JSON fixture + CI；R18：`r18-gap-checklist-v1.43.md`。见 test-report-v1.43.md 及 PR CI。

### 第144轮增量（v1.44）

headroom defer 四类汇总；CAND-09/11/14 共享壳豁免；R02 Figma 字段清单（REHEARSAL_PENDING）。见 test-report-v1.44.md 及 PR CI。

### 第145轮增量（v1.45）

R18 +3 抽页（services 宽屏、access groups/roles）；豁免关闭；Figma 首条 matched。见 test-report-v1.45.md 及 PR CI。

### 第146轮增量（v1.46）

三表同窗 `WIN-WAREHOUSE-REHEARSAL-0146`；shape-rejection gate；Figma 3×matched。见 test-report-v1.46.md 及 PR CI。

### 第147轮增量（v1.47）

staging 团队票彩排；§3 defer↔三表联动；Figma 8×matched。见 test-report-v1.47.md 及 PR CI。

### 第148轮增量（v1.48）

team-fill crossref；生产台账首条真填模板；Figma 11×matched（半数）。见 test-report-v1.48.md 及 PR CI。

### 第149轮增量（v1.49）

defer V149→V148 窗口；R02 gap closeout×4；Figma 13 matched。见 test-report-v1.49.md 及 PR CI。

### 第150轮增量（v1.50）

matrix↔Figma 双向链；runbook 首条真填演练表；Figma 15 matched。见 test-report-v1.50.md 及 PR CI。

### 第151轮增量（v1.51）

closeout↔Figma 交叉；log↔演练表对齐；Figma 17 matched。见 test-report-v1.51.md 及 PR CI。

### 第152轮增量（v1.52）

演练表 C8/log_align；matrix V150 gap 登记；Figma 18 matched。见 test-report-v1.52.md 及 PR CI。

### 第153轮增量（v1.53）

rehearsal 链编排；Figma pending 计划；R21↔open gap 看板；Figma 19 matched。见 test-report-v1.53.md 及 PR CI。

### 第154轮增量（v1.54）

CAND-16 usage 收口；全局 gap 可视化；Figma 20 matched。见 test-report-v1.54.md 及 PR CI。

### 第155轮增量（v1.55）

CAND-17 双字段收口；rehearsal V155 链；Figma **22/22** engineering matched。见 test-report-v1.55.md 及 PR CI。

### 第156轮增量（v1.56）

全局 gap↔dashboard↔matrix 联合门；生产 log 实填彩排；`FIGMA_SIGNOFF_ALL` 阻塞说明文档。见 test-report-v1.56.md 及 PR CI。

### 第157轮增量（v1.57）

三联表与实填 log 工单联动；首条 ENTERED 彩排；gap↔R18 交叉索引。见 test-report-v1.57.md 及 PR CI。

### 第158轮增量（v1.58）

defer V158 挂 v1.57 三联；ENTERED↔log 联席；CAND-14 宽屏 slug 决策。见 test-report-v1.58.md 及 PR CI。

### 第159轮增量（v1.59）

§3 C6↔defer；matrix 17 条目 R18 slug 下钻；triple-gate 同窗。见 test-report-v1.59.md 及 PR CI。

### 第160轮增量（v1.60）

主表 #8 彩排勾选与三联同窗；G4 附录 SHA↔filled log；groups/roles 书面决策。见 test-report-v1.60.md 及 PR CI。

### 第161轮增量（v1.61）

主表 #1–#8 签字路径彩排；R18 narrow-only defer 盘点；G4↔staging 三联 shape。见 test-report-v1.61.md 及 PR CI。

### 第162轮增量（v1.62）

主表 #1–#7↔filled log 彩排；publish-review-narrow 等待决；ENTERED warehouse crossref 彩排。见 test-report-v1.62.md 及 PR CI。

### 第163轮增量（v1.63）

filled log v1.63；主表 #4–#6 shape；narrow 首批 5 条等待决；CONFIRMED warehouse bundle 彩排。见 test-report-v1.63.md。

### 第164轮增量（v1.64）

filled log v1.64；主表 #5 回退生产 shape（签核 PLACEHOLDER）；narrow open 第二批 6 条；team-fill CONFIRMED 与 warehouse 真格式工单同窗彩排。见 test-report-v1.64.md。

### 第165轮增量（v1.65）

narrow open 第三批收尾（余 publish-review-narrow）；主表 #8 与 R21 dashboard 签路径 shape；§3 ENTERED 真格式入库联席彩排。见 test-report-v1.65.md。

### 第166轮增量（v1.66）

publish-review-narrow / narrow batch 收口；主表 #1–#8 生产真签字段模板；ENTERED 台账写入门禁彩排。见 test-report-v1.66.md。

### 第167轮增量（v1.67）

Figma 像素绿子集 + UAT 签收 shape；SRE/平台双签 shape；真 DSN dry-run 台账 shape。见 test-report-v1.67.md。

### 第168轮增量（v1.68）

全局 gap 五项逐项关单彩排；R22 联合 UAT 三场景；生产 apply 前三联 dry-run。见 test-report-v1.68.md。

### 第169轮增量（v1.69）

S5 发布运营清单彩排；真实联合环境挂钩清单；rehearsal-only 闸口。见 test-report-v1.69.md。

### 第170轮增量（v1.70）

R22 真人 UAT 签收 shape 彩排；未签字 production apply 阻断。见 test-report-v1.70.md。

### 第171轮增量（v1.71）

联合环境挂钩 **CONNECTED shape** 彩排；与未签字 apply 闸口同窗。见 test-report-v1.71.md。

### 第172轮增量（v1.72）

R22 真人签收 dry-run 台账；挂钩 shape→LIVE 单独门禁。见 test-report-v1.72.md。

### 第173轮增量（v1.73）

R20 压力/SSE 故障 **测量 shape**（mock）；S5 容量门禁彩排。见 test-report-v1.73.md。

### 第174轮增量（v1.74）

R21 备份/RPO/可观测 **shape 台账**；与 R20 S5 容量门禁同窗。见 test-report-v1.74.md。

### 第175轮增量（v1.75）

R21 **告警 dry-run** 与 **on-call 交接 shape** 台账。见 test-report-v1.75.md。

### 第176轮增量（v1.76）

R20 **正式 SLO 定标 shape** 台账与 **SLO 演练证据门禁**（mock，未团队定标）。见 test-report-v1.76.md。

### 第177轮增量（v1.77）

R21 **备份/RPO 与 R20 SLO 证据门禁同窗复检** 台账与联合门禁（mock）。见 test-report-v1.77.md。

### 第178轮增量（v1.78）

R22 **联合 UAT** 与 **SLO 定标 / pending 签收** 交叉引用台账与门禁（mock）。见 test-report-v1.78.md。

### 第179轮增量（v1.79）

R22 **真人 UAT dry-run** 与 **v1.78 UAT↔SLO 交叉引用同窗复检** 台账与门禁。见 test-report-v1.79.md。

### 第180轮增量（v1.80）

R20 **SLO 团队采纳 shape** 台账与 **同窗 dry-run 门禁**（mock）。见 test-report-v1.80.md。

### 第181轮增量（v1.81）

R21 **SLO 签收 pending** 与 **v1.80 团队采纳 shape 同窗复检** 及联合门禁（mock）。见 test-report-v1.81.md。

### 第182轮增量（v1.82）

D/E `fg_api` 可作为 F/G 默认认知后端；新增 `make dev-de` / `dev-api-de` / `fg-de-smoke`，CI 纳入 D/E 单测与双进程烟测。台账 R11/R12/R19 调至 **开发中**；S2 业务门改为 R12-β/γ 在 D/E 下通过。执行队列见 [fg-de-integration-roadmap.md](./fg-de-integration-roadmap.md)。mockae 降级为契约对照。

### 第183轮增量（v1.83）

R12-β：D/E `rules` 模式注册 `replenishment-gap@v1.1`（`rule.fg.so1002_replenishment`）；Go 集成测试 `fg_de_integration_test.go` 覆盖发布检查→会话→聊天→证据；CI 设 `COGNARA_REQUIRE_FG_DE_TESTS=1`。未签名 internal 探针拒止见 `TestFGDEUnsignedInternalDenied`（R12-γ 种子）。

### 第184轮增量（v1.84）

R11-β：`cognitive.Client` contract capture（`provider: de-fg-api`）、[fg-de-contract-capture-ledger.md](./fg-de-contract-capture-ledger.md)、`validate-fg-de-contract-coverage.py`。R12-γ：`TestFGDERevocationAndIsolation`、`TestFGDEInvalidOrderSkipsCalculation`。R02-β：`r02-de-fg-api-matrix-v1.84.json` + CI 门禁。

### 第185轮增量（v1.85）

R12-δ：D/E `services/discover` 返回与 mockae 对齐的 schema；`TestFGDEServiceDiscoverListsReplenishmentGap`、`TestFGDEModelAgentCallServiceUsesDE`、`TestFGDEExecutionRuleDirectInvoke`。R12-γ：`TestFGDEIncompatibleServiceVersionBlocksRelease`。Capture 扩展 executions/discover。

### 第186轮增量（v1.86）

R12-γ：`TestFGDECognitiveUnreachableBlocksReleaseAndChat`、`TestFGDECognitiveClientTimeout`。R19：`validate_service_arguments`（`service-executions` input_schema）；`TestFGDESO1002NoGapLowQuantity`、`TestFGDEUnknownOrderRejectedByService`。D/E 单测：`test_fg_validation_fixtures.py`。

### 第187轮增量（v1.87）

R12-γ D/E 侧：`TestFGDECallbackUnreachableDeniesSignedCall`、`test_fg_callback_unreachable.py`。`integrated`：`ensure_fg_validation_services` 与 bootstrap 并存；`TestFGDEIntegratedDownstreamSO1002Chain`。R13 种子：D/E `fg_events.py`（usage/audit 回调 + `fg_event_outbox.jsonl` 重试）；`TestFGDEServiceExecutionDeliversUsageToFG`。

### 第188轮增量（v1.88）

R13 F/G 种子：`OutboxEntry` 与轮次同事务审计；`TestTurnPersistCreatesAuditOutboxInSameCommit`。D/E→F/G：capture 门禁扩展 FGX-10/12；[fgx-de-fg-gap-v1.88.md](./fgx-de-fg-gap-v1.88.md)。`fg_de_smoke` 支持 `FG_DE_SMOKE_INTEGRATED=1`。

### 第189轮增量（v1.89）

R13：`FlushOutboxEntries` + 治理 flush 端点；`TestOutboxFlushMarksMirrorDelivered`。R14 种子：D/E `execution-requests/lookup` + service 幂等；`TestFGDEExecutionLookupAfterService`。

### 第190轮增量（v1.90）

R14：D/E cancel 路由 `NOT_SUPPORTED` 契约；R13：`PlanMySQLOutbox` + `cognara-migrate-outbox --check`；治理 outbox 计数 + D/E `healthz.outbox_pending`。

### 第191轮增量（v1.91）

R13：`008_outbox.sql`、`ApplyMySQLOutbox`、`readMySQLApplicationV9`、`cognara-migrate-outbox --apply`；运行时 schema9 outbox 关系读写（append delta）。

### 第192轮增量（v1.92）

R14：`Session.ActiveTurnID` 持久化中断闸门；`TestChatRejectsPersistedActiveTurn` / `TestChatClearsActiveTurnAfterTurn`；stop 清除活跃轮次。

### 第193轮增量（v1.93）

R14 种子：D/E `service-executions` 以 `Idempotency-Key` 作为 `correlation.request_id`；`test_fg_service_correlation.py`。

### 第194轮增量（v1.94）

R13：MySQL schema9 聊天轮次与 audit/outbox 同事务（session writer + `MySQLOutboxTurnCoCommitEnabled`）；`PrepareSchema9IntegrationDB`；专项见 `test-report-v1.94-v1.95.md`。

### 第195轮增量（v1.95）

R14：会话 stop 在清理 `active_turn_id` 后联动 D/E cancel stub，响应 `remote_cancel_status`；`TestStopClearsActiveTurnAndReportsRemoteCancel`。

### 第196轮增量（v1.96）

R13：MySQL schema9 outbox 投递状态补丁（flush 持久化 DELIVERED）；治理 flush 不再仅限 JSON store。

### 第197轮增量（v1.97）

R13：`PlatformURL` + outbox HTTP 投递 `BuildAuditMirrorInboundEvent`（producer G）；`POST /internal/v1/audit-events` 摄入与回执；治理 flush 两阶段避免自调用死锁；`TestOutboxFlushHTTPDeliverAuditMirror`；契约 capture 含 fg-callback audit-events。

### 第198轮增量（v1.98）

R14：D/E 对已完成执行 `NO_OP_ALREADY_COMPLETED`；stop 识别该状态；`test_fg_execution_cancel_completed.py`。

### 第199轮增量（v1.99）

R13：双实例共享 store 投递验收 `TestOutboxFlushDeliversToSecondInstanceSharedStore`（`PlatformURL` 指向 peer，非本进程回环死锁路径）。

### 第200轮增量（v1.100）

R14：`fg_in_flight` + `CANCEL_RECEIVED`；cancel `Idempotency-Key` 重放（`fg_cancel`）；`service-executions` 同步窗口内 in-flight 登记。

### 第201轮增量（v1.101）

R13：`StartOutboxWorker` + `COGNARA_OUTBOX_FLUSH_INTERVAL_SEC` / `COGNARA_PLATFORM_URL`（`cognara-dev`）；`TestOutboxWorkerFlushesPendingMirror`。

### 第202轮增量（v1.102）

R13/R21：`GET /ready` 返回 `outbox_pending`；`TestReadyIncludesOutboxPendingCount`。

### 第203轮增量（v1.103）

R13：`GET /internal/v1/delivery-receipts/{event_id}` + `POST governance/outbox/reconcile`；`TestOutboxFlushDeliversToIsolatedPeerStore`（独立 store）。

### 第204轮增量（v1.104）

R21：`COGNARA_OUTBOX_PENDING_MAX` → `/ready` `status: DEGRADED`；`TestReadyDegradedWhenOutboxPendingExceedsMax`。

### 第205轮增量（v1.105）

R14：`fg_cancel_intent` + lookup `cancel_intent_recorded`；`test_fg_cancel_intent_lookup.py`。

### 第206轮增量（v1.106）

R13：worker/flush 后自动 reconcile 快照；治理 `outbox` 与 `runtime-status` 输出 `delivery_reconcile`。

### 第207轮增量（v1.107）

R21：`COGNARA_OUTBOX_RECONCILE_FAIL_READY=1` → peer 回执缺口时 `/ready` DEGRADED。

### 第208轮增量（v1.108）

R14：cancel 先判 in-flight；`DE_FG_VALIDATE_DELAY_MS` / `optional_validate_delay`（联调/压测窗口种子）。

### 第209轮增量（v1.109）

R13：`GET /internal/v1/outbox-metrics`（服务 Bearer：`outbox_pending` / `outbox_delivered` / `ingress_receipts_g` / 可选 `delivery_reconcile` 字段）；`TestOutboxMetricsAfterFlush`。

R13：producer **G** 独立 store 镜像 **DUPLICATE** 不重复追加 audit（`TestProducerGMirrorDedupOnIsolatedPeer`）；清理 `server.go` 重复 receipt 分支。

R14：lookup **UNKNOWN** + 请求体 `execution_id` 命中 cancel intent → `CANCEL_INTENT_RECORDED`（`enrich_lookup` hints；`test_fg_cancel_intent_unknown.py`）；`fg_cancel_intent` 运行时读取 `config.DATA_DIR`。

### 第210轮增量（v1.110）

R13/R21：reconcile 发现 peer 回执缺口（`missing` / `unreachable`）时自动 upsert 治理异常 `gov-outbox-delivery-reconcile`（`DELIVERY_RECEIPT_GAP`）；无缺口时自动将同 ID 异常置为 `RESOLVED`；flush/worker 与手动 reconcile 共用 `syncReconcileException`（`TestReconcileGapOpensGovernanceException`）。

### 第211轮增量（v1.111）

R14：`DE_FG_ASYNC_ABORT=1` 时 in-flight cancel 返回 **`CANCEL_ACCEPTED`** 并写协作式中止信号（`fg_abort_signal`）；`optional_validate_delay(target_id)` 分片 sleep 检测信号并抛 `EXECUTION_ERROR`（`abort_reason=cancel_signal`）。F/G stop 将 `CANCEL_ACCEPTED` 映射为 `remote_cancel_status=ACCEPTED`。`test_fg_async_abort.py`。

### 第212轮增量（v1.112）

R13：`GET /internal/v1/outbox-metrics?format=prometheus` 输出 OpenMetrics 文本（`cognara_outbox_*`）；`TestOutboxMetricsPrometheusText`。

### 第213轮增量（v1.113）

R21：`GET /api/v1/cognitive/runtime-status` 增加 `observability`（outbox 指标路径、worker 间隔、reconcile 快照字段）；`TestRuntimeStatusObservabilityHints`。`ontoexec/README.md` 补充 `DE_FG_*` 联调变量说明。

### 第214轮增量（v1.114）

R14：`DE_FG_ASYNC_TASKS=1` 启用 `POST/GET/POST-cancel /internal/v1/async-tasks`（`SERVICE_EXECUTION` 后台队列、`recommended_poll_interval_ms`）；共享 `fg_service_invoke.execute_service_execution`；`invocation_purpose` 覆盖 async 路径；`test_fg_async_tasks.py`。

### 第215轮增量（v1.115）

R13/R21：outbox worker 记录 `last_tick_at` / `last_tick_delivered` → `runtime-status.observability.outbox_worker`；`docs/development/outbox-worker-operations.md` 运维手册。

### 第216轮增量（v1.116）

R13：outbox worker **单 leader** 种子——`COGNARA_OUTBOX_WORKER_LEADER_ID` 静态选主；`COGNARA_OUTBOX_WORKER_MYSQL_LEASE=1` 时 MySQL `GET_LOCK` 包裹 flush；`runtime-status.observability.outbox_worker` 增加 `instance_id` / `skipped_ticks`；`TestRunOutboxFlushAsLeaderRespectsStaticLeader`。

### 第217轮增量（v1.117）

R14：`test_fg_async_tasks_e2e.py` 在仓库 data plane 上跑真实 `execute_service_execution`（async 队列 → `SUCCEEDED` + `replenishment-gap@v1.1`）。

### 第218轮增量（v1.118）

R13：MySQL outbox worker lease 争用测试（`TestOutboxWorkerLeaseExclusiveUnderContention`、`TestMySQLOutboxWorkerLeaseSkipsSecondFlushWhileHeld`，`COGNARA_REQUIRE_MYSQL_TESTS=1`）；JSON store no-op lease 冒烟。

### 第219轮增量（v1.119）

R21：[`outbox-worker-production-leader.md`](outbox-worker-production-leader.md)（K8s / StatefulSet 实例 ID、lease、单副本 pin）；`test_fg_async_tasks_idempotent.py`（同 Idempotency-Key 重复 submit）。

### 第220轮增量（v1.120）

R14：`execution-requests/lookup` 支持请求体 `async_task_id` hint → `IN_PROGRESS` / `COMPLETED` / `CANCELED`（`enrich_lookup_from_task`）；`test_fg_async_task_lookup.py`。

### 第221轮增量（v1.121）

R13：`TestMySQLDualHostOutboxWorkerLeaseSoak` — 两 `OpenMySQL` 连接、共享投递面、`MYSQL_LEASE` 下交付且 `skipped_ticks` 争用；`mysqlSchema9Fixture` 返回 DSN。

### 第222轮增量（v1.122）

R14：async 成功后 **`execution-requests/lookup` 按 idempotency_key 返回 `COMPLETED`**（与 `execute_service_execution` / `save_completed` 对齐）；`test_fg_async_task_idempotency_lookup.py`。

### 第223轮增量（v1.123）

R14：`async_task_id` hint 在任务 **FAILED** 时 lookup 返回 `FAILED` + `error`；`test_fg_async_task_lookup_failed.py`。

### 第224轮增量（v1.124）

R13：MySQL schema9 **HTTP 聊天轮次** → audit/outbox 同事务 → 后台 outbox worker → 独立 peer 镜像入库；`TestMySQLTurnCoCommitOutboxWorkerE2E`；`scripts/outbox-mysql-co-commit-worker-harness.sh`、`make check-mysql-outbox-e2e`。

### 第225轮增量（v1.125）

R13：同上链路后治理 **`outbox/reconcile`** 对 peer 回执 `matched>=1`、无 `missing`；`TestMySQLTurnCoCommitOutboxWorkerReconcileE2E`。运维手册补充 MySQL 验收命令。

### 第226轮增量（v1.126）

R13/R21：`cmd/cognara-prepare-schema9` + `scripts/outbox_mysql_dev_smoke.py`（双 cognara-dev：MySQL producer + JSON peer → chat → `/ready` `outbox_pending=0`）；`make outbox-mysql-dev-smoke`。

### 第227轮增量（v1.127）

R12/R13：`fg_de_smoke.py` integrated 模式补 **SO1002 全链**（release-check → chat → 治理 usage 增长；D/E `healthz.outbox_pending=0`）；CI 独立步骤 + `make fg-de-smoke-integrated`。

### 第228轮增量（v1.128）

R13/R21：`outbox_mysql_dev_smoke` 纳入 **fg-validation**（复用 `/tmp/cognara-dev` + `cognara-prepare-schema9`）；脚本支持 `COGNARA_RUNTIME_BINARY` / `COGNARA_PREPARE_SCHEMA9_BINARY`。

### 第229轮增量（v1.129）

R19：`test_so1002_multi_material_rows_at_target_350`（四行物料缺口表 + 336.6 摘要）。R21/runbook：`collect-runbook-smoke-summary.py` 汇总 **schema9 outbox worker** 专项 pass/fail/skip。

### 2026-11-23 增量：R19 独立订单与 R12 撤权回归

SO1003 integrated 仓库 SQL 专项已加入：独立成品/库存/日期、SO1002 对照、未知订单、
同键换订单冲突、首次撤权拒绝、缓存重放撤权拒绝。新增临时目录/独立进程入口，
以 `FG_DE_CHECK_INTEGRATED_ORDERS=1 make check-de` 可选启用，CI 单独执行。
修复 FG 幂等冲突错误码未注册导致断言，以及服务缓存命中绕过当前 service.invoke 的问题。

本次是 D/E 代码+仓库 SQL、SQLite C2 和 F/G 回调夹具；不等于 Go 双进程、真实 C2/SSO
或生产数据库验收。测试证据见 [R19 专项报告](test-report-r19-integrated-orders-20261123.md)。

### 2026-11-23 增量：R14 异步任务隔离

异步任务持久记录绑定可信租户/用户/应用、服务引用及请求摘要；提交重放、轮询、取消和
async_task_id恢复先校验归属与当前service.invoke。任务和服务执行ID使用完整主体与键，
同主体换载荷409，其他主体访问404，旧无归属任务不自动认领或重提。
真实E→D调用的子任务ID也使用可信主体/完整键命名空间，防止两个用户同键串用子执行缓存。
21项新增专项与既有40项、独立订单7项全部通过；R14仍为开发中。
证据见 [R14专项报告](test-report-r14-async-isolation-20261123.md)。

### 2026-11-24 增量：PR #184 测试隔离审查修复

异步安全夹具同时隔离config.DATA_DIR和按值导入路径的fg_idempotency.DATA_DIR，
避免合成完成记录写入开发者执行缓存。新增两个独立进程回归，分别验证缓存不存在时
不创建文件、缓存存在时逐字节保留；修复前均失败、修复后通过。已接入本地及CI门禁。
本地40+23+7共70项通过，R02矩阵通过；不以测试数推导产品完成度，R14仍为开发中。
证据见 [测试隔离修复报告](test-report-async-fixture-isolation-20261124.md)。

**下一项**：模型多工具检查点的逐条lookup与续推理、同步D/E残留、MySQL/多实例恢复及缺数据/退役版本矩阵；
完整F/G+D/E双进程和生产门禁仍按原计划单独验收。


### 2026-11-24 增量：R14 无异步ID执行恢复授权

执行完成记录新增可信租户/用户/应用与资源动作绑定；普通lookup返回结果前重新判权，
服务检查service.invoke，直接指标检查execution.invoke与asset.context.read，
纯输入规则检查execution.invoke。完整主体不匹配或旧记录缺少绑定返回404；
其他主体查不到记录返回UNKNOWN。请求摘要严格校验，授权通过后才返回同键摘要冲突。
普通lookup忽略调用方执行ID提示，仅使用可信记录关联取消意图；UNKNOWN禁止盲重放。
19项恢复专项、原23项异步安全与隔离、40项既有门禁、8项独立订单共90项通过，
另9个subtests与R02矩阵通过。R14仍开发中，未替代双进程和生产验收。
证据见 [恢复授权测试报告](test-report-r14-recovery-authorization-20261124.md)。


### 2026-11-24 增量：R14 执行取消归属、撤权与幂等隔离

直接执行与服务执行取消入口先校验可信记录归属及当前资源权限，再读取取消缓存或写信号。
运行中的服务新增完整主体/服务资源绑定；未知、跨主体、旧无绑定或错误入口ID均404。
取消缓存按可信完整主体和入口哈希隔离，同键换已授权目标409；旧全局缓存不复用。
复用R14恢复授权检查，直接指标包含asset.context.read；服务子执行中止指向所属服务。
新增27项取消安全专项与真实订单取消回归，本地40+69+9共118项及9个subtests通过，
R02矩阵通过。更新旧取消夹具为可信记录并隔离数据路径，未放宽本地或CI门禁。
R14仍开发中，未完成运行中断恢复、生产原子幂等与多实例取消持久一致性验收。
证据见 [取消授权报告](test-report-r14-cancel-authorization-20261124.md)。


### 2026-11-24 增量：剩余任务执行计划与R14异步中断恢复

新增统一执行计划，覆盖剩余任务、外部依赖和逐批退出标准，替换第7节陈旧PR47执行入口。
本轮异步队列启动独占检查并核对遗留任务；只有可信完整完成记录可恢复结果，其他任务
标记FAILED且禁止自动重跑。启动前取消与工作线程认领互斥，任务文件原子替换。
文件独占锁延续到已接受worker退出，防止第二实例把仍运行的任务误判中断。
新增19项启动/退出/缓存绑定/权限/取消/落盘专项，本地40+88+9共137项、9个subtests
及R02矩阵通过。R14未整项关闭，下一批为Go Turn和同步执行中断恢复。
报告见[test-report-r14-async-restart-20261124.md](test-report-r14-async-restart-20261124.md)。


### 2026-11-24 增量：R14-1B Go服务轮次恢复第一切片

基线PR188。Go验证服务调用前保存可信恢复凭据，响应丢失后保留活动轮次，
新增会话recover接口沿原键只查询D/E；确认原成功后以活动Turn作CAS提交原消息与审计。
未知结果、撤权、旧无凭据记录不清锁、不重跑；停止接收也不释放未知轮次。
浏览器会话输出隐藏内部恢复凭据；并发恢复防止重复消息/成功事件。
JSON/SQLite存储重开与重建Go宿主、Mock及真实D/E分别测试，未将存储重开冒充Go硬kill。
R14仍开发中，后续为硬退出、模型多工具日志及真实MySQL/多实例恢复。
详细证据见[test-report-r14-go-turn-recovery-20261124.md](test-report-r14-go-turn-recovery-20261124.md)。


本轮最终验证：完整平台Go竞态回归通过（含实际D/E进程），新增7项顶层恢复测试及组合
子场景；D/E 141项与9个subtests、R02矩阵通过。真实数据库DSN缺失的专项未验收。
同步修复stop委托上下文/稳定取消幂等键，以及PR188完成缓存损坏导致启动失败的审查问题。


### 2026-11-24 增量：R14 Go实际SIGKILL与关系会话恢复凭据修复

独立Go子进程在真实D/E完成前后两个边界被SIGKILL，使用同端口/同数据目录重启。
JSON/SQLite四场景验证只读恢复、原轮次/消息、无业务/用量/成功事件重复；未知结果仍阻止新聊天。
修复PR189审查指出的MySQL变更检测漏掉ActiveTurnID/PendingServiceTurn；四项SQL层
回归固定时间字段，基线均失败、修复后通过。真实MySQL schema5重开专项已加入但无DSN未执行。
没有增加生产故障注入入口，不据此关闭R14的模型多工具及生产多实例验收。
证据见[test-report-r14-hard-exit-20261124.md](test-report-r14-hard-exit-20261124.md)。


本轮最终：完整平台Go竞态（含真实D/E及四个SIGKILL场景）全部通过；D/E 141项及
9个subtests、R02矩阵通过。MySQL真实库重开专项无DSN跳过，R14不整项关项。


### 2026-11-24 增量：R14模型工具持久检查点

复用Engine增加RecordCall端口，服务与指标执行在发送前落STARTED，响应后落
RESPONSE_RECEIVED/UNCERTAIN；未确认结果或持久化失败时不继续派发，保留活动Turn。
Session检查点绑定可信发布和消息；仅随正常消息/审计事务清除，不向浏览器输出凭据。
MySQL新字段比较与克隆同时更新，新增模型检查点SQL落盘三场景，基线均失败、修复后通过。
正常双工具、响应丢失、重新打开存储与重复请求阻止分别测试；模型是协议夹具，D/E有真实进程验证。
R14仍开发中：本轮不实现自动重跑或模型轮次自动恢复，不以只保存最后一个工具结果当完整恢复。
证据见[test-report-r14-model-tool-journal-20261124.md](test-report-r14-model-tool-journal-20261124.md)。


PR191最终验证：执行环境恢复后重新执行完整平台Go竞态，runtime/API/applications等全部通过，
包含模型检查点、真实D/E及SIGKILL；D/E 141项与9个subtests、R02矩阵通过。
R14本轮完成持久检查点第一切片，逐条lookup/续推理、模型硬退出与生产MySQL/多实例仍待。


## 2026-11-24 增量：R14模型工具逐条查询

基线PR191/main@e938f5e。本批新增所有者专属的tool-executions/lookup，只从服务端
检查点沿原委托/原键/原摘要查询服务和指标执行，返回顺序及提供方状态，隐藏内部凭据和结果。
全列表先授权，远端查询后再次检查撤权与轮次变化；无可信凭据或上游异常不推断成功。
COMPLETED不等于业务SUCCESS，也不触发模型续推理或新聊天；原活动轮次保持受控。
接口实现与测试覆盖存储重开、Mock/真实D/E、服务/指标、重复查询、未知状态、撤权及异常响应。
R14仍开发中，下一切片为模型上下文持久化及安全续推理、模型硬退出、同步D/E残留处理；
真实MySQL/多实例依赖专项环境。不根据本批接口或测试数量重新计算产品完成百分比。
证据见[test-report-r14-tool-lookup-20261124.md](test-report-r14-tool-lookup-20261124.md)。

PR192最终本地验证：完整平台Go竞态（含真实D/E、SIGKILL及本批查询）通过；D/E 141项与9个subtests、R02矩阵通过。真实库专项无DSN未验收，R14继续开发中。


## 2026-11-24 增量：R14同步D/E遗留执行处理

基线PR192/main@ded4838。本批处理同步服务执行的遗留in-flight记录：独占运行锁、
同步请求/异步worker租约、启动转INTERRUPTED、异常保留UNCERTAIN、同原键拒绝重复派发。
取消检查原归属/当前权限后，对未知执行返回409且不重放历史受理响应或发送中止信号。
新增进程内同键互斥和认领后完成缓存复查，日志原子写入/损坏保守停止；部署说明已同步。
查询仍沿原完成缓存，UNKNOWN保持禁止重试；Go原活动轮次不解锁。
本批不关闭R14：模型上下文/安全续推理、直接D日志、真实MySQL及生产多实例恢复仍待。
证据见[test-report-r14-sync-de-restart-20261124.md](test-report-r14-sync-de-restart-20261124.md)。

本批最终本地验证：完整平台Go竞态（包含真实D/E退出/重启）通过；D/E 156项与9个subtests、R02矩阵通过。R14仍开发中，真实数据库及多实例依赖不变。


## 2026-11-24 增量：R14直接D执行检查点

基线PR193/main@66850aa。本批将同一同步日志认领机制用于直接D请求；仅完成缓存
落盘后清除，否则保留UNCERTAIN，启动将遗留RUNNING转INTERRUPTED。原键重提409，
换发布/Turn不绕过；内部请求ID不冒充执行ID，未知lookup仍不授权重跑。
同时补齐指标首次/缓存读取前的asset.context.read和完成缓存并发写入互斥。
新增真实uvicorn SIGKILL两场景，在D执行前及D已完成/F/G缓存未保存时分别退出，
重启后拒绝重派发，平台执行数分别保持0/1。协议与README、门禁和专项记录已更新。

| R14切片 | 当前状态 |
|---|---|
| 异步验证队列重启识别 | 已实现并专项验证 |
| Go单服务轮次恢复/Go实际SIGKILL | 已实现，JSON/SQLite及真实D/E验证 |
| 模型工具持久检查点与逐条查询 | 已实现；模型为协议夹具 |
| 同步服务与直接D遗留执行防重派发 | 已实现，真实D/E进程退出/重启验证 |
| 模型上下文持久化和安全续推理 | 待开发，不能自动将最后工具结果当结论 |
| 模型轮次硬退出、真实MySQL与多实例恢复 | 待专项环境和验收，R14保持开发中 |

证据见[test-report-r14-direct-journal-20261124.md](test-report-r14-direct-journal-20261124.md)。

本批最终本地验证：完整平台Go竞态及真实D/E通过；D/E 172项与9个subtests、R02矩阵通过。R14仍开发中，不以测试数换算总体完成率。


## 2026-11-24 增量：R14已完成模型答案准备态

基线PR194/main@f6d9944。本批在模型引擎正常完成后、最终消息提交前持久保存准备态答案，
recover在当前授权与原轮次/发布/资源绑定全部有效时只提交原答案，不重新调用模型或D/E。
原工具未知、没有最终答案、中间推理未完成的轮次仍409；不通过清锁或重跑解决。
准备态从读取/列表/改名隐藏；恢复保留原disable_title，CAS和事务内复核防止重复消息/审计。
MySQL快照深拷贝与SQL落盘专项同时扩展；真实库环境尚未齐备，不据本地SQL关闭生产验收。

本批覆盖消息提交失败后存储重开、JSON检查点导入恢复、Mock/真实D/E，以及实际Go模型
服务SIGKILL后重启提交已保存答案。模型均为HTTP协议夹具，未验收商业模型效果。
R14中“已完成答案准备态提交恢复”已实现；“未完成推理上下文/安全续推理”和对应中途
硬退出、生产MySQL/多实例仍待。完整证据见[test-report-r14-prepared-model-answer-20261124.md](test-report-r14-prepared-model-answer-20261124.md)。

PR195最终本地验证：完整平台Go竞态（含准备态保存失败、实际模型宿主SIGKILL/真实D/E）通过；D/E172项与9个subtests、R02矩阵通过。R14保持开发中，未完成推理上下文及真实MySQL/多实例仍待。


## 2026-11-24 增量：R14工具边界的受限模型续答

基线PR195/main@1778320。本批适配原模型客户端，在工具结果已齐、下一次模型请求前保存
普通文本上下文和资源/原结果绑定；模型失败或宿主中断后，可通过recover发起工具禁用的
单次最终说明，最多3次持久尝试。原业务不重跑，新工具要求拒绝；说明完成后复用准备态
和原消息/审计事务，状态/授权在发模型前及提交前复核。
原生上游Resume专用于审批/协作挂起，本批不直接用于崩溃重放，也不修改固定上游源码。
新增业务调用先废弃旧续答边界；带专有思考签名、多模态或不完整上下文不允许本路径恢复。

R14现有能力：异步/同步/直接执行中断识别、原业务查询、已完成答案提交，以及工具结果
边界的受限续答。仍待：任意中间阶段/多轮新工具继续、特殊模型协议、真实商业模型及
生产MySQL/多实例恢复租约。受限最终说明不等于完整Agent运行快照恢复。
证据见[test-report-r14-bounded-model-continuation-20261124.md](test-report-r14-bounded-model-continuation-20261124.md)。


2026-11-25 PR196最终核验：完整平台Go竞态（含实际中断后受限续答）通过；D/E172项与
9个subtests、R02矩阵通过。历史消息权限依赖也纳入续答授权；未知来源旧消息不进入可恢复
上下文，快照写失败不能通过模型重试绕过。R14新增受限工具边界续答，不关闭一般多轮工具
恢复、特殊协议和生产MySQL/多实例验收。


## 2026-11-25 增量：R14恢复阶段持久租约

基线PR196/main@328bac4。本批在原受限模型续答前持久认领90秒租约，与尝试预算同事务。
两个恢复宿主共享事务存储时，有效租约阻止第二次模型请求；到期接管使用新ID，迟到工作
不能提交旧答案或清除新租约。失败仅释放自身租约，准备态/新业务调用按原规则清除旧租约。
新增双Store/双Server共享SQLite争用、到期接管/旧请求迟到、损坏字段、失败释放及恢复中
实际SIGKILL专项；MySQL关系会话四种租约字段独立变更落盘及schema5重开用例同步扩展。

R14新增恢复阶段持久互斥与结果提交隔离；仍待生产MySQL、多实例完整业务/原始聊天运行
租约、混合版本部署及一般多轮工具恢复。测试共享SQLite不替代已选MySQL生产方案验收。
证据见[test-report-r14-resume-lease-20261125.md](test-report-r14-resume-lease-20261125.md)。

本批最终本地验证：完整平台Go竞态（恢复阶段SIGKILL、双宿主争用与迟到响应隔离）通过；D/E172项与9个subtests、R02矩阵通过。R14仍开发中，生产MySQL与原始聊天完整运行租约等依赖不变。


## 2026-11-25 增量：R14原始聊天运行租约

基线PR197/main@789230b。聊天开始持久认领90秒原运行租约，每10秒续期；续期失败或
所有权丢失取消原上下文，模型/业务派发/快照/准备态/消息提交检查同一所有权。
恢复阶段先拒绝仍有效的原运行租约，到期后才允许沿可信旧上下文接管，旧宿主不能继续
派发业务或提交迟到答案。跨宿主stop不能直接释放原活动轮次；读取/列表/改名隐藏租约。
有未知业务凭据仍保留活动Turn，无可信凭据仍不自动解锁。

新增心跳实际续期、失去所有权取消、共享SQLite跨宿主恢复/聊天/stop争用、迟到答案与
未派发工具隔离。原Go硬退出矩阵补上运行租约到期条件；真实模型宿主退出后先验证有效
租约阻止恢复，再在测试中推进期限验证接管。真实MySQL字段落盘/重开用例同步维护。
R14新增原始运行与恢复阶段隔离；生产MySQL、跨机时钟/混合版本及全业务多实例等仍待。
证据见[test-report-r14-chat-run-lease-20261125.md](test-report-r14-chat-run-lease-20261125.md)。

本批最终本地验证：完整平台Go竞态（原聊天心跳/接管/旧工作隔离和Go/D/E实际退出矩阵）通过；D/E172项与9个subtests、R02矩阵通过。R14仍开发中，生产MySQL、多机时钟/混合版本和全业务水平扩展等尚待。


## 2026-11-26 增量：R14首次业务调用前中断恢复

基线main@b922059。本批为新聊天引入内部日志协议版本租约，事务内确认到期且没有
任何工具/服务凭据时，recover返回ABANDONED_BEFORE_EXECUTION并释放原Turn。
允许新请求，不自动重放原请求，不将未知执行状态认定为未执行。旧版本、未知版本及
存在任何持久调用记录仍保守阻断或走既有恢复。旧模型迟到不能派发业务或覆盖新消息。
新增协议边界与JSON/SQLite真实SIGKILL专项，更新接口和测试证据。
R14状态保持开发中；真实MySQL、生产多实例、混合版本与一般多轮工具续跑仍未验收。
详见test-report-r14-predispatch-recovery-20261126.md。


## 2026-11-26 增量：R11/R12/R19资产上下文与指标就绪

基线PR200。本批修复真实D/E对chip-gap-metric虚假READY：所有上下文级别均NOT_READY，
直接请求也在派发前503拒绝；integrated开关不代表这个桥接指标已接通。
上下文请求/响应按冻结Schema收紧，非法输入400、授权通过后未知资产404、撤权/回调故障403，
失败不签发回执、不执行业务。新增Python契约及真实Go/D/E签名回调测试并纳入门禁。
详见test-report-r11-r12-r19-asset-context-20261126.md。
R11/R12/R19仍部分交付；真实指标桥接、回执消费、退役/版本/超时矩阵继续待验收。
R14及真实MySQL、生产多实例等既有未完成项不因本批测试通过而关闭。


## 2026-11-26 增量：R13本地事件队列防丢与重启重试

基线PR201。本批修复D/E事件队列并发入队被重试回写覆盖、直接写文件中断损坏问题。
单运行实例内按独立队列ID合并投递结果，保留网络期间新增事件；写入采用原子替换，
旧格式投递前迁移，损坏文件/落盘失败保持原文件。实际SIGKILL验证HTTP成功到本地
确认间退出后，重启仍沿原event_id重试。专项纳入make check-de。
R13保持部分交付，不以本地文件持久化代替远端消费、真实MySQL同事务或多实例验收。
证据见test-report-r13-outbox-concurrency-20261126.md。R11/R12/R19、R14等既有开放项不变。


## 2026-11-26 增量：R13接收回执校验

基线PR202。本批完成发送端EventReceipt校验：必须原事件ID及ACCEPTED/DUPLICATE，
不再将任意HTTP成功当作接收确认。错误回执保留原事件，沿原ID有限重试。
新增27项Python专项，以及审计/用量×JSON/SQLite真实Python→Go接收去重与重启验证。
相关接口说明、门禁及test-report-r13-event-receipts-20261126.md同步更新。
R13仍部分交付：初次入队事务缝隙、真实MySQL同事务、生产多实例及生产消费验收未关闭。


## 2026-11-26 增量：R13完成事件组预投递持久化

基线PR203。审计和用量完成事件在首次网络回调前原子入队，避免发送审计后退出导致
用量事件未留存。落盘失败不发回调；投递复用原事件ID、严格回执、有限退避和去重。
新增7项专项，含真实HTTP/独立进程在两次回调间SIGKILL、重启后两条原事件重试。
任务、接口和测试证据同步更新，见test-report-r13-completion-event-pair-20261126.md。
R13仍部分交付：业务成功到首次入队事务缝隙、真实MySQL同事务、生产多实例仍未关闭。


## 2026-11-26 增量：R13后置确认失败与业务成功隔离

基线PR204，处理其P2审查：事件组已持久入队后，投递/确认回写故障不再阻止成功结果
缓存，避免同键重试被误标不明执行。首次入队失败仍传播，完成缓存本身落盘失败仍
保守阻断。队列原记录保留，恢复后沿原ID投递，日志只给出pending告警。
新增7项专项及发送进程重启/真实HTTP验证，已纳入门禁；任务、接口和测试报告同步。
证据见test-report-r13-post-enqueue-failure-20261126.md。R13仍部分交付，生产验收项不变。


## 2026-11-26 增量：R13/R21重试耗尽可观测

基线PR205。新增D/E队列总数、可重试/退避/耗尽计数和独立投递状态，修正
pending=0掩盖耗尽失败记录的问题。损坏/不可读返回503 UNAVAILABLE，不伪报空队列。
联调检查只在CLEAR且完整整数计数全零时通过；健康探针不投递、不改记录、不泄露内容。
新增17项Python专项与真实D/E HTTP验证，并更新运维材料。详见
test-report-r13-r21-outbox-metrics-20261126.md。R13/R21仍部分交付，生产告警、
逐事件恢复、真实MySQL与多实例待验收；既有R14等开放任务不变。


## 2026-11-26 增量：R13/R21只读事件排障

基线PR206。新增本机CLI按状态分页查询队列元数据，默认仅显示耗尽记录，不输出
原始事件主体/认证头，不投递、不写盘、不迁移旧记录。补齐目录路径不应被误报空队列。
新增21项Python专项及实际CLI调用，Go真实D/E健康验证扩展目录故障。运维示例、
接口边界与test-report-r13-r21-outbox-inspect-20261126.md同步更新。
R13/R21仍部分交付，恢复工具/生产告警/真实MySQL/多实例等未关闭，既有R14任务不变。


## 2026-11-26 增量：R13/R21空闲事件重试

基线PR207。新增显式配置启用的D/E定时事件投递，默认关闭，空闲时也能按原队列
投递；复用有限次数、退避、严格回执及接收去重。生命周期停止信号避免继续派发下一条，
排空期间保留运行锁，防止新实例抢占目录。13项专项与真实Go/D/E无业务请求投递验证
纳入门禁，配置/关闭语义同步更新。详见test-report-r13-r21-event-worker-20261126.md。
R13/R21仍部分交付，真实MySQL/生产多实例/身份告警及首次入队事务缝隙保持开放。


## 2026-11-26 增量：R13/R21事件凭据轮换

基线PR208。事件发送改用当前服务令牌，不固定使用旧队列认证；新记录不保存传输
认证头，旧记录在正常写入或有效配置投递前原子清理。缺配置不回退旧令牌，迁移
失败不发回调，健康/CLI仍只读。13项专项及真实Go JSON/SQLite重启投递测试纳入门禁。
运维轮换步骤与test-report-r13-r21-event-credentials-20261126.md同步更新。
R13/R21仍部分交付；R09企业身份/生产轮换、MySQL同事务、多实例等验收项不变。


## 2026-11-26 增量：R20/R13/R21每轮事件批量上限

基线PR209。D/E每轮flush默认最多20次HTTP尝试，可设1—200；成功/失败均计入，
未来重试和耗尽记录不占名额。积压与并发新事件保留原ID，下一触发/tick继续；
完成事件组先持久化，不保证同轮全部发送。无效配置启动失败。新增12项Python专项
及真实Go/D/E分轮排空验证，配置/接口边界/测试报告同步更新。详见
test-report-r13-r20-r21-event-batches-20261126.md。此切片完成，整体仍部分交付；
全文件内存、HTTP耗时、生产容量SLO、MySQL同事务及多实例未由此验收。


## 2026-11-26 增量：R09服务认证缺配置默认拒绝

基线PR210。G内部服务认证与可信trace统一拒绝空/纯空白服务令牌及重复认证头；
委托Sign/Verify拒绝空签名密钥。认知客户端、镜像投递与回执探测缺必要认证配置
时在HTTP之前失败，保持队列失败语义，防止已配置peer退化成本地成功。事件
继续仅使用服务身份，原回执/去重不变。新增认证专项及实际HTTP回调回归。详见
test-report-r09-service-auth-default-deny-20261126.md。

R09由关键开发未闭环推进为部分实现；不是共享生产身份方案已验收。SSO发行方、
audience/角色映射、真实撤销和轮换及R10/R15/R22仍开放。R01专项/R04设计完成、
R05—R08代码待整体验收的口径不变，仍有20个一级任务未关闭，本批不减少关项数。


## 2026-11-26 增量：R09演示身份显式启用

基线PR211。API Server新增AllowDemoIdentities，默认false；所有受保护浏览器
路由默认401，在存储和业务体解析前拒绝。cognara-dev通过既有--demo显式传入，
浏览器测试夹具明确启用，服务接收专用peer不启用。启用后仅接受单个既有Bearer
演示凭据，裸字符串和重复头拒绝，角色/租户隔离及内部ServiceAuth保持分离。
新增API边界和实际开发宿主进程测试，接口/运维与专项报告同步更新。R09仍部分
实现；SSO/JWT提供方与真实身份验收、R10/R15/R22不变，仍有20项一级任务未关闭。


## 2026-11-27 增量：R13/R20/R21对端HTTP请求期限

续接PR213草稿，为Go事件镜像发送和回执probe增加每次10秒子context，保留调用方
较早期限/取消，返回时释放子context。超时不当成功回执，不重放业务或修改原事件
身份；已存在的reconcile聚合期限不变。新增3项专项、8个子场景并补请求结束释放
断言，环境恢复后的门禁证据记录于
test-plan-r13-r20-r21-peer-http-deadline-20261126.md。该切片不代表整轮flush时限、
生产容量SLO或R13/R20/R21整项验收，一级未关闭任务仍20项。


## 2026-11-27 增量：R13 G镜像原事件回执校验

基线PR213。G audit.mirror与冻结EventReceipt对齐：仅HTTP200、原event_id及
ACCEPTED/DUPLICATE；拒绝未知/重复成员、错误类型、多值和过大/截断回执，
不跟随重定向、不回显对端正文。错误回执按既有失败退避保留原记录。新增30种
边界、重定向及JSON/SQLite发送存储重开后原ID重试验证；实际G接收去重一次。
范围/接口/运维和test-report-r13-g-mirror-receipt-20261127.md同步。R13本批切片
完成后整体仍部分交付，真实MySQL、首次入队事务缝隙及生产SLO继续待验收；
20个一级任务未关闭，不用专项数量推导总体完成率。


## 2026-11-27 增量：R13/R21对账回执与重复缺口

基线PR214。对账probe核对现有查询响应的原event_id、PRESENT与producer=G，
404为missing，非法响应/其他状态为unreachable；不随重定向派发或回显正文。
错误回执不能计matched或清告警。补齐RESOLVED后再次缺口自动OPEN，保留
人工ACKNOWLEDGED、租户隔离及版本更新。33种协议、6阶段真实API流程、
3种状态与重定向专项纳入回归，见test-report-r13-r21-peer-reconcile-20261127.md。
本批切片不代表R13/R21整体验收；生产MySQL、SLO/多实例/UAT待，20项一级
未关闭口径不变。


## 2026-11-27 增量：R13/R21对账单次取样

续接PR216，将公开对账的汇总/明细改为一次本地快照、每条符合条件记录的一次
对端观察共同生成，避免状态变化与并发新增造成同一响应矛盾。保留过滤/SKIPPED、
返回字段和后台调用入口。新增3项专项并对照修改前代码复现失败；修复后专项
通过，最终门禁见test-plan-r13-r21-reconcile-snapshot-20261127.md。该切片不
关闭R13/R21整项；20个一级任务仍未关闭，真实MySQL/多实例/SLO/UAT待验收。


## 2026-11-27 增量：R13/R21取消后的部分投递进度

基线PR216。取消后不再派发下一条事件；HTTP路径用独立5秒持久化context保存
已尝试结果，未尝试/孤立/并发新增记录保留。提交失败不返回正的delivered，
保存后仍返回调用方取消。自动对账取消时不启动或发布新观察，避免误改告警。
新增5项专项：四种存储/回执组合、预取消、落盘失败、自动对账取消边界；
修改前组合确定性失败，修复后回归证据见
test-report-r13-r21-outbox-cancel-progress-20261127.md。该切片不关闭整体R13/R21；
20个一级任务未关闭，真实MySQL、生产停机/多实例/SLO和UAT继续待验收。


## 2026-11-27 增量：R13/R21 worker退出与存储关闭顺序

基线PR217。本轮在已有取消保存部分进度基础上，增加每次worker启动的完成通道，
开发宿主取消后等待当前tick退出再关闭Store；同步更新既有测试宿主清理顺序。
新增禁用/预取消、空闲取消、JSON/SQLite有效回执落盘前阻塞的退出专项，并扩展
自有cognara-dev进程SIGTERM回归。完成通道表示线程已退出，不代表本次所有写入
成功或队列清空；存储错误仍按既有状态记录，原事件ID重试规则不变。

详见test-report-r13-r21-worker-drain-20261127.md。R13/R21整项未关闭，仍有20个
一级任务未关闭；生产MySQL、多实例、正式宿主、停机SLO及UAT仍须真实验收。


## 2026-11-27 增量：R20/R21 worker租约释放与错误分类

基线PR218。修复MySQL会话锁在父context取消后无法释放却回到连接池的问题：
原连接独立context清理，确认RELEASE_LOCK=1才复用，无法确认则ErrBadConn丢弃；
获取异常也丢弃不确定连接。获取锁的0值占用与数据库故障分别记录，后者不再
当普通跳过。清理失败保留callback错误及已提交投递计数，不重复业务或重置事件。

新增6项Store和4项worker专项、旧代码失败对照及完整门禁，见
test-report-r20-r21-mysql-lease-cleanup-20261127.md。SQL驱动夹具验证不替代真实
MySQL；无专用DSN，本轮不新增该项通过记录。R13/R20/R21仍部分交付，一级
未关闭仍20项；正式多实例、身份/模型、生产停机SLO和UAT继续待验收。
