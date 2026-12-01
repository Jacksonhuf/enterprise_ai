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
| R02 | P1 | 完整页面与API验收映射 | 对本节后的每个F/G设计条目、启用配置页及既有API登记源码、测试、截图或缺口；路由/Tab/Drawer不重复计数；逐项给出Mock/真实状态 | F/G，冻结现有范围 | 2–3 | 部分实现：当前 matrix v1.45（17条目、50个R18 slug、24个唯一API）+CI；API逐项匹配Go路由注册并清除不存在的restore/session/settings路径；16条R02门禁在未设置PYTHONUTF8的Windows环境全部通过，读取统一UTF-8、输出ASCII并修复drilldown旧slug；3个已核对Figma节点已有机器可校验路由/角色/视口/状态映射并纳入`test:cognara`；新增7路由/37焦点真实键盘矩阵并修复登录身份选择器可访问名称；应用/构建/资产/服务/治理身份四类/授权/服务状态/公共配置/设置分区/编辑器/模型配置/发布历史/聊天/详情23路由68种1280状态（含前端403零请求及API 403清空）已截图并修复空态误叠加，但全页面状态矩阵、node-id、人工读屏、Figma签收和真实环境仍待 |
| R03 | P0 | 偶发UI生命周期异常根因未确认 | 保留pageerror失败门禁；复现时记录调用栈并修复；抽屉/Tab/后退/快速导航回归；不能仅因一次通过宣称根治 | F/G；PR39诊断保留 | 1–3 | 部分完成：PR40修复RadioGroup卸载后测量且最终CI通过；新增无node_modules可运行的4项生命周期离线门禁；独立Chromium上下文覆盖5次迟到审计离页释放、6次治理Drawer后退/前进、5次发布Drawer后退到概览、5次嵌套恢复Dialog后退和5次设置未保存后退/前进，26/26通过且无pageerror；已复现并修复发布Drawer及恢复Dialog在Tab路由变化后残留，其他Drawer、慢网、真实身份与生产交互仍开放 |
| R04 | P0 | MySQL业务关系模型与迁移设计 | 应用、草稿、发布、授权、会话、消息、异常、用量、设置逐表说明租户键/索引/CAS/事务；明确审计原子性、导入导出、旧格式升级、回退策略；兼容原API | F/G；现有schema1/2 | 2–3 | 设计已验收（2026-12-01）：关系模型设计覆盖全部要求域、租户键/索引/CAS/事务、审计原子性、导入导出、旧格式升级与回退；实施和生产门禁分别由R05–R08/R20–R22承担 |
| R05 | P0 | 应用/草稿/发布/检查拆表 | 真实MySQL升级和重启；不可变快照、检查版本绑定、并发草稿409、发布原子性与租户隔离；旧快照迁移前后API等价 | R04，F/G | 3–5 | 代码完成且本地隔离MySQL 8.4应用6项R20矩阵通过；生产运维apply、真实双主机与R20正式登记仍开放 |
| R06 | P0 | 授权与租户范围拆表 | 主体/资源/操作/范围索引；创建去重、撤销幂等；并发授权与撤销正确；事务失败无部分审计/授权 | R04，F/G | 2–4 | 代码完成且本地隔离MySQL 8.4授权授撤/竞态API矩阵通过；生产双主机与ops signoff仍开放 |
| R07 | P0 | 会话/消息/Turn拆表 | 按租户/应用/用户/会话分页；重启完成结果重放；撤权后脱敏；并发写无丢失；迁移对账 | R04，F/G | 3–5 | 代码完成且本地隔离MySQL 8.4 Session/消息重放/撤权脱敏与2项显式R07用例通过；生产多机重启和迁移对账仍开放 |
| R08 | P1 | 异常/用量/设置拆表及锁收敛 | 筛选分页、异常CAS、配置CAS、用量去重等价；移除对应聚合整段更新；真实MySQL多进程并发及慢查询证据 | R04–R07，F/G | 3–5 | 代码完成且本地隔离MySQL 8.4异常/settings CAS、usage分页/去重与治理explain矩阵通过；生产慢查询、多机并发和apply仍开放 |
| R09 | P0 | 共享生产身份方案与接入点 | 与团队明确SSO/JWT发行方、audience、租户/角色映射、撤销及密钥轮换；验证身份只能显式demo启用；缺失配置默认拒绝 | F/G实现端口；共享身份团队提供约定 | 2–3 | 部分实现：服务认证缺配置默认拒绝、身份失败401 AUTHENTICATION_REQUIRED、演示身份显式启用、可信principal类型/租户格式及执行application绑定已补；共享SSO/JWT提供方、真实撤销/轮换仍待对齐 |
| R10 | P0 | 真实登录/用户/组/角色接入 | 使用共享身份源；过期/错aud/跨租户/撤销拒绝；组变化影响授权；UI不把演示固定列表当真实身份；退出清理 | R09，身份团队+F/G | 3–5 | **开发中**：已完成共享身份目录适配（`IdentityDirectory` 接口、`MemoryIdentityDirectory`、`HTTPIdentityDirectory`）、JWT `groups`/`jti` 解析与目录实时同步（缺失/停用/跨租户/错误 fail-closed）、`GET /api/v1/cognitive/auth-mode` 与 `POST /api/v1/cognitive/logout`（撤销 `jti` 及主体退出前令牌并写 `identity.logout` 审计）；治理列表/授权与 `canUse`/`canUseContext` 实时读取租户用户组，移除隐式 `"all-users"` 回退；前端登录页按服务端认证模式切换（`shared_sso` 隐藏演示账户、`unconfigured` fail-closed、`demo` 仅显式开启可用）、治理授权抽屉动态读取目录主体、退出时调用后端撤销并清理 `sessionStorage`/`localStorage`/最近应用缓存与会话状态；Go `-race`、前端 172 项单元与 13 项静态门禁、生产构建及真实 Chromium E2E 均已通过（见 `test-report-r10-shared-identity-login-groups-20261201.md`）；真实企业 IdP/SSO 联调与生产 UAT 仍待外部环境 |
| R11 | P0 | A–E契约与输出Schema冻结 | 逐操作核对当前契约、错误码、分页、版本、幂等、超时与输出字段；拒绝未知能力；变更需版本化；维护HTTP捕获验证 | F/G+D/E；以 fg_api 为联调基线 | 2–3 | **开发中**：主路径已由 D/E 实现；发现、FGX-03/05正式分页响应/错误信封、FGX-04资产上下文正式响应/错误信封、FGX-07服务执行正式POST响应与错误信封、FGX-06直接执行正式成功/错误响应、FGX-06/07请求ID强制、FGX-08证据正式响应与错误信封、FGX-09正式受权查询与错误信封、FGX-06/07/08/09意外异常安全信封、FGX-14恢复lookup正式UNKNOWN响应/错误信封及请求ID强制、FGX-17引用验证正式响应/错误信封、FGX-11运维状态正式响应/错误信封、成功服务输出Schema、PARTIAL真实原因fail-closed、直接执行兼容Profile/载荷分支/max_rows/timeout、F/G与原生写路由有限JSON/深度、400请求体验证/request_id错误信封、metric回执本地持久化/turn/release关联绑定、取消原因入口及Go兼容追踪字段成对约束已严格校验；lookup、直接/服务cancel与operations status已纳入普通D/E和ABC catalog同一capture门禁；正式`ExecutionRequest`与兼容Profile的`rule_ref/asset_ref/preconditions/correlation_context`差异已由机器门禁固定，联合冻结仍OPEN；11个合同测试和漂移脚本已统一使用`referencing.Registry`；2026-11-29 F/G聊天已支持EMPTY无数据与PARTIAL真实原因，禁止误报完整成功；capture扩展与FGX差异冻结见roadmap R11-β；2026-12-01新增运行时兼容冻结v1，18个正式操作+3个异步扩展、16条D/E路由、5条Go操作及请求/成功/错误Schema、请求ID、幂等和证据均纳入门禁；正式ExecutionRequest Profile仍为唯一OPEN项 |
| R12 | P0 | 真实A–E调用与权限链验收 | 目录→配置引用→发布→会话→执行→证据追溯完整真实链；双身份和权限/范围；403/撤权/退役/超时/不可用；不用Mock替代真实通过 | demo 身份可启 R12-α；生产身份仍依赖 R09 | 3–5 | **开发中**：双进程烟测+CI；identity/authorization本机真实TCP回调成功/拒绝/fail-closed已补；2026-11-29本机真实F/G+fg_api integrated已覆盖 release-check→会话→SO1002→EvidenceResponse→usage→outbox，Chromium `--cognitive-url` 真实D/E通过；R12-γ已补撤权/不可达/超时零消息/usage/outbox副作用、EMPTY/PARTIAL业务终态及403/503/504浏览器故障矩阵；生产SSO/G1、真实A/B/C/商业模型与联合UAT仍待 |
| R13 | P0 | 关键事件持久待发送与有限重试 | 业务提交与outbox同事务；幂等事件ID；可恢复重试、退避上限、失败可查；成功业务不因投递失败伪报回滚；接收方回执区分本地入库 | R04及R11；F/G发送端，A–E接收端协作 | 3–5 | **开发中**：schema9 co-commit + worker 端到端专项；本地 outbox 读写锁、事件载荷有限值/64层深度校验、稳定事件身份、服务完成与直接执行SUCCESS两阶段恢复、event_id去重及同ID异内容冲突失败关闭、本机真实TCP 429/DUPLICATE/无效回执/8次耗尽矩阵已补；直接执行SUCCESS/EMPTY/PARTIAL/FAILED均先与完成缓存保存再入队；真实MySQL同事务、跨进程单机租约、强制终止后锁释放，以及本轮隔离MySQL 8.4 co-commit/worker/reconcile harness（73.335秒）已验；2026-12-01补齐无D子执行ID的PARTIAL/FAILED服务完成事件，使用稳定service_execution_id生成event_id且不伪造execution/evidence，可信主体和ID缺失时fail-closed；多机/生产回执与SLO仍待 |
| R14 | P0 | 运行中断恢复与取消语义 | Turn状态持久化；进程中断后可识别未完成状态；明确续执行/失败恢复策略，禁止盲重放有副作用调用；停止接收与远端取消区分；重复取消幂等 | R07、R11；复用Go Runtime | 3–5 | **开发中**：恢复/取消归属与撤权、异步中断识别、取消幂等、请求ID/错误信封和前端权威状态投影已补；Go Turn SIGKILL恢复已在真实D/E下通过JSON/SQLite/MySQL schema9；RUNNING异步服务任务HTTP取消后协作中止并进入CANCELED已通过同进程与独立uvicorn网络进程；2026-12-01选择回归14项本地用例通过；随后在main@b71e4c2补跑真实D/E SIGKILL，原跳过的4项和JSON/SQLite提供方调用前后矩阵均通过（5个顶层用例、6个子用例），已提供 make check-r14-hard-exit；2026-12-01续答检查点改为按已持久化执行凭据计数，允许资产发现/上下文读取后安全恢复，并校验transcript执行调用数、顺序资源、RESPONSE_RECEIVED和请求摘要；任意多轮新工具继续、生产G1、跨主机、多实例原子恢复、TLS与联合UAT仍待 |
| R15 | P0 | 上游Go主宿主集成验证 | 将当前平台适配器接入正式容器/Session/消息/路由装配；必要编译和回归通过；无效应用上下文不降级普通问答；不复制第二套Runtime | R05、R07、R09，F/G | 3–5 | **开发中**：已完成正式DI容器装配（`RegisterFormalPlatformFromEnv` + `HostBrowserIdentityResolver` + `ResourceCleaner`优雅关闭）、`/api/v1/cognitive/*`全量路由挂载（GET/POST/PUT/DELETE + RBAC自检）、全部原生Session/消息变更路由的`session_<24hex>`防泄漏守卫，以及真实`cmd/server`二进制`COGNARA_FORMAL_ENABLED=true`生产配置fail-closed启动+多租户隔离+独立`/internal/v1/*`回调监听+SQLite重启持久化联调门禁（`make check-host-formal-live`与`make check-host-session-live-fg`全过）；真实外部A/B/C、MySQL、TLS多实例与联合UAT仍待R22 |
| R16 | P0 | 真实模型与秘密配置验收 | 配置一个选定商业模型的真实凭据引用；连接/流式/取消/超时/限流/失败真实测试；秘密不返回前端与日志；供应商用量缺失时明确未知 | F/G；有效模型端点/凭据 | 2–3 | 待外部联调：本机loopback TCP已验证两阶段意图/自然回答、当前Authorization、JSON模式、无用户委托头；严格JSON/1MiB上限/空密钥零调用/固定错误脱敏专项通过。真实商业模型鉴权、流式/取消/限流/质量、秘密轮换与用量仍待 |
| R17 | P1 | 启用能力的Go组件接入 | 逐项选择MCP/网页搜索/文档读取/存储/向量/队列/Skills中首期实际需要项；复用Go组件；有权才执行、参数校验、超时、脱敏、真实连接；未启用保持明确禁用 | R09、R16；每个提供方单独验收 | 每项2–4 | 待范围确认，不能承诺全部移植 |
| R18 | P1 | 全页面视觉与交互验收 | 逐页对照当前Figma/UI规范；角色导航、蓝色主题、字体/间距/密度、左下账户、无架构编号；空/错/加载/拒绝/窄屏/键盘；截图差异闭环 | R02，F/G；当前设计文件 | 3–5 | 开发中：50抽页、静态/单元门禁通过；真实F/G Go宿主经WSL CGO构建并由Chromium完成13路由、50抽页、聊天/发布/授权/恢复及分类范围/账户切换/取消焦点状态回归；CAND-08/10已有独立宽/窄抽页，个人资料/通用偏好有宽/窄基线，治理表窄屏可聚焦横向滚动并支持方向键/Home/End；50/50像素基线在阈值内；159项前端测试、类型检查、3459模块构建及bundle预算通过；三个已映射Figma节点已只读复核，四组Tab/单页展示仍待设计确认；其余逐页node-id/人工像素签收、真实SSO/A-B-C/MySQL多实例、读屏与联合UAT仍开放 |
| R19 | P1 | 供应链验证数据扩展 | 增加无缺口/多物料/无权限/退役版本/缺数据等可重复夹具；记录来源、脱敏与预期值；规则计算正确，模型不编数字；真实数据与合成数据分开 | R11；D/E `rules` 模式 | 2–3 | **开发中**：SO1002 四物料表、无缺口/非法订单、输入缺失/边界、无权限/退役、NULL值/缺行、超时/PARTIAL门面、无pytest真实SQL订单核心链、服务/直接执行HTTP 403/429/502/504、G1 obligations不可下推fail-closed及C2/G1本机真实TCP超时/3xx/结构畸形已补；ROW_FILTER已有`eq`值与授权集合无交集时拒绝、同属性多个过滤条件全部参与交集，且失败时原始payload无部分修改；2026-12-01新增真双进程故障矩阵（Go F/G ↔ 真实uvicorn `fg_api`/`api` ↔ 真实loopback HTTP G1/C2与`upstream.db`）8组29项竞态全通过，并修复`d2.dispatch`透传`principal_context`、U-06结构化`columns`归一化、`PurchaseOrder`列名映射致`/healthz`假降级及`task_result.schema.json`缺少`EXECUTION_TIMEOUT`四处真实跨进程缺陷；合成数据明确与真实数据分开；真实外部C2/G1提供方与未冻结的ROW_LIMIT/TIME_WINDOW obligation类型仍待 |
| R20 | P0 | 多实例、容量与故障测试 | 两个Go实例共享MySQL；并发CAS/幂等/撤销一致；压力、连接池、SSE中断和依赖故障；记录测量值，与团队约定SLO对照；未约定不编造达标 | R05–R08、R13–R16 | 3–5 | 开发中：双 HTTP 矩阵、continue-stream 重放和完整 schema8 故障矩阵已通过；修复 SQL 读锁串行化与请求级全量重建后，消息历史 32/64/96-worker 为 0.17/0.51/0.64 秒，48并发`/ready`通过；最新main完整平台Go race（API 67.946秒）及两个Cognara命令通过；2026-12-01隔离MySQL 8.4重跑应用域6项R20（113.115秒）和API域43项R20（766.785秒）全通过；生产多机网络、正式压力/SLO、TLS与联合UAT仍待 |
| R21 | P0 | 生产部署/备份/恢复/可观测性 | 常规容器+入口/MySQL方案；健康/就绪、指标、日志关联、配置校验；数据库备份还原演练、升级失败演练、运维说明；RPO/RTO待团队定标后实测 | R08、R13、R20；运维协作 | 3–5 | 部分实现：容器/运维材料、健康门禁、关键本地快照、OpenMetrics及隔离MySQL快照矩阵已通过；真实MySQL全量备份/PITR与升级失败演练已验；Prometheus firing经Alertmanager送达本地webhook，并验证指标恢复后的resolved通知；D/E Native API已迁移到FastAPI lifespan并保留启动失败关闭；前端依赖审计由14 high/3 moderate/2 low降至全等级0漏洞，KaTeX升级0.18.2、Mermaid升级12.4.0并完成浏览器运行时与41页像素回归；生产MySQL迁移、停机窗口、跨主机恢复、RPO/RTO、生产Alertmanager HA/抑制静默/值班确认、生产SLO与自动回退仍待，Cloudflare继续暂停 |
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

当前代码入口已推进至PR #338/main@598f86f；R01专项已验收、R04设计完成，R05—R08代码完成待生产验收。PR #328合并后完成D/E全量回归三轮验证，并修复损坏完成缓存阻塞启动的问题；PR #329/#330补齐R11恢复/取消/状态捕获及正式请求差异门禁；PR #331修复固定上游bootstrap假完整；PR #333统一合同校验到referencing.Registry；PR #334迁移FastAPI生命周期；PR #335–#337收紧ROW_FILTER授权交集与失败原子性；PR #338完成完整平台Go race审计。该结果不改变各R任务的生产验收状态。剩余工作顺序、依赖和关项标准统一见[2026-11-24执行计划](remaining-delivery-execution-plan-20261124.md)。以下R05 A—D队列和旧快照保留为历史记录，不作为当前执行顺序。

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


## 2026-11-28 增量：R02跨平台校验与当前门禁复核

基线main@7d018c7。R02/R18的三个核心只读校验入口原使用系统默认编码读取
UTF-8 JSON、TypeScript与源码，在Windows默认GBK下会于解码阶段失败。
本批仅为这些入口显式声明UTF-8，不改变矩阵、路由、R18 slug、缺口或验收规则。
在`PYTHONUTF8=0`下R02 17条目/41 slug、R18 41抽页及3个共享壳豁免均通过；
297个JSON fixture解析、Python `compileall`及R02 D/E linkage也通过。

远端`main`最近10次validation均为failure；当前提交的作业在
`runner_id=0`、无runner名称、无执行步骤状态下结束，属CI启动基础设施阻塞，
不能当作代码门禁通过。Go、pytest、前端依赖及真实MySQL/PostgreSQL环境本机
均不可用，相关门禁未执行。R02字段/Figma/真实模型与A–E缺口、R18视觉交互
及20个一级未关闭任务口径不变。证据见
[test-report-r02-cross-platform-validation-20261128.md](test-report-r02-cross-platform-validation-20261128.md)。

开放Issue #199仍将F/G Go + A–E Python双后端是否正式采用列为待决事项。
当前代码和本计划虽按该协作形态运行，但不将“双后端”升级为CONFIRMED；
本批不调整架构、目录或跨后端职责。


### 2026-11-28 增量：R14跨平台运行锁与资源生命周期

同日继续处理D/E本地Journal的Windows兼容缺陷。原`fcntl`无条件导入使异步提交、
in-flight、取消和恢复路径在Windows不可用；现改为Linux `fcntl.flock` /
Windows `msvcrt.locking`的同一非阻塞排他锁适配，并验证重复worker租约在关闭前
继续保护数据目录。异步任务新增worker跟踪与最长6秒关闭等待，超时worker保留租约，
阻止新实例提前接管。`store.py`的SQLite连接由只提交事务改为退出时始终关闭。

Windows既有环境运行全部非pytest D/E unittest：本功能切片54项通过；
继续合入R19、R13与R21后扩展至131项全通过，并在将`ResourceWarning`提升为错误后
连续3轮131/131通过；
新增同步/异步排他锁、worker租约、同键重复提交和数据库文件释放回归。
异步任务文件读取纳入与原子写入相同的可重入锁，100次写/100次读专项连续10轮
通过，消除Windows读者与`os.replace`偶发`WinError 5`竞争。
完成缓存同样补齐锁内读取；取消请求、中止信号、取消意图改为锁内读改写及
临时文件+fsync+原子替换，三类并发专项各连续10轮通过。
平台库、场景库、上游库的连接均在事务退出时关闭，SQLite未关闭警告消失，
仅剩第三方Starlette弃用提示。证据见
[test-report-r14-cross-platform-lock-20261128.md](test-report-r14-cross-platform-lock-20261128.md)。
Linux flock分支、pytest事故注入、Go、真实MySQL/多实例和浏览器门禁未执行，
R13/R14/R20/R21整体状态不变。


### 2026-11-28 增量：R19输入缺失与数量边界

沿用现有`rules`模式和服务`input_schema`，补充目标数量缺失、订单缺失、空对象、
未知订单以及1/100000合法、0/100001非法边界。所有缺字段路径均返回
`INVALID_REQUEST`，不将缺失数量默认为0，也不生成推断业务数字。
`test_fg_validation_fixtures.py`共8个测试方法通过；SO1002合成夹具来源边界不变。
真实上游缺行/缺列/超时、无权限和退役版本HTTP矩阵仍开放，R19继续保持开发中。
同日补充函数级授权拒绝和退役服务门禁：两者均在`E.invoke`前返回
`AUTHORIZATION_DENIED` / `CAPABILITY_UNAVAILABLE`，并断言无业务副作用；
`test_fg_validation_fixtures.py`共10个测试方法通过。另补
`POST /internal/v1/service-executions` HTTP矩阵：授权拒绝403、退役503且业务
零副作用；限流429、执行错误502、F/G回调超时504，
`test_fg_r19_http_matrix.py`共5项通过。
真实F/G回调与双后端进程仍未接入。
另用临时SQLite上游表验证`work_centers.overtime_cost_rate=NULL`：加班成本指标和
规则均返回`value=null`并报告缺字段，不将NULL默认为0、不批准成本约束；
并补工作中心缺行：指标不可用、规则拒绝。`test_fg_validation_fixtures.py`
增至17项。服务超时保留不确定认领并阻止原键重提；PARTIAL保留原因并可按原键
只读复用，不重执行业务；E原生CONTINUE_WITH_PARTIAL验证一步成功/一步失败时
输出保持PARTIAL及完整失败证据。真实网络与双进程故障矩阵仍待。合并前述
跨平台、缺值、R13 outbox锁与R21健康/错误输出保护后，全部非pytest D/E测试
131项连续3轮通过。
证据见[test-report-r19-missing-input-20261128.md](test-report-r19-missing-input-20261128.md)。


### 2026-11-28 增量：R13 outbox存储层自保护

将event outbox的`_load_outbox/_save_outbox`读取与原子写入锁下沉到私有函数，
现有已持锁调用通过RLock重入。新增两写者各20条、单读者100次snapshot的并发测试，
校验40条唯一记录及pending=40，连续10轮通过。该切片不改变事件契约、有限重试、
首次入队顺序、网络投递和G消费边界；首次入队事务缝隙、真实MySQL/多实例、
生产告警与SLO仍开放，R13整体不关闭。证据见
[test-report-r13-outbox-store-lock-20261128.md](test-report-r13-outbox-store-lock-20261128.md)。
完成事件投递新增可选稳定`service_execution_id`，真实D/E调用据此生成
`audit-<id>`/`usage-<id>`及相同correlation；专项验证原执行身份不被随机值替换。
真实`execute_service_execution`成功路径测试确认其将同一执行ID传入事件投递。


### 2026-11-29 增量：R21 outbox健康失败关闭

新增`/healthz`的本地outbox损坏和权限错误回归：两者均返回503 DEGRADED/
UNAVAILABLE，不输出伪造pending计数、本地路径、凭据或事件内容，原损坏文件
保持不变。该测试纳入完整D/E非pytest门禁；生产指标告警、真实MySQL/多实例、
备份恢复和SLO仍未验收，R21不关闭。证据见
[test-report-r21-health-outbox-20261129.md](test-report-r21-health-outbox-20261129.md)。
健康接口不再返回`DE_FG_URL`原值，只暴露`g1_url_configured`布尔状态；
未认证响应不泄露回调地址或服务令牌。
同日修复开发/诊断/执行入口的负limit绕过：`/dev/raw`限制1–200，
`/upstream/v1/tables`由请求校验限制1–200，D1的limit/timeout必须为正，
关系与图适配器防御性拒绝负limit；新增`test_fg_limit_bounds.py`。
上游表详情查询先校验安全标识符并由`sqlite_master`确认存在，再使用数据库返回的
实际表名；恶意引号、空格和不存在表均拒绝，覆盖见
`test_fg_upstream_table_safety.py`。
数据库枚举到的特殊表名统一通过标识符转义；包含双引号的表名计数测试通过。
上游状态/构建失败原因改为固定摘要，成功状态只暴露目录名而非绝对路径。
底层文档检索top_k、场景采样limit、上游表详情limit也拒绝非正值，
避免内部直接调用绕过HTTP层边界。
C2非法JSON/非对象响应返回安全ExecutionError并保留adapter标识，不回显正文；
G1非法/非对象响应继续固定拒绝。
证据清理端点默认403，仅在`DE_ADMIN=1`且days为0–3650时调用；
负留存期、超大留存期和默认关闭路径均有回归。
上游zip解包增加128文件、25MiB单文件、100MiB总量限制，拒绝加密/空名/重复
basename，先完整校验后用临时文件+fsync+原子替换写入。
校验失败不创建输出目录；文件数、单文件和总量限制均有边界测试。
C2/G1外部HTTP响应增加2MiB/64KiB上限，超限分别失败关闭，不进入业务传播。
F/G授权回调响应增加64KiB上限，超限返回403且业务零执行。
原生健康接口不再返回C2/G1 URL，只暴露配置布尔值。
事件回执响应增加1MiB上限，超限不解析JSON、不确认DELIVERED。
zip导入拒绝Windows设备名、控制字符、非法字符及尾随点/空格。
zip basename按casefold去重，避免Windows大小写不敏感路径冲突。
D3证据plan字段纳入递归脱敏，客户名/电话等不再原样落证据。
合法zip解包正向路径验证SQL/README输出及无临时文件残留。
服务定义/发布/弃用/退役与证据清理统一要求`DE_ADMIN=1`，默认403。
D3凭证类字段改为全量掩码，业务敏感字段仍保留首尾。
秘密字段覆盖API key、私钥、DSN、数据库URL、连接串、Cookie和session token。
D1底层执行约束拒绝字符串/布尔型limit/timeout，避免隐式类型转换。
异步服务提交复用同步幂等键256字符边界，在写任务前拒绝超长键。
取消接口可选幂等键复用同一长度边界，在读取执行记录前拒绝。
恢复lookup公共入口严格校验key长度和sha256 64位小写digest。
async_task_id要求字符串及atask_+24位小写hex，字段存在即校验。
上游SQL列名/主键标识符白名单和DDL转义已补，主键括号后尾串拒绝。
zip与现有解包文件内容不同时不静默复用，显式冲突且保留旧文件。
SO1002规则底层拒绝字符串/布尔/浮点数量，不做隐式int转换。
同步service_ref要求对象与非空字符串ID，非法类型在E调用前拒绝。
同步执行门面直接调用也校验body对象及幂等键长度，先于授权和业务派发。
D2、D总兜底和异步worker的未预期异常改为固定安全摘要，不传播原始异常文本；
私有路径、token和password注入测试均通过。证据见
[test-report-r21-error-redaction-20261129.md](test-report-r21-error-redaction-20261129.md)。


### 2026-11-29 增量：R11发现接口请求契约

按`contracts/api/fg-ae-v0.3.json`的`DiscoverAssetsRequest`与
`DiscoverServicesRequest`补D/E内部路由入口校验。此前`limit`会接受字符串和布尔值，
`cursor`会接受数字，未知字段被静默忽略；服务发现缺少`channel`时还会静默填入默认值，
与冻结Schema及“显式INTERNAL_APPLICATION渠道”不一致。该批仅收紧现有请求边界，
不改变资源目录、授权规则、分页顺序、响应结构或跨模块职责。

认证通过后先校验请求对象；未知字段、错误类型、检索词超过256字符、游标超过2048
字符、分页非整数或不在1—100、非法资产类型、空/超长`domain_ref`及缺少服务
`channel`均返回400`INVALID_REQUEST`，且在资源授权检查和目录筛选前结束。分页底层
同时拒绝隐式类型转换，避免内部直接调用绕过HTTP Schema。合法空资产过滤对象、
资产类型过滤和显式服务渠道仍返回原分页结果。

新增5个unittest方法、26个非法请求/分页子场景及合法回归。专项及受影响的内部路由、
边界、回调失败测试19项通过；全部55个非pytest模块在`ResourceWarning`提升为错误后
连续3轮`183/183`通过，四项契约门禁、`compileall`、`pip check`及`git diff --check`
均通过。pytest、真实F/G双进程、A目录权威和真实数据库仍未在本批执行，R11整体
保持开发中。证据见
[test-report-r11-discovery-contract-20261129.md](test-report-r11-discovery-contract-20261129.md)。


### 2026-11-29 增量：R11服务执行请求契约

同步服务执行内部路由此前仅检查`service_ref`，冻结`ServiceExecutionRequest`要求的
显式`INTERNAL_APPLICATION`渠道、服务参数对象及完整关联上下文由下游隐式接受。
本批按OpenAPI在认证与Idempotency-Key检查后、资源授权和服务查询前校验
`service_ref/channel/arguments/correlation_context`，并拒绝未知字段、错误类型和
超过128字符的引用/关联ID。合法请求原样交给既有服务门面，不改变服务定义、
执行控制、幂等摘要、证据或事件身份。

Go现有资产、聊天和Runtime调用点均携带这四个区块，无需新增默认值或修改跨后端
协议。测试同步更新R19 HTTP和同步恢复夹具，新增2个unittest方法覆盖13类非法请求
及合法透传；受影响专项40项通过。全部55个非pytest模块连续3轮`183/183`通过，
四项契约门禁及静态检查通过。Go未在本机编译，pytest风格矩阵未执行，R11保持
开发中。证据见
[test-report-r11-service-execution-contract-20261129.md](test-report-r11-service-execution-contract-20261129.md)。


