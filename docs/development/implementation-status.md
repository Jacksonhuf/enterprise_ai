# 当前实现状态（2026-11-17，PR47代码基线）

当前权威摘要见[进度评估](progress-snapshot-2026-11-17.md)，执行队列见[任务计划](remaining-work-and-delivery-plan.md)。以下早期轮次是历史记录，不能直接用作当前部署说明。

- 生产目标MySQL；当前运行时schema1/2，审计已拆表，应用等域仍为过渡聚合存储。
- R01专项已验收；R04关系模型/迁移设计完成；R03特定UI路径已修复，整项未关闭。
- R05已完成隔离复制、原文持久化/重组、源行锁、v2恢复桥接和根单权威交接演练；尚无正式schema3运行时或公共apply。
- 应用构建/受控对话/授权治理核心闭环可验证；A–E业务仍主要用Mock/合成数据，身份和模型协议夹具不代表真实提供方联调。
- 待完成：正式关系表读写/无损恢复、SSO与真实提供方、outbox/中断恢复、全页面验收及生产UAT/负载/运维。
- 最新代码证据：[PR47完整CI](https://github.com/Jacksonhuf/enterprise_ai/actions/runs/44034157687)通过；本地Go竞态通过，真实数据库及Chromium结论来自CI。没有生产验收结论。

## 历史实施记录（按轮次阅读）

> **当前生产目标（2026-11-16）**：F/G关系数据库改为MySQL。以下各轮PostgreSQL实现与测试是历史验证事实，已开始MySQL过渡适配，正式表改造尚未完成。后续生产数据层按[数据库选型决议](../architecture/fg-database-decision.md)推进，不继续以PostgreSQL为生产目标。

# 本轮实现与验收边界

## 已实现并自动验证

应用草稿独立保存；乐观锁；发布前解析资产当前版本、校验引用；发布检查绑定用户/草稿/有效期；发布快照不可变；同会话下一轮读取最新发布；进行中的轮次固定快照。

用户与应用身份分别授权；A–E通过真实HTTP回调Go校验签名委托、动作和华东验证范围。默认拒绝未授权的资源使用；不同企业、不同用户会话不可互读；服务授权撤销后下一轮被拒绝；输出前再次检查服务授权；前端身份注入字段不被接受。

实际调用链：Vue → Go /agent-chat → A–E Mock /service-executions → Go身份/授权回调 → 固定精度计算 → Go审计/用量事件回调 → 持久化消息 → SSE返回。证据读取再次检查会话归属与授权。Go存储为原子写JSON文件，失败更新不提交。

## 尚未完成

- 原生产 Session 服务整合；Agent引擎、受控服务工具和模型选择已在第二轮接入。
- 企业SSO、生产JWT/密钥轮换、生产身份提供方、PostgreSQL迁移和多节点事务；已增加本地SQLite适配。
- MCP/搜索/存储/队列等真实连接。模型注册、环境变量凭据和连接测试已接入，尚缺商业提供方凭据实测。
- A–E真实联调、其他正式指标/规则执行（验证缺口指标已实现）、真实取消、跨进程幂等/恢复保证、可靠事件发件箱。
- 全量页面清单中全部业务编辑器与深度配置的落地；本轮是核心应用/治理闭环。
- 原上游主服务完整编译、全量上游测试与生产部署。

Mock只支持SO1002、正式服务replenishment-gap v1.1及显式列出的资产。执行结果状态可成功或明确失败；未支持能力不会用虚构结果兜底。执行幂等仅存于Mock进程，重启后恢复返回UNKNOWN且safe_to_resubmit_same_key=false。审计与用量回调为本地验证投递，暂没有可靠发件箱。

SSE为本轮开发入口的消息协议；还不是对全部WeKnora原流事件的完整兼容实现。断流续接只重放已完成缓冲、不重新调用业务服务；服务重启后缓冲失效。停止接收不等于远端取消。

## UI验收

按当前规范应用Cognara Logo、蓝色主题、14px正文/20px标题、260px侧栏、左下账户及权限入口；真实UI不展示架构模块编号。未接入能力有明确状态提示。

当前Figma额度与浏览器预览网络限制阻碍逐屏视觉比对，**尚未完成像素级和全部交互视觉验收**。前端构建和TypeScript检查通过不等于设计验收完成。后续应逐页对照当前Figma完成验收后再宣布UI完成。

## 第二轮更新：原引擎接线与数据库持久化

以下内容取代上文对应的“尚未完成”项：

- 已实际调用固定版本 WeKnora ReAct AgentEngine、ToolRegistry 和原 Chat Completions 协议客户端。
- 已提供服务端非敏感模型注册文件、环境变量凭据引用、模型目录、管理员连接测试、应用模型选择与发布检查。模型错误不返回提供方原始响应或凭据。
- 模型只能通过当前发布引用的受控服务工具调用业务服务；版本、用户、租户、轮次、消息和幂等标识由服务端绑定。工具输入额外身份字段、未引用服务或撤销授权均拒绝。
- 已新增可选 SQLite WAL/事务存储，默认保留 JSON，未自动迁移用户数据。
- 源码导入增加原引擎编译所需的 docs 和 website-docs 嵌入目录。

仍未完成：原生产 Session/数据库服务整合、PostgreSQL、SSO、真实商业模型凭据下的提供方实测、A–E真实联调、其他专业能力适配和全量页面/视觉验收。模型协议测试以本地HTTP提供方夹具完成，不能称为商业模型实测。

## 新增接口（兼容扩展，原v0.3接口参数不变）

| 方法 | 路径 | 权限 | 参数/返回 |
|---|---|---|---|
| GET | /api/v1/cognitive/models | 构建角色 | items: id、name、credential_configured、status；不含密钥 |
| POST | /api/v1/cognitive/models/{id}/test | 管理员 | 路径id；成功status=VERIFIED；失败503；未知/缺凭据同样失败，不伪报连接成功 |
| GET | /api/v1/cognitive/runtime-status | 已登录 | mode、agent_engine、models_configured、`catalog_source=ABC_A4`、`cognitive_url`；observability 同步目录与 outbox 提示。只表示配置存在，不表示模型已被调用 |
| GET | /api/v1/cognitive/selectors/assets | 已登录；治理视图限管理员 | 可见范围由 A4 判定，检索分页见 `fg-abc-de-ops.md` |
| GET | /api/v1/cognitive/selectors/assets/{asset_id}/context | 已登录，由 A4 判定 | 可选 `level`；只读取 A4，不存在 D/E 资产上下文回退 |

模型状态 VERIFIED 仅为本次进程内最近一次连通性测试结果，重启后回到 NOT_TESTED；不承诺实时可用。模型主配置由部署者维护，浏览器只选择与测试，不直接修改服务地址或提交秘密。

## 第三轮更新：资产工具及正式指标

四个受控工具现已按发布配置注册到原ReAct引擎。新增资产发现、专业上下文读取与正式缺口指标执行；只支持显式引用和授权的资源。指标执行要求读取上下文与执行两项独立权限，校验READY、上下文级别、版本、有效期与身份/应用/发布/轮次绑定。只读上下文不能用于执行，凭据不会提供给模型。

上下文、指标与服务使用的资源均在输出前重新鉴权，并在消息持久化事务内复核。正式指标证据根据已保存消息中的来源关联检查指标权限，已覆盖撤销上下文权限后拒绝读取证据；不依赖场景服务授权。

内部HTTP客户端增加可选`X-Invocation-Purpose`路由提示，用于区分资产发现/上下文的配置与运行用途。此提示不构成身份依据：Go仍验证已签名委托中的用途；执行、恢复、证据和取消等固定用途端点不接受该提示改变用途。

执行恢复使用已有v0.3 `DIRECT_EXECUTION`枚举。服务和指标请求统一按收到的JSON进行键排序规范化摘要，保留可选字段是否省略，避免服务端补默认值导致客户端无法恢复。Mock只提供进程内幂等，恢复仍不声称可安全重提。

第三轮完成后，仍需完成原生产Session整合、SSO、PostgreSQL、多节点能力、真实模型凭据与A–E实测、其他专业指标/规则适配及完整视觉验收。上文“直接指标未实现/其余受控工具未接入”只描述此前版本，现以本节为准。

## 第四轮更新：历史与运维可靠性

- 已完成消息的流重放从持久化记录重建，移除进程内流缓存依赖。正在执行或未完成的消息不能冒充完成结果重放。
- 新消息记录resource_uses与authorization_profile=1。历史读取、会话详情、重放及模型历史使用当前授权判断；撤权时返回脱敏占位，清除业务结果与证据入口。旧记录按执行来源及原发布保守判断，未知权限配置版本拒绝直接显示。
- 异常管理基于真实5xx记录，提供OPEN→ACKNOWLEDGED→RESOLVED及RESOLVED→OPEN状态迁移；预期版本不匹配返回409。已完成请求追踪编号与异常、HTTP失败审计的关联。
- 错误接口保持既有错误信封，只返回经过平台控制的信息，不透传提供方原始正文。内部可信服务的合法请求编号可沿用；浏览器不能指定服务端追踪编号。
- 授权新增/撤销、发布及异常处理状态与对应审计同事务提交。审计事件与用量的持久化去重已验证跨数据库重开补投，不重复入账。
- 内部审计/用量事件严格校验必填字段、未知属性、时间、长度、单位和规范uint64企业ID。新审计记录保留企业、资源、请求、应用及执行关联；审计和用量视图按企业隔离。

### 兼容接口补充

新增`POST /api/v1/cognitive/governance/exceptions/{id}/status`，仅管理员可访问本企业记录。请求为`{expected_revision: string, status: "ACKNOWLEDGED"|"RESOLVED"|"OPEN"}`，返回更新后的异常对象；非法状态400、版本冲突或非法迁移409、不可访问记录404。

消息响应新增可选字段：`resource_uses: [{type,id,action}]`、`authorization_profile: number`、`content_redacted: boolean`。原会话及重放路由与参数保持不变。脱敏消息不包含result、execution_id或资源消费列表；业务资源关联由服务端填写。

未承诺：进行中执行的跨进程恢复、A–E证据持久化及发送方发件箱、生产SSO/PostgreSQL/多节点、全量页面视觉验收。当前完成的是F/G接收与展示侧的可靠性验证。

## 第五轮更新：PostgreSQL 与运行验收

已通过现有pgx驱动增加PostgreSQL JSONB聚合存储，串行化启动迁移，行锁保护跨连接状态更新，显式拒绝未知版本并保留原记录。数据库读写设有超时；请求取消传递到数据库事务。既有JSON/SQLite接口保持，现有数据不会自动迁移或重置。

新增`GET /ready`，持久化可读且版本可识别时返回`{status:"UP", persistence:"UP", mode:"validation"}`，失败503并返回DOWN；`/health`继续为进程存活，不承诺所有外部依赖可用。主程序新增`--storage postgres`及`--postgres-dsn-env`，连接串来自环境变量，不放入命令行参数。

39项Go测试已在真实PostgreSQL下全部执行，包含两个API宿主共享权限、事务回滚/取消、启动竞争和恢复。编译主程序的JSON/SQLite/PostgreSQL启动、业务调用、正常退出、重启与重放均通过；CI加入独立数据库服务，缺少真实数据库配置时强制失败。

上文“PostgreSQL尚未接入”描述旧轮次，现已有事务验证适配。仍待实现归一化生产表、数据库级租户隔离、正式迁移、共享身份/签名与分布式运行，以及其他已列出的真实服务和视觉验收。

## 第六轮更新：应用目录与发布复核

应用目录、发布历史已从仅第一页改为既有游标接口的可追加分页，支持失败重试。应用搜索使用后端query，旧搜索返回不能覆盖新查询结果。业务用户搜索仅依据当前发布元数据，构建角色仍搜索草稿。发布历史同时间增加稳定排序。

详情页展示实际草稿/发布模型，并提供发布快照与草稿/当前发布之间的只读差异复核。使用现有TDesign与布局，未新增发布回滚写接口。新增5项前端测试、2项后端测试；详细检查见test-report-v0.6.md。全量页面、生产身份、真实服务和视觉验收仍未完成，不能据本轮变化宣称平台已整体完成。

## 第七轮更新：消息历史分页与目录授权

从main独立分支补齐消息ID游标、较早历史加载、刷新和权限错误处理。聊天页元数据请求可省略全文历史。消息游标保留同时间戳的全部消息，旧时间游标按实际时间比较；会话目录新增应用使用权复核。详细参数及边界见test-report-v0.7.md。

第七轮最初从main独立开发；现已整合PR #2的目录/发布复核改动，保留两轮实现。仍未完成全量UI验收、真实A–E与模型联调、生产身份与存储演进。

## 第八轮更新：授权完整性

创建授权在同一事务内校验企业归属、复用相同有效授权并提交变更审计；重复撤销不重复记录状态变更。重新授权仍保留撤销历史并生成新记录。授权表单加载全部应用目录页，失败时显式重试且不使用残缺选项。现存重复授权不自动清理，完整验证和兼容语义见test-report-v0.8.md。

## 第九轮更新：能力目录与版本选择

已补齐服务发现分页参数转发与Mock分页、能力目录服务端搜索/重试/版本展示，以及编辑器的完整分页选项和单服务单版本选择。目录未返回的现有引用保留并交由发布检查，不自动清空。单个标签删除只移除对应引用。草稿保存和发布检查拒绝重复服务ID，避免运行歧义。测试范围见test-report-v0.9.md；实际服务验证版本仍为v1.1，其他专业能力和生产化/视觉验收未因此完成。

## 第十轮更新：治理台检索与分页

审计、异常、用量和资源授权补齐服务端关联检索、按列表适用的状态/结果/单位及时间筛选、稳定记录ID分页和客户端继续加载。游标绑定企业/列表/筛选并重新鉴权；新增记录不挤乱旧审计页，定位项失效时要求刷新。仍是聚合存储上的内存筛选，不声称生产检索或统计平台完成。接口参数与测试边界见test-report-v0.10.md。

## 第十一轮更新：配置一致性

配置增加企业/用户/分区隔离、持久化版本和可选并发条件；产品表单始终使用版本保护，冲突保留输入。保存与审计同事务，显示名称刷新到账户且不改变授权身份。旧公共键仅原企业可回读，旧个人键按验证账户企业归属回读，新写入使用隔离键；不删除旧记录。详细字段、迁移边界与测试见test-report-v0.11.md。语言/密度的全局应用和公告分发未因此完成。

## 第十二轮更新：应用编辑与发布确认

应用编辑器增加快照保存、冲突保留/重载、模型目录独立降级、检查过期与配置变更拦截、旧页面晚响应隔离。发布结果未确认时不自动重提；发布后的新本地编辑保留。草稿保存审计与数据同事务提交，保持当前已发布快照不变。原API字段不变，验证和边界见test-report-v0.12.md；没有宣称自动合并或生产联调完成。

### 2026-11-16：第十三轮对话历史管理

PR #8已合并main（73ee9ac）。继续完成会话标题搜索、活动排序、快照分页与带版本重命名；服务端授权/标题/审计原子更新，保护自定义标题，前端冲突输入及晚响应隔离。接口增量见fg-ae-contracts.md，测试范围见test-report-v0.13.md。生产联调与逐屏视觉验收仍待完成。

### 2026-11-16：第十四轮页面加载

PR #9已合并main（d6e1d69）。页面组件按需加载，应用搜索解耦上游组织/认证依赖，复用独立搜索组件，修正聊天Textarea键盘事件参数。入口JS约246KB、总JS约724KB；增加构建预算与Chromium主要路由冒烟。验证边界见test-report-v0.14.md；完整视觉及生产联调仍待完成。

### 2026-11-16：第十五轮账户请求隔离

PR #10已合并main（9dcae13）。登录初始化使用代次/凭据绑定并原子发布身份与模型状态，退出失效在途响应，旧登录失败不影响新账户；同账号重新登录也隔离旧资料刷新。增加交错请求测试及真实UI退出/重新登录回归。详见test-report-v0.15.md；生产身份与SSO仍待接入。


### 第十六轮：MySQL过渡验证适配

PR #11、#12已合并。增加MySQL连接、InnoDB聚合事务、启动配置和真实MySQL 8.4 CI；覆盖并发重命名/审计、撤权、多连接重开、取消回滚、未知版本拒绝及编译程序重启回放。现有API不变，单行JSON状态仍为过渡实现，不宣称生产数据层完成。详见test-report-v0.16.md。

### 第十七轮：MySQL初始化兼容检查

PR #13已合并main（acc1be8）。初始化先验证实际表的InnoDB、字段与主键和异常行，不兼容时拒绝接管且不自动迁移。新增并发启动、旧表保护与失败回滚测试；详见test-report-v0.17.md。仍未完成正式生产表和数据迁移工具。

### 第十八轮：迁移前只读快照

PR #14已合并main（632d39c）。增加已有MySQL过渡状态的只读导出命令、一致性读取、SHA摘要、记录计数及0600排他文件发布；保留未知JSON字段，不播种、不覆盖现有目标。新增真实数据库及编译命令验收。详见test-report-v0.18.md；未实现生产表或自动导入/迁移。

### 第十九轮：空目标快照导入

PR #15已合并main（8d73cdd）。增加显式版本与摘要校验的MySQL过渡快照导入，源验证通过后仅向空目标表插入，主键事务仲裁并发导入，拒绝已存在数据及默认种子。新增真实导出/导入/重开/再导出与编译命令验证。详见test-report-v0.19.md；不是正式关系表、在线迁移或外部证据恢复。

### 第二十轮：审计关系表

PR #16已合并main（94ee4d7）。审计新增租户/事件唯一键与顺序索引，显式v1→v2迁移和状态版本原子切换；v2业务更新与审计追加同事务，审计不可改删。现有API不变，仍保留聚合锁及内存查询；v2不受现有v1快照工具支持，需要独立数据库备份。详见test-report-v0.20.md。其他生产关系表尚未完成。

### 第二十一轮：审计按租户顺序查询

PR #17已合并main（e05a168）。MySQL v2审计列表开始使用租户/顺序索引范围分批读取，保留现有游标与筛选语义；其他存储保持原路径。readiness避免全量审计读取。Go内关键词/时间筛选、全局状态锁及其他业务的全量审计重组仍待演进。详见test-report-v0.21.md。

### 第二十二轮：业务审计增量追加

PR #18已合并main（1819aef）。普通API读写使用Operational接口，MySQL v2不再重组历史审计，修改回调仅追加本次新事件，并与业务状态同事务提交。保留完整读取/修改接口用于核对及兼容。新增310条历史和双连接24次并发更新/审计测试。全局状态锁及其他域聚合JSON尚未拆分，详见test-report-v0.22.md。

### 第二十三轮：v2逻辑快照与空库恢复

PR #19已合并main（20da7c1）。新工具支持v2业务状态/审计的一致性快照与空库原子恢复，保留未知JSON字段，拒绝已有状态或孤立审计；v1兼容保留。新增真实并发一致性和编译恢复命令测试，详见test-report-v0.23.md。新工具不再受前文“仅支持v1”限制，旧工具仍拒绝v2；生产完整备份和其他存储恢复仍需独立处理。

### 第二十四轮：恢复后运行验证

PR #20已合并main（2ed7575）。增加源宿主HTTP执行业务、编译命令导出/恢复、独立目标宿主历史/回放/新Turn/用量/撤权的真实MySQL v2演练，使用随机测试库和回环端口，详见test-report-v0.24.md。该项是Mock验证环境恢复验收，不等同生产灾备或真实A–E联调。

### 第二十五轮：审计SQL粗筛

PR #21已合并main（793f4b3）。MySQL v2新增结果精确SQL条件和保守时间粗筛，Go保留完整精度与历史时间复核；无schema变更。逐页对比v1/v2的纳秒/时区/历史边界及结果大小写/空格语义，详见test-report-v0.25.md。尚无生产性能基准，新关系表与全局锁改造仍待推进。

### 第二十六轮：个人界面密度生效

PR #22已合并main（ff87b4c）。个人密度在登录时读取服务端、保存后刷新并应用于导航、卡片、表格与表单，退出恢复标准布局。旧账户及过期请求不能覆盖当前偏好；失败保留当前布局并可重试，首次失败不阻断登录。新增6项前端并发/失败回归及真实浏览器保存、刷新、切换用户验证，详见test-report-v0.26.md。语言/时区仍仅保存，未宣称国际化和全部视觉验收完成。

### 第二十七轮：个人时区展示

PR #23已合并main（65dbbbd）。应用更新时间、发布记录、发布检查有效期、聊天消息和治理采样/审计/用量时间按个人时区显示，并附实际偏移量；未设置或浏览器不支持时使用浏览器时区。原始时间戳、筛选参数与游标不变，日期筛选器明确标注浏览器时区。新增时区/DST/无效输入测试及浏览器保存刷新验证，详见test-report-v0.27.md。语言仍仅保存，其他页面和生产化边界不变。

### 第二十八轮：MySQL审计迁移只读预检查

PR #24已合并main（fad8003）。新增cognara-migrate-audit --check，使用只读一致性事务检查源版本、审计结构/身份/时间/重复项和目标冲突，输出READY或ALREADY_APPLIED。v2按行验证连续序号和payload身份，不加载整份审计。v1预检查和实际迁移复用源校验，拒绝可能在切换后造成歧义的顶层Audit大小写别名。正式迁移仍使用--apply并在事务中重新校验；不代替备份或后续业务表改造。详见test-report-v0.28.md。

### 第二十九轮：MySQL恢复后扩展字段保留

PR #25已合并main（a08aa98）。修复快照恢复后业务更新丢弃未知顶层JSON字段的问题：从本次事务实际锁定行中保留不属于State的顶层扩展，已知字段使用业务回调生成的新值并移除旧大小写别名，避免删除项复活或别名遮蔽。覆盖v1/v2、普通/Operational写入、回滚、双Store并发及再次导出，详见test-report-v0.29.md。此项仅保证未知顶层字段（包含其内部值），不包含已知业务对象中的未知嵌套属性，未替代后续关系表与全局锁改造。

### 第三十轮：MySQL审计结构语义检查

PR #26已合并main（9f06587）。审计结构校验补齐完整索引长度、BTREE/可见性/表达式属性和文本列utf8mb4要求；新表显式指定utf8mb4，避免继承latin1或utf8mb3默认字符集。既有不兼容表拒绝接管，不自动ALTER。新增异常结构各入口拒绝与非UTF8默认库的中文/四字节字符迁移恢复验证，详见test-report-v0.30.md。未改变HTTP契约或schema_version，其他业务关系表与全局锁改造仍待完成。

### 第三十一轮：MySQL配置定向保存

PR #27已合并main（612e923）。MySQL v2的个人/公共配置保存开始使用定向SQL仓储：只投影选中配置与版本，通过JSON_SET更新对应路径，审计同事务追加，不在Go中读取/序列化整份应用与会话，也不获取Store.mu。数据库状态行仍FOR UPDATE串行写入，不宣称移除全局数据库锁或完成关系表拆分。v1、其他存储与旧顶层大小写别名回退原路径，API和乐观锁语义保持。4xx失败审计使用同样不重写body的专用追加事务；5xx异常记录仍用原路径。详见test-report-v0.31.md。

### 第三十二轮：MySQL配置与资料定向读取

PR #28已合并main（7ee71f6）。MySQL v2的配置GET和/me显示资料使用定向投影、只读RepeatableRead事务，不获取Store.mu或FOR UPDATE，不读取完整应用/会话。读写共用同一投影与旧键/别名校验；返回值与版本来自同一快照。v1、其他存储及旧别名仍回退原路径。定向读取失败明确503，不将空配置或默认资料作为成功返回。新增读锁隔离、兼容和API错误回归，详见test-report-v0.32.md。数据库写行锁与关系表拆分仍待完成。

### 第三十三轮：MySQL失败观测记录定向追加

PR #29已合并main（b19761b）。MySQL v2的5xx失败审计与OPEN异常使用同一事务：审计关系表追加、exceptions数组定向追加，不再解码/重写全部业务域；通用独立审计也使用专用追加。v1、其他适配和相关大小写别名回退保持；取消请求仅记审计不新建异常。新增跨表回滚、并发/null容器、真实HTTP追踪与重开验证，详见test-report-v0.33.md。异常状态更新仍走原聚合路径，其他关系表和数据库行锁拆分未完成。

### 第三十四轮：MySQL异常状态定向更新

PR #30已合并main（54f5eb7）。异常确认/解决/重开在MySQL v2按租户和ID精确投影首个匹配记录，保留旧状态机和expected_revision核对；只改状态/版本/更新时间/处理人，审计同事务。其他记录及未知嵌套值不重写，返回事务内实际JSON。新增精确选择、回滚、HTTP状态机与双宿主CAS回归，详见test-report-v0.34.md。数据库仍扫描现有JSON数组并锁状态行，未完成异常关系表与全局锁拆分。

### 第三十五轮：MySQL异常列表定向分批读取

PR #31已合并main（80d60e7）。MySQL v2异常列表按tenant_id精确筛选，在只读一致性事务中每批最多200候选按数组接收顺序倒序读取；Go继续最终筛选与游标锚点复核，不加载全部应用/会话。旧游标、event_id/grant_id/id优先级、状态/搜索/纳秒时间筛选保持；v1/其他适配和旧别名回退。新增新旧逐页比对、写锁隔离、追加/状态变化与错误回归，详见test-report-v0.35.md。数据库仍扫描JSON数组，未实现异常关系表或索引化分页。

### 第三十六轮：MySQL用量列表按租户分批读取

PR #32已合并main（4ff348a）。异常/用量共用只允许固定数组枚举的查询仓储，MySQL v2用量列表按企业分批投影、保留单位/搜索/精确时间和原游标规则，不加载全部应用/会话。事件接收、Receipt去重和入账代码不变，新增实际回调重复投递回归。详见test-report-v0.36.md。数据库仍扫描JSON数组，未完成独立用量关系表/索引或计费模型。

## 第三十七轮：历史发布恢复为草稿

应用详情支持查看恢复差异、确认后将历史发布配置保存为新草稿版本。复用现有 PUT 草稿接口和 CAS；不改变当前发布及历史快照，需重新检查后发布。冲突、超时或结果不确定时要求重新加载核对；阻止重复提交并忽略离开页面后的迟到响应。

新增前端 5 项恢复状态回归、Go HTTP 发布恢复回归和 Chromium 真实操作流程。测试说明见 [test-report-v0.37.md](test-report-v0.37.md)，当前完成度及缺项见 [progress-snapshot-2026-11-16.md](progress-snapshot-2026-11-16.md)。本轮不表示直接线上回滚或全部页面完成。

## 第三十八轮：服务输入/输出契约审阅

认知服务详情增加契约修订、输入/输出切换、嵌套字段/数组/必填范围与约束、原始定义阅读。复用既有服务发现响应，不新增接口。引用和组合约束不擅自解释，缺失输出字段明确提示，字段数/深度/原始文本均有展示上限。

本地 68 项前端测试、Go 竞态、专用类型检查与构建通过；新增 HTTP 权限/透传/无执行副作用回归及 Chromium 业务操作。完整数据库和浏览器结论见对应 PR。详见 [test-report-v0.38.md](test-report-v0.38.md)；完成度仍按 [当前评估](progress-snapshot-2026-11-16.md) 的不同口径衡量。

## 第三十九轮：发布前变更审阅

发布确认抽屉复用既有配置差异能力，显示当前发布到本次检查草稿的变化、草稿版本及发布基线；首次发布展示全部九类配置项。审阅快照独立于后续编辑；缺失/重复/跨应用发布基线阻止检查，检查期间发布指针变化时丢弃结果，保存/重载/失效/发布结束清理审阅。仍使用既有检查和发布 CAS，不新增 API。

新增 8 项前端回归，并扩展 Chromium 到无差异提示、差异值、确认前线上不变及实际发布/历史快照不变。当前无本地执行环境，测试证据以本轮 PR 最新提交的完整 CI 为准，见 [test-report-v0.39.md](test-report-v0.39.md)；更新评估见 [progress-snapshot-2026-11-17.md](progress-snapshot-2026-11-17.md)。

## 第四十轮：模板预览与复制版本保护

模板来源完整加载且独立于管理页搜索/分页，选择后获取详情并预览。已有POST创建接口兼容增加expected_template_revision，新界面绑定预览版本；服务端在同一事务核对来源租户和草稿版本后复制。无发布、会话及授权继承，旧客户端不传版本仍兼容。

增加8项前端和3项Go HTTP回归，以及Chromium空搜索结果下选模板、预览、携带版本创建和新草稿独立性验证。本轮本地执行环境不可用，最终结果以对应PR的最新CI为准，见[test-report-v0.40.md](test-report-v0.40.md)。完成度评估已更新，仍约65%–70%完整功能、80%核心验证闭环、55%生产准备度；非加权验收率。

## 第四十一轮：授权审阅与发布后访问闭环

新增授权先固定主体/资源/操作/范围供审阅，输入锁定后确认；撤销固定本条授权目标。统一状态控制器阻止重复提交、校验响应、隔离迟到结果，未知结果或权限变化要求重新加载核对。新应用名称进入列表和审阅，既有接口及服务端幂等不变。

新增6项前端及2项Go HTTP回归，Chromium验证副本发布、用户授权前不可见、授权后进入、撤销后受限和原应用不受影响。本地执行环境不可用，证据以对应PR最新CI为准；见[test-report-v0.41.md](test-report-v0.41.md)及更新后的完成度评估。

## 第四十二轮：异常状态处理与请求审计追溯

异常确认/解决/重开捕获记录、版本和目标，受控确认并保护重复提交、晚响应和未知结果；成功响应核对请求关联，失败需重新加载。异常可跳转同请求审计，路由只接受标量且符合格式的请求标识，后端权限和通用查询不变，不重试业务执行。

新增7项前端及2项Go HTTP回归，Chromium通过真实未配置模型503生成异常、详情审计跳转及完整状态机。本地环境不可用，结论以对应PR最新完整CI为准；见[test-report-v0.42.md](test-report-v0.42.md)及完成度评估。该失败场景不是商业提供方实测。

## 第43轮：按任务计划推进

已建立22项剩余任务与六阶段验收计划，见[任务入口](remaining-work-and-delivery-plan.md)。本轮R01将管理页公共配置与同企业保存公告对齐，新增真实表单/刷新和租户、重启、冲突、权限回归；未实现全用户公告投放。PR39已合并main。本轮证据见[test-report-v0.43.md](test-report-v0.43.md)和PR最新CI，下一轮R04/R05进入MySQL关系模型及应用发布表，真实身份和A–E按外部依赖分别验收。

## 第44轮：MySQL关系模型与应用迁移预检

PR40已核对同head完整CI及评审并合并main。本轮完成R04设计，新增应用/草稿/发布/检查只读迁移规划器及CLI，CI强制运行真实MySQL和编译后二进制回归。预检不初始化/seed/写入，不支持apply，不启用schema3。R05保持开发中：目标表DDL、复制对账、reader/writer和导入导出切换仍未实现。详情见[设计](../architecture/fg-mysql-relational-design.md)、[任务台账](remaining-work-and-delivery-plan.md)及[test-report-v0.44.md](test-report-v0.44.md)。

## 第45轮：应用关系表结构与原始记录对账

PR41已合并。本轮R05补齐四表DDL、严格结构校验和原始记录拆装/重组对账，公共只读预检新增round_trip_verified。DDL仅隔离测试调用，未提供公共apply、未复制源数据、未启用schema3。下一步SQL事务复制与数据库重载对账，再接运行时/快照切换。证据见[test-report-v0.45.md](test-report-v0.45.md)与PR最终head CI。

## 第46轮：应用四表SQL复制演练

新增仅内部调用的空目标事务演练，四表插入与逐字段数据库重读核对后始终回滚。覆盖成功重复执行、晚期故障回滚与非空目标保护。没有公共apply或schema3切换，R05保持开发中。测试证据见test-report-v0.46.md及对应PR最新head CI。

## 第47轮：原文持久化与数据库无损重组

PR43已合并。本轮R05为四表加入LONGBLOB原文与根封套/形态表，独立重载后验证全部投影并严格重组；新增隔离提交→关闭连接池→重开、八种数据形态、损坏拒绝与精度篡改回滚回归。公共命令及schema_version不变；后续需确定运行时根存储的单一权威并完成正式迁移/读写/导入导出。范围及验证证据见test-report-v0.47.md及对应PR最新CI，R05仍开发中。

## 第48轮：实际源迁移屏障

PR44已合并。内部回滚演练改为可从实际数据库取得源，在State行锁下重新核对schema2、审计与当前body，再复制并重组。覆盖独立连接写锁阻挡/释放、最新源和故障回滚；不切换schema3、不公开apply。见test-report-v0.48.md及关联PR最终CI。

## 第49轮：关系布局恢复检查点

PR45已合并。内部关系原文重载接既有v2快照/审计封装，并验证导入独立空库及再次导出。v2恢复目标数值归一化限制见test-report-v0.49.md；不代表schema3正式快照恢复完成。公共接口/运行时和schema版本不变，R05仍开发中。

## 第50轮：根聚合单权威交接

PR46已合并。剩余根聚合域选择State.body，封套根空哨兵；内部事务演练移除apps/checks并从唯一根与关系原文重组，拒绝双权威。根更新可见和中途失败回滚见test-report-v0.50.md及PR CI。没有公开apply/版本切换，R05仍开发中。

## 第51轮：schema3一致性读取准备

PR48已合并。内部schema3专用读取器在单快照内重组State根+关系域并按需取审计，返回typed及原文；验证隔离提交/重开和并发快照稳定。普通启动与旧writer仍明确拒绝schema3。测试证据见test-report-v0.51.md和PR；旧查询适配、writer、快照及apply尚未完成。

## 第52轮：旧定向读取接schema3

PR49已合并。设置只读、异常/用量和审计查询在schema3下先验证关系状态，再复用既有投影/分页；歧义别名拒绝。设置写入和普通启动仍不支持3，未开放运行时。专项及读取成本限制见test-report-v0.52.md与关联PR。

## 第53轮：通用schema3读取与启动门禁

PR50已合并。通用只读State/operational读取接入schema3重组；locking旧writer保持拒绝。启动使用同一一致性事务限制版本1/2。补健康检查损坏失败、旧快照拒绝无文件、审计/异常写入拒绝回归。见test-report-v0.53.md及PR；正式writer/无损恢复/apply尚未完成。

## 第54轮：schema3草稿事务写入

PR51已合并。R05-B新增内部草稿CAS writer，租户绑定、原文扩展合并、草稿/应用头/审计同事务提交，发布不变；双连接竞争及审计失败回滚见test-report-v0.54.md和PR。未接HTTP/启动，其他写入/无损快照/apply仍待完成。

## 第55轮：schema3创建及模板复制事务

PR52已合并。内部创建writer支持空白及模板复制，租户/预览版本核对、原文扩展保留，头/草稿/审计原子提交；不继承权限/会话/发布。真实回滚/重开及边界见test-report-v0.55.md和PR。未接HTTP/启动；检查、发布和其他writer待完成。

## 第56轮：schema3发布检查与发布事务

PR53已合并。内部检查writer绑定租户、操作人、锁定草稿revision与有效期，不写审计（同旧路径）；发布writer校验检查归属/revision/有效期与当前发布CAS，以草稿原文追加不可变快照并更新指针，同事务消费检查及写审计。并发、过期、旧草稿、故障回滚与重开见test-report-v0.56.md和PR。未接HTTP/启动；其余writer、无损快照与apply待完成。

## 第57轮：schema3根域通用writer

PR54已合并。内部根域writer持State屏障重建完整State，仅写回根域（不含apps/checks），应用/检查改动拒绝并要求专用writer；审计业务模式按序追加、完整模式不可改写；未知根字段保留。并发、拒绝路径、故障回滚与重开见test-report-v0.57.md和PR。未接HTTP/启动；按域切换适配层、无损快照与apply待完成。

## 第58轮：根域业务入口schema3适配

PR55已合并。通用Store更新在schema3下同事务走根域writer；设置、异常状态、审计/失败异常追加三条定向writer开放schema3并加关系完整性校验；根写回按原文合并保留精度与未知字段。应用/检查改动仍需专用writer。并发、回滚、损坏拒绝与变异验证见test-report-v0.58.md和PR。启动仍关闭schema3；应用入口切换、无损快照与apply待完成。

## 第59轮：应用HTTP入口schema3适配

PR56已合并。四条认知应用写入口在schema3下走Store Try*与专用writer；schema2仍走UpdateOperational。通用Store应用域守卫保留。见test-report-v0.59.md和PR。R05-B写入适配完成；C/D待开发；启动仍关闭schema3。

## 第60轮：schema3无损快照

PR57已合并。公共导出/导入支持schema3关系布局原文封装；导入同事务写根、关系表与审计并重组校验。见test-report-v0.60.md和PR。显式apply与启动开放仍待D阶段；OpenMySQL继续拒绝schema3。

## 第61轮：schema3 显式 apply

PR59已合并。`ApplyMySQLApplications` 与 `cognara-migrate-applications --apply`；校验通过后单事务 root handoff 并切换 schema3；`OpenMySQL` 接受经 apply/import/演练验证的 schema3。见 test-report-v0.61.md 与 PR。

## 第62轮：R05 重启与多实例等价

PR60已合并。apply 后 OpenMySQL 重启、双连接草稿 CAS、编译态 GET 等价与 schema3 双主机会话 CAS。R05 代码闭环；生产 apply 与 R20 多实例另计。见 test-report-v0.62.md。

## 第63轮：R06 授权 plan 与 DDL

PR61已合并。`cognara-migrate-grants --check`、`cognara_fg_grants` DDL、grant 布局 round-trip 与彩排复制。无 apply/运行时。见 test-report-v0.63.md。

## 第64轮：R06 授权 apply 与 schema4 读

`ApplyMySQLGrants`、`cognara-migrate-grants --apply`；`readMySQLApplicationV4` 接入 `OpenMySQL` 与根域更新路径；schema4 下 grants 变更走关系域错误。无 grants writer。见 test-report-v0.64.md。

## 第65轮：R06 schema4 授权 writer

`TryMutateGrantsV4` 接入治理 grant HTTP；创建/撤销与审计同事务。无 schema4 快照。见 test-report-v0.65.md。

## 第66轮：R06 schema4 快照

公共 export/import 支持 schema4（根域 + 应用表 + grants 表 + 审计）。见 test-report-v0.66.md。

## 第67轮：R07 会话 plan 与 DDL

`cognara-migrate-sessions --check`、会话/消息目标表 DDL、session 布局 round-trip 与内部彩排复制。要求 schema4；目标 schema5 仅在计划中登记。无 apply/运行时 writer。见 test-report-v0.67.md。

## 第68轮：R07 session apply 与 schema5 读

`ApplyMySQLSessions`、`cognara-migrate-sessions --apply`；`readMySQLApplicationV5` 接入 `OpenMySQL` 与根域更新路径；schema5 下 sessions 变更走关系域错误。无 session writer/快照。见 test-report-v0.68.md。

## 第69轮：R07 schema5 session writer

`UpdateOperationalContext` 与 `TryMutateSessionsV5` 写入会话/消息关系表；grant writer 兼容 schema5 读路径。无 schema5 快照。见 test-report-v0.69.md。

## 第70轮：R07 schema5 快照

公共 export/import 支持 schema5（根域 + 应用表 + grants + sessions/messages + 审计）。代码侧 R07 主链路闭环；分页/脱敏/R20 另验。见 test-report-v0.70.md。

## 第71轮：R08 settings plan 与 DDL

`cognara-migrate-settings --check`、`cognara_fg_settings` DDL、settings 布局 round-trip 与内部彩排复制。要求 schema5；目标 schema6 仅在计划中登记。无 apply/运行时。见 test-report-v0.71.md。

## 第72轮：R08 settings apply 与 schema6 读

`ApplyMySQLSettings`、`cognara-migrate-settings --apply`；`readMySQLApplicationV6` 与 settings 关系读/写投影。根域禁止再写 settings。无 schema6 快照。见 test-report-v0.72.md。

## 第73轮：R08 schema6 快照

`ExportMySQLSnapshot`/`ImportMySQLSnapshot` schema6；settings 行级保真。见 test-report-v0.73.md。

## 第74轮：R08 exceptions plan 与 DDL

`cognara-migrate-exceptions --check`、`cognara_fg_exceptions` DDL、exceptions 数组拆装与内部彩排复制。要求 schema6；目标 schema7 仅在计划中登记。见 test-report-v0.74.md。

## 第75轮：R08 exceptions apply 与 schema7 读

`ApplyMySQLExceptions`、`cognara-migrate-exceptions --apply`；schema7 关系读/写（状态、列表、观测追加）。无 schema7 快照。见 test-report-v0.75.md。

## 第76轮：R08 schema7 快照

`ExportMySQLSnapshot`/`ImportMySQLSnapshot` schema7；exceptions 行级保真。见 test-report-v0.76.md。

## 第77轮：R08 usage plan 与 DDL

`cognara-migrate-usage --check`、`cognara_fg_usage` DDL、usage 数组拆装与内部彩排复制。要求 schema7；目标 schema8 仅在计划中登记。见 test-report-v0.77.md。

## 第78轮：R08 usage apply 与 schema8 读

`ApplyMySQLUsage`、`cognara-migrate-usage --apply`；schema8 关系读/写（治理列表、用量追加）。无 schema8 快照。见 test-report-v0.78.md。

## 第79轮：R08 schema8 快照

`ExportMySQLSnapshot`/`ImportMySQLSnapshot` schema8；usage 行级保真。R08 三域关系化代码闭环完成。见 test-report-v0.79.md。

## 第80轮：R20 schema8 双连接并发（首轮）

schema8 夹具上双 Store 草稿 CAS、用量追加与异常状态并发专项。见 test-report-v0.80.md。

## 第81轮：R20 双 HTTP + R07 schema8 分页/脱敏

`PrepareSchema8IntegrationDB`；双 httptest 主机会话 CAS；治理 usage 分页；撤权后历史脱敏；schema8 会话根写入与 grant writer v8 修复。见 test-report-v0.81.md。

## 第82轮：R20 grant/settings 双 HTTP

schema8 双主机并发 grant 与 profile settings CAS；schema7–8 settings 关系化读写修复。见 test-report-v0.82.md。

## 第83轮：R20 SSE 重放与就绪探测

schema8 双主机 continue-stream 重放与不重跑业务；未知消息 404；48 路 /ready 轻量探测。见 test-report-v0.83.md。

## 第84轮：R20 只读并发与 schema8 apply 模板

治理 usage 与消息 load 双主机并发读；`mysql-schema8-production-apply-runbook.md` 运维登记模板。见 test-report-v0.84.md。

## 第85轮：R20 取消/快照演练与 R02 索引

agent-chat 取消上下文；runbook 快照 import 彩排；R02 MySQL API 证据表。见 test-report-v0.85.md。

## 第86轮：R20 治理只读并发与 schema8 异常列表

审计/异常双主机并发读；schema8 治理 exceptions 关系化查询修复。见 test-report-v0.86.md。

## 第87轮：R20 grants 并发读、异常/草稿双主机 CAS

治理 grants 只读并发；异常状态与应用草稿 HTTP 层 CAS；R02 证据 v0.87。见 test-report-v0.87.md。

## 第88轮：R20 发布检查/发布 CAS 与 grant 撤权并发

release-checks 陈旧修订拒绝；双主机单 check 发布 CAS；grant 双主机撤权审计不重复。见 test-report-v0.88.md。

## 第89轮：R20 模板复制 CAS 与 grant 授撤交叉

模板陈旧修订双主机 409；当前修订双主机并发复制；grant POST/DELETE 交叉序列化。见 test-report-v0.89.md。

## 第90轮：R20 会话跨主机探测与 EXPLAIN 烟测

peer 主机会话创建、会话列表只读并发、跨主机 agent-chat；治理 EXPLAIN 清单。见 test-report-v0.90.md。

## 第91轮：schema8 会话 writer 与连续创建修复

TryMutateSessionsV5 覆盖 5–8；HTTP createSession 挂接；连续会话创建专项。见 test-report-v0.91.md。

## 第92轮：rename 与 agent-chat 关系化写入

`applySessionMutation` 统一 rename/chat/create；双轮对话关系化验收。见 test-report-v0.92.md。

## 第93轮：continue-stream 并发重放与 SLO 探针基线

32 路双主机 SSE 重放；R20 探针基线文档。见 test-report-v0.93.md。

## 第94轮：治理/消息读阶梯与 R21 SLO 草案

治理 usage、消息 load 32→64 阶梯墙钟；R21 SLO 定标模板。见 test-report-v0.94.md。

## 第95轮：混合只读烟雾与 R21 告警 handoff

单测编排 ready+治理+message load；告警同步与 runbook 首条实填清单。见 test-report-v0.95.md。

## 第96轮：settings/public 并发读与 SSE 断连恢复

governance 公告列表与 settings/public 双主机读；continue-stream 提前关闭后重放。见 test-report-v0.96.md。

## 第97轮：settings/public 写 CAS 与进行中 turn 语义

双主机 public 写 CAS；进行中 continue-stream 409；断连语义说明。见 test-report-v0.97.md。

## 第98轮：settings 写矩阵与 public 写后烟雾

profile/general 双主机 CAS；public 写后混合读。见 test-report-v0.98.md。

## 第99轮：混合烟雾写阶段与 R21 试点签核表

public+profile 写后读编排；SLO 试点填表。见 test-report-v0.99.md。

## 第100轮（v1.00）：runbook 默认烟雾与 R21 签核记录

`TestR20Schema8RunbookDefaultSmoke`；签核记录表。见 test-report-v1.00.md。

## 第101轮（v1.01）：CI 默认烟雾与实填指引

`fg-runbook-default-smoke.yml`；首条实填指引。见 test-report-v1.01.md。

## 第102轮（v1.02）：validation runbook 摘要 artifact

`collect-runbook-smoke-summary.py`；CI 上传摘要 JSON。见 test-report-v1.02.md。

## 第103轮（v1.03）：R18 抽页与 R02 进度快照

浏览器抽页；工程彩排台账。见 test-report-v1.03.md。

## 第104轮（v1.04）：R18 截图 artifact 与彩排 §3 模板

CI `r18-spot-screenshots`；彩排登记模板。见 test-report-v1.04.md。

## 第105轮（v1.05）：R18 像素基线门

`frontend/r18-baselines/`；`verify-r18-capture-baseline.mjs`。见 test-report-v1.05.md。

## 第106轮（v1.06）：R18 抽页扩展与彩排 JSON 校验

10 抽页；`validate-rehearsal-log-record.py`。见 test-report-v1.06.md。

## 第107轮（v1.07）：R18 聊天/编辑与 R21 告警 dry-run

12 抽页；`validate-r21-alerting-dry-run.py`。见 test-report-v1.07.md。

## 第108轮（v1.08）：R18 发布审阅与 staging 告警渲染

13 抽页；`render-r21-alerting-staging-prometheus.py`。见 test-report-v1.08.md。

## 第109轮（v1.09）：R18 详情/会话与 staging 导入验收

15 抽页；`validate-r21-staging-alert-render.py`。见 test-report-v1.09.md。

## 第110轮（v1.10）：R18 发布/用量与 staging 工单模板

17 抽页；`validate-staging-import-ticket.py`。见 test-report-v1.10.md。

## 第111轮（v1.11）：R18 异常/审计 Tab 与 R09 probe

19 抽页；SLO 待签 JSON；`r09-ready-probe-harness.sh`。见 test-report-v1.11.md。

## 第112轮（v1.12）：message load 96w 与治理窄屏 R18

21 抽页；`r09-message-load-tier-harness.sh`。见 test-report-v1.12.md。

## 第113轮（v1.13）：usage 96w 与告警 6 规则

23 抽页；dry-run tier96。见 test-report-v1.13.md。

## 第114轮（v1.14）：指标接线草案与 build/chat 窄屏

25 抽页；metrics wiring draft。见 test-report-v1.14.md。

## 第115轮（v1.15）：ENTERED 形状与 recording rule 样例

27 抽页。见 test-report-v1.15.md。

## 第116轮（v1.16）：tier 摘要 artifact 与 OpenMetrics 样例

29 抽页。见 test-report-v1.16.md。

## 第117轮（v1.17）：tier 入账打包与编辑器窄屏

31 抽页。见 test-report-v1.17.md。

## 第118轮（v1.18）：exporter mock 与 detail/session 窄屏

33 抽页。见 test-report-v1.18.md。

## 第122–123轮（v1.22–v1.23）

OpenMetrics 全量 CI 联动；容差审计与治理窄屏收紧。见 test-report-v1.22.md、test-report-v1.23.md。

## 第124轮（v1.24）：容差第二轮与 R18 对账

38 抽页 manifest 同步；exporter 评审形状。见 test-report-v1.24.md。

## 第125轮（v1.25）：release 门禁与第三轮容差

APPROVED 形状；`mysql-schema8-r20-release-gate-r18-manifest.md`。见 test-report-v1.25.md。

## 第126轮（v1.26）：第四轮容差与 runbook §4 勾选

editor 窄屏（chat 保持）；§4 G1–G4。见 test-report-v1.26.md。

## 第127轮（v1.27）：第五轮容差与 §3↔G4 联动

session/publish 窄屏；`mysql-schema8-runbook-section3-g4-linkage.md`。见 test-report-v1.27.md。

## 第128轮（v1.28）：第六轮容差与 G4 SHA256 附录

app-detail/forbidden 窄屏；exporter 附录 A、台账 SHA256 形状。见 test-report-v1.28.md。

## 第129轮（v1.29）：第七轮容差与 staging CLOSED 形状

build-apps 窄屏；`CLOSED_SHAPE_ONLY`。见 test-report-v1.29.md。

## 第130轮（v1.30）：第八轮容差与 bundle 工单挂接

settings 窄屏（assets 保持）；`staging_import_ticket_ref`。见 test-report-v1.30.md。

## 第131轮（v1.31）：第九轮容差与 bundle↔ledger 工单对账

governance-ops 窄屏；`validate-pilot-ledger-bundle-ticket-sync.py`。见 test-report-v1.31.md。

## 第132轮（v1.32）：容差 rollup 与三证/联席形状

rollup artifact；triple + joint 校验。见 test-report-v1.32.md。

## 第133轮（v1.33）：grants 容差与三联 runbook 门

`governance-grants-narrow`；`validate-runbook-triple-gate-rehearsal.py`。见 test-report-v1.33.md。

## 第134轮（v1.34）：services 锁定与工单交叉表

rollup 分段；`validate-production-gate-ticket-crossref.py`。见 test-report-v1.34.md。

## 第135轮（v1.35）：slug 编目与 headroom artifact

像素门 measured；交叉表入库模板。见 test-report-v1.35.md。

## 第136轮（v1.36）：implicit-default 批量编目与 headroom 门

batch-1 显式 2%；阈值门与 FILLED 交叉表。见 test-report-v1.36.md。

## 第137轮（v1.37）：batch-2 编目与工单入库格式

implicit 清零；SLO 联动；WAREHOUSE 交叉表。见 test-report-v1.37.md。

## 第138轮（v1.38）：收紧候选与 crossref 联席

候选 artifact；headroom env 开关；joint 校验。见 test-report-v1.38.md。

## 第139轮（v1.39）：publish-review 容差与 CONFIRMED 联席

v1.39 tightening；services-narrow defer；enforce workflow。见 test-report-v1.39.md。

## 第140轮（v1.40）：headroom 子集与签字名形状

v1.40 chat-user；forbidden defer；subset gate。见 test-report-v1.40.md。

## 第141轮（v1.41）：CONFIRMED 彩排与子集扩展

build-apps defer；subset + CONFIRMED rehearsal（无容差 diff）。见 test-report-v1.41.md。

## 第142轮（v1.42）：publish-review defer 与 ENTERED 同桌

narrow subset；ENTERED/CONFIRMED joint。见 test-report-v1.42.md。

## 第143轮（v1.43）：R02 全条目 matrix 与 R18 缺口清单

17 设计条目映射 + 38 slug CI；进度 `progress-snapshot-2026-11-19-r02-r18.md`。见 test-report-v1.43.md。

## 第144轮（v1.44）：defer 汇总、共享壳豁免、Figma 字段清单

四类 headroom defer rollup；CAND-09/11/14 豁免登记。见 test-report-v1.44.md。

## 第145轮（v1.45）：R18 +3 抽页与豁免关闭

41 抽页；matrix v1.45；Figma enter-app-cta matched。见 test-report-v1.45.md。

## 第146轮（v1.46）：三表同窗与拒 SHAPE 真签门

`THREE_TABLE_WINDOW_SYNC_V146`；shape-rejection gate。见 test-report-v1.46.md。

## 第147轮（v1.47）：§3 defer 联动与 staging 团队票彩排

runbook C7 linkage；Figma 8 matched。见 test-report-v1.47.md。

## 第148轮（v1.48）：team-fill crossref 与生产首条台账模板

`THREE_TABLE_WINDOW_SYNC_V148`；Figma 半数 matched。见 test-report-v1.48.md。

## 第149轮（v1.49）：defer V148 链与 R02 gap 收口

matrix V149；RUNBOOK defer V149。见 test-report-v1.49.md。

## 第150轮（v1.50）：matrix↔Figma 双向与真填演练表

首条真填演练 JSON；Figma V150。见 test-report-v1.50.md。

## 第151轮（v1.51）：closeout↔Figma 与 log 演练对齐

RUNBOOK_LOG_REHEARSAL_ALIGNMENT；Figma V151。见 test-report-v1.51.md。

## 第152轮（v1.52）：演练表 C8 与 matrix V150 gap 登记

RUNBOOK_FIRST_FILL_REHEARSAL_TABLE_V152；open gap registry。见 test-report-v1.52.md。

## 第153轮（v1.53）：rehearsal 链与 R21 open gap 看板

RUNBOOK_REHEARSAL_CHAIN_V153；Figma V153。见 test-report-v1.53.md。

## 第154轮（v1.54）：全局 gap 可视化与 usage Figma 收口

GLOBAL_GAP_VISUAL_V154；Figma V154。见 test-report-v1.54.md。

## 第155轮（v1.55）：Figma 字段满编与 rehearsal V155 链

REHEARSAL_ALL_FIELDS_MATCHED；RUNBOOK_REHEARSAL_CHAIN_V155。见 test-report-v1.55.md。

## 第156轮（v1.56）：联合门与实填 log 彩排

JOINT_V156；REHEARSAL 实填 log；FIGMA 全局阻塞说明。见 test-report-v1.56.md。

## 第157轮（v1.57）：三联表、log 工单与 R18 缺口索引

THREE_TABLE V157；ENTERED 首条彩排；gap↔R18 cross-index。见 test-report-v1.57.md。

## 第158轮（v1.58）：defer 升级与 services 宽屏决策

DEFER V158；ENTERED/log 联席；services-engineer 决策 artifact。见 test-report-v1.58.md。

## 第159轮（v1.59）：§3 勾选 C6/defer 与条目 gap 下钻

FILL C6 DEFER；entry drilldown；triple-gate 同窗。见 test-report-v1.59.md。

## 第160轮（v1.60）：主表 #8、G4 SHA、groups/roles

MAIN_TABLE_8 window check；G4↔filled log SHA；CAND-09/11 书面决策；彩排链 **V160**。见 test-report-v1.60.md。

## 第161轮（v1.61）：主表签字路径、narrow 盘点、G4 staging 三联

SIGNOFF_PATH #1–#8；narrow defer inventory；G4 staging triple shape；彩排链 **V161**。见 test-report-v1.61.md。

## 第162轮（v1.62）：主表 log 绑定、publish-review-narrow、ENTERED warehouse

ROWS1_7_LOG；publish-review-narrow wait；ENTERED warehouse crossref；彩排链 **V162**。见 test-report-v1.62.md。

## 第163轮（v1.63）：#4–#6 log、narrow 分批、CONFIRMED warehouse

ROWS4_6_LOG；narrow batch wait；CONFIRMED bundle warehouse；彩排链 **V163**。见 test-report-v1.63.md、progress-completion-v1.63.md。

## 第164轮（v1.64）：#5 rollback、narrow 第二批、team-fill/warehouse 同窗

filled log v1.64；row5 rollback shape；narrow batch 2；teamfill confirmed warehouse window；彩排链 **V164**。见 test-report-v1.64.md、progress-completion-v1.64.md。

## 第165轮（v1.65）：narrow 收尾、#8 签路径、ENTERED 入库

narrow batch 3；main table #8 dashboard signoff path；section3 ENTERED warehouse intake；彩排链 **V165**。见 test-report-v1.65.md、progress-completion-v1.65.md。

## 第166轮（v1.66）：publish-review 收口、真签模板、ENTERED 门禁

narrow batch closeout；publish-review-narrow closeout；main table production signoff template；ENTERED ledger write gate；彩排链 **V166**。见 test-report-v1.66.md、progress-completion-v1.66.md。

## 第167轮（v1.67）：Figma/UAT、双签、DSN dry-run

Figma pixel-green + UAT shape；SRE/platform dual signoff；DSN dry-run ledger；彩排链 **V167**。见 test-report-v1.67.md、progress-completion-v1.67.md。

## 第168轮（v1.68）：全局 gap 逐项、R22 UAT、apply 前三联

global gap item closeout；R22 joint UAT scenarios；production apply preflight triple；彩排链 **V168**。见 test-report-v1.68.md、progress-completion-v1.68.md。

## 第169轮（v1.69）：S5 发布运营、联合环境挂钩、rehearsal-only 闸口

S5 release ops checklist；real joint environment hooklist；rehearsal-only gate enforcement；彩排链 **V169**（47 步）。见 test-report-v1.69.md、progress-completion-v1.69.md。

## 第170轮（v1.70）：真人 UAT 签收 shape、未签字 apply 阻断

R22 real human UAT signoff shape；unsigned UAT production apply block；彩排链 **V170**（49 步）。见 test-report-v1.70.md、progress-completion-v1.70.md。

## 第171轮（v1.71）：联合环境 CONNECTED shape

joint environment CONNECTED shape rehearsal；connected + unsigned gate；彩排链 **V171**（51 步）。见 test-report-v1.71.md、progress-completion-v1.71.md。

## 第172轮（v1.72）：签收 dry-run 台账、shape→LIVE 门禁

R22 UAT signoff dry-run ledger；joint env shape-to-LIVE gate；彩排链 **V172**（53 步）。见 test-report-v1.72.md、progress-completion-v1.72.md。

## 第173轮（v1.73）：R20 压力/SSE 测量 shape

R20 pressure/SSE fault measurement shape；S5 capacity gate；彩排链 **V173**（55 步）。见 test-report-v1.73.md、progress-completion-v1.73.md。

## 第174轮（v1.74）：R21 运维可观测 shape 台账

R21 backup/RPO/observability shape ledger；backup RPO rehearsal gate；彩排链 **V174**（57 步）。见 test-report-v1.74.md、progress-completion-v1.74.md。

## 第175轮（v1.75）：告警 dry-run 与 on-call 交接 shape

R21 alert dry-run ledger；on-call handoff gate；彩排链 **V175**（59 步）。见 test-report-v1.75.md、progress-completion-v1.75.md。

## 第176轮（v1.76）：R20 正式 SLO 定标与演练证据

R20 formal SLO target shape ledger；SLO evidence rehearsal gate；彩排链 **V176**（61 步）。见 test-report-v1.76.md、progress-completion-v1.76.md。

## 第177轮（v1.77）：备份/RPO 与 SLO 证据同窗复检

R21 backup/RPO + SLO evidence recheck ledger；backup/SLO joint gate；彩排链 **V177**（63 步）。见 test-report-v1.77.md、progress-completion-v1.77.md。

## 第178轮（v1.78）：R22 UAT 与 SLO 交叉引用

R22 joint UAT SLO crossref ledger；UAT SLO signoff gate；彩排链 **V178**（65 步）。见 test-report-v1.78.md、progress-completion-v1.78.md。

## 第179轮（v1.79）：UAT dry-run 与 UAT↔SLO 同窗复检

R22 UAT/SLO dry-run recheck ledger；dry-run gate；彩排链 **V179**（67 步）。见 test-report-v1.79.md、progress-completion-v1.79.md。

## 第180轮（v1.80）：R20 SLO 团队采纳 shape

R20 SLO team adoption ledger；adoption rehearsal gate；彩排链 **V180**（69 步）。见 test-report-v1.80.md、progress-completion-v1.80.md。

## 第181轮（v1.81）：R21 SLO pending 与采纳同窗复检

R21 SLO pending / team adoption recheck ledger；rehearsal gate；彩排链 **V181**（71 步）。见 test-report-v1.81.md、progress-completion-v1.81.md。

## 第119轮（v1.19）：tier 联动 OpenMetrics

35 抽页。见 test-report-v1.19.md。

## 第120轮（v1.20）：runbook OpenMetrics 与治理窄屏补齐

38 抽页。见 test-report-v1.20.md。

## 第121轮（v1.21）：mixed-read snapshot 与窄屏盘点

窄屏覆盖率 artifact。见 test-report-v1.21.md。

## 第122轮（v1.22）：OpenMetrics snapshot 全链路验收

CI 6 指标联动脚本与 R18 容差审计 artifact。见 test-report-v1.22.md。

## 第119轮（v1.19）：tier 联动 OpenMetrics

35 抽页。见 test-report-v1.19.md。