### 2026-11-29 增量：R11引用验证请求契约

`references/validate`此前仅做非空判断，字符串引用列表、非对象条目、超长或错误类型
字段可能在遍历时产生500或进入授权检查。本批按冻结`ReferenceValidationRequest`
和`PinnedReference`补认证后入口校验及门面直接调用防护：1—100条引用；每条只允许
ASSET/SERVICE及1—128字符ID/版本，可选contract_revision；draft_revision和用途
必填；未知字段拒绝。错误请求在资源授权前返回`INVALID_REQUEST`，合法请求仍逐项
判定VALID/DENIED/VERSION_INCOMPATIBLE并保持原响应。

新增3个unittest方法覆盖完整非法矩阵、直接调用前置拒绝及合法BLOCKED响应。受影响
26项通过；全部55个非pytest模块连续3轮`183/183`通过，四项契约门禁与静态检查均
通过。直接`/executions`仍存在需联合处理的正式Schema差异，本批未单边改变Go调用
或契约。R11保持开发中。证据见
[test-report-r11-reference-validation-contract-20261129.md](test-report-r11-reference-validation-contract-20261129.md)。


### 2026-11-29 增量：R11异步服务任务请求契约

异步任务提交此前只检查操作名和部分service_ref，缺少同步执行已要求的channel、
arguments与完整correlation_context。现复用`ServiceExecutionRequest`，在剥离可选
异步operation字段后校验完整服务请求；错误请求在任务所有者解析、服务授权、幂等
任务写入、租约获取和worker启动前返回`INVALID_REQUEST`。

保留现有异步行为：operation省略时仍默认`SERVICE_EXECUTION`，显式值仅支持该操作；
幂等键范围、任务ID、请求摘要、轮询、取消、恢复和worker执行参数不变。更新所有既有
异步测试夹具以符合正式服务请求。新增2个unittest方法覆盖11类非法请求及合法worker
透传；受影响异步/执行/R19专项22项通过。全部55个非pytest模块连续3轮`183/183`
通过，四项契约门禁与静态检查通过。证据见
[test-report-r11-async-service-task-contract-20261129.md](test-report-r11-async-service-task-contract-20261129.md)。


### 2026-11-29 增量：R11取消请求原因契约

FGX-15/16取消入口此前完全忽略JSON请求体，正式`CancelRequest`必填的
1—256字符`reason`既未校验也未进入取消处理。现认证后先校验取消请求；缺失、
空值、非字符串、超长原因、错误追踪字段及任意未知字段在查找完成记录、
重新判权、写取消意图或生成幂等响应前返回`INVALID_REQUEST`。

当前Go stop除reason外还发送session_id/message_id。为不破坏现有链路，D/E兼容
这两个1—128字符可选追踪字段并拒绝其他额外字段；正式v0.3 `CancelRequest`仍只
声明reason且additionalProperties=false，该扩展差异需联合更新契约，不在本批
单边修改OpenAPI或Go。响应状态继续使用已记录的实现补充枚举。

新增2个unittest方法，对两个取消入口覆盖16个非法HTTP场景及2个认可载荷。
受影响取消/恢复/R19专项19项通过；全部55个非pytest模块连续3轮`183/183`
通过，四项契约门禁与静态检查通过。R11/R14保持开发中。证据见
[test-report-r11-cancel-request-contract-20261129.md](test-report-r11-cancel-request-contract-20261129.md)。


### 2026-11-29 增量：R21异步任务存储健康失败关闭

`DE_FG_ASYNC_TASKS`启用后，运行期间异步任务JSON损坏此前可能仍由`/healthz`
返回UP，掩盖提交/轮询不可用。现在健康探针在功能启用时只读加载任务文档；
内容损坏、权限错误、根节点非对象或任一任务记录非对象均返回503 DEGRADED及
`async_task_store_status=UNAVAILABLE`。功能关闭时返回DISABLED且不读取该文件，
可用队列返回AVAILABLE。

严格化`fg_async_tasks._load`的根对象和记录对象形状检查，使同一损坏不会只在
健康接口出现不同解释。探针不修复、不重写、不迁移文件，也不返回路径、任务主体、
凭据或原始异常。新增3个健康测试方法，覆盖4种损坏内容、权限错误及关闭不读取；
健康/异步/锁17项通过。全部55个非pytest模块连续3轮`183/183`通过，四项契约
门禁与静态检查通过。生产告警、备份恢复、真实MySQL/多实例和SLO仍未验收，
R21保持部分交付。证据见
[test-report-r21-async-task-health-20261129.md](test-report-r21-async-task-health-20261129.md)。


### 2026-11-29 增量：R21同步日志与完成缓存健康失败关闭

同步执行日志`fg_in_flight.json`和可信完成缓存`fg_idempotency.json`此前只在
业务路径读取；运行期间损坏后，`/healthz`仍可能返回UP。现在两者纳入只读健康
检查，分别暴露`sync_journal_store_status`和`completion_cache_status`：
文件有效为AVAILABLE，损坏、不可读、根节点非对象或记录非对象为UNAVAILABLE。

完成缓存`_load`同步加强所有记录必须为对象；同步日志原有形状检查继续复用。
健康响应任一关键存储不可用时返回503 DEGRADED，不修复、重写或迁移文件，
也不返回私有路径、记录主体、凭据或原始异常。合法/缺失文件仍为AVAILABLE。

新增2个健康测试方法，覆盖两种存储各3类损坏内容。健康、缓存锁与运行锁15项
通过；全部55个非pytest模块连续3轮`183/183`通过，四项契约门禁与静态检查通过。
生产告警、备份恢复、真实MySQL/多实例和SLO仍未验收，R21保持部分交付。证据见
[test-report-r21-critical-store-health-20261129.md](test-report-r21-critical-store-health-20261129.md)。


### 2026-11-29 增量：R21取消状态健康失败关闭

取消幂等记录、取消意图及协作中止信号此前未校验JSON形状，运行期间损坏可能
导致取消重放、恢复提示或中止检查异常而`/healthz`仍为UP。现三类存储均只读
纳入健康快照，分别暴露`cancel_request_store_status`、
`cancel_intent_store_status`和`abort_signal_store_status`。

取消记录与取消意图要求根节点对象且记录为对象；记录中的body如存在必须为对象。
协作中止信号要求根对象且值为布尔。任一损坏、不可读或结构不符均使总状态返回
503 DEGRADED，响应不修复、不重写、不迁移文件，也不返回路径、主体或异常。

新增1个健康测试方法，覆盖三类存储各2种损坏形状。取消、健康与锁20项通过；
全部55个非pytest模块连续3轮`183/183`通过，四项契约门禁与静态检查通过。
R21继续保持部分交付。证据见
[test-report-r21-cancellation-state-health-20261129.md](test-report-r21-cancellation-state-health-20261129.md)。


### 2026-11-29 增量：R21 D/E烟测健康门禁

`fg_de_smoke.py`此前只在SO1002全链末检查outbox是否CLEAR，健康字段缺失或关键
本地存储UNAVAILABLE仍可能被视为烟测成功。现启动阶段和全链结束均要求：
进程status=UP、event outbox CLEAR且五项计数严格整数零、异步任务存储为
DISABLED或AVAILABLE，完成缓存/同步日志/取消请求/取消意图/中止信号均为AVAILABLE。

任一字段缺失、类型错误或不可用均以固定非敏感错误阻止烟测。该门禁不修改健康接口、
取消协议或跨后端调用；正常规则模式无记录时仍通过。新增2个unittest方法覆盖合法
DISABLED/AVAILABLE状态及7个健康字段各缺失/UNAVAILABLE/错误类型共21种失败状态。
专项12项通过；全部55个非pytest模块连续3轮`183/183`通过，四项契约门禁与静态
检查通过。本机无Go，实际双进程烟测未运行，CI仍须按同一head执行。证据见
[test-report-r21-smoke-health-gate-20261129.md](test-report-r21-smoke-health-gate-20261129.md)。


### 2026-11-29 增量：R14取消幂等并发串行

本地取消实现此前先 replay、再执行取消副作用、最后 record；同一幂等键的并发请求
可能都看到无缓存，随后一方返回另一方目标已记录的错误响应。现按完整主体、入口与
幂等键生成操作锁，在重新授权和可信目标查找后，将 replay、取消响应生成、取消意图/
协作信号动作与幂等记录置于同一受控区。

锁仅覆盖相同幂等作用域；无幂等键时按入口与目标串行。引用计数保证最后等待者退出后
清理锁表，异常路径同样在finally释放。该修复不改变取消响应、权限检查顺序、键哈希、
缓存格式或跨实例MySQL语义。

新增1个并发unittest：使用慢record扩大竞争窗口，两线程同键取消两个已授权目标，
稳定得到一个缓存响应及一个409 IDEMPOTENCY_CONFLICT，锁表清空。取消专项7项通过；
全部55个非pytest模块连续3轮`183/183`通过，四项契约门禁与静态检查通过。生产
多实例原子幂等仍待MySQL专项，R14保持开发中。证据见
[test-report-r14-cancel-idempotency-concurrency-20261129.md](test-report-r14-cancel-idempotency-concurrency-20261129.md)。


### 2026-11-29 增量：R11恢复 lookup 请求契约

`execution-requests/lookup`此前手工校验operation、幂等键和digest，但未知字段、
错误异步任务ID格式及错误执行ID提示类型可能进入恢复分支。现建立
`ExecutionLookupRequest`入口校验，在正式operation/幂等键/digest之外，受控兼容
文档已声明的async_task_id、execution_id和service_execution_id提示。

核心字段缺失、未知operation、幂等键非字符串/空/超256、digest格式错误、非法
async_task_id、超长/错误类型提示及未知字段均返回400`INVALID_REQUEST`；校验在
普通恢复或异步任务授权查询前结束。合法提示仍不被普通lookup用于授权或结果选择。
R19原“非法async_task_id返回404不可用”口径同步修正为400。

新增2个unittest方法，覆盖17类非法请求及2类合法lookup。lookup/R19专项16项通过；
全部55个非pytest模块连续3轮`183/183`通过，四项契约门禁与静态检查通过。直接
`/executions`的preconditions/rule_ref正式契约差异仍待联合处理。证据见
[test-report-r11-execution-lookup-contract-20261129.md](test-report-r11-execution-lookup-contract-20261129.md)。


### 2026-11-29 增量：R11直接执行兼容Profile

直接`/executions`此前直接读取capability/payload/target，列表等错误类型可能产生500，
未知字段被静默忽略，幂等键也没有长度上限。现建立`ExecutionRequest`兼容Profile：
严格校验capability枚举、target或asset_ref单一目标、payload对象、可选preconditions、
已知execution_options和关联字段；拒绝双目标、未知字段、错误类型及超长键。

为不破坏现行Go，Profile保留正式Schema尚未收口的兼容差异：preconditions与
correlation_context可省略，payload保留rule_ref兼容，target/asset_ref均可作为目标。
这些差异继续OPEN，不能作为正式契约冻结。合法legacy、request_id关联和完整Go关联
形态仍到达D派发，幂等摘要和日志绑定不变。

新增3个unittest方法，覆盖18类非法请求、3类合法Profile与超长幂等键。受影响
契约/R19专项30项通过；全部55个非pytest模块连续3轮`183/183`通过，四项契约
门禁与静态检查通过。证据见
[test-report-r11-direct-execution-compatibility-contract-20261129.md](test-report-r11-direct-execution-compatibility-contract-20261129.md)。


### 2026-11-29 增量：R19直接执行HTTP故障矩阵

在直接执行兼容Profile基础上补充HTTP故障矩阵。授权拒绝返回403且不创建执行日志、
不调用D；D抛出RESOURCE_LIMIT_EXCEEDED/EXECUTION_ERROR/EXECUTION_TIMEOUT时分别
映射429/502/504，执行日志保持UNCERTAIN，同键重试返回409 VERSION_INCOMPATIBLE、
`safe_to_resubmit_same_key=false`且D只调用一次。

新增2个unittest方法覆盖403、429、502、504及同键阻止重复派发。直接执行专项5项
通过；全部55个非pytest模块连续3轮`183/183`通过，四项契约门禁与静态检查通过。
真实网络、双进程和业务数据验收仍待，R19保持开发中。证据见
[test-report-r19-direct-http-matrix-20261129.md](test-report-r19-direct-http-matrix-20261129.md)。


### 2026-11-29 增量：R21平台数据库健康只读探针

`/healthz`此前检查关键JSON状态但未验证平台SQLite。运行中库被删除、损坏或DE表
缺失时仍可能返回UP。现读取`platform.db`时使用`mode=ro`只读URI并执行有界
`SELECT 1 FROM de_service LIMIT 1`，不创建、不修复、不迁移数据库。

缺失、损坏、不可读或缺少必需表均返回503 DEGRADED及
`platform_database_status=UNAVAILABLE`；库和schema可用为AVAILABLE。该字段同步
纳入D/E烟测，字段缺失或非AVAILABLE即阻止成功。

新增4个数据库健康unittest及1个健康接口场景，覆盖缺失不创建、初始化可用、
损坏原字节保留和缺表失败。健康/Store/烟测21项通过；全部55个非pytest模块连续
3轮`183/183`通过，四项契约门禁与静态检查通过。真实MySQL、多实例、备份恢复
和生产SLO仍未验收，R21保持部分交付。证据见
[test-report-r21-platform-database-health-20261129.md](test-report-r21-platform-database-health-20261129.md)。


### 2026-11-29 增量：R19无pytest真实订单核心链

现有完整集成订单矩阵依赖pytest，在当前环境无法运行。新增
`fg_integrated_orders_core.py`及unittest子进程包装，在临时目录复制仓库SQL、
使用真实E/D执行与隔离数据面，验证九个核心场景。

SO1003实际得到缺口0、可承诺、最早2026-04-08、5个子执行及证据；SO1002得到
缺口180、不可承诺、最早2026-04-12，两者D子执行ID不相交；SO1999返回EMPTY；
同键SO1003重放一致，换SO1002返回409 IDEMPOTENCY_CONFLICT。子进程不读取已有
platform.db，不修改开发者数据。扩展场景还验证撤权后的缓存重放返回403且不新增
usage、完成lookup撤权后不返回历史结果，以及两个不同用户使用同一幂等键时
SO1002/SO1003的D子执行仍完全不相交。

产能瓶颈服务在临时业务库中分别设置`overtime_cost_rate=NULL/0/600`：NULL返回
加班成本未知且不批准，0返回成本0并允许，600返回成本1200并拒绝；三次均得到
4个子执行与证据，结束后恢复原值。

未知服务版本和已退役版本均在D派发与usage事件前返回503
`CAPABILITY_UNAVAILABLE`；活动版本仍可执行。

新增1个unittest方法，在完整套件中执行真实子进程核心链。测试约3秒；全部54个
非pytest模块连续3轮`183/183`通过，四项契约门禁与静态检查通过。身份/授权/事件
仍为夹具，SQL为仓库合成数据，不替代真实C2/SSO/双进程或生产UAT。证据见
[test-report-r19-integrated-orders-core-unittest-20261129.md](test-report-r19-integrated-orders-core-unittest-20261129.md)。


### 2026-11-29 增量：R21集成业务数据库健康

集成模式实际依赖UPSTREAM SQL或本地CSV业务库，但健康接口此前只检查平台库。
现`scenario.database_status()`按现有优先级选择`upstream.db`或`scenario.db`，
使用`mode=ro`和有界`SELECT 1 FROM customer_orders LIMIT 1`探针，不创建或迁移库。

规则模式返回`scenario_database_status=NOT_REQUIRED`；集成模式要求AVAILABLE。
库缺失、损坏、不可读或缺customer_orders表返回UNAVAILABLE并使健康503 DEGRADED。
D/E烟测在集成模式同样要求AVAILABLE，规则模式接受NOT_REQUIRED/AVAILABLE。

新增4个业务库探针测试及1个集成健康接口场景、1个烟测模式场景。受影响20项通过；
全部55个非pytest模块连续3轮`183/183`通过，四项契约门禁与静态检查通过。
真实MySQL/多实例/备份恢复/SLO仍未验收，R21保持部分交付。证据见
[test-report-r21-scenario-database-health-20261129.md](test-report-r21-scenario-database-health-20261129.md)。


### 2026-11-29 增量：R11 metric上下文回执绑定

直接BASIC_METRIC此前只校验preconditions字段格式，未验证context_receipt。现按
主体tenant/user/application、目标asset_id、EXECUTION_CONTEXT级别及5分钟有效期
绑定校验；只有与当前授权目标一致的receipt才进入D派发。

缺失、未知或过期receipt返回400 INVALID_REQUEST，目标不在receipt或级别错误同样
400；主体/应用/用户不匹配返回403 AUTHORIZATION_DENIED。过期项在签发及校验时
清理。BASIC_RULE兼容路径仍不要求receipt，避免破坏现行Go规则调用；chip-gap-metric
仍先返回既定503未接通错误。

新增2个receipt单元测试、1个HTTP metric测试及3个既有测试夹具更新。相关专项29项
通过；全部55个非pytest模块连续3轮`183/183`通过，四项契约门禁与静态检查通过。
receipt仅存在当前进程内存，不是共享持久授权，不等于生产多实例回执存储。证据见
[test-report-r11-context-receipt-20261129.md](test-report-r11-context-receipt-20261129.md)。


### 2026-11-29 增量：R11关联上下文委托绑定

同步/异步服务执行和直接执行虽校验turn_id/application_release_id格式，但请求值
可与可信委托不一致。现若委托包含turn_id或application_release_id，请求correlation
中同名字段必须完全匹配；伪造任一值返回403 AUTHORIZATION_DENIED，且在服务/D派发
前结束。委托未提供相关字段的兼容调用继续通过。

关联字段仍只作追踪，不单独作为授权依据；assistant_message_id/tool_call_id继续
只做格式校验。新增2个绑定单元测试及直接/服务HTTP各1项，相关专项15项通过。
全部55个非pytest模块连续3轮`183/183`通过，四项契约门禁与静态检查通过。
证据见[test-report-r11-correlation-binding-20261129.md](test-report-r11-correlation-binding-20261129.md)。


### 2026-11-29 增量：R09可信Principal类型与执行应用绑定

F/G回调返回的principal此前仅检查tenant/actor非空，数字、数组或非法租户字符串
可能在owner key中被字符串化。现要求tenant为规范uint64十进制、actor为1–128字符，
application/release/turn如存在也必须为1–128字符；身份结构错误默认拒绝。

直接与同步/异步服务执行额外要求显式application_id，缺失返回
AUTHORIZATION_DENIED且不创建执行/任务副作用。发现与配置类接口仍允许合同中的
可选application字段，不把服务认证或demo身份冒充生产SSO。

新增3个principal unittest；相关身份/执行/订单专项36项通过；全部55个非pytest模块
连续3轮`183/183`通过，四项契约门禁与静态检查通过。共享SSO/JWT、真实撤销/轮换、
R10/R22生产身份仍未验收，R09保持部分实现。证据见
[test-report-r09-principal-identity-20261129.md](test-report-r09-principal-identity-20261129.md)。


### 2026-11-29 增量：R11 max_rows执行限制语义

正式直接执行Schema使用`execution_options.max_rows`，但D1实际读取`limit`，此前
该字段只通过校验而未生效。现路由在保持原请求body与幂等摘要不变的情况下，将
唯一的max_rows规范化为D envelope的limit；max_rows与limit同时出现时拒绝歧义。

合法max_rows进入D时只保留对应limit，值范围仍为1—1000；非法类型/越界由Profile
校验，歧义请求在资源授权和D派发前返回INVALID_REQUEST。不改变Go现有limit调用。

新增1个直接执行unittest，覆盖max_rows=1规范化及双字段拒绝。直接执行与真实订单
专项9项通过；当前完整55个非pytest模块连续3轮`184/184`通过，四项契约门禁与
静态检查通过。证据见
[test-report-r11-max-rows-normalization-20261129.md](test-report-r11-max-rows-normalization-20261129.md)。


### 2026-11-29 增量：R11 Direct Timeout最小值

直接执行兼容Profile和D1此前接受1—99ms timeout，低于task envelope的minimum100。
现HTTP Profile要求100—30000真正整数，D1底层防御同样拒绝小于100或大于30000；
类型/下界错误在授权/D派发前返回INVALID_REQUEST，超上限继续返回
RESOURCE_LIMIT_EXCEEDED。

新增1个边界unittest，并将1/99加入直接执行HTTP非法矩阵。timeout专项15项通过；
当前完整55个非pytest模块连续3轮`185/185`通过，四项契约门禁与静态检查通过。
真实网络超时、Go Runtime、C2双进程和容量SLO仍未验收。证据见
[test-report-r11-timeout-minimum-20261129.md](test-report-r11-timeout-minimum-20261129.md)。


### 2026-11-29 增量：R11直接执行载荷分支

直接执行Profile此前只要求payload为对象。现BASIC_METRIC要求parameters对象，
dimensions/filters如存在须为数组，拒绝未知payload字段；BASIC_RULE要求
rule_ref符合`rule.`前缀且inputs为对象，保留现行Go rule_ref兼容字段。

缺字段、非法rule_ref、错误parameters/inputs和payload未知字段均在授权/D派发前
400 INVALID_REQUEST。Metric parameters最多64个标量；dimensions单项1—128；
filters逐项校验property、eq/in operator、标量/数组value及未知字段。Rule inputs
同样限64个标量属性，嵌套对象和超量输入拒绝。合法Metric/Rule和真实订单链保持通过。

新增18类直接执行非法载荷子场景，测试方法数不变。直接执行/Metric专项10项
通过；当前完整55个非pytest模块连续3轮`185/185`通过，四项契约门禁与静态检查
通过。证据见
[test-report-r11-payload-branches-20261129.md](test-report-r11-payload-branches-20261129.md)。


### 2026-11-29 增量：R11请求JSON有限数值

Python JSON解码默认接受NaN/Infinity，而标准JSON不允许，且部分无约束对象/数字
字段会让这些值进入服务或D。现所有使用统一请求校验器的入口递归检查所有dict/list
标量；任一非有限float返回400 INVALID_REQUEST及安全字段路径。

该检查覆盖发现、引用、直接能力、兼容对象和后续使用同一校验器的新路由；在服务/
D派发前结束。新增1个嵌套JSON完整性测试与1个直接执行HTTP NaN测试。相关专项18项
通过；当前完整56个非pytest模块连续3轮`187/187`通过，四项契约门禁与静态检查
通过。证据见
[test-report-r11-finite-json-20261129.md](test-report-r11-finite-json-20261129.md)。


### 2026-11-29 增量：R21原生D/E有限JSON入口

统一F/G请求校验器已拒绝NaN/Infinity，但旧`app.api`原生D/E写入口仍直接接收
Python扩展JSON。现为D任务/校验、服务定义/发布/退役/调用、授权mock及演示/Mock
写入口统一增加有限值检查。

原生入口检测到非有限数值时返回400 INVALID_REQUEST及安全字段路径，不调用D
handle或E define/store。合法有限整数、浮点、布尔和null保持不变。

新增2个原生HTTP unittest，覆盖D任务NaN及服务定义Infinity。相关JSON/管理边界
专项15项通过；当前完整57个非pytest模块连续3轮`189/189`通过，四项契约门禁与
静态检查通过。证据见
[test-report-r21-native-json-integrity-20261129.md](test-report-r21-native-json-integrity-20261129.md)。


### 2026-11-29 增量：R21上游状态路径脱敏

原生`/upstream/v1/status`此前在顶层db和mapping.db返回业务库绝对路径，root还
返回材料目录名。现upstream状态只暴露固定`root=configured`和数据库文件名
`upstream.db`/`scenario.db`；API层再次覆盖，防止上游状态实现回退泄露路径。

新增2个unittest，分别验证status文档与HTTP响应不含私有临时目录或绝对路径。
相关上游状态/表安全/原生JSON专项9项通过；当前完整59个非pytest模块连续3轮
`195/195`通过，四项契约门禁与静态检查通过。证据见
[test-report-r21-upstream-status-redaction-20261129.md](test-report-r21-upstream-status-redaction-20261129.md)。


### 2026-11-29 增量：R11成功服务输出Schema

E成功服务此前未校验output_schema。现对非空SUCCESS output使用Draft7校验；不合
契约返回受控EXECUTION_ERROR 502，detail仅含字段路径，不回显输出值或Schema错误
文本。

服务定义阶段同时用Draft7 check_schema校验input/output Schema，非法定义400且
不落库。校验发现bootstrap场景服务把真实标量输出字段声明成object；已将种子定义
调整为声明字段但不虚构单一物理类型，SO1002/SO1003真实链保持成功。新增2个输出
契约unittest和1个非法Schema定义测试；相关输出/订单专项4项通过；当前完整60个
非pytest模块连续3轮`198/198`通过，四项契约门禁与静态检查通过。

PARTIAL和EMPTY输出的Schema处理仍保持现状，需后续单独确定。证据见
[test-report-r11-service-output-schema-20261129.md](test-report-r11-service-output-schema-20261129.md)。


### 2026-11-29 增量：R11 JSON深度与内部服务门面

有限JSON递归检查增加最大64层；超过时返回INVALID_REQUEST且错误路径截断到256
字符，避免深层嵌套触发未受控RecursionError。同步服务门面直接调用也执行有限值
检查，不再只依赖HTTP路由。

新增1个深度unittest，并在直接门面非法矩阵加入NaN arguments。相关JSON/原生入口/
缺值专项27项通过；当前完整57个非pytest模块连续3轮`190/190`通过，四项契约门禁
与静态检查通过。证据见
[test-report-r11-json-depth-internal-20261129.md](test-report-r11-json-depth-internal-20261129.md)。


### 2026-11-29 增量：R11 F/G请求体验证错误协议

FastAPI默认对缺失、畸形或顶层类型错误的请求体返回422及详细validation输入。
F/G冻结协议要求契约错误返回INVALID_REQUEST；现`fg_api`专用handler将
RequestValidationError固定映射为400，仅返回安全错误信封。

handler不包含异常文本、输入值或Pydantic detail；原生E/其他FastAPI应用未修改，
其既有422语义保持。新增2个unittest覆盖缺失body、畸形JSON及数组顶层。

相关协议/边界/有限JSON专项12项通过；当前完整58个非pytest模块连续3轮
`192/192`通过，四项契约门禁与静态检查通过。证据见
[test-report-r11-request-validation-errors-20261129.md](test-report-r11-request-validation-errors-20261129.md)。


### 2026-11-29 增量：R11 F/G错误信封Request ID

F/G错误响应此前只有error，缺少冻结ErrorEnvelope要求的顶层request_id。现合法
`X-Request-ID`（1—128位字母数字下划线连字符）透传，缺失或非法值生成
`request_`+32位hex；响应头与body request_id一致。

DeError handler和RequestValidationError handler均已更新；非法调用方ID不回显，
也不被当作可信关联。新增1个边界unittest覆盖合法透传与非法替换。相关错误协议/
发现/服务/直接执行专项39项通过；当前完整58个非pytest模块连续3轮`193/193`
通过，四项契约门禁与静态检查通过。证据见
[test-report-r11-error-request-id-20261129.md](test-report-r11-error-request-id-20261129.md)。


### 2026-11-29 增量：R14异步worker启动失败收口

异步任务先持久化PENDING，再获取worker/服务租约并启动线程。原实现任一步骤失败时
只关闭租约并抛出未包装异常，任务永久保持PENDING；同键重放继续得到无worker认领的
假运行记录。现统一关闭已取得租约，并将该任务原子写为FAILED/INTERNAL_ERROR，
retryable=false，detail含admission_failed=true、recovery_required=true及
safe_to_resubmit_same_key=false，不返回原始异常文本。

新增2个unittest，先复现原RuntimeError逃逸，修复后租约失败与线程启动失败均持久化
FAILED，同键重放返回失败记录。相关异步专项7项通过；当前完整61个非pytest模块连续
3轮`200/200`通过，四项契约门禁与静态检查通过。本批不证明生产多实例、MySQL队列、
进程硬退出补偿或pytest重启矩阵，R14保持开发中。证据见
[test-report-r14-async-admission-failure-20261129.md](test-report-r14-async-admission-failure-20261129.md)。


### 2026-11-29 增量：R14异步取消意图可验证

异步RUNNING任务在协作式中止关闭时原返回CANCEL_RECEIVED并声称已记录意图，实际
未写入取消意图；按async_task_id恢复也没有绑定任务已有service_execution_id，
无法展示该意图。现取消始终先持久化意图，协作信号改为后续可选能力；意图保存成功
后才返回CANCEL_RECEIVED，信号保存成功才返回CANCEL_ACCEPTED。

async_task_id恢复带入任务已有的不透明服务执行ID；IN_PROGRESS等非终态可标注
cancel_intent_recorded=true，但不改变状态/结果或重放权限。意图/信号存储故障分别
返回INTERNAL_ERROR及recorded/aborted明确字段，不泄露原始异常。新增3个unittest，
相关异步/取消专项13项通过；完整62个非pytest模块连续3轮`203/203`通过，四项契约
门禁与静态检查通过。生产多实例、MySQL取消状态、硬退出后的远端核对及pytest完整
矩阵仍未验收，R14保持开发中。证据见
[test-report-r14-async-cancel-intent-20261129.md](test-report-r14-async-cancel-intent-20261129.md)。


### 2026-11-29 增量：R11/R21 FGX-11运维状态门面

冻结契约中的`GET /internal/v1/operations/status`此前未实现。现新增仅ServiceAuth
的只读门面，强制`X-Request-ID`，不要求用户委托也不触发identity/authorization
回调；响应通过OperationsResponse Schema。

A/B/C在D/E内无独立探针时明确UNKNOWN；D/E按平台存储及集成业务库探针返回
UP/DOWN/DEGRADED。能力声明只报告可实现事实：参考校验与取消状态依赖存储可用，
取消只保证意图/协作语义；生产多实例原子幂等和资源投影继续false。响应不包含路径、
原始异常或凭据。

新增4个unittest，相关运维状态与健康专项27项通过；完整63个非pytest模块连续
3轮`207/207`通过，四项契约门禁与静态检查通过。真实A/B/C、C2/G1、Go capture、
真实MySQL/多实例和部署监控仍未验收；R11继续开发中，R21继续部分交付。证据见
[test-report-r11-r21-operations-status-20261129.md](test-report-r11-r21-operations-status-20261129.md)。


### 2026-11-29 增量：R11 FGX实现状态元数据门禁

v0.3配套OpenAPI此前把已有Python提供方路由仍标为未实现。现仅依据固定
`fg_api.py`路由与对应非pytest契约测试，将FGX-03/04/05/06/07/08/09/11/14/15/16/17
标为`LOCAL_IMPLEMENTED_NOT_PRODUCTION_ACCEPTED`，并以`x-local-evidence`绑定证据；
协议Schema未改。Go提供方FGX-01/02/10/12/13与FGX-18提案保持未实现，不能因客户端
适配器或本机TCP夹具升级状态。

新增状态图例和校验器，静态解析路由装饰器并检查18个操作ID、方法/路径、测试目录
边界和证据存在性；`Makefile`新增`validate-fg-ae-status`并纳入`check-de`。3项
元数据正负向测试及12个操作对应契约回归73项通过。完整86个非pytest模块连续3轮
`335/335`通过，四项契约门禁、`compileall`、`pip check`、`git diff --check`和
秘密模式扫描通过。真实Go、MySQL、部署、多实例和联合UAT未执行，R11仍开发中。证据见
[test-report-r11-fgx-implementation-status-20261129.md](test-report-r11-fgx-implementation-status-20261129.md)。


### 2026-11-29 增量：R13直接执行SUCCESS完成事件两阶段保护

正式AuditEvent样例与现有Go mockae已定义直接执行的`execution.completed`审计及
`CALL`用量，但本地D/E直接执行原先不生成完成事件。现直接执行SUCCESS生成稳定
`audit-{execution_id}`/`usage-{execution_id}`事件，与正式ExecutionResponse及
`pending_completion_events`写入同一完成缓存；保存失败零事件，写入成功后才原子
入队outbox并清除待入队标记。同键重放不重执行D、不重造事件。EMPTY/PARTIAL/FAILED
不生成成功事件，留待单独冻结审计语义。

新增6个unittest，事件契约/直接执行/R13恢复/健康关联59项通过。事件字段通过冻结
AuditEvent与UsageEvent Schema，完成保存失败不发回调，SUCCESS重放不重复投递，
EMPTY边界不生成成功事件；本机真实TCP回调实际收到两事件、凭当前ServiceAuth/
稳定幂等键/独立请求ID投递，收到ACCEPTED回执后outbox清零。可选Turn缺失时不写空
ID，直接执行与服务审计事件均省略`turn_id`。完整87个非pytest模块
连续3轮`341/341`通过，五项契约/元数据门禁、`compileall`、`pip check`、
`git diff --check`和秘密模式扫描通过。真实G2/G4、MySQL同事务、多实例与联合UAT
仍未验收，R13保持开发中。证据见
[test-report-r13-direct-completion-events-20261129.md](test-report-r13-direct-completion-events-20261129.md)。


### 2026-11-29 增量：R11取消兼容追踪字段成对约束

FGX-15/16当前Go取消载荷可在正式reason之外携带session_id/message_id。此前两个
兼容字段可只传一个，随后被静默忽略，容易把无意义的半组追踪信息当作合法请求。
现Draft7兼容Profile要求二者必须同时出现且各1—128字符；单独字段、未知字段和
错误类型仍在执行记录查找、取消副作用与判权前返回INVALID_REQUEST。正式
CancelRequest是否吸收这组字段仍需联合版本化冻结，本批只收紧现有兼容边界。

新增1个unittest，取消契约及直接执行路径11项通过。完整87个非pytest模块连续3轮
`342/342`通过，五项契约/元数据门禁、`compileall`、`pip check`与
`git diff --check`通过。真实Go stop、远端强制中止、MySQL多实例及联合UAT仍未
验收，R11/R14保持开发中。证据见
[test-report-r11-cancel-trace-pair-20261129.md](test-report-r11-cancel-trace-pair-20261129.md)。


### 2026-11-29 增量：R11/R21主CI脚本UTF-8读取收口

契约HTTP捕获、D/E契约覆盖和Runbook默认烟测三个CI主入口仍使用无encoding参数的
`Path.read_text()`，Runbook摘要写出也未声明编码，可能受Windows或容器进程默认
locale影响。现契约JSON、capture JSONL、烟测日志与JSON摘要均固定UTF-8；契约、
匹配及摘要规则不变。同日继续覆盖R21告警规则、Prometheus渲染/校验和Staging工单
四个入口，统一输入/输出编码；6条告警及工单状态语义不变。

新增9个unittest，在`PYTHONUTF8=0`下用包含中文和Emoji的capture/日志/规则/工单
验证端到端脚本仍成功，并贯通mixed-read日志收集、tier→runbook→mixed-read→
六指标OpenMetrics全快照及exporter草稿指标集合。
另增加测试源码静态门禁，要求所有`read_text/write_text`显式声明编码。
告警门禁同时对规则数量、名称唯一性、单行标识及真实正有限
数值fail-closed，拒绝bool、NaN、Infinity、负数和换行注入。合同格式检查的可选
date-time依赖只在测试子进程中补一个本地检查器，
不改变主脚本“缺少RFC3339检查器必须失败”的约束。完整90个非pytest模块连续3轮
`370/370`通过，五项契约/元数据门禁、R21告警及六指标联动门禁、`compileall`、
`pip check`与`git diff --check`通过。真实CI artifact、导入SRE系统、
Go/MySQL/多实例和联合UAT未执行。
证据见[test-report-r11-r21-ci-script-utf8-20261129.md](test-report-r11-r21-ci-script-utf8-20261129.md)。


### 2026-11-29 增量：R13 outbox事件JSON完整性fail-closed

outbox此前只对`next_at`检查有限性，事件体中的NaN/Infinity、重复对象键、非字符串键、
未知值类型、超过64层嵌套及超长event_id/outbox_id可能在加载或重投时被静默接受。
现入队与加载共同执行事件/header有限JSON和深度校验，解析拒绝重复键，写入禁止
NaN输出，event_id/outbox_id限制1—128字符；损坏记录使健康与投递明确失败关闭，
保留原文件供诊断，不自动清空或改写。

新增3个unittest，直接NaN入队不创建队列，持久化NaN、重复event_id及过深事件在
加载时拒绝；R13 outbox/恢复/健康/直接完成事件关联31项通过。完整89个非pytest
模块连续3轮`351/351`通过，五项契约/元数据门禁、R21告警端到端门禁、`compileall`、
`pip check`与`git diff --check`通过。真实G2/G4、MySQL同事务、多实例和联合UAT
仍未验收，R13保持开发中。证据见
[test-report-r13-outbox-event-json-integrity-20261129.md](test-report-r13-outbox-event-json-integrity-20261129.md)。


### 2026-11-29 增量：R21关键本地JSON严格读写

`fg_json_store`此前只负责原子写入，读取仍散落为宽松`json.loads`。现新增共享严格
读写器，拒绝重复对象键、NaN/Infinity、非字符串键、未知值类型和超过64层嵌套；
写入同样禁用NaN且失败时不替换原文件。完成缓存、context receipt、中止信号、
取消请求、取消意图、异步任务和in-flight journal已迁移，损坏状态保持文件并让
对应健康探测UNAVAILABLE。

新增12个严格JSON测试及2个平台库JSON健康测试，覆盖本地状态文档、SQLite任务/
证据/服务/发布列、角色/资产/契约文件、上游状态缓存及防回退静态门禁。完整90个
非pytest模块连续3轮`369/369`通过，五项契约/元数据门禁、R21告警端到端
门禁、`compileall`、`pip check`与`git diff --check`通过。真实MySQL/PITR、
多实例与联合UAT仍未完成，R21保持部分交付。
证据见[test-report-r21-critical-json-store-integrity-20261129.md](test-report-r21-critical-json-store-integrity-20261129.md)。


### 2026-11-29 增量：R21上游库原子重建

上游SQLite库强制重建此前先删除旧库；后续DDL或数据导入失败会丢失上一份可用库。
现改为同目录临时库完整构建，全部成功后通过`os.replace`原子切换。失败路径关闭
连接、清理临时库并保留旧库。新增2个unittest，覆盖重复表DDL失败保留旧库，以及
成功重建后完整替换。上游安全关联31项通过；完整91个非pytest模块连续3轮
`372/372`通过，五项契约/元数据门禁、R21告警及六指标联动门禁、`compileall`、
`pip check`与`git diff --check`通过。断电目录项持久性、磁盘满、真实上游包和
生产恢复仍未验收，R21保持部分交付。证据见
[test-report-r21-upstream-build-atomic-20261129.md](test-report-r21-upstream-build-atomic-20261129.md)。


### 2026-11-29 增量：R21本地CSV场景库原子重建

本地回退场景库`scenario.build(force=True)`此前先删除旧库，再按表读取CSV并写入。
现改为同目录临时SQLite库完整构建，所有表建立和CSV读取成功后原子替换；读取故障
保留旧库并清理临时文件。场景库健康同时继续核对必需表和映射列。

新增2个unittest，CSV读取故障保留旧标记数据，成功重建后新数据可见且临时文件
清零；场景/健康/订单关联26项通过。完整92个非pytest模块连续3轮`374/374`通过，
五项契约/元数据门禁、R21告警及六指标联动门禁、`compileall`、`pip check`与
`git diff --check`通过。断电目录项持久性、磁盘满和真实联合环境仍未验收，
R21保持部分交付。证据见
[test-report-r21-local-scenario-build-atomic-20261129.md](test-report-r21-local-scenario-build-atomic-20261129.md)。


### 2026-11-29 增量：R21健康错误黑盒脱敏

平台JSON损坏已使数据库健康失败关闭，但新增HTTP黑盒验证确保`/healthz`返回503和
`platform_database_status=UNAVAILABLE`时，不泄露任务ID、NaN原文、表名或临时路径。
新增1个unittest，场景/健康黑盒13项通过；完整92个非pytest模块连续3轮
`375/375`通过，五项契约/元数据门禁、R21告警及六指标联动门禁、`compileall`、
`pip check`与`git diff --check`通过。真实MySQL、生产日志聚合和联合UAT仍待，
R21保持部分交付。证据见
[test-report-r21-critical-json-store-integrity-20261129.md](test-report-r21-critical-json-store-integrity-20261129.md)。


### 2026-11-29 增量：R21 C2/G1 resolver配置fail-fast

未知DE_C2_MODE/DE_G1_MODE此前静默回退Mock；http模式未配置URL时还会隐式发送到
本机8041/8042。现mode仅允许mock/http，http URL必须显式提供，且必须为HTTP(S)
base地址、含host并禁止userinfo/query/fragment。resolver统一validate_config在
fg_api和原生API启动期执行，发生在运行锁/worker/业务请求前。mock模式不校验未使用
URL。C2/G1适配器工厂直接调用时同样fail-fast，不再保留隐式本机默认地址。

新增1个unittest，覆盖启动校验及直接工厂调用的缺失URL拒绝；resolver配置unittest
共5项，启动/resolver/适配器关联18项通过；完整75个非pytest模块连续
3轮`280/280`通过，四项契约门禁与静态检查通过。DNS/TLS/真实C2-G1、多实例/SLO
仍未验收，R12/R21保持开发中或部分交付。证据见
[test-report-r21-resolver-config-20261129.md](test-report-r21-resolver-config-20261129.md)。


### 2026-11-29 增量：R11 FGX-14 X-Request-ID fail-fast

FGX-14恢复lookup此前为兼容异步与恢复调用未强制通用协议要求的X-Request-ID，OpenAPI
已将该头声明为required，但实现仍可缺失。现认证后、请求体校验与恢复/异步任务查询前
校验1—128位`[A-Za-z0-9_-]`请求ID；缺失、超长或含非法字符返回INVALID_REQUEST固定
错误信封，合法ID原样回显，非法值不回显。请求ID仍仅用于关联追踪，不是授权或恢复
凭据。

FGX-14契约测试新增请求头门禁，并同步Python恢复、异步、取消关联、直接执行和订单
测试调用方；Go公共认知客户端原本已统一生成该头，无请求契约改动。
lookup契约4项、相关专项37项通过；完整75个非pytest模块连续3轮`281/281`通过，
四项契约门禁、`compileall`、`pip check`与`git diff --check`通过。pytest、Go编译/
capture、真实MySQL多实例及联合UAT未执行，R11整体仍开发中。证据见
[test-report-r11-execution-lookup-request-id-20261129.md](test-report-r11-execution-lookup-request-id-20261129.md)。


### 2026-11-29 增量：R11 FGX-06/07请求ID fail-fast

直接执行与服务执行OpenAPI均要求`X-Request-ID`，但两路由此前只校验身份、请求体与
Idempotency-Key，缺失或畸形请求ID仍可能进入授权、执行日志或业务派发。现两路由在
服务身份/委托认证后、请求体和业务处理前强制1—128位`[A-Za-z0-9_-]`请求ID；
非法值返回INVALID_REQUEST固定错误信封，不进入资源授权、执行日志、幂等记录或派发。
合法ID原样回显，只用于追踪，不作为身份或授权依据。

新增2个unittest，直接执行与服务执行契约21项通过；完整75个非pytest模块连续
3轮`286/286`通过，四项契约门禁、`compileall`、`pip check`与`git diff --check`
通过。正式ExecutionRequest兼容差异、Go capture、真实MySQL多实例和联合UAT未执行，
R11仍开发中。证据见
[test-report-r11-execution-request-id-20261129.md](test-report-r11-execution-request-id-20261129.md)。


### 2026-11-29 增量：R11/R14 FGX-15/16正式取消响应

FGX-15/16此前成功响应使用CANCEL_RECEIVED/CANCEL_ACCEPTED/
NO_OP_ALREADY_COMPLETED兼容值，并携带不属于冻结CancelResponse的
`downstream_abort_signaled`。现直接执行与服务执行取消统一返回
`ACCEPTED/CANCELED/ALREADY_TERMINAL/NOT_SUPPORTED`正式枚举，只保留
cancel_request_id、target_id、status和可选message；已完成执行返回ALREADY_TERMINAL，
进行中执行无论是否发出协作信号均返回ACCEPTED，由message说明是否已发信号。

取消入口认证后先强制合法X-Request-ID，再执行原因、记录、判权、幂等和副作用。
旧缓存CANCEL_RECEIVED/CANCEL_ACCEPTED投影为ACCEPTED，
NO_OP_ALREADY_COMPLETED投影为ALREADY_TERMINAL；旧额外字段不返回，缺失/非法
关联ID或未知状态安全失败。异步任务管理端点原有兼容状态不在本切片改变；
CancelRequest的session_id/message_id兼容扩展仍OPEN。

新增3个unittest，取消契约6项、受影响专项30项通过；完整75个非pytest模块连续
3轮`284/284`通过，四项契约门禁、`compileall`、`pip check`与`git diff --check`
通过。真实远端强制中止、Go编译/capture、MySQL多实例和联合UAT未执行，
R11/R14仍开发中。证据见
[test-report-r11-cancel-response-formal-20261129.md](test-report-r11-cancel-response-formal-20261129.md)。


### 2026-11-29 增量：R14异步任务扩展请求ID与正式错误信封

异步任务扩展的提交、轮询和取消三个HTTP入口此前只校验身份与业务归属，未落实通用
协议要求。现三入口均在服务身份/委托认证后、当前service.invoke、任务读取、创建或
取消状态写入前强制1—128位`[A-Za-z0-9_-]`的X-Request-ID；缺失、超长或含非法字符
返回INVALID_REQUEST固定错误信封。非法请求不读取任务、不授权、不创建任务且不产生
取消副作用；请求ID只用于追踪，不能替代归属、权限或幂等键。三入口未预期异常
同时改为固定安全INTERNAL_ERROR，不回显异常类型、文本、堆栈或存储细节。
受控DeError保留原错误码和HTTP分类，但HTTP响应统一只含
request_id/code/message/retryable，stage/detail不进入错误信封。

新增3个unittest，覆盖三个入口各自的缺失、含非法字符和超长请求ID共9个HTTP场景、
三个入口的意外异常安全500及三个受控错误正式信封；异步任务请求ID及关联异步/
恢复专项通过。完整76个非pytest模块连续3轮`294/294`
通过，四项契约门禁、`compileall`、`pip check`与`git diff --check`通过。pytest、
真实Go/MySQL多实例和联合UAT未执行，R11/R14仍开发中。证据见
[test-report-r14-async-request-id-20261129.md](test-report-r14-async-request-id-20261129.md)、
[test-report-r14-async-controlled-errors-20261129.md](test-report-r14-async-controlled-errors-20261129.md)。


### 2026-11-29 增量：R19 C2/G1出站请求ID

D/E HTTP C2/G1适配器此前只发送业务JSON，没有通用请求关联头。现优先复用当前执行
correlation_context.request_id；缺失或非法时生成安全`request_`加32位hex。请求头
不改变C2/G1业务载荷、授权判定、超时和故障关闭语义。

新增2个unittest，适配器/真实TCP/R19/订单核心关联26项通过；完整85个非pytest模块
连续3轮`331/331`通过，四项契约门禁、`compileall`、`pip check`与
`git diff --check`通过。真实C2/G1提供方、TLS/代理、多实例和SLO未执行。
证据见[test-report-r19-http-request-id-20261129.md](test-report-r19-http-request-id-20261129.md)。


### 2026-11-29 增量：R13事件投递请求ID

AuditEvent/UsageEvent投递此前只带ServiceAuth和原Idempotency-Key，缺少通用协议
要求的X-Request-ID。现每次HTTP尝试生成新的安全`event_`加32位hex请求ID；event_id
与Idempotency-Key保持稳定，因此request_id变化不会绕过去重。请求ID只用于本次投递
关联，不是事件或接收方身份。

新增1个unittest，事件投递/回执关联通过；完整85个非pytest模块连续3轮`328/328`
通过，四项契约门禁、`compileall`、`pip check`与`git diff --check`通过。真实G2/G4、
代理/网关、多实例和SLO未执行，R13仍开发中。证据见
[test-report-r13-event-request-id-20261129.md](test-report-r13-event-request-id-20261129.md)。


### 2026-11-29 增量：R19证据摘要完整性

D3证据`result_digest`与上游TTL/B2/B3文件摘要此前以`sha256:`为前缀但截断输出。
现对`ensure_ascii=False`、键排序且禁止NaN/Infinity的规范化JSON和上游文件原始字节分别计算并保存
完整64位hex SHA-256；空/中文/顺序不同但规范化相同的数据可稳定复算。新增证据
完整性专项验证摘要与标准库计算结果完全一致。

证据完整性/上游安全/证据契约/订单核心关联8项通过；完整85个非pytest模块连续3轮`332/332`
通过，四项契约门禁、`compileall`、`pip check`与`git diff --check`通过。历史证据
摘要不批量改写；真实D3证据存储、MySQL和多实例未执行。证据见
[test-report-r19-evidence-digest-20261129.md](test-report-r19-evidence-digest-20261129.md)。


### 2026-11-29 增量：R11/R14安全标识熵统一

上下文回执、取消请求以及D3执行/证据ID此前分别只保留64/48/48位随机hex。
现所有随机不透明ID使用完整128位UUID十六进制；确定性幂等和service execution ID
继续使用绑定tenant/application/user及业务键的SHA-256命名空间，不改为随机值。

新增/强化回执、取消、D3和事件默认ID格式测试；完整83个非pytest模块连续3轮`325/325`
通过，四项契约门禁、`compileall`、`pip check`与`git diff --check`通过。真实碰撞
压力、跨实例唯一性数据库约束和联合UAT未执行。证据见
[test-report-r11-id-entropy-20261129.md](test-report-r11-id-entropy-20261129.md)。


### 2026-11-29 增量：R19/R13 UTC时间协议一致性

D/E/D3运行时间、证据留存截止时间和FG验证服务初始化此前通过`astimezone()`转换为
服务器本地时区，与正式UTC RFC3339要求不一致。现统一输出`+00:00`；服务完成事件
AuditEvent/UsageEvent继续共享同一UTC时间。新增运行时间专项，验证解析后UTC偏移为0。

新增1个unittest，时间/订单核心关联通过；完整82个非pytest模块连续3轮`322/322`
通过，四项契约门禁、`compileall`、`pip check`与`git diff --check`通过。旧存储中的
带偏移历史时间仍可解析，但未执行批量改写；真实MySQL/多实例/UAT未执行。
证据见[test-report-r19-utc-timestamps-20261129.md](test-report-r19-utc-timestamps-20261129.md)。


### 2026-11-29 增量：R02测试源码UTF-8读取收口

16个非pytest测试文件仍使用无encoding参数的Path.read_text，在Windows非UTF-8
进程默认编码下可能无法读取含中文的契约JSON或日志。现机械补为
`encoding="utf-8"`，不改变断言、输入或测试逻辑。应用运行时代码读取已保持显式
UTF-8/UTF-8-SIG。

完整85个非pytest模块在`PYTHONUTF8=0`下连续3轮`331/331`通过，证明该测试门禁不依赖
进程UTF-8默认模式；四项契约门禁、`compileall`、`pip check`与`git diff --check`
通过。Go/pytest/前端依赖、真实MySQL/多实例和联合UAT未执行。
证据见[test-report-r02-test-utf8-20261129.md](test-report-r02-test-utf8-20261129.md)。

后续同日全量复核新增AST门禁，要求所有测试`read_text/write_text`显式UTF-8；
当前90个非pytest文件在`PYTHONUTF8=0`下单轮`370/370`通过，墙钟45.128秒。
该结果与`PYTHONUTF8=1`连续三轮基线共同使用，不能据此推断历史脚本、真实pytest、
Go/前端或生产环境均已通过。


### 2026-11-29 增量：R03 TDesign生命周期离线门禁

前端生命周期测试原先硬依赖缺失的`node_modules/tdesign-vue-next`，干净工作树无法
执行。现测试在安装依赖时优先读取真实1.19.2 RadioGroup源码，未安装时使用与补丁
锚点一致的本地最小夹具，继续覆盖卸载/断连、几何动画、隐藏fallback清理和版本
边界。Node内置测试4项连续3轮通过，`node --check`通过；未运行Vue构建、真实TDesign
包或浏览器回归，R03/R18仍开放。证据见
[test-report-r03-tdesign-lifecycle-offline-20261129.md](test-report-r03-tdesign-lifecycle-offline-20261129.md)。


### 2026-11-29 增量：R12回调出站请求ID关联

D/E调用F/G identity/introspect和authorization/check时此前只发送ServiceAuth与委托，
未携带X-Request-ID。现复用当前入站请求的安全请求ID；缺失/非法值使用安全生成值。
同一业务请求的identity与所有authorization回调保持相同request_id，便于串联，但该值
仍不是身份或授权依据。

新增1个unittest，认证/真实TCP回调/请求头/资产上下文关联12项通过；完整85个非pytest
模块连续3轮`330/330`通过，四项契约门禁、`compileall`、`pip check`与
`git diff --check`通过。生产SSO/G1、TLS/代理、多实例和联合UAT未执行。
证据见[test-report-r12-callback-request-id-20261129.md](test-report-r12-callback-request-id-20261129.md)。


### 2026-11-29 增量：R11全响应请求ID关联头

F/G此前只在错误信封路径回写X-Request-ID；成功和框架层405等响应可能缺少关联头。
现增加HTTP响应中间件，所有F/G响应都携带X-Request-ID。合法调用方值原样回显，
缺失/非法值生成安全`request_`加32位hex，且不回显非法输入。成功业务JSON Schema
不变，请求ID仍不是身份或授权依据。

新增2个unittest，覆盖health成功、路由405、验证/认证错误及缺失/非法请求ID；
完整81个非pytest模块连续3轮`321/321`通过，四项契约门禁、`compileall`、
`pip check`与`git diff --check`通过。真实Go ingress、代理和多实例未执行，
R11仍开发中。证据见
[test-report-r11-response-request-id-20261129.md](test-report-r11-response-request-id-20261129.md)。


### 2026-11-29 增量：R11正式错误码目录完整性

OpenAPI ErrorDetail枚举包含`AUTHENTICATION_REQUIRED`与
`CANCELLATION_NOT_SUPPORTED`，此前Python DeError目录未完整覆盖，后者还可能落入
默认502。现所有正式错误码均可构造、显式映射HTTP状态；认证失败为401，取消不支持
为409且不可重试。新增目录完整性unittest，防止未来新增正式错误码时遗漏注册或映射。

错误目录/请求验证/认证/取消关联13项通过；完整80个非pytest模块连续3轮`319/319`
通过，四项契约门禁、`compileall`、`pip check`与`git diff --check`通过。真实Go
capture、生产代理、MySQL多实例和联合UAT未执行，R11仍开发中。证据见
[test-report-r11-error-code-catalog-20261129.md](test-report-r11-error-code-catalog-20261129.md)。


### 2026-11-29 增量：R11/R21完成缓存运维状态一致性

FGX-11此前只根据平台库、业务库和context receipt决定D状态；可信完成缓存损坏时
`/healthz`已降级，但运维状态仍可能显示D为UP。现完成缓存不可用会使D报告
DEGRADED，E保持独立依赖状态；平台存储不可用仍为DOWN。摘要分别区分context receipt、
完成缓存和业务库故障，不把局部缓存故障误报为整个执行服务停机。

新增8个unittest，运维状态/健康关联通过；完整79个非pytest模块连续3轮`317/317`
通过，四项契约门禁、`compileall`、`pip check`与`git diff --check`通过。生产多实例、
真实MySQL、SLO和联合UAT未执行，R11/R21仍开发中或部分交付。证据见
[test-report-r11-r21-operations-completion-cache-20261129.md](test-report-r11-r21-operations-completion-cache-20261129.md)。


### 2026-11-29 增量：R09/R13身份与完成缓存并发加固

可信principal中的畸形tenant/actor或可选ID此前返回403，与“身份未通过”语义不符；
现统一返回401 AUTHENTICATION_REQUIRED，执行缺少application_id仍保持403绑定不足。
HTTP测试覆盖tenant=0、空actor和非法application_id，均在业务处理前拒绝。

完整回归还复现Windows下完成缓存读取与原子替换的偶发PermissionError。根因是私有
保存入口允许被直接调用但自身未持锁；现完成缓存、同步日志、异步任务、取消请求/
意图、中止信号和上下文回执的私有读写入口均自带RLock，外层调用可安全重入。
完成缓存并发专项连续10轮、小型JSON/异步/完成缓存组合专项连续5轮通过。

新增/强化相应身份、健康和回执并发测试；完整79个非pytest模块连续3轮`310/310`通过，四项契约
门禁、`compileall`、`pip check`与`git diff --check`通过。证据见
[test-report-r09-r13-concurrency-identity-hardening-20261129.md](test-report-r09-r13-concurrency-identity-hardening-20261129.md)。


### 2026-11-29 增量：R13服务完成事件两阶段恢复

服务执行成功路径此前先入队/投递完成事件，再写可信完成缓存；完成缓存写失败时
事件已经对外发送。直接交换顺序又会留下完成成功但事件永久丢失的窗口。现先将
同组AuditEvent/UsageEvent与完成结果写入同一完成缓存原子文档的
`pending_completion_events`，完成写入成功后再原子入队outbox，入队成功立即清除
待入队标记。完成写入失败时零事件。

启动恢复和事件worker扫描待入队标记；入队前崩溃可继续入队，入队后、清标记前
崩溃按`(kind,event_id)`去重并清除标记，不重复append。恢复不重执行业务。该方案
只覆盖服务完成事件与本地JSON完成缓存，不等同完成缓存、outbox及MySQL业务库单事务；
直接执行/其他业务事件、真实MySQL同事务、多实例和断电完整性仍OPEN。
后续同日切片已补直接执行SUCCESS两阶段事件；非成功直接执行与其他业务事件仍OPEN。
健康快照暴露待恢复计数，烟测要求明确为零；事件ID冲突或完成缓存损坏均失败关闭。
服务完成事件的occurred_at固定UTC RFC3339（+00:00），不随服务器本地时区变化。

新增7个unittest，完成事件恢复/身份/服务执行/健康关联23项通过；完整79个
非pytest模块连续3轮`309/309`通过，四项契约门禁、`compileall`、
`pip check`与`git diff --check`通过。证据见
[test-report-r13-completion-event-recovery-20261129.md](test-report-r13-completion-event-recovery-20261129.md)。


### 2026-11-29 增量：R11 PARTIAL原因fail-closed

直接执行与服务执行的PARTIAL投影此前在缺少受控error时生成通用英文原因，掩盖了
上游未提供真实部分失败原因的问题。现服务执行PARTIAL必须有合法受控错误，直接
执行优先保留受控错误，只有可信`data.truncated=true`时允许映射为明确截断原因；
其他PARTIAL返回REFERENCE_NOT_READY，不伪造完整成功文案。PARTIAL/EMPTY业务输出
是否套用服务output_schema仍未冻结，不在本批改变。

新增4个unittest，PARTIAL/服务查询/直接执行/验证夹具关联47项通过；完整78个
非pytest模块连续3轮`300/300`通过，四项契约门禁、`compileall`、`pip check`与
`git diff --check`通过。真实Go capture、MySQL多实例和联合UAT未执行，R11仍开发中。
证据见[test-report-r11-partial-reason-20261129.md](test-report-r11-partial-reason-20261129.md)。


### 2026-11-29 增量：R09身份失败401正式分类

Go身份入口已明确服务凭据、委托用途或inactive身份失败返回401
`AUTHENTICATION_REQUIRED`；Python F/G此前错误复用403 `AUTHORIZATION_DENIED`，
导致调用方混淆“身份未通过”和“已认证但无权”。现Python错误目录注册该正式错误码，
服务身份校验、用途校验和inactive内省统一返回401固定三字段信封，且在资源授权、
业务体处理或D/E派发前结束。身份已通过但缺少执行application绑定、G1明确拒绝及
授权回调故障仍维持各自既有拒绝分类。

新增2个unittest，身份/边界/真实TCP回调/运维关联19项通过；完整77个非pytest模块
连续3轮`296/296`通过，四项契约门禁、`compileall`、`pip check`与
`git diff --check`通过。真实共享SSO/JWT、撤销/轮换、Go双进程和联合UAT未执行，
R09/R12仍部分实现或开发中。证据见
[test-report-r09-authentication-required-20261129.md](test-report-r09-authentication-required-20261129.md)。


### 2026-11-29 增量：R11/R21上下文回执持久化与健康

BASIC_METRIC的context_receipt此前仅存进程内存，签发后一旦进程重启即失效，
也无法通过健康检查发现存储损坏。现新增D/E数据目录内原子JSON验证库，仅保存
tenant/user/application绑定、资产版本、级别和过期时间；默认5分钟过期，签发与
校验均清理过期记录。每次读取以文件为权威，父进程签发后可由新进程恢复校验。

存储不存在或有效为AVAILABLE；不可读、损坏、根节点/记录不合法或到期时间非法为
UNAVAILABLE，并使`/healthz`返回503 DEGRADED及`context_receipt_store_status`。
FGX-11运维状态在回执库不可用时将D标记为DEGRADED，不误报DOWN；烟测要求该字段
必须AVAILABLE。损坏库不会被健康探针修复或改写，也不返回路径、主体、回执ID或
原始异常。结构探针进一步校验principal三字段、非空资产版本和合法级别，避免
有效JSON但字段畸形的库误报AVAILABLE。

新增2个receipt unittest、2个health测试和1个FGX-11降级测试，
receipt/资产上下文/健康/运维状态/直接执行关联37项通过；完整76个非pytest模块
连续3轮`293/293`通过，四项契约门禁、
`compileall`、`pip check`与`git diff --check`通过。该JSON库只用于本地验证，
不替代生产MySQL共享回执、分布式过期索引、备份/PITR或多实例服务；R11/R21仍开发中
或部分交付。证据见
[test-report-r11-context-receipt-persistence-20261129.md](test-report-r11-context-receipt-persistence-20261129.md)。


### 2026-11-29 增量：R11请求验证错误正式信封

FastAPI层的缺失body、畸形JSON和顶层形状错误此前已固定为HTTP 400，但`error`仍
包含`stage/detail`，不符合冻结ErrorEnvelope只允许`code/message/retryable`的约束。
现RequestValidationError统一经`_fixed_error_response`生成400 INVALID_REQUEST；
合法请求ID原样回显，非法值生成安全`request_`编号，异常文本、Pydantic detail和
输入内容均不返回。原生D/E接口的既有422业务分类不受影响。

请求体协议/有限JSON/恢复/取消15项关联测试通过，并以正式ErrorEnvelope Schema
验证成功；完整76个非pytest模块连续3轮`293/293`通过，四项契约门禁、
`compileall`、`pip check`与`git diff --check`通过。真实Go/代理、MySQL多实例和
联合UAT未执行，R11仍开发中。证据见
[test-report-r11-request-validation-envelope-20261129.md](test-report-r11-request-validation-envelope-20261129.md)。


### 2026-11-29 增量：R21启动关键配置fail-fast

F/G启动此前只检查service token与回调URL非空。现要求token无首尾空白，DE_FG_URL为
http/https且含host、不含userinfo/query/fragment，downstream仅rules/integrated，
异步开关仅显式布尔值。校验发生在目录创建、schema检查、运行锁和worker前，错误
不包含token或完整URL。

新增3个unittest，启动配置/schema初始化关联8项通过；完整74个非pytest模块连续
3轮`275/275`通过，四项契约门禁与静态检查通过。DNS/TLS/代理、Secret Manager、
SSO/JWT和多实例配置一致性仍未验收，R09/R21保持部分实现。证据见
[test-report-r21-startup-config-20261129.md](test-report-r21-startup-config-20261129.md)。


### 2026-11-29 增量：R21异步布尔开关统一fail-fast

`DE_FG_ASYNC_ABORT`此前未知值被静默解释为false，`DE_FG_ASYNC_TASKS`启动校验和
运行期解析也各自实现，`DE_STARTUP_BOOTSTRAP`同样静默降级。现抽取共享布尔解析器，
仅允许空值或0/1/false/true/no/yes；启动期同时校验三个开关，运行期读取非法值同样
抛出错误，不再静默降级。原生API的`DE_ADMIN`/`DE_DEV`也接入同一规则：启动期
非法值失败，未执行lifespan的请求路径对非法值仍默认拒绝。

新增断言，非法`DE_STARTUP_BOOTSTRAP`、`DE_FG_ASYNC_ABORT`、
`DE_ADMIN`和`DE_DEV`启动失败；启动/管理/健康/异步配置16项通过。
完整93个非pytest模块连续3轮`378/378`通过，五项契约/元数据门禁、R21告警及
六指标联动门禁、`compileall`、`pip check`与`git diff --check`通过。真实配置
热更新、多实例一致性和Secret Manager仍未验收，R21保持部分交付。证据见
[test-report-r21-startup-config-20261129.md](test-report-r21-startup-config-20261129.md)。


### 2026-11-29 增量：R21证据留存配置fail-fast

`DE_EVIDENCE_RETAIN_DAYS`此前在模块导入时直接转int，负值可扩大证据删除范围；
`d3.purge()`直接调用也未校验范围。现环境变量和直接清理入口只接受0—3650的显式
整数，布尔、小数、负数、非数字和超上限值在访问存储前拒绝。F/G与原生API启动期
校验环境配置，管理端点继续返回既有400 INVALID_REQUEST。

新增2个unittest，留存配置与直接清理/管理端点关联15项通过。完整93个非pytest
模块连续3轮`377/377`通过，五项契约/元数据门禁、R21告警及六指标联动门禁、
`compileall`、`pip check`与`git diff --check`通过。真实清理调度、备份联动和
生产数据保留策略仍未验收，R21保持部分交付。证据见
[test-report-r21-evidence-retention-config-20261129.md](test-report-r21-evidence-retention-config-20261129.md)。


### 2026-11-29 增量：R13事件outbox真实TCP回执

原outbox回执测试多为Mock。现新增本机真实HTTP接收方，验证429失败保留原event_id与
Idempotency-Key并按next_at重试；DUPLICATE视为已接收；200无效JSON或错误event_id
保持pending并增加attempts。请求只使用当前ServiceAuth。

新增6个真实TCP unittest，outbox/回执边界非pytest专项7项通过；连续429达到8次后
标记EXHAUSTED并停止重试，同批失败只保留失败事件，批次上限外的未选中事件不增加
尝试次数。完整73个非pytest模块连续3轮`272/272`通过，四项契约门禁与静态检查
通过。生产G2/G4回执、MySQL同事务/多实例竞争、生产耗尽告警和SLO仍未验收，
R13/R21保持开发中。证据见
[test-report-r13-outbox-tcp-20261129.md](test-report-r13-outbox-tcp-20261129.md)。


### 2026-11-29 增量：R21显式数据库初始化

普通fg_api/原生API启动此前自动store.init并可能bootstrap seed，违反“初始化/迁移
必须显式执行”。现新增`python -m app.init_db`，Makefile `init-de`及文档命令；
默认启动只读检查schema，缺失立即失败且不创建文件。`DE_STARTUP_BOOTSTRAP=1`仅供
隔离测试/显式本地bootstrap；check-de和烟测显式设置，R19核心脚本显式初始化。

新增5个unittest，显式启动/store生命周期/DB健康专项13项通过；完整72个非pytest模块
连续3轮`266/266`通过，四项契约门禁与静态检查通过。该入口只是本地SQLite验证工具，
真实MySQL迁移/DBA签核/备份回滚仍待，R21保持部分交付。证据见
[test-report-r21-explicit-schema-init-20261129.md](test-report-r21-explicit-schema-init-20261129.md)。


### 2026-11-29 增量：R21异步轮询配置fail-fast

`DE_FG_ASYNC_POLL_MS`此前非法时静默回退200ms。现未设置为200ms，合法值必须为
大于等于50的整数；非整数、小数、0、负数、小于50均在启动运行锁/worker前拒绝。
任务提交继续使用同一校验，避免返回不一致轮询建议。

新增3个unittest，异步配置/任务/smoke健康关联8项通过；完整71个非pytest模块
连续3轮`261/261`通过，四项契约门禁与静态检查通过。客户端仍可选择不按建议轮询，
生产调度/SLO和启动隐式store.init OPEN问题未变，R21保持部分交付。证据见
[test-report-r21-async-poll-config-20261129.md](test-report-r21-async-poll-config-20261129.md)。


### 2026-11-29 增量：R12 F/G身份授权真实TCP回调

原F/G回调故障测试使用httpx.post Mock。现新增本机真实TCP身份/授权服务，验证逐资产
ALLOW发现、DENY过滤为空、inactive、无效JSON和503均fail-closed；回调错误正文不
回显。该证据替代本候选回调的Mock，不代表生产SSO/G1。

新增3个unittest，回调/发现专项10项通过；完整70个非pytest模块连续3轮`258/258`
通过，四项契约门禁与静态检查通过。生产SSO/JWT、真实G1、TLS/多实例/UAT仍待，
R09/R10/R12保持部分实现或开发中。证据见
[test-report-r12-fg-callback-tcp-20261129.md](test-report-r12-fg-callback-tcp-20261129.md)。


### 2026-11-29 增量：R14 FGX-15/16取消错误信封

直接/服务取消路由此前错误仍带兼容stage/detail。现DeError与普通Exception统一返回
固定ErrorEnvelope，只含request_id/code/message/retryable；原因、Go trace pair、
幂等、归属与权限校验不变。成功CANCEL_RECEIVED/CANCEL_ACCEPTED/
NO_OP_ALREADY_COMPLETED保持兼容，正式成功枚举与请求ID收紧仍OPEN。

后续同日切片已将两个路由成功响应投影为正式CancelResponse，并强制X-Request-ID；
上句仅表示本错误信封切片当时状态。

新增1个意外异常unittest并强化错误字段断言；取消请求/幂等/意图/执行链关联专项
8项通过。完整69个非pytest模块连续3轮`254/254`通过，四项契约门禁与静态检查
通过。真实远端强制中止、MySQL多实例原子取消和UAT仍未验收，R14保持开发中。
证据见[test-report-r14-cancel-error-envelope-20261129.md](test-report-r14-cancel-error-envelope-20261129.md)。


### 2026-11-29 增量：R19 C2/G1真实TCP适配器故障

原C2/G1适配器故障测试全部使用Mock。现新增本机127.0.0.1随机端口真实HTTP服务，
验证C2成功规范化、C2真实超时映射及G1 503/无效JSON fail-closed；错误不回显URL或
上游正文，服务与线程在测试结束关闭。

新增8个真实TCP unittest，覆盖成功、超时、504/500、无效JSON和响应上限；真实TCP/
Mock适配器专项18项通过。完整67个非pytest模块连续3轮`242/242`通过，四项契约
门禁与静态检查通过。本机夹具不等于真实C2/G1 API、版本、TLS/代理或生产SLO，
R19/R12仍开发中。证据见
[test-report-r19-http-adapter-tcp-20261129.md](test-report-r19-http-adapter-tcp-20261129.md)。


### 2026-11-29 增量：R19 G1 obligations fail-closed

原实现会忽略未知obligation类型、记录skipped后继续查询，或对不支持的已有过滤器
operator保持原条件，存在放宽行级范围风险。现G1决策通过本地schema校验；D层只允许
可下推ROW_FILTER，未知类型、畸形scope、不可下推属性及不支持operator统一
AUTHORIZATION_DENIED，在业务查询前结束。

新增4个obligations unittest并扩展真实TCP G1形状验证，相关专项27项通过；完整
68个非pytest模块连续3轮`251/251`通过，四项契约门禁与静态检查通过。COLUMN_MASK/
ROW_LIMIT/TIME_WINDOW尚未实现，真实G1/MySQL/多实例仍待，R19/R12保持开发中。证据见
[test-report-r19-obligations-fail-closed-20261129.md](test-report-r19-obligations-fail-closed-20261129.md)。


### 2026-11-29 增量：R21本机SQLite与关键JSON恢复演练

在临时目录使用SQLite在线backup API对D/E平台库生成独立备份并记录SHA-256；备份
integrity_check为ok。修改源库/删除证据后，从备份恢复到新库并验证任务与证据复原；
损坏备份在恢复前被拒绝，源库保留。

新增5个unittest，平台/业务SQLite分别备份并联合恢复；完成缓存、context receipt
和event outbox生成带SHA-256 manifest的本地快照，恢复前先校验全部哈希，删除后可
联合恢复。SQLite/JSON恢复与健康专项9项通过。本演练不证明MySQL物理/逻辑备份、binlog/PITR、主从、
RPO/RTO、跨存储原子恢复、升级回退或生产恢复；R21继续部分交付。
完整82个非pytest模块连续3轮`323/323`通过，四项契约门禁与静态检查通过。
证据见[test-report-r21-sqlite-backup-restore-20261129.md](test-report-r21-sqlite-backup-restore-20261129.md)。


### 2026-11-29 增量：R19 C2/G1响应结构fail-closed

C2成功此前只要求JSON对象，未校验rows/row_count/columns/meta类型；G1也未校验
decision枚举和obligations结构。现C2要求对象数组rows、非负整数row_count且长度一致，
columns/meta结构正确；畸形error对象转为固定安全错误。G1只接受ALLOW/DENY，
obligations如存在必须为数组，否则DENY。

新增3个真实TCP unittest，真实TCP/Mock适配器专项23项通过；完整67个非pytest模块
连续3轮`247/247`通过，四项契约门禁与静态检查通过。真实C2/G1 API、TLS/代理/
多实例/SLO仍未验收，R19/R12保持开发中。证据见
[test-report-r19-http-adapter-tcp-20261129.md](test-report-r19-http-adapter-tcp-20261129.md)。


### 2026-11-29 增量：R19 C2/G1 3xx fail-closed

真实TCP矩阵发现C2/G1原先只拒绝4xx/5xx，3xx若带合法JSON可能被误当作成功。现C2仅
接受2xx，3xx返回EXECUTION_ERROR；G1非2xx直接DENY，不解析重定向响应。新增2个真实
TCP 302测试，验证合法ALLOW/rows JSON也不能绕过。

真实TCP/Mock适配器专项20项通过；完整67个非pytest模块连续3轮`244/244`通过，
四项契约门禁与静态检查通过。真实C2/G1提供方、TLS/代理/多实例/SLO仍未验收，
R19/R12保持开发中。证据见
[test-report-r19-http-adapter-tcp-20261129.md](test-report-r19-http-adapter-tcp-20261129.md)。


### 2026-11-29 增量：R11 FGX-09服务执行查询

冻结契约中的`GET /internal/v1/service-executions/{id}`此前缺失。现服务执行完成时
在缓存行内保存service_ref与dep_snapshot摘要引用，POST兼容响应不变；GET按ID查询后
重新检查owner与当前service.invoke，返回正式ServiceExecutionResponse。

新响应将步骤id投影为step_id，只返回step_id/execution_id/status；FAILED错误只保留
code/message/retryable。旧记录缺历史版本/快照元数据返回409 REFERENCE_NOT_READY，
不按当前定义猜测。E的失败及空数据终止步骤同时记录实际execution_id。

新增7个unittest，相关服务/恢复/订单专项21项通过；完整64个非pytest模块连续
3轮`214/214`通过，四项契约门禁与静态检查通过。真实Go capture、真实MySQL/
多实例和生产持久化仍未验收，R11保持开发中。证据见
[test-report-r11-service-execution-get-20261129.md](test-report-r11-service-execution-get-20261129.md)。


### 2026-11-29 增量：R11 FGX-06直接执行正式响应

FGX-06成功路径此前直接返回D内部task_id/meta/data结构。现投影为冻结
ExecutionResponse：data→result，资产meta生成实际ASSET依赖，evidence ID投影为
execution_id对象；SUCCESS/EMPTY error=null，FAILED/PARTIAL按正式错误与原因字段
裁剪。新完成结果以正式形状进入幂等缓存，旧缓存命中时响应前投影且不重新派发。

新增3个unittest，直接执行/R19/运维/订单/缺值关联非pytest专项48项通过；完整
64个非pytest模块连续3轮`217/217`通过，四项契约门禁与静态检查通过。缓存依赖与
证据引用同时严格校验，损坏或跨执行关联的缓存不会被当作成功结果返回。正式
ExecutionRequest的preconditions/rule_ref兼容差异仍OPEN；非成功HTTP错误信封和
真实Go/MySQL验证仍未关闭，R11保持开发中。证据见
[test-report-r11-direct-execution-response-20261129.md](test-report-r11-direct-execution-response-20261129.md)。


### 2026-11-29 增量：R11 FGX-07服务执行正式响应

同步/异步服务执行共享门面此前返回status/result/step_executions/evidence_refs旧形状。
现复用FGX-09正式投影，POST返回service_execution_id、service_ref、依赖快照引用、
正式步骤与受控错误；同键重放返回同一正式结果且不重新执行。旧缓存缺服务版本/
依赖快照元数据时返回409 REFERENCE_NOT_READY，不从当前定义猜测。

FGX-09专项、异步、真实SQL订单、缺值及R19 HTTP故障关联43项通过；R19核心链改
以service_execution_id、service_ref、dependency_snapshot_ref和step_id验证。
完整64个非pytest模块连续3轮`216/216`通过，四项契约门禁与静态检查通过。真实Go、
MySQL/多实例和生产UAT仍未验收，R11保持开发中。证据见
[test-report-r11-service-execution-post-20261129.md](test-report-r11-service-execution-post-20261129.md)。


### 2026-11-29 增量：R11 FGX-07/09正式错误信封

FGX-07/09此前虽已返回正式成功响应，DeError仍经全局兼容handler暴露stage/detail/
trace等内部字段。现仅这两个路由捕获DeError并返回冻结ErrorEnvelope：顶层request_id
与响应头一致，error只含code/message/retryable；其他兼容路由保持不变。

新增1个错误信封unittest并强化FGX-09缺请求ID测试；服务合同/查询/R19 HTTP关联
22项通过。完整64个非pytest模块连续3轮`218/218`通过，四项契约门禁与静态检查
通过。直接执行及其他兼容路由错误信封、真实Go/MySQL/多实例和UAT仍未收口，R11
保持开发中。证据见
[test-report-r11-service-error-envelope-20261129.md](test-report-r11-service-error-envelope-20261129.md)。


### 2026-11-29 增量：R11 FGX-06正式错误信封

FGX-06直接执行此前成功已正式化，但DeError和D非成功结果仍暴露stage/detail或
内部失败结构。现两类错误统一为ErrorEnvelope：request_id与响应头一致，error仅含
code/message/retryable；D路由状态码保留，未知/畸形错误回退INTERNAL_ERROR。

UNCERTAIN记录与同键409保持不变，“原键不安全”改由execution-requests/lookup的
safe_to_resubmit_same_key=false表达，不再依赖error.detail。直接执行/R19/服务合同/
查询关联35项通过；完整64个非pytest模块连续3轮`219/219`通过，四项契约门禁与
静态检查通过。其他兼容路由错误信封仍待逐项收口，R11保持开发中。证据见
[test-report-r11-direct-error-envelope-20261129.md](test-report-r11-direct-error-envelope-20261129.md)。


### 2026-11-29 增量：R11 FGX-08证据响应契约

FGX-08证据读取此前缺少冻结Schema的测试门禁，错误仍走兼容详情。现成功响应通过
EvidenceResponse验证，字段限定执行ID、状态、实际依赖、来源引用、计算依据与
脱敏说明；强制合法X-Request-ID，DeError返回只含code/message/retryable的正式
错误信封。既有evidence.read授权、owner匹配和内容裁剪保持不变。

新增2个unittest，证据契约/内部投影专项7项通过；完整65个非pytest模块连续
3轮`221/221`通过，四项契约门禁与静态检查通过。真实MySQL/G2回传、敏感字段覆盖、
Go客户端和多实例仍未验收；R11保持开发中。证据见
[test-report-r11-evidence-response-20261129.md](test-report-r11-evidence-response-20261129.md)。


### 2026-11-29 增量：R11正式路由意外异常信封

FGX-06/07/08/09已对DeError返回正式信封，但普通Exception仍可能落入框架默认500。
现四个路由包装层捕获未预期Exception并返回固定500 INTERNAL_ERROR，仅含安全
request_id/code/message/retryable，不暴露异常类型、消息、堆栈或路径。

捕获不改变底层业务语义：直接执行已写入的UNCERTAIN保留，仍需原键lookup核实。
新增4个unittest，正式路由合同/查询/证据专项30项通过；完整65个非pytest模块
连续3轮`225/225`通过，四项契约门禁与静态检查通过。其他兼容路由错误迁移和
真实Go/MySQL/多实例仍未完成，R11保持开发中。证据见
[test-report-r11-contract-unexpected-errors-20261129.md](test-report-r11-contract-unexpected-errors-20261129.md)。


### 2026-11-29 增量：R11 FGX-04资产上下文正式响应

FGX-04此前成功由pytest Schema覆盖，但非pytest门禁、请求ID与正式错误信封未收口。
现强制合法X-Request-ID，成功通过AssetContextResponse，DeError及普通Exception均
返回固定安全信封。撤权、未知资产、回执失败均不签发context_receipt；
chip-gap-metric继续NOT_READY，不因契约通过放开执行。

新增3个unittest，资产上下文/内部投影专项8项通过；完整66个非pytest模块连续
3轮`228/228`通过，四项契约门禁与静态检查通过。真实A目录、版本解析、数据范围、
Go/MySQL/多实例仍未验收，R11保持开发中。证据见
[test-report-r11-asset-context-formal-20261129.md](test-report-r11-asset-context-formal-20261129.md)。


### 2026-11-29 增量：R11 FGX-03/05发现接口正式响应

资产发现与服务发现此前已校验冻结请求并分页，但请求ID、成功Schema和正式错误信封
未形成非pytest门禁。现两路由强制合法X-Request-ID，成功分别通过
DiscoverAssetsResponse/DiscoverServicesResponse，DeError及普通Exception返回固定
安全信封；权限过滤和目录权威不变。

新增2个unittest并强化既有分页Schema断言，发现契约专项7项通过；完整66个非pytest
模块连续3轮`230/230`通过，四项契约门禁与静态检查通过。真实A目录、外部服务目录、
Go/MySQL/多实例仍未验收，R11保持开发中。证据见
[test-report-r11-discovery-response-20261129.md](test-report-r11-discovery-response-20261129.md)。


### 2026-11-29 增量：R11 FGX-17引用验证正式响应

FGX-17此前已校验引用请求并返回PASS/BLOCKED，但请求ID、成功Schema与正式错误信封
未形成门禁。现强制X-Request-ID，成功通过ReferenceValidationResponse及PASS全VALID
约束，DeError/普通Exception返回固定安全信封。PASS仍不构成发布授权、预约或长期有效
证明。

引用契约专项5项通过；完整66个非pytest模块连续3轮`232/232`通过，四项契约门禁
与静态检查通过。真实A目录、版本图、发布锁、Go/MySQL/多实例仍未验收，
R11保持开发中。证据见
[test-report-r11-reference-response-20261129.md](test-report-r11-reference-response-20261129.md)。


### 2026-11-29 增量：R11 FGX-14恢复lookup正式响应

FGX-14此前请求核心字段已严格校验，但错误仍走兼容详情，UNKNOWN成功缺少非pytest
Schema门禁。现UNKNOWN通过ExecutionLookupResponse，DeError/普通Exception返回固定
安全信封；owner、digest、异步归属、当前权限和cancel-intent enrichment不变。

为兼容现有调用，本批暂不强制X-Request-ID并保留OPEN。lookup契约专项3项通过；
完整66个非pytest模块连续3轮`233/233`通过，四项契约门禁与静态检查通过。真实
JSON原子lookup、Go/MySQL/多实例仍未验收，R11保持开发中。证据见
[test-report-r11-lookup-response-20261129.md](test-report-r11-lookup-response-20261129.md)。


### 2026-11-29 增量：R11/R21 FGX-11正式错误信封

FGX-11成功已通过OperationsResponse且使用ServiceAuth，但DeError/意外异常仍走兼容
详情。现路由统一返回固定ErrorEnvelope，仅含request_id/code/message/retryable；
ServiceAuth失败、缺失请求ID和探针异常均不泄露内部错误、路径或存储细节。

新增1个unittest，运维状态与健康关联28项通过；完整66个非pytest模块连续
3轮`234/234`通过，四项契约门禁与静态检查通过。真实A/B/C、C2/G1、Go capture、
MySQL多实例和部署监控仍未验收，R11/R21保持开发中/部分交付。证据见
[test-report-r11-r21-operations-status-20261129.md](test-report-r11-r21-operations-status-20261129.md)。


### 2026-11-29 增量：R18抽页身份隔离与Figma V1.1来源登记

R18原有截图采集只在本抽页声明身份时覆盖浏览器状态，未声明项会继承前一张截图身份，
manifest却回填`demo-admin`。抽查确认治理、设置和用量等管理员PNG实际显示禁止页，
不能作为视觉验收证据。现41个抽页全部隔离身份：39个非公开页显式声明角色，2个公开
登录页清空身份；manifest记录实际值，同步门禁逐项核对声明与元数据。

`node --check`、Python编译与R18 manifest同步门禁通过；身份分布为18 admin、14
engineer、7 user、2 public。当前缺`node_modules`、Go工具链和可运行二进制，未重新
采集PNG，已提交管理员基线仍需重建。R18保持开发中。证据见
[test-report-r18-identity-isolation-20261129.md](test-report-r18-identity-isolation-20261129.md)。

用户已提供UI V1.1 Figma原型。首轮对照登记侧栏分组、应用列表分类/最近使用、
账户与企业切换以及应用配置展示差异；A–E专业页面不得由F/G重造。任务归属与
WeKnora组件复用矩阵见[figma-v1.1-ui-task-map.md](figma-v1.1-ui-task-map.md)。


### 2026-11-29 增量：R18离线图标与前端入口闭包

活动入口此前引用未入库的TDesign离线图标保护，应用页还缺少上游
`ResourceCardAvatar`、`ResourceIcon`及7个导航SVG；忽略规则也会吞掉恢复文件。
现按Tencent/WeKnora `main@c3786353`同源恢复离线保护、本地0.4.1 sprite和资源图标
依赖，index.html预加载本地sprite，CDN只保留不可执行的去重占位节点。

新增从`src/main.ts`递归跟随静态、副作用和动态import的无依赖门禁，当前50个可达
文件、0缺失。离线保护专项覆盖5个版本、重复安装、DOM延迟和非浏览器环境，3/3通过；
sprite Git blob与官方`e1589361…`一致。当前无`node_modules`、Go工具链和运行二进制，
真实Vite/Chromium回归仍未执行，R18保持开发中。证据见
[test-report-r18-offline-icons-import-closure-20261129.md](test-report-r18-offline-icons-import-closure-20261129.md)。


### 2026-11-29 增量：R03聊天页请求生命周期隔离

聊天页此前只中止发送流，会话元数据、历史分页和证据读取可在路由离开或抽屉关闭后
继续提交迟到结果，甚至触发卸载后的历史刷新。现新增`RequestGeneration`，并给
`MessageHistory`增加主动失效入口；Chat页统一在路由离开/组件卸载时中止页面读取、
证据读取和发送流，离页后不再刷新历史。独立证据请求替换/关闭时也会取消上一请求。

请求代次3场景、迟到消息页抑制、Chat脚本语法和入口闭包51文件门禁通过。当前无
`node_modules`、Go工具链及运行二进制，完整前端测试与真实浏览器离页回归未执行；
R03保持部分完成，其他页面异步读取继续审计。证据见
[test-report-r03-chat-request-lifecycle-20261129.md](test-report-r03-chat-request-lifecycle-20261129.md)。


### 2026-11-29 增量：R03应用详情页请求生命周期

应用详情页的应用、发布历史、模型、资产和运行状态请求此前未绑定组件生命周期；
快速重载时旧历史reset也可能先完成。现给`PagedCollection`增加主动失效入口，详情页
使用页面AbortController与独立请求代次；新详情读取先失效旧历史，组件卸载时中止
全部读取并失效恢复草稿状态。

详情页脚本语法、迟到分页抑制和51文件入口闭包门禁通过。完整前端测试和真实浏览器
快速重载/离页回归仍受本机缺少`node_modules`、Go工具链及运行二进制限制；R03继续
保持部分完成，下一步审计Editor与治理页。证据见
[test-report-r03-application-detail-lifecycle-20261129.md](test-report-r03-application-detail-lifecycle-20261129.md)。


### 2026-11-29 增量：R03编辑器外层请求生命周期

`ApplicationDraft`原有加载/保存/检查/发布代次保持不变。Editor页新增页面级
AbortController与模型、选择器请求代次；应用HTTP、模型目录、资产分页和服务版本
分页在组件卸载时中止或失效，迟到结果不能更新目录、错误、loading或打开选择器。
一秒时钟继续在卸载时清理。

Editor脚本语法、RequestGeneration最新请求/释放语义、51文件入口闭包门禁通过。
完整前端测试和真实浏览器编辑页离页/抽屉/快速切换回归仍受本机依赖限制；R03继续
保持部分完成，下一步审计治理页。证据见
[test-report-r03-editor-lifecycle-20261129.md](test-report-r03-editor-lifecycle-20261129.md)。


### 2026-11-29 增量：R03治理页请求生命周期

治理页已有授权、异常状态与审计跳转代次，但分页和静态运营/配置请求未绑定页面取消，
卸载时也未失效分页，应用目录请求仅靠代次隔离。现增加页面AbortController、
静态请求代次和卸载时collection失效；应用目录分页绑定取消，首次load未完成即离页
不再继续加载目录。GrantMutation、ExceptionTransition与审计导航原语保持。

四页脚本语法、分页迟到抑制、51文件入口闭包及41抽页R18身份门禁通过。完整前端测试
和真实浏览器Tab/Drawer快速切换仍受本机依赖限制；R03保持部分完成。后续前端优先
转入Figma共享壳层和应用页视觉/交互优化。证据见
[test-report-r03-governance-lifecycle-20261129.md](test-report-r03-governance-lifecycle-20261129.md)。


### 2026-11-29 增量：R18用户应用页Figma视觉

依据UI V1.1节点`4-2 应用`，用户应用目录将搜索占位、标准应用标识、卡片辅助信息、
底部体验说明和卡片悬浮反馈收敛到Figma结构；管理页表格、发布状态和操作密度保持。
未伪造分类元数据，也未把`updated_at`冒充“最近使用”。

Applications脚本语法、51文件入口闭包和41抽页R18身份门禁通过。当前无依赖和运行
二进制，不能生成新PNG或执行像素/键盘/窄屏浏览器回归，因此不构成视觉签收；R18仍
开发中。证据见
[test-report-r18-applications-visual-20261129.md](test-report-r18-applications-visual-20261129.md)。


### 2026-11-29 增量：R18账户与当前企业弹层

依据UI V1.1节点`35-3354`，账户菜单重构为用户/角色头部、当前企业卡片、带说明的
设置入口和独立退出操作；打开后聚焦关闭按钮，支持Esc返回账户按钮和点击外部关闭。
增加阴影、焦点轮廓、进入动画、窄屏宽度及reduced-motion处理。当前无真实企业成员
关系，未显示不可执行的租户切换，R10接入后再开放。

App脚本语法、12项ARIA/键盘/视觉锚点和51文件入口闭包门禁通过。当前无依赖与运行
二进制，真实焦点顺序、窄屏遮挡和像素签收未执行；R18保持开发中。证据见
[test-report-r18-account-panel-20261129.md](test-report-r18-account-panel-20261129.md)。


### 2026-11-29 增量：R18侧栏导航视觉与交互

共享壳层主导航改为语义nav，现有F/G入口增加分类标识、活动强调线、键盘焦点、禁用态、
搜索去空格/大小写不敏感和无匹配提示；侧栏、分组、折叠导航与聊天历史补齐层级和反馈。
未新增A–E专业页面路由，避免越过页面归属。

App脚本语法、9项导航结构/视觉/可访问性锚点和51文件入口闭包门禁通过。当前无依赖
与运行二进制，真实键盘顺序、折叠/窄屏和截图签收未执行；R18保持开发中。证据见
[test-report-r18-sidebar-navigation-20261129.md](test-report-r18-sidebar-navigation-20261129.md)。


### 2026-11-29 增量：R18聊天页与历史侧栏视觉

历史侧栏增加当前会话上下文卡、统一返回/新建标识、搜索按钮组合、空态和会话焦点反馈。
聊天主区升级顶部状态、品牌欢迎卡、建议问题、消息头像与分层气泡、处理中状态、结果/
证据层级和输入区快捷键/焦点反馈，并补齐窄屏与reduced-motion。消息协议、SSE、停止
接收、分页和证据读取逻辑未改。

App/Chat脚本语法、16项聊天视觉与交互锚点、51文件入口闭包和41抽页R18身份门禁通过。
当前无依赖与运行二进制，真实滚动、键盘、停止接收、Drawer和宽窄屏截图未执行；
R18保持开发中。证据见
[test-report-r18-chat-visual-20261129.md](test-report-r18-chat-visual-20261129.md)。


### 2026-11-29 增量：R18应用详情与发布历史视觉

CAND-06/07增加发布状态标题、当前状态/模型/能力引用/目录来源摘要卡、权限边界说明，
发布历史增加不可变快照说明、只读标识、版本/时间/说明/状态层级、空态和分页操作样式。
草稿与当前发布差异、恢复草稿、发布分页和请求生命周期逻辑未改。

ApplicationDetail脚本语法、10项详情/发布视觉锚点、51文件入口闭包和41抽页身份门禁
通过。当前无依赖和运行二进制，差异Drawer、恢复Dialog、表格宽窄屏和截图签收未执行；
R18保持开发中。证据见
[test-report-r18-application-detail-visual-20261129.md](test-report-r18-application-detail-visual-20261129.md)。


### 2026-11-29 增量：R18四组应用配置编辑器视觉

PAGE-F2-02增加四组配置状态标签、组编号/名称/用途说明、统一表单工作区、引用空态、
受控能力面板、选择器搜索/已选数量/空态和发布检查摘要。窄屏间距与选择器工具栏同步
适配；草稿CAS、请求生命周期、检查预算、发布确认和恢复草稿语义未改。

Editor脚本语法、11项配置组/引用/选择器/发布摘要锚点、51文件入口闭包和41抽页身份
门禁通过。当前无依赖和运行二进制，Tab键盘、选择器、发布Drawer和截图签收未执行；
R18保持开发中。证据见
[test-report-r18-editor-visual-20261129.md](test-report-r18-editor-visual-20261129.md)。


### 2026-11-29 增量：R18治理页视觉与交互

CAND-08—17增加企业治理标题层级、统一Tab、搜索/采样状态条、独立筛选面板、表格行
hover、状态/审计结果徽标、运行状态指示点、居中分页及授权/异常Drawer说明。窄屏下
选择器和日期范围自适应；筛选、详情、授权审阅、撤销隔离和异常CAS逻辑未改。

Governance脚本语法、11项治理视觉锚点、51文件入口闭包和41抽页身份门禁通过。当前无
依赖和运行二进制，Tab键盘、筛选、Drawer、横向滚动和截图签收未执行；R18保持开发中。
证据见
[test-report-r18-governance-visual-20261129.md](test-report-r18-governance-visual-20261129.md)。


### 2026-11-29 增量：R18资产/服务目录视觉与生命周期

`/assets`、`/services`增加能力目录层级、搜索/计数/刷新工具栏、类型标识卡片、版本
层级、详情摘要头、契约Tab和上下文loading。目录分页绑定页面取消，运行状态与资产
上下文使用请求代次，切换详情/卸载时取消旧请求；可发现不等于执行授权的边界保留。

References脚本语法、10项目录/契约/生命周期锚点、51文件入口闭包和41抽页身份门禁
通过。当前无依赖和运行二进制，真实A4/D/E目录、契约Drawer、分页和截图签收未执行；
R18/R03保持开发中。证据见
[test-report-r18-catalog-visual-20261129.md](test-report-r18-catalog-visual-20261129.md)。


### 2026-11-29 增量：R18设置页视觉与生命周期

设置页增加设置中心层级、个人/模型/企业运营/能力接入分组导航、面板编辑状态、模型
标识与状态色，并保留未接入能力的明确占位。设置读写、初始读取和模型测试绑定页面
取消与请求代次，SettingsDraft新增卸载失效；密钥仍只在服务端环境变量中。

Settings脚本语法、10项分区/模型/生命周期锚点、SettingsDraft迟到加载抑制、51文件
入口闭包和41抽页身份门禁通过。当前无依赖和运行二进制，模型连接、设置冲突、离开
确认、窄屏和截图签收未执行；R18/R03保持开发中。证据见
[test-report-r18-settings-visual-20261129.md](test-report-r18-settings-visual-20261129.md)。


### 2026-11-29 增量：R18登录与状态页视觉

登录页增加验证环境、身份用途预览、Enter登录、保障标签和离页后迟到认证结果隔离；
403/404增加状态码、说明、服务端权限提示、返回应用和返回上一页。演示身份不等于
真实SSO，前端状态不替代服务端权限校验。

Login/State脚本语法、13项视觉/键盘/状态操作锚点、51文件入口闭包和41抽页身份门禁
通过。当前无依赖和运行二进制，Enter登录、焦点顺序、历史返回和截图签收未执行；
R18保持开发中。证据见
[test-report-r18-login-state-visual-20261129.md](test-report-r18-login-state-visual-20261129.md)。


### 2026-11-29 增量：R18跨页面视觉基础

全局统一表面/边框/文字/品牌/圆角/阴影/焦点令牌，并收敛标题、focus-visible、卡片、
状态徽标、表格、行hover和reduced-motion。新增16锚点设计令牌静态门禁并接入
`test:cognara`，防止后续页面移除统一基础。

设计令牌门禁、51文件入口闭包和41抽页R18身份门禁通过。当前无依赖和运行二进制，
Vite、浏览器截图、颜色对比和焦点顺序签收未执行；R18保持开发中。证据见
[test-report-r18-visual-foundation-20261129.md](test-report-r18-visual-foundation-20261129.md)。


### 2026-11-29 增量：R18移动导航与跳到正文

发现窄屏会隐藏完整侧栏但紧凑导航仅依赖`collapsed=true`渲染，默认移动端可能无主导航。
现紧凑导航始终参与渲染：桌面非折叠CSS隐藏，桌面折叠和640px以下显示；补齐资产、
服务等入口，并增加skip link与可聚焦main目标。设计基础门禁扩展到23项并禁止旧
`v-else class="compact-nav"`结构回归。

App脚本、23项视觉/响应式门禁、51文件入口闭包和41抽页身份门禁通过。当前无依赖和
运行二进制，390px截图、触摸目标与焦点跳转未执行；R18保持开发中。证据见
[test-report-r18-responsive-navigation-20261129.md](test-report-r18-responsive-navigation-20261129.md)。


### 2026-11-29 增量：R18可访问性静态契约

新增18文件可访问性门禁并接入`test:cognara`：检查图片alt、Drawer/Dialog标题、
图标按钮名称、target=_blank rel、页面h1、skip link/main、全局焦点移除和正tabindex。
当前所有高置信静态检查通过；该门禁不替代axe、DOM可访问名称、焦点陷阱、颜色对比
或人工键盘/读屏验收。

可访问性、23项视觉基础和51文件入口闭包门禁通过，R18 41抽页身份门禁不变。R18完整
A11Y继续开放。证据见
[test-report-r18-accessibility-contract-20261129.md](test-report-r18-accessibility-contract-20261129.md)。


### 2026-11-29 增量：R18跨页面UI状态契约

聊天页补初始加载态，会话归属/应用发布/历史读取完成前不再提前显示欢迎与输入区，
并支持aria-live和reduced-motion。新增9页面38锚点UI状态门禁并接入`test:cognara`，
覆盖加载、错误、空态、冲突、处理中、未连接、403/404等关键状态。

状态、可访问性、23项视觉基础、51文件入口闭包和41抽页身份门禁通过。静态契约不
证明布局、转场和动态播报，真实浏览器加载/错误/空态仍需签收；R18保持开发中。证据见
[test-report-r18-ui-state-contract-20261129.md](test-report-r18-ui-state-contract-20261129.md)。


### 2026-11-29 增量：R18键盘操作契约

新增全局`/`快捷键聚焦侧栏导航/会话搜索，折叠状态自动展开；两个搜索输入声明
aria-keyshortcuts。所有Drawer/Dialog显式声明Esc策略，忙碌时禁止关闭。登录Enter、
聊天Enter、账户Esc保持。新增17 Vue文件键盘门禁并接入`test:cognara`。

键盘、状态、A11Y、23项视觉基础、51文件入口闭包和41抽页身份门禁通过。真实Tab顺序、
焦点陷阱、焦点恢复、快捷键冲突和读屏播报仍需Chromium/axe/人工签收；R18保持开发中。
证据见
[test-report-r18-keyboard-contract-20261129.md](test-report-r18-keyboard-contract-20261129.md)。


### 2026-11-29 增量：R18动态状态ARIA播报

新增全局polite/assertive live regions和播报代次队列，路由变化清理旧状态；登录接入
身份验证与失败播报，聊天接入初始加载、处理、完成、停止接收、历史和证据读取状态。
可访问性门禁同时要求App live regions、sr-only样式、播报模块及关键页面调用存在。

播报代次/覆盖/清理、App/Chat/Login脚本、A11Y、38状态、17键盘、23视觉、52文件入口
闭包和41抽页身份门禁通过。真实读屏播报时机、重复抑制、SSE/证据流和TDesign Alert
去重仍需浏览器验收；R18保持开发中。证据见
[test-report-r18-live-regions-20261129.md](test-report-r18-live-regions-20261129.md)。


### 2026-11-29 增量：R18应用进入防重复与会话请求隔离

用户应用列表快速重复点击“进入应用”可并发创建多个会话。现增加enteringId单请求门禁，
当前按钮loading、其他按钮禁用；会话创建绑定页面AbortController，卸载时中止并失效
目录与创建状态机，进入/失败接入live region。前端不生成session ID，仍使用服务端结果。

Applications/Chat脚本、40状态、18文件A11Y、17文件键盘、52文件入口闭包和41抽页身份
门禁通过。真实双击/慢网/离页与读屏焦点仍需浏览器签收；R18/R03保持开发中。证据见
[test-report-r18-application-entry-ui-20261129.md](test-report-r18-application-entry-ui-20261129.md)。


### 2026-11-29 增量：R18应用搜索防抖

应用目录连续输入此前每键触发服务端重置。现新增DebouncedRunner，应用搜索220ms防抖，
排队时显示loading；重试、模板核对和离页取消待执行搜索，核对期间不重复触发。
分页代次与页面取消继续隔离旧响应。

防抖合并/取消、Applications脚本、40状态、18 A11Y、17键盘、53文件入口闭包和41抽页
身份门禁通过。真实慢网请求次数、视觉闪烁和220ms体验仍需浏览器评审；R18保持开发中。
证据见
[test-report-r18-search-debounce-20261129.md](test-report-r18-search-debounce-20261129.md)。


### 2026-11-29 增量：R18全站检索行为审计

应用、治理筛选、资产/服务目录均使用服务端检索/分页，统一复用220ms DebouncedRunner、
排队loading和离页取消；显式刷新/状态变更会取消待执行筛选。设置、登录、导航搜索为
本地或即时操作，不引入无意义延迟。

References/Governance脚本、防抖契约、43状态、18 A11Y、17键盘、23视觉、53文件入口
闭包和41抽页身份门禁通过。真实请求次数、慢网闪烁、治理日期事件和220ms主观体验仍
需浏览器验收；R18保持开发中。证据见
[test-report-r18-search-audit-20261129.md](test-report-r18-search-audit-20261129.md)。


### 2026-11-29 增量：R18动作反馈一致性

治理、目录、应用、发布历史刷新/重试补齐loading+disabled；模型测试期间禁用其他模型
按钮。新增Action Feedback门禁21锚点并接入`test:cognara`，覆盖进入、发送、停止、
保存、检查、发布、刷新、重载、登录、加载更多、模型测试和恢复草稿。

动作、43状态、18 A11Y、17键盘、53文件入口闭包和41抽页身份门禁通过。静态契约不能
证明慢网/失败/并发最终状态，成功提示和live region去重仍需浏览器验收；R18保持开发
中。证据见
[test-report-r18-action-feedback-20261129.md](test-report-r18-action-feedback-20261129.md)。


### 2026-11-29 增量：R18错误与成功播报去重

登录、聊天和应用列表的手动assertive播报与错误TAlert存在双播报风险。现视觉Alert
保留但设置aria-live=off，由全局assertive region唯一动态播报；应用列表错误改由watch
统一播报，进入流程不再重复调用。无手动播报页面继续由TAlert承担错误语义。

新增播报去重门禁并接入`test:cognara`，同时通过21动作、43状态、18 A11Y、17键盘、
53文件入口闭包和41抽页身份门禁。真实读屏DOM角色、失败重试和SSE播报节奏仍需
浏览器验收；R18保持开发中。证据见
[test-report-r18-announcement-dedup-20261129.md](test-report-r18-announcement-dedup-20261129.md)。


### 2026-11-29 增量：R18 TDesign Alert/Message ARIA审计

核对固定`tdesign-vue-next@1.19.2`提交`ce4c6e99`官方源码：Alert与Message根节点均无
role/aria-live/aria-atomic，视觉Alert和toast不能替代读屏播报。现所有动态错误页面
接入assertive region，保存/发布/恢复/授权/模型测试等成功toast接入polite region；
手动播报Alert保留aria-live=off作为未来升级去重策略。

播报覆盖门禁、6页脚本、21动作、43状态、18 A11Y、17键盘、53文件入口闭包和41抽页
身份门禁通过。真实DOM/播报时机和升级后ARIA仍需浏览器验收；R18保持开发中。证据见
[test-report-r18-tdesign-aria-audit-20261129.md](test-report-r18-tdesign-aria-audit-20261129.md)。


### 2026-11-29 增量：R18 Chromium基础无障碍Smoke

现有Chromium smoke新增assertBasicA11y，对登录、应用入口和13主要路由检查按钮/表单
可访问名称、图片alt、链接名称、唯一h1和重复id；登录身份下拉补aria-label，服务契约
Drawer补Escape隐藏断言。A11Y/键盘静态门禁同时检查这些smoke调用存在。

smoke语法、A11Y、键盘、53文件入口闭包和41抽页身份门禁通过。当前无依赖/Go/运行
二进制，Chromium smoke尚未实际执行，不能登记为通过；R18保持开发中。证据见
[test-report-r18-browser-a11y-smoke-20261129.md](test-report-r18-browser-a11y-smoke-20261129.md)。


### 2026-11-29 增量：R18异步页面aria-busy

登录、应用、聊天、编辑器、治理、目录、设置和应用详情根节点增加动态aria-busy，
覆盖读取、搜索排队、保存、检查、发布、回复、模型测试和历史读取。A11Y门禁增加8个
页面busy条件检查，结构或条件移除会失败。

8页脚本、18文件A11Y、43状态、21动作、播报去重、53文件入口闭包和41抽页身份门禁
通过。真实屏幕阅读器busy时机和动态恢复仍需浏览器验收；R18保持开发中。证据见
[test-report-r18-aria-busy-20261129.md](test-report-r18-aria-busy-20261129.md)。


### 2026-11-29 增量：R18 Drawer/Tabs ARIA结构

核对TDesign 1.19.2源码：Drawer无内建dialog角色但透传attrs，Tabs导航/面板均为普通
div且缺tablist/tab/tabpanel和方向键。现8个应用Drawer显式补role=dialog、aria-modal、
aria-label和Esc策略，A11Y门禁逐Drawer检查；Tabs完整语义保留为后续优先项，不冒充
已支持键盘Tab模式。

6页脚本、A11Y、17键盘、43状态、21动作、53文件入口闭包和41抽页身份门禁通过。真实
焦点陷阱/恢复、Drawer关闭控件和Tabs键盘仍未浏览器验收；R18保持开发中。证据见
[test-report-r18-drawer-tabs-aria-20261129.md](test-report-r18-drawer-tabs-aria-20261129.md)。


### 2026-11-29 增量：R18 AccessibleTabs应用层包装

TDesign 1.19.2 Tabs导航/面板均为div且缺tablist/tab/tabpanel和方向键。新增
AccessibleTabs包装，保留原渲染事件，运行时补角色、ID关联、roving tabindex，并支持
方向键/Home/End/Enter/Space、跳过禁用项。应用详情、编辑器、治理两处和服务契约均已
替换，browser smoke加入ARIA关系及ArrowRight/Enter断言。

焦点算法、包装/4页脚本、19文件A11Y、18文件键盘、43状态、21动作、55文件入口闭包和
41抽页身份门禁通过。当前无依赖/Go/运行二进制，真实DOM顺序与Chromium键盘未执行；
R18保持开发中。证据见
[test-report-r18-accessible-tabs-20261129.md](test-report-r18-accessible-tabs-20261129.md)。


### 2026-11-29 增量：R18 AccessibleDialog应用层包装

TDesign Dialog仅blur焦点，DialogCard无dialog角色，也无初始焦点、Tab循环和关闭焦点
恢复。新增AccessibleDialog，固定attach容器，补role/aria-modal/标题关联、首控件聚焦、
Tab循环和关闭恢复。App重命名、恢复草稿、撤销授权、异常状态四处Dialog已替换，浏览器
smoke要求撤销授权对话框具role且可访问名称正确。

焦点循环、包装/3页脚本、20文件A11Y、19文件键盘、43状态、21动作、57文件入口闭包和
41抽页身份门禁通过。当前无依赖/Go/运行二进制，Teleport/transition/Chromium焦点
仍需验收；R18保持开发中。证据见
[test-report-r18-accessible-dialog-20261129.md](test-report-r18-accessible-dialog-20261129.md)。

### 2026-11-29 增量：R18应用页全部应用/最近使用

对照Figma `4-2`补齐应用页“全部应用/最近使用”双视图。成功建立应用会话后保存最多
六项最小本机快捷信息，损坏记录降级为空；本地记录只用于展示，每次进入仍由后端重新
判权，403/404移除失效入口。最近视图支持本机搜索、空态和键盘Tab切换。真实构建同时
修复Governance表格错误的`v-else`Template链，该缺陷此前阻断Vite生产构建。

124项前端测试、58文件入口闭包、20文件A11Y、9页/46状态、19文件键盘、21动作及播报
去重通过；Cognara类型检查、3457模块Vite构建和真实Chromium登录/进入/返回/最近使用/
ArrowLeft+Enter/搜索空态/返回全部应用通过。外部xlsx tarball导致`npm ci`未从空目录
完整收口，官方41抽页smoke仍需本地二进制和依赖环境；R18保持开发中。证据见
[test-report-r18-recent-applications-20261129.md](test-report-r18-recent-applications-20261129.md)。

### 2026-11-29 增量：R18账户弹层焦点与语言偏好

账户弹层补齐关闭按钮、语言调整、资料、偏好与退出操作的Tab焦点循环，Esc关闭后恢复
账户菜单焦点；详情增加当前角色、企业和从`settings/general`读取的语言偏好，注销恢复
默认值。未伪造企业切换，继续等待R10企业列表、目标租户和上下文隔离契约。

124项前端测试、58文件入口闭包、20文件A11Y、9页+App shell/49状态、19文件键盘、21动作
及播报去重通过；Cognara类型检查、3457模块生产构建和真实Chromium正反向Tab循环/
Escape焦点恢复通过。R18完整像素签收及R10企业切换仍未完成，R18保持开发中。证据见
[test-report-r18-account-focus-language-20261129.md](test-report-r18-account-focus-language-20261129.md)。

### 2026-11-29 增量：R18懒加载Tabs真实面板与关闭Drawer

真实DOM发现TDesign默认只挂载活动TTabPanel，而旧包装将唯一面板固定关联第一个Tab；
应用页选中“最近使用”时虽视觉正确，辅助技术仍读取“全部应用”。新增面板活动索引映射，
确保`aria-controls`/`aria-labelledby`指向真实活动面板。应用创建Drawer改为条件挂载，
关闭后不再以`role=dialog`残留在可访问树。

125项前端测试、58文件入口闭包、20文件A11Y、9页+App shell/49状态、19文件键盘、21动作
及播报去重通过；Cognara类型检查、3457模块构建以及真实Chromium活动面板名称/关闭
Drawer数量验证通过。其他直接TDrawer页面的可访问树残留仍待逐项审计，R18保持开发中。
证据见
[test-report-r18-lazy-tabs-closed-drawer-20261129.md](test-report-r18-lazy-tabs-closed-drawer-20261129.md)。

### 2026-11-29 增量：R18关闭态Drawer与Dialog跨页审计

聊天证据、应用发布差异、资产/服务详情、编辑器选择与发布、治理详情与新增授权Drawer
全部改为关闭即卸载；AccessibleDialog内部Dialog也仅在visible时挂载。关闭浮层不再以
`role=dialog`残留在可访问树。A11Y门禁要求每个TDrawer声明`v-if`。

125项前端测试、58文件入口闭包、20文件A11Y、9页+App shell/49状态、19文件键盘、21动作
及播报去重通过；Cognara类型检查、3457模块构建以及9个业务路由关闭态dialog=0、资产
详情和创建应用Drawer的Esc打开/关闭回归通过。Drawer打开态焦点循环仍待专项，R18保持
开发中。证据见
[test-report-r18-closed-drawer-audit-20261129.md](test-report-r18-closed-drawer-audit-20261129.md)。

### 2026-11-29 增量：R18 Drawer打开态焦点生命周期

TDesign Drawer本身只聚焦根节点，关闭控件为不可键盘操作的div且无Tab循环。新增统一
AccessibleDrawer，保留原Body Teleport/遮罩/尺寸动画，增加首控件或关闭按钮初始焦点、
关闭按钮role/aria-label/Enter/Space、Tab/Shift+Tab首尾循环及关闭后下一帧恢复触发器。
当前应用创建、聊天证据、发布差异、资产/服务详情、编辑器选择、发布检查、治理详情与
新增授权共8个Drawer已接入，继续保证关闭即卸载。

125项前端测试、59文件入口闭包、21文件A11Y、9页+App shell/49状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3459模块构建和真实Chromium引用详情/创建应用Drawer
初始焦点、正反向循环、Esc关闭与焦点恢复通过。R18整体逐页像素与人工签收仍待，保持
开发中。证据见
[test-report-r18-accessible-drawer-20261129.md](test-report-r18-accessible-drawer-20261129.md)。

### 2026-11-29 增量：R18 Dialog关闭控件与真实生命周期

TDesign Dialog默认关闭控件为仅点击span，并在打开时blur原焦点；包装器立即卸载又打断
300ms关闭过渡。现由关闭态focusin记录外部触发、关闭span补role/aria-label/Enter/Space，
TDialog改用lazy+destroy-on-close，并在真实closed事件后恢复触发焦点。重命名Dialog
正反向Tab循环、Enter关闭和关闭后dialog=0均通过真实Chromium验证。

125项前端测试、59文件入口闭包、21文件A11Y、9页+App shell/49状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3459模块生产构建通过。R18整体像素与人工签收仍待，
保持开发中。证据见
[test-report-r18-accessible-dialog-lifecycle-20261129.md](test-report-r18-accessible-dialog-lifecycle-20261129.md)。

### 2026-11-29 增量：R03/R18治理Tab同页稳定性

`router-view`原以fullPath为key，治理页每次切`?tab=`都会整页销毁重建并丢失焦点。新增
routeViewKey忽略tab但保留request_id/未知身份query；Governance增加section watcher，在
同页切换时清理旧弹层与筛选、加载新分区并按需加载应用目录。

128项前端测试、60文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3460模块构建和真实Chromium运营用量/身份用户组分区
切换、Tab焦点保持与数据加载通过。R03/R18本轮专项闭环，整体像素与人工签收仍待。
证据见
[test-report-r03-governance-tab-stability-20261129.md](test-report-r03-governance-tab-stability-20261129.md)。

### 2026-11-29 增量：R03/R18应用详情Deep Link

应用详情概览/发布历史Tab改为URL驱动，新增只接受overview/releases的解析helper。
切换Tab写入`?tab=`并保留其他query，刷新和分享可直接恢复发布历史；复用routeViewKey
避免Tab切换重建页面，浏览器返回和query watcher同步本地选中状态。

129项前端测试、61文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3461模块构建和真实Chromium发布历史URL/焦点/无
remount/Deep Link直达通过。R03/R18本轮专项闭环，整体像素与人工签收仍待。
证据见
[test-report-r03-application-detail-deep-link-20261129.md](test-report-r03-application-detail-deep-link-20261129.md)。

### 2026-11-29 增量：R03/R18 SPA路由主内容焦点

共享壳层已有skip-link和main-content tabindex，但SPA跨页导航未主动转移焦点。现页面身份
key变化后在DOM更新完成时聚焦main-content并preventScroll；同页tab query不改变pageKey，
保留当前Tab焦点。登录进入工作台和侧栏跨页导航均落到主内容。

129项前端测试、61文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3461模块构建和真实Chromium跨页/同页焦点验证通过。
R03/R18本轮专项闭环，整体像素与人工签收仍待。证据见
[test-report-r03-spa-route-focus-20261129.md](test-report-r03-spa-route-focus-20261129.md)。

### 2026-11-29 增量：R18数据表可访问语义

当前9个原生数据表统一补齐表级aria-label和全部列头scope=col，覆盖应用列表、模板预览、
发布变更、治理动态列表、发布历史、配置差异、恢复差异、聊天结果与服务契约。A11Y静态
门禁禁止无名表和无scope表头，browser smoke同时对真实DOM执行相同检查。

129项前端测试、61文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3461模块构建和真实Chromium五类动态/详情表格语义
验证通过。R18整体像素与人工签收仍待。证据见
[test-report-r18-table-semantics-20261129.md](test-report-r18-table-semantics-20261129.md)。

### 2026-11-29 增量：R03/R18应用列表视图Deep Link

应用页全部应用/最近使用加入`?view=recent`URL状态，新增严格view解析；routeViewKey对
/apps忽略view避免同页切换重建。最近使用支持刷新保持和分享直达，管理页仍固定全部应用。

131项前端测试、62文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3462模块构建和真实Chromium URL/焦点/无remount/
Deep Link直达通过。R03/R18本轮专项闭环，整体像素与人工签收仍待。证据见
[test-report-r03-application-list-view-deep-link-20261129.md](test-report-r03-application-list-view-deep-link-20261129.md)。

### 2026-11-29 增量：R18设置页未保存确认Dialog

设置页移除`window.confirm`，新增UnsavedChangesPrompt串行管理异步路由/重载决策，使用
AccessibleDialog显示离开或重新加载确认；取消保留URL和输入，确认后才解决原Promise。
浏览器硬刷新/关闭继续保留beforeunload兜底，静态门禁禁止Settings重新引入原生confirm。

133项前端测试、63文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3463模块构建和真实Chromium继续编辑/离开主路径通过。
R18整体像素与人工签收仍待。证据见
[test-report-r18-unsaved-settings-dialog-20261129.md](test-report-r18-unsaved-settings-dialog-20261129.md)。

### 2026-11-29 增量：R18设置表单可访问名称

TDesign Form视觉标签未自动关联内部原生控件，真实浏览器无法按“时区”等名称定位。设置页
读取`.t-form__item`标签并写入实际input/textarea；语言/时区/密度/显示名称均可按语义
角色定位，browser smoke不再依赖CSS字段查找，重新加载未保存Dialog也已完成主路径验证。

133项前端测试、63文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3463模块构建和真实Chromium四个设置字段名称验证通过。
R18整体像素与人工签收仍待。证据见
[test-report-r18-settings-form-labels-20261129.md](test-report-r18-settings-form-labels-20261129.md)。

### 2026-11-29 增量：R18通用表单标签能力

设置页标签修复抽成formLabels工具，从`.t-form__item`读取可见label并写入唯一原生control；
AccessibleDialog/Drawer在Teleport语义增强阶段自动应用，Settings/Editor页面根节点同样
接入。已存在aria名称或组级多控件时保持谨慎，不覆盖每项自有标签。

134项前端测试、64文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3464模块构建和真实Chromium设置/编辑器基础与模型/
创建应用Drawer字段语义定位通过。R18整体像素与人工签收仍待。证据见
[test-report-r18-reusable-form-labels-20261129.md](test-report-r18-reusable-form-labels-20261129.md)。

### 2026-11-29 增量：R18应用列表真实Tab面板

AccessibleTabs新增可选panelId，将Tab的aria-controls指向外部真实内容容器，活动外部
容器获得tabpanel/aria-labelledby/tabindex，内部TDesign空面板转为presentation并隐藏。
应用列表加载、卡片、空态、说明和分页统一进入application-view-panel，选中的最近使用
面板直接包含应用卡片。

134项前端测试、64文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3464模块构建和真实Chromium panel内卡片计数通过。
其他Tabs页仍待逐页接入panelId，R18保持开发中。证据见
[test-report-r18-real-tab-panel-20261129.md](test-report-r18-real-tab-panel-20261129.md)。

### 2026-11-29 增量：R18应用详情真实Tab面板

应用详情传入application-detail-panel，概览区与发布历史表统一包裹在真实共享容器中；
AccessibleTabs将活动Tab的aria-controls/labelledby指向该容器。浏览器验证概览overview
区和发布历史table均直接位于对应tabpanel，URL/焦点/无remount行为保持。

134项前端测试、64文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3464模块构建通过。编辑器/治理/契约Tabs仍待接入
panelId，R18保持开发中。证据见
[test-report-r18-application-detail-tab-panel-20261129.md](test-report-r18-application-detail-tab-panel-20261129.md)。

### 2026-11-29 增量：R18编辑器真实Tab面板

应用编辑器form-panel接入editor-config-panel，四组配置共用受控真实区域；活动Tab的
aria-controls/labelledby指向该容器。浏览器验证基本信息内应用名称字段和模型组内提示词
字段均位于对应tabpanel，AX树不再出现空面板。

134项前端测试、64文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3464模块构建通过。治理/契约Tabs仍待接入panelId，
R18保持开发中。证据见
[test-report-r18-editor-tab-panel-20261129.md](test-report-r18-editor-tab-panel-20261129.md)。

### 2026-11-29 增量：R18治理页真实Tab面板

身份权限与平台运营两组Tabs共享governance-content-panel，搜索筛选、状态卡片、治理表格、
空态和分页统一进入真实容器；活动Tab的aria-controls/labelledby随之更新。

134项前端测试、64文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3464模块构建和真实Chromium基础用量/企业用户面板表格
验证通过。契约Drawer Tabs仍待接入panelId，R18保持开发中。证据见
[test-report-r18-governance-tab-panel-20261129.md](test-report-r18-governance-tab-panel-20261129.md)。

### 2026-11-29 增量：R18服务契约真实Tab面板

References服务契约Tabs接入service-contract-panel，输入/输出契约表与调用说明统一进入
真实容器。A11Y门禁新增所有accessible-tabs必须声明panel-id，防止空语义壳回归。

134项前端测试、64文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3464模块构建和真实Chromium输入/输出契约面板验证
通过。当前F/G已知AccessibleTabs均已接入真实内容面板，R18整体像素与人工签收仍待。
证据见
[test-report-r18-service-contract-tab-panel-20261129.md](test-report-r18-service-contract-tab-panel-20261129.md)。

### 2026-11-29 增量：R18路由页面标题

新增pageDocumentTitle覆盖登录、应用详情/配置、聊天、资产服务、治理与设置分区。App在
页面身份key变化后更新document.title，同页tab query不重复触发；未知路径保留平台标题。

136项前端测试、65文件入口闭包、21文件A11Y、9页+App shell/50状态、20文件键盘、21动作
及播报去重通过；Cognara类型检查、3465模块构建和真实Chromium登录/应用/设置/资产标题
验证通过。R18整体像素与人工签收仍待。证据见
[test-report-r18-page-document-titles-20261129.md](test-report-r18-page-document-titles-20261129.md)。

### 2026-11-29 增量：R03前端标准命令可移植性

六个前端门禁/产物脚本改为基于`import.meta.url`定位，不再依赖仓库根cwd；package的
type-check同步为正式tsconfig.cognara，另保留upstream入口。现在标准`cd frontend`后
`npm run test:cognara`和`npm run check:cognara-bundle`均可直接运行。

标准test:cognara通过65文件入口、21文件A11Y、50状态、20键盘、21动作和136项测试；
bundle为260088/799912 bytes；Cognara类型检查和3465模块生产构建通过。当前部分node_modules
缺.bin，直接包入口验证，干净npm ci仍需外部tarball恢复。证据见
[test-report-r03-frontend-command-portability-20261129.md](test-report-r03-frontend-command-portability-20261129.md)。

### 2026-11-29 增量：R18折叠与窄屏导航

紧凑导航改由权限驱动的数据生成，每项具备完整可访问名称；应用、构建和全部治理子路由
保持精确当前项，并写入`aria-current=page`。640px以下隐藏不会改变布局的折叠按钮，
导航增加独立滚动区和静蓝当前项反馈，避免左下账户入口拥挤。

140项前端测试、66文件入口闭包、28视觉锚点、20个入口闭包A11Y文件、
9页+App shell/52状态、19个入口闭包Vue键盘文件、21动作及播报去重通过；
Cognara类型检查、3466模块生产构建和
260328/800152 bytes bundle通过。真实Chromium在1280折叠态及390×844窄屏验证完整名称、
治理跨分区当前项、64px侧栏和折叠按钮隐藏。固定夹具只用于导航验证，不代表真实身份或
全链数据通过；R18整体像素与人工签收仍待。证据见
[test-report-r18-compact-navigation-20261129.md](test-report-r18-compact-navigation-20261129.md)。

### 2026-11-29 增量：R03 Cognara 前端门禁作用域

正式水合 WeKnora 源码后，A11Y/键盘门禁不再遍历并误判上游全部页面，而是从Cognara
正式入口递归计算本地导入闭包；共享组件仍进入检查，缺失本地导入继续失败。上游源码
保持固定提交`cbdcebabf48c5ee2d6868b370326aa8341703f62`，未修改其页面以满足Cognara合同。

66文件闭包、20个A11Y文件、19个Vue键盘文件、140项测试、Cognara类型检查、3466模块
生产构建和260328/800152 bytes bundle通过。证据见
[test-report-r03-cognara-import-scope-20261129.md](test-report-r03-cognara-import-scope-20261129.md)。

### 2026-11-29 增量：R13 Worker累计投递观测

使用官方Go 1.27.4并用SHA-256校验，经WSL GCC执行真实`nomsgpack`测试。首次API测试定位
到30ms worker的瞬时tick与持久reconcile快照竞态；新增`delivered_total`累计投递值，
保留`last_tick_delivered`最近tick语义，专项重复5轮通过。

Runtime和API非竞态通过；`-race`分别通过6.979s和76.280s；API全包非竞态33.735s。
该累计值仅限单进程生命周期，未连接真实MySQL/PostgreSQL或外部接收方，R13/R21整项
仍保持开发中。证据见
[test-report-r13-outbox-worker-delivered-total-20261129.md](test-report-r13-outbox-worker-delivered-total-20261129.md)。

随后以构建后的Linux`cognara-dev`、Windows Vite代理和真实Chromium完成本地主路径：
业务用户创建真实会话并得到SO1002芯片缺口276.6及四行证据，管理员进入身份/用户组和
运行状态页面，390×844治理当前项与64px侧栏保持正确。该证据仍属本地合成验证环境。

### 2026-11-29 增量：R18 Tab作用域与应用页视觉

修复`AccessibleTabs`把调用方class/style传入TDesign内层、导致Vue scoped CSS失效的问题；
class/style现绑定真实外层host，其他属性继续透传。应用页搜索框改为Figma主宽度，
卡片图标与“标准应用”标识同排，视图Tab恢复360px宽度，编辑/治理页间距恢复一致。

140项测试、66文件闭包、34视觉锚点、20个A11Y文件、9页+App shell/54状态、19个Vue
键盘文件、Cognara类型检查、3466模块构建和260328/800423 bytes bundle通过。真实Chromium
验证应用Tab、最近使用真实面板、编辑器Tab间距与治理Tab面板，浏览器error为空；R18整体
逐页像素和人工签收仍待。证据见
[test-report-r18-tabs-class-scope-app-page-20261129.md](test-report-r18-tabs-class-scope-app-page-20261129.md)。

### 2026-11-29 增量：R18编辑器操作层级

应用编辑器操作组增加语义名称，把“重新加载/保存草稿”降为描边次要操作，
“检查并发布”保留唯一主强调；720px以下操作组占满宽度并等宽换行。

140项测试、55状态锚点、Cognara类型检查、3466模块构建和260328/800524 bytes bundle
通过。真实Chromium在1280px及600×900验证操作层级和换行，浏览器error为空；R18整体
人工签收仍待。证据见
[test-report-r18-editor-action-hierarchy-20261129.md](test-report-r18-editor-action-hierarchy-20261129.md)。

### 2026-11-29 增量：R18聊天建议问题焦点

聊天欢迎区点击建议问题后自动把焦点移入“继续提问”textarea，可直接按Enter发送；
输入框补充独立可访问名称，原Enter/Shift+Enter、SSE、停止接收和证据逻辑不变。

140项测试、57状态锚点、Cognara类型检查、3466模块构建和260328/800669 bytes bundle
通过。真实Chromium验证点击建议后焦点进入输入框、直接Enter发送并得到SO1002结果，
浏览器error为空。证据见
[test-report-r18-chat-suggestion-focus-20261129.md](test-report-r18-chat-suggestion-focus-20261129.md)。

### 2026-11-29 增量：R18聊天结果复制

聊天“复制回答”不再只复制说明文字，而是在其后追加当前消息已有的TSV结果表；单元格内
换行/Tab会归一化，不完整表格退化为原文。按钮文案同步改为“复制回答”。

144项测试、67文件入口闭包、59状态锚点、Cognara类型检查、3467模块构建和
260328/800969 bytes bundle通过。新增4项专项测试覆盖无表格、TSV列序、单元格规范化和
不完整投影。证据见
[test-report-r18-chat-result-copy-20261129.md](test-report-r18-chat-result-copy-20261129.md)。

### 2026-11-29 增量：R18目录空态恢复

资产/服务目录搜索无结果时显示“未找到匹配内容”，提供“清除搜索条件”按钮；
清除操作取消待执行防抖、立即恢复完整目录并通过live region播报。搜索框补充动态
可访问名称。

144项测试、62状态锚点、Cognara类型检查、3467模块构建和260328/801599 bytes bundle
通过。真实Chromium验证2项资产→无结果→清除后恢复2项，浏览器error为空。证据见
[test-report-r18-catalog-empty-state-20261129.md](test-report-r18-catalog-empty-state-20261129.md)。

### 2026-11-29 增量：R18应用列表空态恢复

应用列表搜索无结果时增加“清除搜索条件”，兼容全部应用、最近使用和管理页；服务端视图
取消待执行防抖后立即重载，最近使用保持本地过滤，并播报清除状态。

144项测试、64状态锚点、Cognara类型检查、3467模块构建和260328/801883 bytes bundle
通过。真实Chromium验证1个应用→无结果→清除后恢复，浏览器error为空。证据见
[test-report-r18-application-empty-state-20261129.md](test-report-r18-application-empty-state-20261129.md)。

### 2026-11-29 增量：R18对话搜索空态恢复

聊天历史侧栏搜索无结果时增加“清除对话搜索”，恢复当前应用完整会话目录并通过
live region播报；搜索框补充独立可访问名称，`/`和Enter搜索保持不变。

144项测试、66状态锚点、Cognara类型检查、3467模块构建和260619/802174 bytes bundle
通过。真实Chromium验证3个会话→无结果→清除后恢复3个，浏览器error为空。证据见
[test-report-r18-session-search-empty-20261129.md](test-report-r18-session-search-empty-20261129.md)。

### 2026-11-29 增量：R18设置页操作层级

设置页操作组增加语义名称，把“重新加载”降为描边次要操作，“保存”保留唯一主强调；
640px以下操作组占满宽度并等宽换行。

144项测试、67状态锚点、Cognara类型检查、3467模块构建和260619/802250 bytes bundle
通过。真实Chromium在1280px及600×900验证操作层级和换行，浏览器error为空。证据见
[test-report-r18-settings-action-hierarchy-20261129.md](test-report-r18-settings-action-hierarchy-20261129.md)。

### 2026-11-29 增量：R18设置状态真实性

设置页新增纯状态投影，区分只读、读取中、需重新核对、无法编辑、待保存和已同步；
绿色只表示已同步，待保存使用静蓝，冲突和失败使用警告色。

145项测试、68状态锚点、Cognara类型检查、3467模块构建和260619/802614 bytes bundle
通过。真实Chromium验证初始“已同步”及修改后“待保存”，浏览器error为空。证据见
[test-report-r18-settings-mode-truthfulness-20261129.md](test-report-r18-settings-mode-truthfulness-20261129.md)。

### 2026-11-29 增量：R18设置加载失败恢复

设置页抽取统一`loadPage`，可编辑配置、模型目录和其他只读分区首次加载失败时提供
“重试加载”；成功后清理旧assertive错误并播报“设置已加载”。存在未保存输入时仍走
未保存确认，不自动重载或重放失败保存。

145项测试、70状态锚点、Cognara类型检查、3467模块构建和260628/802991 bytes bundle
通过。真实Chromium验证停止后端→SPA进入设置失败→重启后端→重试恢复，浏览器error为空。
证据见
[test-report-r18-settings-load-retry-20261129.md](test-report-r18-settings-load-retry-20261129.md)。

### 2026-11-29 增量：R15上游宿主编译门禁

新增`make check-host-compile`，先校验固定WeKnora源码，再以`nomsgpack`编译
`internal/container`、`internal/handler/session`和`cmd/server`。编译在Linux Go
1.27.4+CGO/GCC环境通过。

新增`make check-host-session`：Session handler完整498项测试通过；
SessionService中以`Session`匹配的174项测试通过（22–24s）。目标使用测试桩/临时存储，
不启动正式Container或生产数据库。

R15推进为开发中；正式Container替换`cognara-dev`、Session/消息/路由装配、生产配置、
真实身份与MySQL联调仍未完成。证据见
[test-report-r15-host-compile-gate-20261129.md](test-report-r15-host-compile-gate-20261129.md)。

### 2026-11-29 增量：R18用户应用卡片信息层级

用户应用卡片按Figma `4-2`收敛为“标准应用 → 应用名称 → 用途 → 进入操作/授权说明”，
移除分散注意力的卡片图标，加入轻量品牌光晕、焦点和进入中状态。进入按钮的可访问名称
包含应用名称，卡片通过`aria-labelledby`关联标题；640px以下固定单列，主操作位于辅助
说明之前。

145项测试、58文件入口闭包、74状态锚点、Cognara类型检查、3454模块构建和
260556/793112 bytes bundle通过。真实Chromium在1280×720及390×844验证：无横向溢出、
按钮名称唯一、`aria-busy=false`、窄屏单列298px、主操作在辅助说明前，浏览器error为空。
证据与截图见
[test-report-r18-application-card-hierarchy-20261129.md](test-report-r18-application-card-hierarchy-20261129.md)。

### 2026-11-29 增量：R18导航搜索空态恢复

共享侧栏“搜索导航”无匹配项时新增“清除导航搜索”，恢复当前角色可见的导航分组；
按钮与Escape都清空输入、播报“导航搜索已清除”并把焦点送回搜索框。Escape监听放在
原生搜索容器上，避免依赖TDesign组件对`.esc`修饰事件的转发。

145项测试、58文件入口闭包、77状态锚点、Cognara类型检查、3454模块构建和
261038/793594 bytes bundle通过。干净Chromium会话验证按钮与Escape两条路径、`/`
快捷键、焦点恢复和live region，控制台error为空。证据与截图见
[test-report-r18-navigation-empty-recovery-20261129.md](test-report-r18-navigation-empty-recovery-20261129.md)。

### 2026-11-29 增量：R18账户与企业上下文面板

账户弹层按Figma `35-3354`补齐当前企业、企业上下文隔离规则、管理员“管理企业”
入口和低高度滚动，宽度调整为332px。管理员入口进入企业设置；非管理员不显示该入口。
由于身份源未返回可切换组织，本轮没有伪造组织选项或租户切换。

145项测试、58文件入口闭包、81状态锚点、Cognara类型检查、3454模块构建和
261622/794178 bytes bundle通过。真实Chromium在1280×720及390×844验证面板尺寸、
窄屏无横向越界、管理企业路由、Tab正反焦点循环、Escape关闭与焦点恢复，控制台error为空。
证据与截图见
[test-report-r18-account-context-panel-20261129.md](test-report-r18-account-context-panel-20261129.md)。

### 2026-11-29 增量：R18编辑器能力筛选空态恢复

资产和服务选择器在筛选无结果时新增“清除能力筛选”，恢复当前有权发现的完整目录，
保留已选项、播报状态并把焦点送回筛选框；空目录与无搜索结果分别使用“暂无可选内容”和
“没有匹配的可选项”，避免误导。

145项测试、58文件入口闭包、85状态锚点、Cognara类型检查、3454模块构建和
261622/794828 bytes bundle通过。真实Chromium验证资产2项与服务1项的无结果→清除恢复，
已选数量不变、焦点和live region正确，控制台error为空。证据与截图见
[test-report-r18-editor-picker-empty-recovery-20261129.md](test-report-r18-editor-picker-empty-recovery-20261129.md)。

### 2026-11-29 增量：R18治理筛选空态恢复

治理查询、状态、结果、单位和时间范围共用`hasActiveFilters`状态；有筛选且列表为空时，
空态提供“清除筛选条件”，顶部“清空筛选”仅在存在筛选时启用。清除后重置分页查询并播报
“治理筛选条件已清除”，治理API和数据范围不变。

145项测试、58文件入口闭包、88状态锚点、Cognara类型检查、3454模块构建和
261622/795142 bytes bundle通过。真实Chromium验证审计筛选空态、授权真实记录
`5→0→5`恢复、按钮启停和live region，控制台error为空。证据与截图见
[test-report-r18-governance-filter-empty-recovery-20261129.md](test-report-r18-governance-filter-empty-recovery-20261129.md)。

### 2026-11-29 增量：R18编辑器未保存确认对话框

应用编辑器离开和重新加载不再使用原生`window.confirm`，改为复用
`UnsavedChangesPrompt`与`AccessibleDialog`。离开、重新加载、继续编辑、Esc关闭和确认
操作共享统一焦点生命周期；硬刷新仍保留浏览器级`beforeunload`提示。草稿保存、冲突和
发布规则未变。

145项测试、58文件入口闭包、92状态锚点、Cognara类型检查、3454模块构建和
261670/796241 bytes bundle通过。真实Chromium验证修改后出现脏状态、两条确认路径、
继续编辑保留输入、Esc返回触发链接及确认后才离开，控制台error为空。证据与截图见
[test-report-r18-editor-unsaved-dialog-20261129.md](test-report-r18-editor-unsaved-dialog-20261129.md)。

### 2026-11-29 增量：R18发布历史首次发布引导

应用详情的发布历史空态由静态提示增加“完善草稿并开始发布”，直接进入当前应用编辑器；
操作名称与页头“编辑草稿”区分，避免同页同名按钮歧义。发布版本和检查行为不变。

145项测试、58文件入口闭包、94状态锚点、Cognara类型检查、3454模块构建和
261670/796497 bytes bundle通过。真实Chromium创建空白应用后进入详情发布历史，
验证空态、唯一操作和编辑器跳转，控制台error为空。证据与截图见
[test-report-r18-release-history-empty-guidance-20261129.md](test-report-r18-release-history-empty-guidance-20261129.md)。

### 2026-11-29 增量：R02/R18 Figma路由映射门禁

将用户提供的三个已核对Figma节点固化为机器可校验JSON：应用页`4-2`、应用配置
`34-3404`、账户与租户切换`35-3354`。每条记录包含路由/界面、角色、宽窄视口、交互状态
和源码入口；9类未取得node-id的路由显式标为UNBOUND，不伪造设计关联。

新增`npm run check:r18-figma-map`并接入`test:cognara`。门禁通过：3个绑定节点、
9个显式未绑定路由和41个烟测页面；145项测试与既有A11Y/UI/键盘/反馈/播报门禁通过。
映射仍是人工只读Figma基线，`api_sync=false`，不代表像素签收。证据见
[test-report-r02-r18-figma-route-map-gate-20261129.md](test-report-r02-r18-figma-route-map-gate-20261129.md)。

### 2026-11-29 增量：R18聊天会话加载失败重试

聊天页把会话进入失败与发送失败拆成独立状态，提供“重试进入会话”；失败时隐藏历史、
消息区和输入框，避免在未就绪会话上继续操作。重试继续校验会话、应用绑定和权限，
不自动发送问题或创建替代会话。

145项测试、58文件入口闭包、96状态锚点、Cognara类型检查、3454模块构建和
261670/796986 bytes bundle通过。真实Chromium用错误应用ID验证会话不匹配错误、
重试入口和交互区隐藏，返回正确会话后输入框恢复，控制台error为空。证据与截图见
[test-report-r18-chat-session-load-retry-20261129.md](test-report-r18-chat-session-load-retry-20261129.md)。

### 2026-11-29 增量：R14/R18聊天停止接收语义

聊天停止接收从通用红色错误拆成独立警告卡，明确浏览器已停止接收但远端执行状态未知，
提示刷新记录核对后再决定是否重试。操作期间增加“正在停止”防重复状态，并用polite
live region播报“停止接收不代表远端已经取消”。

146项测试、59文件入口闭包、101状态锚点、Cognara类型检查、3455模块构建和
261670/797596 bytes bundle通过。新增停止文案单测覆盖“远端未知”和禁止误称请求失败。
本地验证回答完成过快，本轮没有伪造进行中流截图；真实流式断连和远端取消仍在R14待验收。
证据见
[test-report-r14-r18-chat-stop-semantics-20261129.md](test-report-r14-r18-chat-stop-semantics-20261129.md)。

### 2026-11-29 增量：R14停止身份与恢复状态

停止接口补齐远端`cancel_request_id`、目标一致性和恢复Turn关联：活动Turn缺失时从
待处理服务或工具Turn取得关联；远端目标串用时整个状态失败关闭为`UNKNOWN`。新增无活动
执行409、PendingToolTurn恢复日志保留、重复停止稳定幂等键和不可达恢复提示测试，并将
Chromium停止提示扩展到ACCEPTED/CANCELED/ALREADY_TERMINAL/UNREACHABLE/UNKNOWN矩阵。

前端`152/152`测试、Cognara类型检查和3457模块生产构建通过。当前宿主缺少Go工具链，
Go专项未执行；WSL无Chromium且Windows Chrome不能跨WSL远程调试，浏览器矩阵本机为
NOT_RUN。Actions启动前故障与真实远端强制中止、MySQL多实例、联合UAT仍开放，R14保持
开发中。证据见
[test-report-r14-stop-identity-recovery-20261129.md](test-report-r14-stop-identity-recovery-20261129.md)。

### 2026-11-29 增量：R13非成功完成事件状态映射

R13完成事件将正式结果状态映射到冻结`AuditEvent.outcome`：SUCCESS/EMPTY为success、
PARTIAL为partial、FAILED为failed，用量记录一次实际能力调用。直接执行四种结果均先与
完成缓存保存，再原子入队outbox；服务执行在已有稳定子执行ID时使用同一映射，不伪造ID。
未知状态在生成事件前失败关闭。

事件契约、直接执行、服务完成身份、恢复和错误信封专项`37/37`通过，Python
`compileall`、`pip check`和差异检查通过。真实G2/G4、MySQL同事务、多实例、生产回执和
SLO仍未验收，R13保持开发中。证据见
[test-report-r13-non-success-completion-events-20261129.md](test-report-r13-non-success-completion-events-20261129.md)。

### 2026-11-29 增量：R13/R21 outbox完成结果安全排障

本机只读outbox排障在审计事件通过正式枚举与长度校验时显示event_type、producer和
outcome，便于区分success/partial/failed未投递记录；用量事件不复制审计字段，subject、
关联上下文、认证头、正文和任意私密扩展仍不输出。检查继续零修改、零投递、零重试。

排障与事件凭据专项`35/35`通过，Python编译、依赖和差异检查通过。生产日志平台、
告警投递、MySQL事件存储及多实例仍待，R13/R21保持开发中或部分交付。证据见
[test-report-r13-r21-outbox-outcome-inspection-20261129.md](test-report-r13-r21-outbox-outcome-inspection-20261129.md)。

### 2026-11-29 增量：Issue #284 有界多步计划与证据聚合

面向聚合、排序、计数和归因问题，演示F层新增受控`PLAN`：最多3个已校验的SERVICE/TASK
子步骤；每步仍走原E服务或D五类能力，继续执行D1六项校验并产生D3证据。计划禁止嵌套、
未知能力、额外身份/授权/URL字段和超预算步骤；任一步硬失败即停止，最终只汇总已实际
产生的execution/evidence，不伪造缺失凭据。

新增协议、权限边界、聚合和隔离真实D/E子进程测试。隔离两订单承诺计划产生`8`个执行号
和`8`份凭据，耗时低于15秒；完整discovery`417`项`OK (skipped=3)`，隔离场景为
指标/规则64、四场景37、控制台34、对话25全绿。真实商业模型下的64题重跑与“10题至少8题”
尚未执行，因此Issue #284不关闭；该实现仅覆盖D/E演示编排，不宣称生产F/G或R22已验收。
证据见
[test-report-issue-284-plan-orchestration-20261129.md](test-report-issue-284-plan-orchestration-20261129.md)。

### 2026-11-29 增量：R12真实F/G多工具证据投影

生产F/G Runtime已允许一轮最多5次ReAct迭代和8次受控工具调用，但消息只保存最后一次
`execution_id`，前序工具证据会从页面追溯链丢失。本轮新增向后兼容的`execution_ids`：
Runtime累计每次受控服务调用产生的全部`step_executions`，消息、模型续跑检查点和
只读历史投影均保留列表；旧消息/旧检查点没有列表时仍回退到单个`execution_id`。

证据接口只允许读取当前消息关联的执行，撤权后仍拒绝；消息脱敏同时清理全部执行号。
前端多凭据入口显示“查看全部依据（N）”，Drawer内可按“凭据1/2…”切换并保留请求代际，
单个旧消息的交互不变。

新增Runtime多工具、续跑边界、证据接口和前端选择器测试。`runtime/applications`竞态
测试通过，指标证据可从第二个关联执行号读取；前端`155/155`、UI状态锚点121、入口闭包
62文件通过。仍为本机协议夹具，不代表真实商业模型质量/用量、真实A/B/C、MySQL多实例或
联合UAT；Issue #284继续开放。证据见
[test-report-r12-multi-evidence-projection-20261129.md](test-report-r12-multi-evidence-projection-20261129.md)。

### 2026-11-30 增量：R14远端取消不可达与恢复状态

完整F/G API测试暴露R14语义缺口：远端取消连接不可达时虽然返回`UNREACHABLE`，却清空
活动Turn且不返回`recovery_required`；远端已返回但取消响应JSON畸形时又被误分类为
`UNREACHABLE`。现区分“收到响应但无法投影”和“传输层未达”：前者`UNKNOWN`，后者
`UNREACHABLE`；`ACCEPTED`、`NOT_SUPPORTED`、`UNKNOWN`、`UNREACHABLE`都保留活动Turn
和恢复标记，只有`CANCELED`、`ALREADY_TERMINAL`可在无其他待处理状态时收敛。

同时修正EMPTY/PARTIAL测试夹具的虚假usage断言，并为多执行号撤权历史补脱敏检查。
完整`internal/platform/api`包`go test`通过（约37秒），取消路径定向竞态测试继续执行。
真实远端强制停止、真实MySQL/多实例和联合UAT仍待，R14/R22保持开放。证据见
[test-report-r14-remote-cancel-recovery-20261130.md](test-report-r14-remote-cancel-recovery-20261130.md)。

### 2026-11-30 增量：完整Go平台竞态门禁

使用经验证SHA-256的portable Go 1.27.4、WSL GCC和复制到WSL本地文件系统的Go模块
缓存，完整执行
`go test -tags=nomsgpack -p 1 -race ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications`。
Runtime、API、Applications、ABC/Cognitive连接器、治理、Mock A–E及两个命令包全部通过。

此前DrvFs直接读取Windows module cache会长时间停留在模块加载阶段；本轮未缩小测试集合，
而是迁移缓存后重新执行同一门禁并取得完成证据。该结果仍为本地SQLite/协议夹具，不替代
真实MySQL/PITR、真实商业模型、真实A/B/C、多实例SLO、生产停机或联合UAT；R20–R22
保持开放。证据见
[test-report-platform-go-race-20261130.md](test-report-platform-go-race-20261130.md)。

### 2026-11-30 增量：Issue #284无LLM确定性多步降级

对话演示在未配置商业模型时补充两项受控多步能力：

- 两个订单紧迫度比较：分别查询两次D，按要求和优先级排序，保留2个执行号与2份证据；
- 目标数量物料缺口：先查当前订单数量，再调用受控场景服务计算目标数量下的BOM缺口，
  汇总订单查询与场景步骤全部证据；无缺口或未知订单明确返回受控EMPTY。
- 本周风险订单计数：查询订单与生产工单，以证据`data_snapshot.as_of`确定自然周，
  按预计完工晚于要求日期计算风险，不使用电脑当前日期替代业务时点。

每步仍走D1/D3和已发布E服务，不绕过权限或证据。演示烟测`42/42`，隔离场景为
指标/规则64、四场景49、控制台34、对话42全绿；完整Python discovery`419`项
`OK (skipped=3)`。仍未完成真实商业模型64题、对比与根因其余题型、真实A/B/C/UAT，
Issue #284保持开放。证据见
[test-report-issue-284-deterministic-aggregates-20261130.md](test-report-issue-284-deterministic-aggregates-20261130.md)。

### 2026-11-29 增量：Issue #242 场景承诺输出契约

四个ATP场景服务的`commitment`、`gaps`、`options`和`gaps_basis`原先只是执行后追加的
额外字段，`output_mapping`与`output_schema`并未正式声明。现将其纳入映射和强类型契约：
承诺需含日期/类型/置信度/风险，缺口项需含物料/需求/可用/缺口，方案需含名称/日期，
计算依据需含成品可用、生产量、总缺口和最晚到货日；缺任何必需依据会明确
`EXECUTION_ERROR`，不会静默返回不完整承诺。

已有场景定义继续通过幂等升级补字段并保留原`PUBLISHED`等状态。隔离场景验收由37项增至
49项全绿；完整discovery`419`项`OK (skipped=3)`，指标/规则64、控制台34、对话25通过，
ruff、compileall与差异检查通过。#242的业务口径/置信度产品确认和真实A/B/C/MySQL/UAT
仍待，Issue保持开放，R12/R19不据此关闭。证据见
[test-report-issue-242-commitment-output-contract-20261129.md](test-report-issue-242-commitment-output-contract-20261129.md)。

### 2026-11-29 增量：R02/R18人读台账与机器源同步

机器矩阵已为17个设计条目、41个R18抽页，但人读R02仍停留在38项，并把CAND-09/11/14
标为无专属抽页。新增当前v1.45人读矩阵和R18缺口清单：groups、roles、services宽/窄
均已挂靠，字段核对17/17 matched仍不等于Figma最终签字。

新增`validate-r02-r18-doc-sync.py`并接入`make check-de`，校验矩阵与manifest抽页数、
17个设计ID、全部41个slug、groups/roles/services专属项及过期38项标记；现有R02矩阵与
R18 manifest校验同时通过。R02/R18整项仍因Figma人工签收、真实身份/A–E/MySQL和UAT
保持开放。证据见
[test-report-r02-r18-doc-sync-20261129.md](test-report-r02-r18-doc-sync-20261129.md)。

### 2026-11-29 增量：主分支承诺/拒答提交安全回归恢复

`main@b279254`新增参考引擎缺口口径、LLM拒答和查询归一化时，误删或削弱了多项既有
P0门禁，完整discovery由绿转红（`17 failures + 18 errors`）：场景库健康/事务/原子构建、
LLM密钥与畸形意图校验、服务输入输出Schema、UTC时间戳、审计并发和有界JSON均受影响。

恢复采用“保留目标功能、恢复安全边界”：重新接回场景库只读健康、事务和临时库原子替换；
保留新缺口口径与`Inbound`映射，但只通过受控适配器取数；文档无语料仅返回
`EMPTY/NO_CORPUS`，其他数据库损坏继续上抛；LLM新增`REFUSE`和实体/字段归一化，
仍严格解析JSON、只接受明确`DEEPSEEK_API_KEY=`、限制文件/响应大小并拒绝不完整意图；
服务Schema、UTC时间、审计锁和严格JSON读写全部恢复。

新增7个回归测试；完整discovery`414`项`OK (skipped=3)`。隔离场景验收为指标/规则64、
四场景37、控制台33、对话13全绿；受影响pytest`17/17`，定向ruff、Python编译和依赖检查
通过。真实商业模型、真实A/B/C/MySQL/多实例及联合UAT仍待，不据此关闭R12/R16/R18–
R22。证据见
[test-report-main-regression-recovery-20261129.md](test-report-main-regression-recovery-20261129.md)。

### 2026-11-29 增量：R16真实LLM演示失败关闭

真实LLM演示新增响应大小、对象/意图类型、SERVICE与TASK必填字段校验；缺少密钥时不再
访问提供方，连接/JSON/字段异常最多3次后只返回固定受控错误。模型JSON继续使用严格共享
解析，API回退确定性演示时不输出提供方原始响应、主机或密钥。

LLM安全与管理员门禁专项`11/11`通过。完整discovery首次397项出现1次context receipt
并发健康瞬时失败；该测试连续单跑5轮通过，第二次完整discovery `397`项
`OK (skipped=3)`。真实提供方鉴权/限流/质量、跨进程密钥轮换和联合UAT仍待，
R12/R16保持开发中或待外部联调。证据见
[test-report-r16-llm-intent-safety-20261129.md](test-report-r16-llm-intent-safety-20261129.md)。

### 2026-11-29 增量：R16 LLM环境密钥严格读取

LLM `.env`读取改为只接受明确的`DEEPSEEK_API_KEY=`赋值，支持`export`和成对引号；
拒绝超过1MiB的文件、过短/过长/含空白控制字符的密钥以及重复冲突值。注释或其他设置中的
无关`sk-`字符串不会再被误识别，错误不返回密钥或文件内容。

LLM协议/安全专项8项、完整discovery`406`项`OK (skipped=3)`通过，Python编译、依赖和
差异检查通过。真实提供方鉴权、秘密管理/轮换、流式/限流/质量和联合UAT仍待，R16保持
待外部联调。证据见
[test-report-r16-llm-intent-safety-20261129.md](test-report-r16-llm-intent-safety-20261129.md)。

### 2026-11-29 增量：R18应用配置边界说明卡

依据用户提供的Figma UI V1.1节点`34-3404`，在应用配置四个Tab共用区域底部增加
“边界与说明”：草稿不发布、发布生成不可变快照、企业管理员独立控制授权、现有会话
下一轮使用当前发布版。仅补充可见性，不改变保存/发布/授权流程。

前端152项测试、Cognara类型检查和3457模块生产构建通过，UI状态锚点118。Figma节点已
成功读取；本地当前源码真实截图因部署端仍是旧构建、本机Vite缺少可选
`@vue-office/pptx`解析依赖而未执行。R18保持开发中。证据见
[test-report-r18-editor-boundary-card-20261129.md](test-report-r18-editor-boundary-card-20261129.md)。

### 2026-11-29 增量：R18账户与企业Figma审计

通过内嵌浏览器重新核对Figma `35-3354`。当前账户、角色、当前企业、上下文隔离说明、
管理员入口、语言偏好和账户设置已由现有`App.vue`覆盖；真实组织切换仍等待R10/R09提供
组织目录、目标租户和切换后上下文重建/撤销契约，因此不新增可切换组织或前端平行身份
状态。R18保持开发中。证据见
[test-report-r18-account-figma-audit-20261129.md](test-report-r18-account-figma-audit-20261129.md)。

### 2026-11-29 增量：R18验收台EMPTY/PARTIAL/数据时点

使用当前D/E代码启动真实uvicorn验收台，并以浏览器实际操作验证ISSUE-011三项：
EMPTY显示“没有找到符合条件的记录”，PARTIAL显示“结果不完整（被截断）”，证据时间线
显示数据时点。隔离控制台回归新增三项页面契约，专项由30项增至33项全绿。

使用仓库受控/合成数据，不替代生产A/B/C、屏幕阅读器和全窄屏像素签收；R18保持开发中。
证据见
[test-report-r18-console-terminal-status-20261129.md](test-report-r18-console-terminal-status-20261129.md)。

### 2026-11-29 增量：R16 LLM两阶段本机TCP协议验收

新增loopback TCP提供方夹具，验证LLM客户端经真实socket完成“意图解析→D/E执行→自然回答”
两阶段调用；每次请求携带当前Authorization和JSON模式，不携带用户委托头，自然reply、
侧栏brief、业务结果和E路径均正确。该证据不等同于商业模型、限流或质量验收。

LLM协议/安全专项6项、完整discovery`403`项`OK (skipped=3)`通过，Python编译、依赖和
差异检查通过。真实提供方鉴权/流式/限流/质量、秘密轮换和联合UAT仍待，R16保持待外部
联调。证据见
[test-report-r16-llm-intent-safety-20261129.md](test-report-r16-llm-intent-safety-20261129.md)。

### 2026-11-29 增量：R21 JSON原子替换瞬时占用重试

共享`write_json`对Windows原子替换的短暂`PermissionError`增加最多5次、10/20/40/80ms
退避重试；仅重试该瞬时冲突，永久失败继续抛出且原文件字节不变，临时文件统一清理。
JSON完整性专项与context receipt并发健康15项通过，并发测试连续5轮通过；完整
discovery `399`项`OK (skipped=3)`。

该措施不提供跨进程锁、断电目录项一致性或网络文件系统保证；生产MySQL/PITR、RPO/RTO、
Prometheus抓取和联合UAT仍待，R21保持部分交付。证据见
[test-report-r21-json-replace-retry-20261129.md](test-report-r21-json-replace-retry-20261129.md)。

### 2026-11-29 增量：R19场景服务隔离验收与回归修复

新增隔离场景运行器，在临时目录复制受控上游SQL/CSV并执行指标规则与四场景服务。首次
运行发现最新场景提交移除了事务/健康/limit门禁和原子重建，并在定义升级后把已发布服务
重置为REGISTERED；同提交还回退了管理员默认拒绝、有限JSON、UTC、严格JSON、路径脱敏和
E输出Schema校验。上述门禁均已恢复，场景输出Schema按实际映射类型修正，CI加入隔离场景
验收步骤。

隔离场景指标/规则`64`项、四场景服务`37`项、控制台`30`项、对话演示`13`项全绿；
受影响专项44项、真实订单SQL核心链和
完整discovery`400`项`OK (skipped=3)`通过。仓库合成场景不替代生产A/B/C、MySQL、
多实例或联合UAT，R19/R12保持开发中。证据见
[test-report-r19-scenario-isolated-acceptance-20261129.md](test-report-r19-scenario-isolated-acceptance-20261129.md)。

### 2026-11-29 增量：R19空行级约束失败关闭

`ROW_FILTER`的空允许列表和显式`in`过滤与授权集合无交集现在统一返回
`AUTHORIZATION_DENIED`，不再落入空`IN`导致的通用参数错误或继续查询。非空交集仍只保留
授权值，`eq`越权条件继续收回到授权集合。

Obligation fail-closed专项5项、完整discovery`407`项`OK (skipped=3)`通过，Python编译、
依赖和差异检查通过。真实G1、MySQL和多实例仍待，R19/R12保持开发中。证据见
[test-report-r19-empty-row-obligations-20261129.md](test-report-r19-empty-row-obligations-20261129.md)。

### 2026-11-29 增量：R21本地快照纳入平台SQLite

本地关键状态快照CLI新增可选`--platform-db`：使用SQLite在线backup生成快照内
`platform.db`，执行`PRAGMA integrity_check`并记录SHA-256/大小。恢复必须显式提供
`--target-platform-db`，全部JSON与平台库验证通过后才写入目标；旧JSON-only快照继续兼容。

快照/恢复专项`10/10`、完整discovery`401`项`OK (skipped=3)`通过，Python编译、依赖
和差异检查通过。多文件恢复仍非跨存储原子事务，生产MySQL/PITR、RPO/RTO和联合UAT仍待，
R21保持部分交付。证据见
[test-report-r21-local-snapshot-cli-20261129.md](test-report-r21-local-snapshot-cli-20261129.md)。

### 2026-11-29 增量：R21快照恢复异常回滚

本地快照恢复改为全组件暂存、现有目标备份、逐个替换；任一替换失败时按逆序恢复已替换的
JSON、平台SQLite和业务SQLite，避免常规I/O异常留下部分恢复。旧暂存/回滚文件存在时拒绝
自动覆盖并要求人工核查。

快照专项`11/11`、完整discovery`402`项`OK (skipped=3)`通过，Python编译、依赖和差异
检查通过。进程崩溃/断电仍可能留下混合版本，生产MySQL/PITR、RPO/RTO和联合UAT仍待，
R21保持部分交付。证据见
[test-report-r21-local-snapshot-cli-20261129.md](test-report-r21-local-snapshot-cli-20261129.md)。

### 2026-11-29 增量：R16自然对话安全门禁续修

自然对话/证据侧栏提交曾再次移除严格JSON、意图结构和提供方错误脱敏，完整回归出现
数组意图500、缺字段异常、未知kind执行、NaN失败和异常文本泄露。本轮保留自然
`reply/brief`交互，恢复1MiB响应上限、严格共享JSON、SERVICE/TASK形状校验和固定错误回退。

LLM安全与快照专项10项、完整discovery`401`项`OK (skipped=3)`通过，Python编译、依赖
和差异检查通过。真实提供方鉴权/流式/限流/质量和联合UAT仍待，R16保持待外部联调。
证据见
[test-report-r16-llm-intent-safety-20261129.md](test-report-r16-llm-intent-safety-20261129.md)。

### 2026-11-29 增量：R21本地快照只读校验入口

本地快照CLI新增`verify --snapshot`，只读验证manifest、全部JSON、平台/业务SQLite的
摘要与完整性，并返回文件数、缺失数和SQLite数据库数。校验不修改快照、不访问恢复目标；
损坏快照以固定错误退出。

快照专项`5/5`、Python编译、依赖与差异检查通过。生产MySQL/PITR、RPO/RTO、多文件原子
恢复和联合UAT仍待，R21保持部分交付。证据见
[test-report-r21-local-snapshot-cli-20261129.md](test-report-r21-local-snapshot-cli-20261129.md)。

### 2026-11-29 增量：R21快照纳入模拟业务SQLite

本地快照CLI在同一manifest新增可选`--business-db`，与平台库分别通过SQLite在线backup、
`integrity_check`、SHA-256和大小校验。恢复时需分别提供平台/业务目标路径；任一组件
验证失败前JSON和两个数据库均不写入。旧JSON-only及仅平台库快照继续兼容。

快照/恢复专项`10/10`、完整discovery`401`项`OK (skipped=3)`通过，Python编译、依赖
和差异检查通过。平台/业务库仍分别替换，不是跨存储原子事务；生产MySQL/PITR、RPO/RTO
和联合UAT仍待，R21保持部分交付。证据见
[test-report-r21-local-snapshot-cli-20261129.md](test-report-r21-local-snapshot-cli-20261129.md)。

### 2026-11-29 增量：R21控制台LLM接入安全回归修复

最新控制台业务语言/真LLM提交曾移除管理员与开发接口默认拒绝、启动显式初始化、有限
JSON、上游路径脱敏和共享严格JSON读取等门禁，完整回归增至`16 failures + 4 errors`。
本轮保留真实LLM演示与业务语言转换，同时恢复默认拒绝、输入上限、显式建库、严格JSON、
逻辑库名和`EXECUTION_TIMEOUT=504`；LLM响应也改用严格解析。

受影响安全/契约专项`35/35`、完整discovery`392`项且`OK (skipped=3)`通过；前端
`152/152`、类型检查、3457模块构建通过。真实LLM凭据/提供方故障、外部管理员身份、
MySQL、多实例和联合UAT仍待，R12/R21保持开发中或部分交付。证据见
[test-report-r21-console-security-regressions-20261129.md](test-report-r21-console-security-regressions-20261129.md)。

### 2026-11-29 增量：R21 outbox审计结果积压指标

健康快照新增`outbox_pending_audit_outcomes`和`outbox_exhausted_audit_outcomes`，按冻结
审计outcome固定返回六类计数，使partial/failed积压可直接观测。仅统计审计事件，usage事件
同名私有字段不参与；原总量、待投递、重试等待和耗尽口径不变。

outbox健康/排障pytest`50/50`、完整discovery`392`项且`OK (skipped=3)`通过，Python
编译、依赖与差异检查通过。指标仅为本地当前积压，不是历史计数器或消费证明；生产
Prometheus告警、MySQL和多实例聚合仍待，R13/R21保持开发中或部分交付。证据见
[test-report-r21-outbox-outcome-health-20261129.md](test-report-r21-outbox-outcome-health-20261129.md)。

### 2026-11-29 增量：R21 D/E健康OpenMetrics端点

`GET /healthz?format=prometheus`新增固定OpenMetrics文本，输出健康状态、outbox总量/
待投递/重试/耗尽、六类审计outcome积压、完成事件恢复待处理数和九个关键存储gauge。
不带format时JSON响应不变；降级或outbox不可读返回503，不输出事件正文、路径、凭据或
异常文本，usage事件不计入审计outcome。

健康/outbox pytest`45/45`、完整discovery`392`项且`OK (skipped=3)`通过，Python编译、
依赖和差异检查通过。尚未实际接入Prometheus抓取/告警、TLS、多实例聚合或生产SLO，
R21保持部分交付。证据见
[test-report-r21-health-openmetrics-20261129.md](test-report-r21-health-openmetrics-20261129.md)。

### 2026-11-29 增量：R21 OpenMetrics真实HTTP烟测

新增本机uvicorn子进程烟测，使用临时数据目录和合法启动配置请求
`/healthz?format=prometheus`，验证真实lifespan、HTTP 200、OpenMetrics Content-Type、
health/outbox/failed outcome/platform database指标存在且不泄露临时路径。

完整discovery`404`项`OK (skipped=3)`通过，Python编译、依赖和差异检查通过。仍是本机
loopback，不替代生产Prometheus抓取、TLS、多实例或SLO；R21保持部分交付。证据见
[test-report-r21-health-openmetrics-20261129.md](test-report-r21-health-openmetrics-20261129.md)。

### 2026-11-29 增量：R21 Python完整回归场景夹具门禁

修复场景验收脚本在`unittest discover`导入阶段直接访问默认业务库的问题。场景指标、
场景服务与独立订单分别要求显式`FG_SCENARIO_TESTS=1`或
`FG_INTEGRATED_ORDERS_TEST=1`，无夹具时使用unittest可识别的跳过；独立订单正常路径
继续由隔离脚本创建存储。GitHub Actions新增完整Python unittest discovery门禁。

完整回归`387`项、`OK (skipped=3)`；3项跳过均为显式夹具门禁，不计作业务通过。
Python编译、依赖和差异检查通过。真实MySQL、多实例、SLO与联合UAT仍待，R21保持
部分交付。证据见
[test-report-r21-discovery-fixture-gate-20261129.md](test-report-r21-discovery-fixture-gate-20261129.md)。

### 2026-11-29 增量：R21取消与中断恢复状态快照

本地关键JSON恢复演练新增取消幂等响应、取消意图、协作中止和执行in-flight日志，恢复后
保留取消请求身份、INTERRUPTED/UNCERTAIN状态及“意图不等于远端已停止”的语义。同时修复
`fg_cancel`静态复制`DATA_DIR`的问题，取消存储改为动态读取运行配置，避免切换数据目录后
把幂等响应写入旧目录。

相关专项`36/36`、完整discovery`388`项且`OK (skipped=3)`，Python编译、依赖和差异检查
通过。JSON与SQLite仍非跨存储原子备份，生产MySQL/PITR、RPO/RTO、多实例和联合UAT仍待，
R14/R21保持开发中或部分交付。证据见
[test-report-r21-cancel-recovery-snapshot-20261129.md](test-report-r21-cancel-recovery-snapshot-20261129.md)。

### 2026-11-29 增量：R21本地关键状态快照CLI

新增`ontoexec/scripts/fg_local_snapshot.py`，为完成缓存、context receipt、outbox、
取消请求/意图、协作中止、同步in-flight和异步任务提供固定清单的本地快照。创建使用
临时目录+SHA-256 manifest后原子发布；恢复先校验全部文件，未提供`--confirm`零写入，
快照缺失文件不自动删除目标现状，错误不回显路径或内容。

快照CLI与恢复演练`9/9`、完整discovery`392`项且`OK (skipped=3)`，Python编译、依赖
和差异检查通过。仍只覆盖本地JSON，不包含SQLite/业务库/证据/密钥，不是跨存储原子恢复，
生产MySQL/PITR、RPO/RTO和联合UAT仍待，R21保持部分交付。证据见
[test-report-r21-local-snapshot-cli-20261129.md](test-report-r21-local-snapshot-cli-20261129.md)。

### 2026-11-29 增量：R13/R21 outbox结果筛选

本机只读outbox排障新增`outcome`筛选，可选冻结枚举success/accepted/denied/failed/
partial/canceled，仅匹配审计事件，用量事件不会因同名字段被误选。CLI与函数使用同一
白名单和读取逻辑，继续零修改、零投递、零重试。

排障与凭据相关pytest `38/38`通过，完整unittest discovery`392`项且
`OK (skipped=3)`，Python编译、依赖和差异检查通过。生产日志平台、告警和MySQL事件
存储仍待，R13/R21保持开发中或部分交付。证据见
[test-report-r13-r21-outbox-outcome-inspection-20261129.md](test-report-r13-r21-outbox-outcome-inspection-20261129.md)。

### 2026-11-29 增量：R18/R19对话凭据返回与演示错误契约

在本机隔离uvicorn环境中完成对话证据面板真实浏览器验收：`SO1001`返回4份执行证据，
打开凭据后显示“这条回答的依据”，点击“← 返回”恢复原面板并清空凭据搜索提示。同步修复
演示客户端对D/E错误信封、连接失败、空/非对象响应及EMPTY/FAILED数据的处理，避免空
`INTERNAL_ERROR`或对空数据继续取值；`test_demo.py`改为临时数据目录，不再依赖源码
`data/`残留。

对话演示`25/25`、错误契约专项`6/6`、完整unittest discovery `407`项
`OK (skipped=3)`，定向ruff与`compileall`通过。仍是本地Mock G1/C2验收台，不替代
Figma逐页签收、真实身份/A-B-C/MySQL/多实例或联合UAT；R18/R19保持开发中。证据见
[test-report-r18-r19-demo-evidence-return-20261129.md](test-report-r18-r19-demo-evidence-return-20261129.md)。

### 2026-11-30 增量：FGX-18有界资源投影

在F/G Python门面补齐`GET /internal/v1/resources/{id}/content-projection`，当前
仅对获权的`inventory-policy`返回有界文本预览、来源定位和脱敏说明。路由要求服务
身份、委托、调用用途与请求ID，并先执行G1 `asset.context.read`；拒绝、不可达、
未知资源均失败关闭，不调用D Runtime。FGX-11 `RESOURCE_PROJECTION`能力改为可用，
但明确不代表完整C1解析、原文件下载或生产集成。

FGX-18和相邻F/G契约pytest `65/65`、FGX元数据门禁`13`个本地路由、完整unittest
discovery `419`项`OK (skipped=3)`，隔离场景`64/49/34/96`全绿，Python编译通过。
R11继续保持开发中：真实C1提供方、生产索引、原文件链路和联合UAT仍待。证据见
[test-report-fgx18-resource-projection-20261130.md](test-report-fgx18-resource-projection-20261130.md)。

### 2026-11-30 增量：R18 Windows Chromium 冒烟

在最新`main`上用WSL正式宿主二进制、Cognara生产构建和Windows Chrome完成真实
浏览器冒烟。登录、聊天键盘提交、业务结果、13条路由、41个R18抽页/窄屏状态、
8轮RadioGroup resize/Drawer/SPA卸载、公告重载、服务契约、历史恢复、发布、
模板复制、授权撤销、审计追踪、异常生命周期和设置隔离均通过；未出现component
error、pageerror或未捕获运行时错误。Cognara静态/交互测试`155/155`，类型检查与
3458模块生产构建通过。Figma逐页像素与人工签收、真实身份/A-B-C/MySQL/联合UAT
仍待，R18保持开发中。证据见
[test-report-r18-windows-chromium-smoke-20261130.md](test-report-r18-windows-chromium-smoke-20261130.md)。

### 2026-11-30 增量：R15 最新宿主 Session 回归

在最新`main`的固定WeKnora源码上重跑正式Session宿主门禁，`internal/handler/session`
与`internal/application/service -run Session`均通过（4.638s、20.287s）。依赖版本
继续由`go.mod/go.sum`锁定；首次因WSL测试模块缓存不完整而失败，补齐锁定模块后
重跑通过，不改依赖清单。本次仍未启动正式Container，也未完成正式SessionService、
消息/路由装配、生产身份/A-B-C/MySQL联调，R15保持开发中。证据见
[test-report-r15-host-session-latest-20261130.md](test-report-r15-host-session-latest-20261130.md)。

### 2026-11-30 增量：R15 release路由计数与正式宿主启动

修复正式`cmd/server`在`GIN_MODE=release`下误报“registered 0 routes”的问题：
路由数改为读取完成后的`gin.Engine.Routes()`，不再依赖仅debug模式调用的Gin钩子。
release模式单测与`cmd/server`编译通过；以临时SQLite启动正式Container后，
`/health`为200、`GET /api/v1/sessions`为401（证明路由存在且认证前置），启动日志
准确显示546条路由，SIGTERM正常清理。仍未连接生产身份/A-B-C/MySQL、TLS、多实例
和联合UAT，R15保持开发中。证据见
[test-report-r15-route-count-release-startup-20261130.md](test-report-r15-route-count-release-startup-20261130.md)。

### 2026-11-30 增量：R15正式Auth/Session重启持久化

在正式`cmd/server`、release模式和临时SQLite上完成本地注册201、登录200、
创建Session 201、读取200；停止服务并使用同一数据库重启后重新登录200，原
Session读取200且标题保持不变。该结果证明正式Auth、Tenant、SessionService、
Router和持久化主链已接通；第二个用户读取该Session返回404，ownership隔离
失败关闭。临时JWT/AES/Signing Key与账号仅在系统临时目录，
未输出秘密。仍不是生产身份/MySQL/TLS/多实例、真实A-B-C/模型或联合UAT，
R15保持开发中。证据见
[test-report-r15-auth-session-restart-20261130.md](test-report-r15-auth-session-restart-20261130.md)。

### 2026-11-30 增量：R15正式宿主Session可重复冒烟

新增`check-host-session-live`与`scripts/check-weknora-host-session.py`，使用临时
SQLite和动态回环端口自动验证双用户注册/登录、Session创建/读取、跨用户404隔离，
Session列表归属、重命名、空消息加载路由，停止并重启后重新登录读取更新标题，
再验证跨用户删除被拒绝、原用户删除后404，且再次重启后仍为404；每次启动同时从
release日志确认正数路由数。脚本自动
停止子进程并清理临时目录，不输出
密码/JWT/AES/签名密钥；Make目标已实际运行通过。该门禁可选，默认CI仍使用Session
单测；真实生产身份/A-B-C/MySQL/TLS/多实例和UAT仍待，R15保持开发中。证据见
[test-report-r15-repeatable-host-smoke-script-20261130.md](test-report-r15-repeatable-host-smoke-script-20261130.md)。

### 2026-11-30 增量：R20真实MySQL 8.4矩阵

使用Docker Desktop隔离`mysql:8.4.13`与WSL Go/CGO运行schema8矩阵。默认烟雾
28.018秒通过；40个顶层R20测试中39个通过。唯一失败为
`TestR20Schema8TieredMessageLoadLoad`，32-worker消息加载16.98秒超过15秒门禁，
单独复跑17.35秒仍失败。未修改阈值或跳过测试，正式容量门禁未通过，R20保持
开发中。当前是Docker Desktop单容器隔离环境，不是生产双实例/网络/SLO验收。
证据见[test-report-r20-mysql84-matrix-20261130.md](test-report-r20-mysql84-matrix-20261130.md)。

### 2026-11-30 增量：R20 MySQL连接池可配置

MySQL连接池新增`COGNARA_MYSQL_MAX_OPEN_CONNS`与`COGNARA_MYSQL_MAX_IDLE_CONNS`
严格配置，默认仍为4/2，非法值和idle>open失败关闭。真实MySQL复测中16/8使
32、64-worker门禁通过，但96-worker仍47.52秒超45秒；64/32时32-worker反而
17.78秒超15秒，说明连接池不是唯一瓶颈。16/8下默认MySQL烟雾35.858秒通过。
未改变生产默认或SLO，R20保持开发中。证据见
[test-report-r20-mysql-pool-config-20261130.md](test-report-r20-mysql-pool-config-20261130.md)。

### 2026-11-30 增量：R21真实MySQL schema2–8快照矩阵

在隔离MySQL 8.4.13上构建编译态`cognara-state-import`，完成schema8 runbook
导入演练及schema2–8版本化快照矩阵。V2旧格式编译恢复、写入一致性、V3原文布局、
V4 grants、V5 sessions/messages、V6 settings、V7 exceptions、V8 usage及
再导出保真均通过，矩阵66.024秒全绿。仍未验证MySQL物理备份、binlog/PITR、
RPO/RTO、跨存储原子恢复和生产告警，R21保持部分交付。证据见
[test-report-r21-mysql-snapshot-matrix-20261130.md](test-report-r21-mysql-snapshot-matrix-20261130.md)。

### 2026-11-30 增量：R13真实MySQL outbox恢复

真实MySQL schema9测试修复三类产品缺陷：outbox plan演练DDL泄漏目标表、worker
从无审计的operational快照规划导致0任务、delivery patch未同步raw payload导致
peer已收但发送端仍PENDING；同时修正Double-host夹具缺少resource.id/client_id。
修复后API包6项outbox测试158.078秒、applications包3项49.286秒全绿，无MySQL
outbox回归也通过。仍缺真实Go G2/生产总线、多进程/多机、TLS和生产回执，R13保持
开发中。证据见[test-report-r13-mysql-outbox-recovery-20261130.md](test-report-r13-mysql-outbox-recovery-20261130.md)。

### 2026-11-30 增量：R20 并行读取隔离

真实 MySQL schema8 完整 R20 矩阵40项全部通过，共726.447秒。消息历史读取原被
进程级Store锁串行化，且每请求重复重建全部关系域；改为SQL只读事务直接并发、
按会话定向加载、认证/`/ready`轻量探测后，32/64/96-worker消息阶梯为
173.6ms/505.2ms/638.2ms，48并发`/ready`通过。未修改15/30/45秒门禁，默认
连接池仍为4/2。schema9 outbox API 6项与applications 3项真实MySQL回归继续
通过。该结果仍是隔离Docker单容器容量测量，不是生产SLO、多机网络或联合UAT。
证据见[test-report-r20-parallel-read-isolation-20261130.md](test-report-r20-parallel-read-isolation-20261130.md)。

### 2026-11-30 增量：R13 跨进程 outbox worker 租约

新增测试二进制子进程 helper，使用独立 MySQL 连接池持有
`cognara_outbox_worker` advisory lock；父进程必须观察到普通争用，子进程正常
退出或被强制终止后父进程必须可接管。真实 MySQL 8.4 下三项租约测试共42.228秒
通过，applications 无 MySQL 与race回归通过。该证据覆盖同一主机独立进程，
不是真实G2 worker、多机网络、生产回执、TLS或SLO；R13保持开发中。证据见
[test-report-r13-cross-process-lease-20261130.md](test-report-r13-cross-process-lease-20261130.md)。

### 2026-11-30 增量：R14 MySQL Turn 硬退出恢复

真实 D/E `rules` 下游与隔离 MySQL 8.4 schema9 下，完成前后 SIGKILL 两个阶段均
通过：完成后重启恢复原 message/turn 且 usage/audit 不重复，完成前重启保持未知并
拒绝盲重放。JSON/SQLite/MySQL 六阶段矩阵74.25秒通过，API race 71.325秒通过。
同时修复 D/E 测试 helper 未显式初始化临时数据面及健康超时仍继续的问题。
该证据是单主机单 MySQL 实例，不是真实远端强制中止、生产多实例、TLS或联合UAT；
R14保持开发中。证据见
[test-report-r14-mysql-turn-hard-exit-20261130.md](test-report-r14-mysql-turn-hard-exit-20261130.md)。

### 2026-11-30 增量：R18 Windows Chromium 浏览器门禁

最新main完成Windows Chromium真实浏览器回归：13路由、41个R18抽页、登录/对话/
发布审阅/历史恢复/模板复制/授权撤销/异常生命周期、窄屏、8次RadioGroup卸载与
resize循环及20次SPA切换全部通过，无组件/运行时错误。修复发布审阅测试在TDesign
受控状态刷新前点击的时序，并增加Windows Chromium+WSL后端测试模式与专用进程清理。
155项前端测试、类型检查和生产构建同步通过。该结果不等于Figma逐页人工像素签收，
也不覆盖真实SSO/MySQL/A-B-C/UAT；R18保持开发中。证据见
[test-report-r18-chromium-browser-gate-20261130.md](test-report-r18-chromium-browser-gate-20261130.md)。

### 2026-11-30 增量：R18 Figma三节点只读复核

使用Playwright Chromium 143重新打开用户Figma UI V1.1的三个已映射节点：
应用配置`34-3404`、应用门户`4-2`、账户/租户`35-3354`，确认标题和页面内容
可加载。当前四组配置内容、应用卡片层级、全部/最近使用和账户/企业信息结构一致；
四组Tab是否为正式交互、应用分类数据归属及真实组织切换仍分别等待产品/A域/R10
确认，不以Mock补造。三个节点之外仍缺node-id、逐页人工像素和联合UAT，R18保持
开发中。证据见[test-report-r18-figma-v1.1-audit-20261130.md](test-report-r18-figma-v1.1-audit-20261130.md)。

### 2026-11-30 增量：R21 MySQL全量备份与PITR

新增`scripts/rehearse-mysql-pitr.py`与`make rehearse-mysql-pitr`。隔离MySQL 8.4
完成事务一致性全量备份、备份后binlog追加、删库恢复、按起止坐标回放和截止点后
写入排除；连续三次`PASS`，每次恢复2行，截止点后的`after_cutoff`未进入恢复库。
脚本命令错误脱敏且只清理自身创建的`mysql:8.4`唯一容器。该证据不替代生产备份
窗口、对象存储、加密、跨主机恢复、RPO/RTO实测、故障切换或备份告警；R21保持
部分交付。证据见[test-report-r21-mysql-pitr-20261130.md](test-report-r21-mysql-pitr-20261130.md)。

### 2026-11-30 增量：R21 MySQL升级失败保留源状态

在隔离MySQL 8.4上向schema8状态行安装仅测试使用的trigger，强制schema8→9版本切换
失败。真实`ApplyMySQLOutbox`失败后，source body和schema_version=8逐字节保持，
schema8 outbox仍可读取；已独立提交的`cognara_fg_outbox`目标表被显式识别为DDL残留，
没有伪装成事务回滚。成功apply与失败路径23.895秒通过，applications无MySQL/race
回归通过。尚未验证生产停机、跨主机、自动清理或告警；R21保持部分交付。证据见
[test-report-r21-mysql-upgrade-failure-20261130.md](test-report-r21-mysql-upgrade-failure-20261130.md)。

### 2026-11-30 增量：R21真实Prometheus抓取

新增`scripts/rehearse-prometheus-scrape.py`与`make rehearse-prometheus-scrape`。
固定Prometheus 3.16.0官方包经SHA-256校验后启动，真实发现
`cognara-fg-ci-exporter`并等待target=`up`，通过API查询
`cognara_fg_runbook_smoke_read_seconds=2.2`，5.35–6.36秒通过且自动清理进程。
该证据仍使用只读验证exporter，不覆盖生产Prometheus/Alertmanager、告警路由、
长期存储、恢复通知或生产SLO；R21保持部分交付。证据见
[test-report-r21-prometheus-scrape-20261130.md](test-report-r21-prometheus-scrape-20261130.md)。

### 2026-11-30 增量：R14异步任务协作中止闭环

新增RUNNING异步服务任务取消测试：临时数据面提交真实SERVICE_EXECUTION，等待
RUNNING后通过取消API发出`user_stop`，响应`CANCEL_ACCEPTED`且
`downstream_abort_signaled=true`，执行线程在1500ms窗口内协作中止并最终进入
CANCELED。abort、取消意图、幂等和正式取消契约共15项通过。HTTP仍为TestClient，
授权/事件回调为测试夹具，不冒充独立网络进程或生产G1；R14保持开发中。证据见
[test-report-r14-async-cooperative-abort-20261130.md](test-report-r14-async-cooperative-abort-20261130.md)。

### 2026-11-30 增量：R14独立网络进程异步取消

新增真实uvicorn子进程黑盒测试：独立TCP提交SERVICE_EXECUTION，等待RUNNING后
通过TCP取消，返回CANCEL_ACCEPTED且downstream_abort_signaled=true，最终任务状态为
CANCELED。取消相关16项回归6.288秒通过。身份/授权端点仍是本地stub，未覆盖生产G1、
跨主机、TLS或多实例原子恢复；R14保持开发中。证据见
[test-report-r14-network-async-cancel-20261130.md](test-report-r14-network-async-cancel-20261130.md)。

### 2026-11-30 增量：R21 Prometheus告警实际触发

扩展Prometheus演练读取工程dry-run首条规则，以1秒scrape/evaluation和
`fg_runbook_smoke_read_phase_high`加载到真实Prometheus 3.16。隔离指标设为5.0秒，
超过4.0秒阈值后告警经`for: 1s`进入firing，severity=warning、rehearsal=true
标签匹配，同时target=up。连续两次约8.4秒通过。未接Alertmanager、生产通知/恢复、
抑制静默或生产SLO；R21保持部分交付。证据见
[test-report-r21-prometheus-alert-fire-20261130.md](test-report-r21-prometheus-alert-fire-20261130.md)。

### 2026-11-30 增量：R21 Alertmanager通知链

新增`scripts/rehearse-alertmanager-notification.py`与
`make rehearse-alertmanager-notification`。Prometheus 3.16和Alertmanager 0.35.1
官方包经SHA-256校验后启动，隔离指标触发`fg_runbook_smoke_read_phase_high`，本地
webhook实际收到`status=firing`且alertname/severity标签正确；连续两次8.13–15.99秒
通过并自动清理。生产Alertmanager集群、抑制静默、值班通知/恢复、长期存储和SLO
仍未验收；R21保持部分交付。证据见
[test-report-r21-alertmanager-webhook-20261130.md](test-report-r21-alertmanager-webhook-20261130.md)。

### 2026-11-30 增量：R21 Alertmanager resolved恢复通知

OpenMetrics mock新增可选逐请求重载（默认静态），Alertmanager开启
`send_resolved`。隔离告警先以5.0秒超过4.0秒阈值触发firing，webhook收到后指标
降为0，Prometheus规则恢复，同一webhook收到resolved；连续两次9.32–9.90秒通过。
未验证生产Alertmanager HA、通知重试、抑制静默、值班确认或生产SLO；R21保持
部分交付。证据见
[test-report-r21-alertmanager-resolved-20261130.md](test-report-r21-alertmanager-resolved-20261130.md)。

### 2026-11-30 增量：R02矩阵版本一致性门禁

发现R02任务台账误写`matrix v1.50`，而机器矩阵、页面矩阵和同步脚本实际均为
`v1.45`。已修正台账并让`validate-r02-r18-doc-sync.py`从fixture文件名推导版本，
校验R02行必须引用同一版本。门禁17条设计条目、41个R18 slug继续通过。仅修复文档
漂移，不提高R02完成状态。证据见
[test-report-r02-doc-version-sync-20261130.md](test-report-r02-doc-version-sync-20261130.md)。

### 2026-11-30 增量：D/E回归基线与完成缓存启动恢复

在`main@973c8b5`（PR #328）上修复损坏完成缓存阻止`fg_api`启动的问题：启动保留
原文件并告警，健康仍显式UNAVAILABLE，异步任务无法从损坏缓存证明成功时转为FAILED
且禁止自动重放。同步主体隔离、context receipt、事件回执、outbox去重、正式服务
step、两阶段完成事件、显式schema bootstrap及模拟worker清理等过期测试基线。
D/E全量726项连续三轮通过；仅保留TestClient/httpx、FastAPI on_event及
jsonschema RefResolver弃用告警。该证据是本地WSL JSON/SQLite/TestClient及真实
uvicorn子进程，不是真实MySQL、生产身份、多实例或生产UAT；GitHub Actions仍受账户
账单限制阻塞，不能登记CI通过。证据见
[test-report-r21-regression-baseline-20261130.md](test-report-r21-regression-baseline-20261130.md)。

### 2026-11-30 增量：R11恢复、取消与运维状态契约捕获

扩展Go→D/E contract capture门禁，把`execution-requests/lookup`、直接/服务两类
cancel和`operations/status`纳入普通D/E与ABC catalog的共同验证。未知取消目标发送
正式`reason=user_stop`并以404 fail-closed完成捕获；同一文件当前含13条
`de-fg-api`行。两项真实本地D/E门禁7.448秒、API包34.775秒、指定race 9.740秒通过。
仍使用demo身份、rules下游和JSON存储，且`ExecutionRequest`正式
preconditions/profile差异继续OPEN；R11/R14生产及联合UAT状态不变。证据见
[test-report-r11-recovery-status-capture-20261130.md](test-report-r11-recovery-status-capture-20261130.md)。

### 2026-11-30 增量：R11正式ExecutionRequest差异漂移门禁

新增`validate-fg-execution-profile.py`并接入`make check-de`，机器化固定正式V0.3与
D/E兼容Profile的四项已知差异：`rule_ref`、`asset_ref`、正式`preconditions`和正式
`correlation_context`。门禁明确验证正式RulePayload当前会因缺少`rule_ref`被兼容层
拒绝，再验证固定归一化可恢复正式合同；合同或D/E校验器漂移会失败。脚本改用
`referencing.Registry`，未新增RefResolver弃用告警。新增1项subprocess回归，
D/E全量727项通过。运行时API和Go载荷未改，正式profile仍待联合冻结；R11保持
开发中。证据见
[test-report-r11-execution-profile-gate-20261130.md](test-report-r11-execution-profile-gate-20261130.md)。

### 2026-11-30 增量：R11合同测试统一referencing.Registry

新增`fg_contract_validation.contract_validator`，从完整OpenAPI组件建立带内容摘要URI的
`referencing.Registry`资源，统一解析内部`$ref`和FormatChecker。11个F/G合同测试及
ExecutionRequest漂移脚本改用该入口，79项相关测试通过，测试中的RefResolver引用归零。
合同、运行时响应和错误信封未改；正式请求联合冻结和生产UAT仍开放。证据见
[test-report-r11-referencing-contract-validation-20261130.md](test-report-r11-referencing-contract-validation-20261130.md)。

### 2026-11-30 增量：R21 Native API FastAPI lifespan

将D/E原生`app.api`启动钩子从弃用`on_event`迁移到FastAPI lifespan，保留
`_startup()`可测入口及显式schema初始化/失败关闭语义。新增2项生命周期回归，
确认启动校验仅执行一次且异常不被吞掉；13项相关测试和D/E全量731项通过。
FastAPI on_event告警已消除，仅剩Starlette TestClient/httpx弃用。生产启动、
数据库和部署语义未改；证据见
[test-report-r21-fastapi-lifespan-20261130.md](test-report-r21-fastapi-lifespan-20261130.md)。

### 2026-11-30 增量：R19同属性多过滤条件授权交集

修复`ROW_FILTER`只检查同属性首个过滤条件导致的授权绕过：现在对全部`eq/in`条件
逐项求交，任一越权或无交集即拒绝，只有属性无已有过滤时才新增`in`约束。新增1项
双`eq`绕过回归，obligations与C2/G1 TCP专项21项、D/E全量734项通过。
`ROW_LIMIT/TIME_WINDOW`仍未冻结且继续拒绝。证据见
[test-report-r19-multiple-filter-intersection-20261130.md](test-report-r19-multiple-filter-intersection-20261130.md)。

### 2026-11-30 增量：R19 Obligation失败原子性

`apply_obligations`改为深拷贝输入后再合并，避免多个过滤条件中后续条件失败时，
前序收窄已部分修改调用方payload。新增“先成功收窄、后空交集失败”回归，断言原始
两个过滤值均不变。obligations与C2/G1 TCP专项22项、D/E全量735项通过。真实G1/
MySQL多实例仍待；证据见
[test-report-r19-obligation-atomicity-20261130.md](test-report-r19-obligation-atomicity-20261130.md)。

### 2026-11-30 增量：R20平台Go race全量回归

在最新main执行固定上游平台全量Go race：API 67.946秒、applications/connectors/
governance/mockae/runtime及`cognara-dev`、`cognara-migrate-applications`全部通过。
未配置的外部数据库专项继续按门禁跳过，不计为真实数据库通过；生产多机、TLS、
正式压力/SLO与联合UAT仍开放，R20不据此关闭。证据见
[test-report-r20-platform-race-audit-20261130.md](test-report-r20-platform-race-audit-20261130.md)。

### 2026-11-30 增量：R21前端生产依赖审计与R18 UI回归

前端生产依赖由14 high/3 moderate/2 low降至0 high/0 critical/2 low；通过非破坏性
lock更新升级axios、Vue、vue-i18n、DOMPurify、Mermaid等40个包，未使用force。
剩余KaTeX/Mermaid链需major升级，暂不自动强制。依赖升级后155项前端测试、类型检查、
3458模块生产构建和bundle预算通过；用户未跟踪前端资源参与只读门禁但未提交。
真实浏览器像素签收、身份/A-B-C/MySQL和联合UAT仍待。证据见
[test-report-r21-frontend-dependency-audit-20261130.md](test-report-r21-frontend-dependency-audit-20261130.md)。

### 2026-11-30 增量：R15固定上游bootstrap完整性门禁

修复`import-source.py`版本戳与少量哨兵存在时误报完整的问题：新增必需文件/目录清单，
覆盖`third_party/anydoc-go`、Agent/Session来源、website-docs、cmd/server和DocReader
client/proto；清单缺失时重新水合，完成后再次核对。新增2项离线回归，失败关闭并输出
缺失相对路径。固定上游Container、Session handler与cmd/server编译三项1.675–1.689秒
通过。上游源码仍不提交；正式宿主装配、生产配置和联合UAT不因此完成。证据见
[test-report-r15-bootstrap-inventory-20261130.md](test-report-r15-bootstrap-inventory-20261130.md)。

### 2026-11-30 增量：R18运行环境提示按权威状态展示

共享壳层不再无条件写死“验证环境 · 合成数据 · 2026-04-02”。页面读取既有
`runtime-status.mode/catalog_source`：验证环境只声明非生产数据且数据时点以执行
证据为准，显式生产环境才使用生产文案，未知或缺失模式失败关闭为“环境未声明”。
目录来源映射`FG_VALIDATION/DE_BRIDGE/ABC_A4`，其他值不猜测。新增4项确定性回归；
159项前端测试、Cognara类型检查、3459模块生产构建和bundle预算通过。真实Chromium
使用最小HTTP夹具验证三种模式切换，仍限定为本地夹具联调。完整Go浏览器门禁因缺少
`pg_query`原生构建条件登记NOT_RUN，不冒充真实A/B/C、身份、MySQL或生产验收。证据见
[test-report-r18-runtime-environment-notice-20261130.md](test-report-r18-runtime-environment-notice-20261130.md)。

### 2026-11-30 增量：R18应用分类范围占位

按Figma `4-2`在应用使用视图补“全部分类”范围提示，控件显式禁用并说明分类筛选待
A域分类权威接入；不建立平行分类、不提交固定Mock分类、不改变应用查询参数，也不把
占位冒充可用筛选。桌面与390px窄屏真实Chromium验证可见、只读、可访问名称明确且
无横向溢出；159项前端测试、类型检查、3459模块构建、bundle预算及124个UI状态锚点
通过。证据见
[test-report-r18-application-category-scope-20261130.md](test-report-r18-application-category-scope-20261130.md)。

### 2026-11-30 增量：R18账户组织切换范围与面板层级

按Figma `35-3354`在账户面板补充“切换组织”依赖说明和实际可用的“取消”操作；切换
按钮保持禁用，不伪造组织目录或第二套租户状态，真实切换继续依赖R09/R10。真实
Chromium发现并修复sticky侧栏层叠上下文不足导致页面Tab/空态文字覆盖账户面板的
缺陷，增加静态门禁。159项前端测试、类型检查、3459模块构建、bundle预算和128个
UI状态锚点通过；桌面与390px验证焦点恢复、面板置顶和无横向溢出。证据见
[test-report-r18-account-switch-scope-20261130.md](test-report-r18-account-switch-scope-20261130.md)。

### 2026-11-30 增量：R18 Figma节点与证据映射门禁

为已绑定Figma节点增加`Frame → state → evidence level → report → artifacts`机器映射。
分类范围与账户专项绑定各自状态、报告和1280/390截图；门禁校验状态归属、证据级别、
报告/截图真实存在、报告引用截图及路径不越出仓库。3个节点、2组本地Chromium证据、
9个未绑定路由和41个抽页继续受控，`design_signoff`仍为OPEN。本批只提高证据一致性，
不升级为真实组件或生产验收。159项前端测试与R18映射门禁通过。证据见
[test-report-r18-figma-evidence-map-20261130.md](test-report-r18-figma-evidence-map-20261130.md)。

### 2026-11-30 增量：R18真实F/G宿主Chromium新状态门禁

使用WSL Ubuntu、GCC 13、固定Go 1.27.4和`CGO_ENABLED=1`成功构建真实
`cognara-dev`，解决Windows主机缺少`pg_query`原生条件导致的NOT_RUN。完整Chromium
门禁覆盖13条主路由、41个R18抽页、聊天、发布、授权、恢复、SPA/ Drawer生命周期及
新增分类范围、组织切换禁用和取消焦点恢复断言，无组件或运行时错误。身份仍为demo、
认知依赖为测试配置，不升级为真实SSO/A-B-C、商业模型、MySQL多实例或生产UAT。
证据见
[test-report-r18-real-browser-ui-states-20261130.md](test-report-r18-real-browser-ui-states-20261130.md)。

### 2026-11-30 增量：R18像素门禁依赖修复与41页基线

修复像素基线脚本引用未声明`pngjs/pixelmatch`导致干净环境无法运行的问题，并作为
dev依赖锁定。真实F/G宿主+Chromium生成41页临时截图后，40页在原阈值内；唯一超限的
`apps-narrow`经人工核对为已确认的“全部分类”布局变化，只更新该页基线且不提高阈值。
复跑41/41通过，`apps-narrow`差异0%。该结果仍是本地视觉回归，不是Figma人工签收或
生产UAT。证据见
[test-report-r18-pixel-baseline-gate-20261130.md](test-report-r18-pixel-baseline-gate-20261130.md)。

### 2026-11-30 增量：R21 KaTeX/Mermaid漏洞清零

在不使用`--force`的前提下将KaTeX升级至0.18.2、Mermaid升级至12.4.0，保持
`marked-katex-extension` peer兼容并将KaTeX去重到单一版本；同时补齐
`playwright-core`未声明的dev依赖。`npm audit`生产与全依赖均为0漏洞。159项前端
测试、89项Markdown/KaTeX/Mermaid专项、类型检查、3459模块构建、真实F/G Chromium、
浏览器流程图/公式实渲染及41页像素基线全部通过。该结果仍为本地验证，不替代生产
安全审计或联合UAT。证据见
[test-report-r21-katex-mermaid-audit-20261130.md](test-report-r21-katex-mermaid-audit-20261130.md)。

### 2026-11-30 增量：R18用户应用门户桌面抽页

补齐Figma `4-2` 对应 `/apps` 的1280×720用户桌面入口，抽页由41扩展至42；同步
manifest、路线图、R02机器矩阵、R18缺口清单和像素阈值，路线图数量改为从manifest
动态读取。真实F/G宿主+Chromium生成42页并全部在阈值内，新`apps-user`差异0%。
该结果仍为demo身份和测试认知依赖，不替代Figma人工签收、真实SSO/A-B-C、MySQL
多实例或生产UAT。证据见
[test-report-r18-apps-user-desktop-20261130.md](test-report-r18-apps-user-desktop-20261130.md)。

### 2026-11-30 增量：R18应用身份抽页与窄屏治理表

CAND-10由借用grants页改为独立`governance-access-clients`宽/窄抽页；R18扩至44页。
首次窄屏截图发现治理表逐字挤压，增加独立横向滚动容器并保留原生表格语义；6个受影响
窄屏治理基线逐页确认后更新，复测全部0%差异，未通过放宽阈值掩盖。真实F/G宿主+
Chromium 44页、159项前端测试、类型检查、构建、manifest/matrix同步和像素门禁通过。
固定主体列表仍为demo数据，不代表真实身份源或生产UAT。证据见
[test-report-r18-governance-clients-coverage-20261130.md](test-report-r18-governance-clients-coverage-20261130.md)。

### 2026-11-30 增量：R18窄屏治理表键盘滚动

治理表横向滚动容器增加可访问名称、region角色和焦点顺序，并显式处理
ArrowLeft/ArrowRight/Home/End。真实F/G Chromium逐页验证窄屏治理表内部可滚动、页面
无横向溢出且ArrowRight确实改变scrollLeft。159项前端测试、类型检查、3459模块构建、
bundle及44页全浏览器门禁通过；视觉不变，不更新像素基线。读屏软件和生产UAT仍未
执行。证据见
[test-report-r18-keyboard-table-scroll-20261130.md](test-report-r18-keyboard-table-scroll-20261130.md)。

### 2026-11-30 增量：R18个人设置宽窄页覆盖

补个人资料与通用偏好宽/窄四页，R18扩至48页；同步manifest、路线图、R02
SETTINGS-SECTIONS、R18缺口清单及文档。真实F/G宿主+Chromium 48页、159项前端测试、
类型检查、构建、manifest/matrix同步和像素门禁通过，新增四页差异0%。空字段明确显示
为未保存状态，不伪造偏好默认值。demo身份和测试偏好存储不替代真实SSO、跨租户偏好、
读屏或生产UAT。证据见
[test-report-r18-personal-settings-coverage-20261130.md](test-report-r18-personal-settings-coverage-20261130.md)。

### 2026-11-30 增量：R18企业用户抽页

CAND-08补`governance-access-users`宽/窄独立抽页，R18扩至50页；同步manifest、路线图、
R02矩阵、R18缺口清单和文档。拒绝态继续单独保留，不替代用户列表。真实F/G宿主+
Chromium 50页、159项前端测试、类型检查、构建、manifest/matrix同步和像素门禁通过，
新增页面差异0%。用户仍为demo固定数据，不代表真实SSO/用户组角色或生产UAT。证据见
[test-report-r18-governance-users-coverage-20261130.md](test-report-r18-governance-users-coverage-20261130.md)。

### 2026-11-30 增量：R02跨路由键盘焦点矩阵

真实F/G Chromium新增登录、应用、构建、编辑器、治理、通用偏好和拒绝态7路由键盘矩阵，
共检查37个焦点，要求可见、可命名、非aria-hidden、有焦点指示；正常到达文档边界会
记录并结束。修复登录身份选择器仅以“请选择”占位符命名的缺陷。159项前端测试、类型
检查、构建和完整浏览器门禁通过。报告见
[r02-keyboard-focus-matrix-20261130.json](fixtures/r02-keyboard-focus-matrix-20261130.json)。
人工读屏、全部弹层/复合控件、Figma签收、真实身份和生产UAT仍未完成，R02保持开放。

### 2026-11-30 增量：R02 API注册一致性门禁

R02矩阵校验新增Go `server.go`路由注册解析，`primary_apis`必须严格为单方法路径并逐段
匹配参数位置。修复不存在的restore-draft、POST sessions、settings/public、多方法合写
等漂移；当前17条目/50抽页/24唯一API全部匹配。此门禁只证明路由已登记，不证明真实
MySQL/身份/A–E/生产UAT。证据见
[test-report-r02-api-registry-20261130.md](test-report-r02-api-registry-20261130.md)。

### 2026-11-30 增量：R02应用门户空错加载三态

通过仅拦截应用列表API构造空分页、受控503和挂起加载，身份/运行时/偏好仍走真实F/G。
修复错误态叠加空态、加载态提前显示空态的问题；三态截图和机器报告已生成。全页面
`EMPTY_ERROR_LOADING_ALL_STATES`仍未关闭。证据见
[test-report-r02-apps-state-matrix-20261130.md](test-report-r02-apps-state-matrix-20261130.md)。

### 2026-11-30 增量：R02列表页扩展三态

将三态矩阵扩展到`/apps`、`/assets`、`/services`，共9状态通过；修复References在
搜索防抖期间顶层loading为true但collection.loading为false导致空态提前出现的问题。
错误态不叠加空态，加载态不提前声明无数据。全页面状态矩阵、Figma签收与生产环境
仍未完成。证据见
[test-report-r02-list-state-matrix-20261130.md](test-report-r02-list-state-matrix-20261130.md)。

治理资源授权列表随后纳入同一三态矩阵，修复错误/加载时显示“没有匹配记录”的问题；
状态截图强制使用1280×720并记录视口。随后增加配置编辑器和个人通用偏好的错误/
加载二态，再增加聊天会话和应用详情的错误/加载态，当前8路由/20状态全部通过。聊天
错误态不显示输入框或消息，详情加载态不保留Tab或旧概览。随后覆盖构建应用管理的
空/错/加载态，并扩展治理审计、异常和用量，当前12路由/32状态全部通过。全页面状态
矩阵、Figma签收与生产环境仍未完成。

### 2026-11-30 增量：R19等值过滤器授权交集

修复`ROW_FILTER`合并时已有`eq`过滤值不在G1允许集合却改写成允许首项的越权放宽：
现在返回`AUTHORIZATION_DENIED/empty_filter_intersection`且payload不变；范围内
`eq`保持原operator/value。新增2项回归，obligations与C2/G1 TCP专项20项通过；
与最新main等价树的全量733项通过。`ROW_LIMIT/TIME_WINDOW`因结构/语义未冻结
继续明确拒绝，不自行扩展。证据见
[test-report-r19-eq-obligation-intersection-20261130.md](test-report-r19-eq-obligation-intersection-20261130.md)。

### 2026-12-01 增量：R02设置占位页状态矩阵

管理员只读设置分区（模型目录、MCP、技能、网页搜索、凭据、对象存储、向量存储、任务队列、
系统设置、API密钥）接入同一`settingsSectionFailureStates`门禁，各覆盖拒绝/错误/加载三态，
共39项通过，占位页不存在保存按钮。完整冒烟在未改动基线上已有既有失败（资产选择器过滤与
治理授权撤销等待），本轮以同一helper独立运行器验证。全页面状态矩阵、Figma签收与读屏仍开放，
R02保持开发中。证据见
[test-report-r02-settings-placeholder-states-20261201.md](test-report-r02-settings-placeholder-states-20261201.md)。

### 2026-12-01 增量：R15正式容器装配、完整/cognitive路由与真实cmd/server联调门禁

完成R15上游Go主宿主正式容器与路由装配：新增`backend/platform/internal/platform/api/formal_host_wiring.go`，
提供基于上游已验证请求上下文的`HostBrowserIdentityResolver`（严格要求`PrincipalWebUser`与非零`TenantID`，
按`SystemAdmin/Owner/Admin→admin`、`Contributor→engineer`、`Viewer/默认→user`失败关闭映射）、
严格校验生产环境变量的`FormalPlatformConfigFromEnv`（禁用演示身份、`COGNARA_SIGNING_KEY`长度≥16字节、
合法`http(s)`认知服务地址及存储配置）、以及接入`dig.Container`与`interfaces.ResourceCleaner`的
`RegisterFormalPlatformFromEnv`（含可选独立`/internal/v1/*`服务回调监听与outbox worker优雅关闭）。
在`adapters/host/session.go`补齐`IsCognitiveSessionID`与`RequireNativeSessionParam`，并通过受控补丁
`patches/weknora/cbdcebab-r15-z-formal-platform-wiring.patch`及`scripts/import-source.py`后置条件，
将`cmd/server/main.go`接入`RegisterFormalPlatformFromEnv`、将`routes_chat.go`扩展为全量
`/api/v1/cognitive/*path`（GET/POST/PUT/DELETE），并为全部原生Session/消息变更路由补齐
`session_<24hex>`隔离守卫。新增`make check-host-formal-live`，在真实编译的`cmd/server`二进制上验证
默认fail-closed模式、无效生产配置启动即拒、`COGNARA_FORMAL_ENABLED=true`全链路（`/cognitive/me`、
`/cognitive/runtime-status`、`/cognitive/apps`、`/cognitive/governance/audit`、跨租户隔离、
原生路由防泄漏、独立`/internal/v1/outbox-metrics`服务鉴权与SQLite重启持久化）；`make check-host-compile`、
`make check-host-session`、`make check-host-session-live-fg`与`internal/router` RBAC自检全部通过。
真实外部A/B/C、MySQL、TLS多实例与联合UAT仍待R22，R15继续受控推进。证据见
[test-report-r15-formal-host-container-wiring-20261201.md](test-report-r15-formal-host-container-wiring-20261201.md)。

### 2026-12-01 增量：R19双进程故障矩阵与跨进程契约修复

新增真双进程故障矩阵套件（`backend/platform/internal/platform/api/r19_dual_process_fault_matrix_test.go`）及 `Makefile` 目标 `check-r19-dual-process`，以真实 Go F/G HTTP 服务、真实 Python `uvicorn` 子进程（`app.fg_api:app` / `app.api:app`）、真实 `create-database.sql` SQLite `upstream.db` 与真实本机 TCP HTTP G1/C2 故障服务覆盖 8 组 29 项场景（多订单 SQL 隔离、幂等冲突与跨调用方隔离、退役/未注册版本 fail-closed、撤权零副作用、C2 HTTP 504/502/429/302/畸形 JSON/空行、G1 `ROW_FILTER` 交集与未冻结 obligations/故障 fail-closed、聊天故障代理不编数字）。联调期间同步暴露并修复 4 处真实跨进程缺陷：`d2.dispatch` 透传 `principal_context`、`d2.dispatch` 将 U-06 结构化 `columns` 归一化为字符串数组、`scenario.UP_PROPERTY_COLUMN["PurchaseOrder"]` 列名映射修正（解决真 `upstream.db` 下 `/healthz` 假降级 503）及 `task_result.schema.json` 补齐 `EXECUTION_TIMEOUT`。`make check-r19-dual-process`（-race）、`TestFGDE`（-race）、`ontoexec` TCP/矩阵/健康回归 34 项及 `make check-de` 全通过。外部真实 C2/G1 提供方与未冻结 `ROW_LIMIT`/`TIME_WINDOW` 仍待，R19 保持开发中。证据见 [test-report-r19-dual-process-fault-matrix-20261201.md](test-report-r19-dual-process-fault-matrix-20261201.md)。
