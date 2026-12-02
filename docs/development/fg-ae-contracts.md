# Cognara：F/G 与 A—E API接口及交互流程

V0.3｜2026-11-15｜工程协作草案，替代V0.2作为当前接入设计

本文用于F/G负责人和A—E团队协作。模块编号只用于架构追踪，真实UI使用“应用、资产、服务、身份与权限”等业务名称。本文不是已部署API清单，也不表示Figma图稿已变成实现。

## 1. 本轮变化与固定边界

| 项目 | 当前约定 |
|---|---|
| 产品品牌 | Cognara / Enterprise Cognitive Platform |
| 前端 | 一个Vue/TypeScript/TDesign工程：frontend/，部署为platform-web |
| F/G后端 | 一个Go主服务：backend/platform/，部署为platform-api；沿用WeKnora运行、身份与审计实现并扩展 |
| A—E后端 | 一个Python业务服务：backend/cognition/，部署为cognition-api；局部复用Semantica专业组件 |
| 数据权威 | F应用发布/绑定，G身份授权/审计/运营；A资产身份，B专业定义，C资源与实际过滤，D执行证据，E服务定义/注册/渠道 |
| Python排除范围 | 排除WeKnora的Python DocReader及未获准Python沙箱，不删除A—E Python业务服务 |
| 内部API | 沿用13个核心操作，补充5个按能力开关启用的提案，共18个；详细Schema见配套OpenAPI |
| 浏览器API | 复用已有聊天等路由；平台应用管理、选择器和证据代理为新增提案，不与18个内部操作混算 |
| 首期运行 | 同租户、已验证在线用户；后台Agent、跨租户、IM、Embed分别验证后再启用 |
| 执行子集 | 直接执行只形式化BASIC_METRIC与BASIC_RULE；其他能力在专业载荷与数据范围协议完成前拒绝 |

不新增全局BFF、第二套会话平台或按A—G拆出的七个微服务。G1/G2/G4目前是Go进程内模块；跨后端才产生网络调用。

源码基线沿用WeKnora `cbdcebabf48c5ee2d6868b370326aa8341703f62`、Semantica `1e14db0af8d78890b9a1513b49bef264cbb59e9b`，不声称本轮更新到最新main。本轮重新读取前者的routes_chat.go、container.go、knowledge_process.go，复核聊天、停止/续流以及DocReader依赖；其余源码事实继承V0.2核查记录。新增内部接口均需双方实现。

## 2. 调用边界与团队职责

```mermaid
flowchart TB
    UI["统一前端"] --> F["Go 应用构建与运行"]
    UI --> G["Go 身份授权与运营"]
    F -->|受控资产、执行与服务请求| AE["Python 认知业务服务"]
    AE -->|身份校验、判权、审计与用量| G
    G -->|运行状态查询| AE
    F -. 同进程调用 .-> G
    AE --> R["专业组件与受限数据源"]
```

| 边界 | 提供方 | 使用方 | 责任 |
|---|---|---|---|
| 可见资产与正式上下文 | A；内容由B/C提供 | F选择器和受控工具 | 不复制一套资产目录；披露和内容读取分别判权 |
| 服务发现与调用 | E | F配置及运行 | 内部开放渠道、固定服务版本和输入输出契约 |
| 直接执行与证据 | D | F运行及证据面板 | 返回执行ID、实际依赖与受权投影；完整证据留D |
| 实际数据读取 | C | D/E及获准资源预览 | 真实落实行、列、图、文档范围；不能只判断布尔ALLOW |
| 业务知识、模型与规则 | B | A/D/E | F不写B专业定义，不把LLM输出当正式规则 |
| 身份、授权与委托 | G1 | F及A—E | 真实用户与应用双身份、租户/受众/用途绑定、撤销 |
| 审计与基础用量 | G2/G4 | A—E与F | 事件去重、关联请求、有限补偿，不保存完整业务结果 |
| 运行状态与公共配置 | Python聚合/G4 | G4/Python | 非秘密配置、采样时间和未知/降级状态 |

C1实现可暂留Go宿主以复用知识库与RAG，业务资源身份仍由C1统一。若采用此模式，C1门面调用Go适配器；不得让Go与Python各维护一套独立Document ID。F通常通过A/D/E使用B/C，不直接调用其专业CRUD。

## 3. 通用协议与身份规则

### 3.1 请求头

| 字段 | 规则 |
|---|---|
| Authorization: Bearer | 服务间凭据，证明调用服务；具体发行/轮换机制仍待选型 |
| X-Delegation-Token | 受保护业务调用必需；从Go受信上下文产生，绑定真实用户、应用、租户、用途和受众；不得来自LLM参数 |
| X-Request-ID | 每个HTTP请求必填；重试产生新request_id，但保留同一个业务调用幂等键 |
| traceparent | 可选链路追踪；不能作为身份或权限依据 |
| Idempotency-Key | 执行、服务执行、取消和事件写入必填；同一业务调用保持稳定，禁止随机换键重试 |

事件接收、运行状态和公共配置使用服务身份，不能因为无在线用户而伪造真人。回调G时，委托放X-Delegation-Token，不能当作G登录Bearer；G检查委托原受众、用途与调用服务。

V0.3收紧：直接执行必须提供preconditions.context_receipt；在线应用运行身份必须显式绑定application_id、application_release_id和turn_id。V0.2调用方需同步更新，不能仅替换文档而保持旧载荷。

线协议tenant_id使用十进制字符串，并校验uint64范围。其他ID分别使用app_id、asset_id、resource_id、service_id、session_id、release_id、execution_id，不能互换。时间采用UTC RFC3339；D/E/D3运行时间、完成事件和验证服务初始化均固定`+00:00`，不随服务器本地时区变化。精确Decimal采用字符串并携带类型/单位；禁止NaN与Infinity。

随机不透明执行/证据、取消请求和上下文回执ID使用完整128位UUID十六进制，不截断
随机熵；确定性幂等/服务执行ID继续使用绑定完整主体的SHA-256命名空间。

### 3.2 授权与数据范围

- 用户直接读资产：验证用户对该资产内容的直接访问权。
- 用户通过应用运行：验证用户的应用使用权、应用的资源/服务调用权、用户的实际数据范围；不要求用户另行取得所有底层资源的直接访问权。
- 应用管理动作分别授权：`application.use`只允许使用已发布应用；`application.edit`只允许查看管理草稿并保存编辑；`application.publish`只允许管理读取、发布检查和创建不可变发布。三者互不隐含，均按企业、应用、USER/GROUP及范围校验。正式宿主模式没有显式Grant时拒绝；演示/验证模式仅在应用尚无edit/publish授权历史时保留构建角色兼容路径，一旦启用显式管理授权（包括撤权后）不再回退到角色。该兼容路径不自动创建或回填Grant。
- 创建空白应用仍要求构建角色，创建点尚无应用ID且不自动授权；从模板复制还要求来源应用`application.edit`。新应用在正式模式中须由管理员显式授予后续编辑/发布动作。
- 后台Agent：只有明确支持独立机器授权时允许；actor_user_id为空，不能填创建者冒充真人。
- G返回decision_id、policy_revision及scope_ref；C解析并执行范围约束。无法解析、过期或无法实现的范围必须拒绝。
- 范围表达、解析位置和绑定校验由G/C共同冻结，当前仍是实施阻塞项，不把一个scope_ref字符串当作安全已经实现。
- Go→Python→Go的授权回调不能持有跨网络数据库事务锁；不得把ALLOW缓存为跨Turn永久许可。

### 3.3 业务状态

D/E结果状态仍为SUCCESS、EMPTY、PARTIAL、FAILED。PARTIAL必须带原因；HTTP 200不等于业务成功。ACCEPTED只表示取消请求受理，不表示已经中止。执行恢复接口的CANCELED状态与原结果状态区分，不私自给旧Schema添加同义枚举。

## 4. 内部API目录：18个操作

所有路径为**拟议服务间API**，不是已经存在的上游路由。前13个保持V0.2路径；后5个为本轮新增能力提案。内部路径不直接暴露给浏览器。

| ID | 提供方 | 方法与路径 | 核心输入 → 输出 |
|---|---|---|---|
| FGX-01 | Go G1 | POST /internal/v1/identity/introspect | audience、purpose → active、可信principal_context |
| FGX-02 | Go G1 | POST /internal/v1/authorization/check | action、resource、context → ALLOW/DENY、decision_id、范围引用 |
| FGX-03 | Python A | POST /internal/v1/assets/discover | 类型、检索词、cursor → 获权资产摘要及next_cursor |
| FGX-04 | Python A | POST /internal/v1/assets/context | asset_refs、level → 正式内容、实际版本、就绪状态、context_receipt |
| FGX-05 | Python E | POST /internal/v1/services/discover | INTERNAL_APPLICATION渠道、检索词 → 服务版本及I/O Schema |
| FGX-06 | Python D | POST /internal/v1/executions | 正式资产引用、受限任务、前置凭据、关联 → 执行结果、实际依赖、证据引用 |
| FGX-07 | Python E | POST /internal/v1/service-executions | service_id/version、arguments、关联 → 服务结果、快照引用与子执行引用 |
| FGX-08 | Python D | GET /internal/v1/executions/{id}/evidence | 执行ID与当前授权 → 经裁剪的来源和计算依据 |
| FGX-09 | Python E | GET /internal/v1/service-executions/{id} | 服务执行ID与当前授权 → 已完成服务执行概要和子执行引用 |
| FGX-10 | Go G2 | POST /internal/v1/audit-events | producer/event_id、主体、对象、结果、关联 → ACCEPTED/DUPLICATE |
| FGX-11 | Python聚合 | GET /internal/v1/operations/status | 服务身份 → 采样时间、模块状态、可选能力开关 |
| FGX-12 | Go G4 | POST /internal/v1/usage-events | event_id、对象、单位、数量 → 去重回执 |
| FGX-13 | Go G4 | POST /internal/v1/config/resolve | 允许的keys、已知revision → 非秘密values与revision |
| FGX-14 新 | Python D/E恢复门面 | POST /internal/v1/execution-requests/lookup | operation、原幂等键、请求摘要 → 受权状态和可恢复结果 |
| FGX-15 新 | Python D | POST /internal/v1/executions/{id}/cancel | 执行ID、取消原因、幂等键 → 受理/已中止/已结束/不支持 |
| FGX-16 新 | Python E | POST /internal/v1/service-executions/{id}/cancel | 服务执行ID、原因 → 服务级取消状态；由E传播到子执行 |
| FGX-17 新 | Python A/E引用门面 | POST /internal/v1/references/validate | 固定资产/服务引用、draft_revision → PASS/BLOCKED、检查凭据和有效期 |
| FGX-18 新 | Python C1门面 | GET /internal/v1/resources/{id}/content-projection | 资源ID、当前范围 → 有界文本预览、来源定位、脱敏说明 |

FGX-14/17采用同一Python业务服务中的薄门面，协调已有模块；不是新增部署服务。FGX-18是可选资源预览，不是重新引入DocReader、文档上传或完整知识库接口。嵌入、解析与原文件下载另行约定；不能拿预览响应代替完整解析链路。

配套OpenAPI的`x-implementation-status`只描述当前固定源码与本地契约测试证据，
不是部署或生产验收状态。FGX-03/04/05/06/07/08/09/11/14/15/16/17/18标为
`LOCAL_IMPLEMENTED_NOT_PRODUCTION_ACCEPTED`，并通过`x-local-evidence`绑定对应
非pytest契约测试。Go提供方的FGX-01/02/10/12/13仍为
`NOT_IMPLEMENTED_IN_AUDITED_FORKS`；FGX-18已补齐本地C1薄门面，仍不代表完整
C1解析、下载或生产集成验收。
状态门禁会用静态AST检查对应Python路由确实存在于`fg_api.py`，并检查证据文件
存在；它不证明真实Go连接、MySQL多实例、TLS/代理、部署或联合UAT。

FGX-03/05的D/E实现按本文件冻结请求Schema在认证后校验请求对象；未知字段、类型不符、检索词/游标超长、分页越界及缺失服务发现`channel`均返回`INVALID_REQUEST`，且在资源授权与目录筛选前结束。合法请求继续返回`items`和`next_cursor`，本实现不改变目录权威、权限判断或响应结构。

FGX-03/05入口还强制合法X-Request-ID；成功结果分别通过
DiscoverAssetsResponse/DiscoverServicesResponse Schema，DeError与普通Exception
返回固定ErrorEnvelope/安全INTERNAL_ERROR。合法发现仍按当前权限逐项过滤，Schema通过
不等于资源已授权，也不改变本地目录与分页权威。

所有F/G请求校验器及原生D/E写入口递归拒绝NaN和正负Infinity；标准JSON不允许
这些值，不能利用Python `json`默认扩展绕过对象字段约束。错误返回
INVALID_REQUEST及不敏感的字段路径，不进入服务定义、任务或D派发。嵌套深度
最多64层，错误路径截断到256字符；同步服务门面直接调用同样执行有限值检查。

原生上游状态只暴露固定`root=configured`和数据库文件名，不返回材料目录名或
绝对路径；API层再次覆盖db/root，防止状态实现回退导致路径泄露。

F/G HTTP请求体缺失、畸形JSON或顶层类型不符合FastAPI声明时，统一返回400
`INVALID_REQUEST`固定安全信封，不返回Pydantic 422明细或输入回显。该映射仅用于
F/G应用，不改变原生E接口既有的422业务分类。

F/G错误信封包含顶层request_id；合法X-Request-ID仅允许1—128位
`[A-Za-z0-9_-]`并原样写入body和响应头，缺失/非法值生成安全`request_`加32位hex。
非法调用方ID不回显，request_id只用于关联追踪，不作为身份或授权依据。
F/G HTTP响应中间件对成功、框架错误和业务错误统一回写X-Request-ID响应头；成功响应
不需要为此改变业务JSON Schema。
D/E调用Go identity/introspect与authorization/check时复用当前请求的安全
X-Request-ID，使一次业务请求的身份、判权和执行调用可串联；非法/缺失时使用安全生成值。
D/E调用HTTP C2/G1时同样携带X-Request-ID：优先复用当前执行correlation request_id，
缺失或非法时生成安全`request_`值。该头只用于跨服务追踪，不改C2/G1业务载荷。

FGX-07的D/E同步路由同样在认证和Idempotency-Key检查后校验完整`ServiceExecutionRequest`：`service_ref`、`channel`、`arguments`、`correlation_context`均必填，渠道固定为`INTERNAL_APPLICATION`，关联上下文的四个ID完整且长度不超过128；未知字段与错误类型不进入资源授权、服务查询或执行。合法请求保持原服务门面参数不变。异步任务入口在可选`operation=SERVICE_EXECUTION`外层下复用同一服务请求校验，非法请求不创建任务或启动worker。

FGX-06直接执行与FGX-07服务执行均在服务身份/委托认证后、请求体和
Idempotency-Key业务处理前强制合法X-Request-ID。缺失、超长或含非法字符的请求
返回INVALID_REQUEST固定错误信封，不进入资源授权、执行日志、幂等记录或业务派发；
合法请求ID原样回显，但只用于追踪，不作为身份或授权依据。

E服务非空SUCCESS输出必须在返回前通过不可变服务定义的output_schema；不匹配返回
受控EXECUTION_ERROR，路径可记录但不得回显输出值或原始Schema错误。PARTIAL/EMPTY
结果当前不套用该成功输出校验，需另行冻结语义。PARTIAL的响应状态不变量已收紧：
必须保留受控error.message作为partial_reason；直接执行仅在可信`data.truncated=true`
时允许生成明确的截断原因。其他缺少原因的部分成功返回REFERENCE_NOT_READY，不伪造
通用成功文案。

服务定义提交时还会用Draft7 check_schema校验input_schema与output_schema本身；
非法Schema返回INVALID_REQUEST且不写入服务目录，避免运行期才出现未受控SchemaError。

FGX-06直接执行的当前兼容Profile要求capability为BASIC_METRIC/BASIC_RULE，target或asset_ref恰有一个且asset_id为1—128字符，payload为对象，幂等键1—256字符；可选preconditions、execution_options和关联字段须符合已知类型/长度/边界，未知字段拒绝。为了兼容现行Go，preconditions/correlation_context仍可省略，payload.rule_ref和asset_ref别名暂保留；这些差异不构成正式Schema冻结。

直接执行`execution_options.max_rows`在进入D前规范化为envelope的`limit`，原请求
摘要不变；`max_rows`与`limit`同时出现时返回INVALID_REQUEST，避免两个行数口径
产生歧义。合法范围仍为1—1000。现行Go的limit调用保持原样。

直接执行`execution_options.timeout_ms`与task envelope一致，只接受100—30000的
真正整数。HTTP Profile对类型或下界错误返回INVALID_REQUEST，D1超上限继续返回
RESOURCE_LIMIT_EXCEEDED；该约束不等于真实网络请求的硬中止或实际耗时SLO。

直接执行成功结果由D内部结构投影为正式ExecutionResponse：data变为result，
task_id/meta不返回；实际依赖只从可信资产ID/版本生成，字符串evidence引用投影为
{execution_id}对象。SUCCESS/EMPTY的error为null，FAILED要求受控错误，PARTIAL带
partial_reason；错误只保留code/message/retryable。新结果以该形状写入幂等缓存，
旧D形状缓存命中时仅在响应前投影，不重新派发或就地改写。非成功HTTP兼容错误路径
与uncertain保护不变。

直接执行payload按capability分支校验：BASIC_METRIC必须有parameters对象，
parameters最多64个标量；dimensions为ID数组；filters逐项要求property、
eq/in operator、value（eq为标量、in为标量数组）且禁止未知字段；
BASIC_RULE必须有rule_ref
（`rule.`前缀）和inputs对象；inputs最多64个标量属性，禁止未知/嵌套字段。
rule_ref为现行Go兼容扩展，正式
ExecutionRequest RulePayload仍只声明inputs，该差异保持OPEN。

BASIC_METRIC例外要求preconditions.context_receipt：D/E验证receipt存在、未过期、
level为EXECUTION_CONTEXT、包含目标asset_id，且tenant/user/application与当前
委托一致。缺失/未知/过期/目标或级别错误返回INVALID_REQUEST，主体不匹配返回
AUTHORIZATION_DENIED。receipt存于D/E数据目录的非秘密原子JSON本地验证库，
默认5分钟过期；签发和校验会清理过期项，进程重启后可继续校验。存储损坏时
失败关闭，不签发新回执且不返回畸形成功。该实现不等同生产MySQL多实例共享回执、
分布式过期索引或持久授权；生产迁移仍需独立评审。BASIC_RULE兼容路径不要求receipt。

同步/异步服务执行与直接执行的correlation_context若携带turn_id或
application_release_id，而可信principal_context已有同名值，则两者必须完全匹配。
不一致返回AUTHORIZATION_DENIED，并在服务/D派发前结束。关联上下文只用于追踪，
不作为授权依据；assistant_message_id/tool_call_id仍只校验格式和长度。

FGX-17的D/E实现按冻结`ReferenceValidationRequest`校验1—100条固定引用、草稿版本及`APPLICATION_RELEASE`用途；每条引用只含`ASSET`/`SERVICE`类型、1—128字符ID/版本和可选契约版本。未知字段或错误类型在资源授权前返回`INVALID_REQUEST`。直接`/executions`已有受控兼容Profile，但正式`ExecutionRequest`的preconditions/rule_ref/profile仍OPEN，待联合冻结。

FGX-17还强制合法X-Request-ID；PASS/BLOCKED成功结果通过
ReferenceValidationResponse Schema，错误使用固定ErrorEnvelope，普通Exception返回
安全INTERNAL_ERROR。PASS仍只表示本次逐项检查通过，不构成发布授权、预约或长期有效
证明。

FGX-09的D/E实现按服务执行ID查询受信完成缓存，重新检查记录owner与当前
service.invoke后再返回正式`ServiceExecutionResponse`。新记录内部保存service_ref及
依赖快照引用；旧记录缺失这些元数据时返回409 REFERENCE_NOT_READY，不从当前服务定义
或调用方输入猜测历史版本。子步骤使用step_id/execution_id/status，错误只投影
code/message/retryable；evidence_refs、error stage/detail等不进入该契约。POST
服务执行与异步任务成功结果复用同一正式投影；同键重放返回该正式结果且不重新执行。
旧缓存缺少服务版本/依赖快照元数据时不得用当前定义补齐。

FGX-07/09错误响应使用固定ErrorEnvelope：request_id与X-Request-ID一致，error仅含
code/message/retryable；stage/detail/trace_id及原始异常不进入正式响应。其他兼容
路由保持原错误细节，后续逐路由收口，不把本补充外推为全局错误格式已冻结。

FGX-06直接执行同样使用固定ErrorEnvelope。DeError与D返回的非成功结果均投影为
code/message/retryable，不返回stage/detail/trace；D路由状态码保留，未知/畸形错误
回退INTERNAL_ERROR。UNCERTAIN不因错误字段裁剪而丢失，同键重试继续409；调用方从
execution-requests/lookup读取safe_to_resubmit_same_key=false，不解析error.detail。

FGX-08证据读取响应通过冻结EvidenceResponse：成功只含执行ID、状态、实际依赖、
来源引用、计算依据和脱敏说明。该路由强制合法X-Request-ID，错误使用固定
ErrorEnvelope；当前证据权限与owner判断保持不变，不把Schema收口解释为扩大证据访问。

FGX-06/07/08/09路由包装层还捕获普通Exception并返回固定500 INTERNAL_ERROR，
仅含安全ErrorEnvelope，不暴露异常类型、消息、堆栈或路径。该捕获不改变底层业务
异常处理；直接执行已写入的UNCERTAIN记录继续保留，必须用原键lookup核实。

FGX-04资产上下文强制合法X-Request-ID，成功通过AssetContextResponse Schema，
错误使用固定ErrorEnvelope，普通Exception返回安全INTERNAL_ERROR。无权限、未知
资产或回执失败均不签发context_receipt；chip-gap-metric继续为NOT_READY，Schema
通过不等于允许执行。该收口不代表真实A目录、版本解析或数据范围已完成。

FGX-11的integration_capabilities用于协商REFERENCE_VALIDATION、ATOMIC_IDEMPOTENCY_LOOKUP、EXECUTION_CANCEL、SERVICE_EXECUTION_CANCEL、RESOURCE_PROJECTION。缺少能力声明按不支持处理。FGX-17未实现时发布链路必须采用已验证的等效逐项检查，不能直接PASS；其余可选能力未实现时不展示可用入口。

FGX-11的D/E实现采用ServiceAuth与必填`X-Request-ID`，不要求用户委托，也不调用
identity/authorization回调。响应通过冻结`OperationsResponse`；A/B/C无D/E独立探针
时返回UNKNOWN，D/E按平台存储及集成业务库探针返回UP/DOWN/DEGRADED。能力声明只报告
可实现事实：REFERENCE_VALIDATION和取消路由依赖可用存储，取消不保证远端终止；
生产多实例原子幂等与RESOURCE_PROJECTION仍为false。该路由不证明外部C2/G1、真实
A/B/C服务或生产部署健康，且其Go capture仍待补。执行上下文回执库不可用时，
D模块报告DEGRADED而非伪造DOWN。可信完成缓存不可用时同样降级D，避免完成结果、
恢复lookup与幂等查询不可用却仍显示UP。事件outbox不可读或EXHAUSTED时E降级为
DEGRADED；普通PENDING仍表示可重试，不直接判停。规则执行和服务路由能力声明保持
既有事实边界。取消请求或取消意图存储不可用时E降级，并关闭
EXECUTION_CANCEL/SERVICE_EXECUTION_CANCEL能力声明。完成事件恢复计数非零或
未知时E同样降级，避免业务完成但事件尚未持久入队仍显示UP。同步执行日志不可用时
D降级；异步任务启用且其存储不可用时E降级，功能禁用则不误报。协作式中止启用且
信号存储不可用时E降级；中止关闭时该存储不参与健康判断。

FGX-11的DeError与普通Exception同样使用固定安全错误信封；ServiceAuth失败、缺失/
非法请求ID和不预期探针异常均不返回内部异常、路径或存储细节。

## 5. F控制面、运行与证据接口

以下浏览器→Go路径为设计建议，不包含在18个内部操作中。保留既有Agent接口作为草稿来源，不能让它成为第二套应用发布权威。

| 状态 | 方法与路径 | 处理 |
|---|---|---|
| 新增 | GET/POST /api/v1/cognitive/apps | 使用门户与管理列表按权限/用途过滤；创建平台应用并绑定Agent草稿 |
| 新增 | GET/PUT /api/v1/cognitive/apps/{app_id} | 返回详情或更新四组草稿；校验draft_revision，冲突409 |
| 新增 | POST /api/v1/cognitive/apps/{app_id}/release-checks | 调A/E检查引用、检查发布权；返回check_id、草稿版本和阻塞项 |
| 新增 | POST /api/v1/cognitive/apps/{app_id}/releases | check_id、expected_draft_revision、expected_current_release_id → 不可变发布和新指针 |
| 新增 | GET /api/v1/cognitive/apps/{app_id}/releases | 只读发布历史；不默认增加回滚/撤回动作 |
| 新增 | POST /api/v1/cognitive/apps/{app_id}/sessions | Go事务中复用SessionService创建会话并绑定app及owner |
| 新增 | GET /api/v1/cognitive/selectors/assets | 将浏览器筛选适配为FGX-03；无权内容不因目录可见而返回 |
| 新增 | GET /api/v1/cognitive/selectors/services | 将筛选适配为FGX-05；仅展示内部开放且可引用版本 |
| 新增 | GET /api/v1/cognitive/evidence/{execution_id} | 从Go校验会话/app/Turn及当前证据权限，再代理FGX-08 |
| 已有需改造 | POST /api/v1/agent-chat/{session_id} | 保留WeKnora消息/引擎/SSE链路；服务端取绑定app和当轮release |
| 已有需改造 | GET /api/v1/sessions/continue-stream/{session_id} | 恢复原流，不重新启动执行 |
| 已有需改造 | GET /api/v1/messages/{session_id}/load | 同时检查owner、app、当前权限；只读历史引用 |
| 已有需改造 | POST /api/v1/sessions/{session_id}/stop | 请求停止生成；是否中止远端D/E由取消协议确认 |

所有Session列表、详情、发送、历史、续流、停止、删除均要检查绑定；fork/rewind未实现完整绑定前禁用。企业应用会话不得改走普通knowledge-chat绕过能力限制。

发布事务先验证检查凭据与当前草稿一致，网络检查完成后再做短事务和并发比较；不把远端校验与本地数据库当成分布式原子事务。引用可能在发布后失效，因此运行仍需重新检查。既有会话**下一Turn使用当前发布指针**；已开始Turn固定所取release，不在执行中途切换。

Go到D/E的四个工具继续为cognitive_discover_assets、cognitive_get_asset_context、cognitive_execute、cognitive_call_service。保持原Tool接口与SSE消息，不另造模型工具协议。显式allowlist；nil不得意外启用上游默认全集。

### 5.1 直接执行样例

模型只提交业务参数；不接受租户、用户、应用、服务URL、release或任意SQL/程序。以下关联和前置字段由Go补充：

```json
{
  "capability_type": "BASIC_METRIC",
  "target": {"asset_id": "asset_demo"},
  "payload": {"parameters": {"period": "2026-10"}, "dimensions": ["warehouse"], "filters": []},
  "preconditions": {"context_receipt": "context_demo"},
  "execution_options": {"max_rows": 100},
  "correlation_context": {
    "turn_id": "turn_demo", "application_release_id": "release_demo",
    "assistant_message_id": "message_demo", "tool_call_id": "call_demo"
  }
}
```

D检查目标在发布允许引用中、正式定义有效、参数符合专业定义、receipt与主体/目标匹配，并执行当前数据范围。指标/规则未就绪时拒绝，不临时聚合或执行LLM生成规则绕过。服务arguments必须符合所选版本的input_schema；不能因JSON结构合法便允许调用。

### 5.2 发布前引用检查样例

```json
{
  "references": [
    {"kind":"ASSET","id":"asset_demo","version":"v1"},
    {"kind":"SERVICE","id":"svc_demo","version":"v1","contract_revision":"contract_demo"}
  ],
  "draft_revision":"draft_3",
  "purpose":"APPLICATION_RELEASE"
}
```

返回validation_id、draft_revision、valid_until、status及逐项状态。服务端绑定真实主体、租户、完整引用及配置版本。PASS要求所有引用VALID；凭据不是永久授权或资源预留。若服务版本在渠道下线，不能退回“最新服务”或任意历史版本。

## 6. 交互时序与泳道

### 6.1 配置、发布与会话建立

```mermaid
sequenceDiagram
    participant U as 开发者界面
    participant F as Go应用服务
    participant G as Go授权模块
    participant AE as Python资产与服务
    U->>F: 保存四组草稿
    F->>AE: FGX-03/04/05 发现和读取可引用能力
    AE->>G: FGX-01/02 校验身份与访问范围
    G-->>AE: 当前判权结果
    AE-->>F: 资产内容、服务版本及契约
    U->>F: 请求发布检查
    F->>G: 同进程检查发布操作权
    F->>AE: FGX-17 检查固定引用与草稿版本
    AE-->>F: PASS或阻塞项
    alt 检查阻塞或配置已变化
        F-->>U: 返回问题或版本冲突
    else 检查通过且并发比较通过
        F->>F: 提交不可变发布及当前指针
        F-->>U: 发布成功
    end
    U->>F: 请求应用会话
    F->>G: 同进程检查当前使用权
    F->>F: 原子创建并绑定会话
    F-->>U: 返回绑定会话
```

### 6.2 一轮业务调用

```mermaid
sequenceDiagram
    participant U as 业务用户
    participant F as Go运行与受控工具
    participant G as Go授权模块
    participant AE as Python执行与数据
    U->>F: 提问并携带绑定会话
    F->>G: 检查用户、应用和会话范围
    F->>F: 固定本轮发布版并补可信关联
    F->>AE: FGX-06或07 受控任务和委托
    AE->>G: FGX-01/02 身份及资源范围检查
    G-->>AE: 当前decision与scope引用
    alt 拒绝或范围无法落实
        AE-->>F: 受控错误，不执行
        F-->>U: 业务提示
    else 范围可落实
        AE->>AE: C落实过滤，D执行，E保留快照
        AE-->>F: 结果、限制与执行证据引用
        F->>F: 分离模型临时数据、UI投影和持久化引用
        F-->>U: SSE业务结果与来源入口
    end
```

E内部步骤共用一次解析的正式兼容快照；固定有限步骤默认Fail-fast。E到D/C的委托需要保留真实用户和应用身份，并限制用途/资源，不用全权服务Key代替用户范围。

### 6.3 历史结果与证据读取

```mermaid
sequenceDiagram
    participant U as 用户证据面板
    participant F as Go证据代理
    participant G as Go授权模块
    participant D as Python证据服务
    U->>F: 点击历史消息的证据引用
    F->>G: 检查当前用户及会话应用关系
    F->>D: FGX-08 使用新证据读取委托
    D->>G: 检查当前evidence.read及来源范围
    alt 当前无权或来源不可披露
        G-->>D: DENY
        D-->>F: 拒绝或裁剪后的响应
        F-->>U: 提示当前无权或内容已隐藏
    else 当前有权
        G-->>D: ALLOW及范围
        D-->>F: 来源、计算依据与脱敏说明
        F-->>U: 展示受权证据投影
    end
```

历史答案不自动授权完整证据。过期Turn委托不得拿来读取证据，Go需建立新的evidence_read上下文。历史消息中的敏感数据与源权限变更后的展示/留存策略，仍须G/D/F共同冻结；禁止只保护新证据而默认所有旧持久化内容永久可见。

### 6.4 审计和基础用量

```mermaid
sequenceDiagram
    participant AE as Python业务模块
    participant Q as 本地待投递记录
    participant G as Go审计与运营
    AE->>Q: 与业务状态一起持久化关键事件
    Q->>G: FGX-10 producer与event_id
    alt 首次有效事件
        G->>G: 去重记录与AuditLog同事务写入
        G-->>Q: ACCEPTED
    else 已接收的相同事件
        G-->>Q: DUPLICATE
    end
    alt 网络或接收失败
        Q->>Q: 有限重试并保留待处理状态
    else 收到有效回执
        Q->>Q: 标记投递完成
    end
    AE->>G: FGX-12 独立用量事件
    G-->>AE: 去重回执
```

本地待投递记录是新增建议，不要求引入消息总线。producer必须与服务身份允许的来源匹配；去重键为租户/producer/event_id，绑定内容摘要，同键不同内容返回409。审计与用量各自去重，不能把一条成功调用的所有层都重复计费；当前仅做运营用量，不定义账单。

### 6.5 超时恢复、续流与取消

```mermaid
sequenceDiagram
    participant U as 业务用户
    participant F as Go运行服务
    participant X as Python执行门面
    participant W as 执行工作单元
    F->>X: FGX-06/07 原幂等键
    X->>W: 持久化受理后执行
    X--xF: 响应超时或连接中断
    F->>X: FGX-14 原键与请求摘要核对
    alt 已完成且当前有权
        X-->>F: 返回同一执行结果
        F-->>U: 恢复结果展示
    else 仍运行或状态未知
        X-->>F: IN_PROGRESS或UNKNOWN
        F-->>U: 显示真实状态，不新建执行
    end
    U->>F: 请求停止
    F->>X: FGX-15/16 请求取消
    X->>W: 传递取消信号
    X-->>F: ACCEPTED或NOT_SUPPORTED
    W-->>X: 确认中止或正常结束
    U->>F: SSE续流
    F-->>U: 继续原流及最终已确认状态
```

NOT_FOUND不等于一定没执行。仅提供方已实现持久化原子幂等受理、同键摘要检查并明确safe_to_resubmit_same_key=true时，才允许同键重提交；不换新键。权限已撤销后不借恢复接口继续披露结果。取消不支持时只能停止后续生成并告知执行未必终止；不误报“已取消”。

### 6.6 运行状态与配置读取

```mermaid
sequenceDiagram
    participant A as 平台管理员
    participant G as Go运营模块
    participant AE as Python业务服务
    A->>G: 查看运行状态
    G->>AE: FGX-11 查询模块状态及能力开关
    AE-->>G: sampled_at、状态、可用能力
    G-->>A: 聚合展示并标记新鲜度
    AE->>G: FGX-13 按白名单keys读取公共配置
    G-->>AE: 非秘密值与配置revision
    alt 状态查询失败或过期
        G-->>A: UNKNOWN或DEGRADED，不显示正常
    end
```

Go模型、MCP、存储等14个支撑配置子视图优先复用上游管理API，不全部变成跨服务接口。G公共配置不覆盖B专业定义、C数据源配置或E服务定义；API Key不是用户委托。

## 7. 错误、版本、可靠性与输出保护

| 情况 | 协议与行为 |
|---|---|
| 结构非法 | 400 INVALID_REQUEST；身份/URL/任意代码字段不得进入模型工具参数 |
| 身份失效 | 401 AUTHENTICATION_REQUIRED；不切匿名或高权机器身份 |
| 无权 | 403 AUTHORIZATION_DENIED；存在性敏感场景按约定统一不可用响应 |
| 对象不可见或不存在 | 404 ASSET_UNAVAILABLE；不披露对象内部属性 |
| 版本或幂等冲突 | 409 VERSION_INCOMPATIBLE/IDEMPOTENCY_CONFLICT；不得静默改版本 |
| 限流 | 429 RESOURCE_LIMIT_EXCEEDED；保留同一业务调用关联 |
| 能力未实现或依赖缺失 | 503 CAPABILITY_UNAVAILABLE；不以空结果、Mock或提示词绕过 |
| 远端超时 | 504 EXECUTION_TIMEOUT；结果可能未知，按原键核对 |
| 不支持取消 | 业务NOT_SUPPORTED或明确受控错误；UI不声称已中止 |
| 部分成功 | PARTIAL及原因；保留已有执行引用，不能伪装完整成功 |

context_receipt、validation_id、scope_ref、release_id与snapshot_ref各自有不同权威，不得互换。发布快照固定能力引用，不冻结动态业务数据；as_of/数据快照需具体服务定义支持，不能由F假定所有调用自动使用同一数据时点。

D/E Python错误目录覆盖正式ErrorDetail全部code。`CANCELLATION_NOT_SUPPORTED`映射为
409且retryable=false，表示当前目标不支持取消；取消路由仍优先返回正式
CancelResponse的`NOT_SUPPORTED`业务状态，不以错误码替代成功响应语义。

D/E完整业务结果只在必要运行内存中提供给模型。ToolResult.Data、SSE和AgentSteps只存获权小投影及引用；Output同样需清理，防止通过文本结果持久化整表。委托、凭据和原始秘密不能进入模型、日志、历史或证据链接URL。

G2只保存关键事件和关联，完整执行证据由D3掌握。Python业务与Go审计不能构成单事务：关键写操作必须有可靠事件保护，未完成前不得承诺生产就绪。只读执行的审计失败也需可查并补偿，不能将授权拒绝改成允许。

D3证据的`result_digest`使用完整SHA-256（64位小写hex），对规范化JSON结果计算；
不再以`sha256:`前缀标注截断到128位的摘要。TTL/B2/B3上游文件sha256同样使用
完整64位hex，不以前缀标注截断摘要。摘要规范化拒绝NaN/Infinity，不能对非标准JSON
生成证据摘要。

## 8. 排除DocReader后的资源交互

已复核：Go容器装配仍注册initDocReaderClient，文档处理仍通过resolveDocReader与callDocReaderWithTimeout。排除Python容器不自动消除这些调用点。

实施选择必须明确：①由C1提供替代解析适配，并满足Document/Chunk/来源定位、错误和权限契约；或②暂时禁用受影响的上传、解析、附件及相关检索入口。不能只隐藏配置页而让后台队列继续调用不存在的服务。

B1 TTL导入是语义模型专业入口，不经通用DocReader，不应随文档解析一起删除。已有已验证索引能否继续检索取决于实际存储与权限，不把“新文档不能解析”等同于“所有检索必须停止”。FGX-18只提供当前可访问内容的有界投影。

## 9. 软件接入点与分工

| 负责人 | 目录或接入点 | 交付 |
|---|---|---|
| F/G负责人 | backend/platform/internal/platform/applications | 应用对象、不可变发布、会话绑定、Turn引用 |
| F/G负责人 | internal/platform/connectors/cognitive | Go HTTP客户端、认证/委托、超时、状态映射；无未知执行盲重试 |
| F/G负责人 | internal/platform/governance | 授权/委托、审计接收去重、公共运营聚合 |
| F/G负责人 | 原qa.go、session_agent_qa.go、context_clone.go | 受信发布上下文进入异步Agent链；不覆盖原Caller/Principal |
| F/G负责人 | 原tools定义/目录/allowlist/注册/persist及前端chat | 四个受控工具、结果卡与证据入口；显式投影 |
| A—E团队 | backend/cognition对应模块 | 资产上下文、正式定义、实际数据过滤、执行证据和服务快照 |
| 共同维护 | contracts及C1复用门面 | Schema、版本兼容、范围、错误、幂等、解析替代与样例 |

新增Go扩展必须在既有module内部，不从平级Go模块非法import internal包。业务代码复用WeKnora但目标目录不保留品牌名；源文件版权和来源仍保留。禁止Go/Python直接写对方权威表或共同运行一套迁移。

## 10. 联调顺序与验收

1. 共同确认现有13操作与5个补充提案、服务认证、scope表达和两类正式执行载荷。
2. 先跑通在线用户→绑定应用→BASIC_METRIC→受限数据源→证据引用→SSE与历史。
3. 验证用户有应用使用权但无底层直访权的合法场景，以及跨应用/跨租户/撤权拒绝。
4. 验证草稿变更不影响线上、下一Turn读取新发布、运行中Turn不换版本、引用失效拒绝。
5. 验证发现/上下文/执行/证据各自判权，C真正过滤行列、图和文档；不支持范围则拒绝。
6. 验证HTTP200业务FAILED、PARTIAL、EMPTY正确映射，敏感结果和Token不进入持久化。
7. 故障注入：业务成功但响应超时、审计回执丢失、重复事件、同键不同载荷、取消不支持和取消晚到。
8. 验证旧DocReader未启动时无后台误调用；替代解析缺失有明确不可用提示。
9. 回归WeKnora原登录、普通Agent、会话、SSE和审计；平台模式不得从旧兼容分支绕过。

未决阻塞：服务凭据方案及委托TTL/撤销；G/C范围协议；引用兼容与原子快照规则；审计可靠性；执行原子幂等受理与取消；C1替代解析。F3完整撤回/回滚、G3、通用Workflow、长期记忆仍不自动纳入。

配套包含OpenAPI 3.1 JSON、18份正向样例、负向校验脚本、7张Mermaid图源码及固定提交来源记录。校验只验证结构、引用、样例和指定规则，不代表API已部署、Go/Python已构建、真实授权或端到端已通过。Mermaid源码另附，未声称已完成渲染验证。

## 附录：关键真实源码

- [会话、聊天、停止与续流路由](https://github.com/Jacksonhuf/WeKnora/blob/cbdcebabf48c5ee2d6868b370326aa8341703f62/internal/router/routes_chat.go)
- [Go依赖装配与DocReader客户端](https://github.com/Jacksonhuf/WeKnora/blob/cbdcebabf48c5ee2d6868b370326aa8341703f62/internal/container/container.go)
- [文档处理与解析调用](https://github.com/Jacksonhuf/WeKnora/blob/cbdcebabf48c5ee2d6868b370326aa8341703f62/internal/application/service/knowledge_process.go)
- [Agent运行配置](https://github.com/Jacksonhuf/WeKnora/blob/cbdcebabf48c5ee2d6868b370326aa8341703f62/internal/application/service/session_agent_qa.go)
- [工具目录与注册](https://github.com/Jacksonhuf/WeKnora/blob/cbdcebabf48c5ee2d6868b370326aa8341703f62/internal/application/service/agent_service.go)
- [工具结果投影与持久化](https://github.com/Jacksonhuf/WeKnora/blob/cbdcebabf48c5ee2d6868b370326aa8341703f62/internal/agent/tools/persist.go)
- [Semantica专业服务源码](https://github.com/Jacksonhuf/semantica/blob/1e14db0af8d78890b9a1513b49bef264cbb59e9b/semantica/server.py)

Semantica的Explorer共享API Key、图会话和stdio MCP不直接等同平台多租户业务服务；其SPARQL路径不等同Ontop；PolicyEngine不代替G1。继续按V0.2记录的薄封装与边界改造，不将上游能力名称改名后当作接入完成。

### 对话历史兼容扩展（第七轮）

消息读取`GET /api/v1/messages/{session_id}/load`新增可选`before_message_id`，与`before_time`互斥，仅接受本会话的消息ID。保留`success/data`，增加`has_more: boolean`及`next_before_message_id: string|null`。默认20条，`limit`限定1–200；无效游标/时间/数量400。`before_time`按真实时间比较，ID游标按保存顺序向前读取，继续执行现有授权与脱敏。

会话详情可加`include_messages=false`，只读元数据，不在详情响应中加载历史，默认行为保持。会话目录`GET /api/v1/sessions?app_id=...`校验当前应用使用权，缺app_id返回400，无权403，其他企业应用404。

### 授权写入兼容语义（第八轮）

创建授权仍返回200与原Grant结构；同企业、主体类型/ID、资源类型/ID、操作和范围均相同的有效授权，在事务内复用原grant_id，不重复写authorization.grant事件。主体和资源归属在同一事务内复核。重复撤销本企业已撤销记录成功但不重复写authorization.revoke事件；撤销后重新授权创建新记录并保留历史。现存重复记录不自动合并。

### 目录分页与版本约束（第九轮）

GET /api/v1/cognitive/selectors/assets和/selectors/services接受既有query、cursor、limit。代理按v0.3转发到内部发现接口：query至多256字符，cursor至多2048字符，limit为1–100；无效参数400且不请求上游。服务channel由平台固定为INTERNAL_APPLICATION，cursor保持不透明。

应用service_refs仍为原结构，但同一service_id只能出现一次，保存草稿或发布检查发现重复返回400 INVALID_REQUEST。选择不同版本需显式替换原版本，不改变其他服务引用。此约束与受控服务工具按service_id查找发布引用的既有执行方式一致。

### 治理列表检索与分页（第十轮）

GET /api/v1/cognitive/governance/{audit|exceptions|usage|grants}新增query、limit、cursor，默认20条，最大100条，next_cursor为末页null或下一页不透明定位游标。每次读取仍检查管理员与企业归属；游标绑定企业/列表/筛选条件，不作为授权依据。

audit支持outcome，exceptions/grants支持各自status，usage支持unit；除grants外支持RFC3339格式的from_time/to_time（包含边界）。query最长256字符，范围或筛选无效、条件改变后复用游标、定位项不再匹配时400；需刷新重新读取。搜索包含request_id及执行/用户/应用/资源标识，结果按接收顺序由新到旧，不提供跨单位汇总。原全量响应改为分页后，调用方需继续消费next_cursor。

### 配置版本与隔离（第十一轮）

GET /api/v1/cognitive/settings/{section}新增revision。PUT原values结构保留，新增可选expected_revision；产品UI必传，冲突409 VERSION_INCOMPATIBLE并保持原配置。成功返回values/revision；省略版本的旧客户端仍可写但不受并发保护。

profile只接收display_name，general只接收language/timezone/density，public只接收notice；其他分区仍只读。配置按企业/个人范围隔离，旧公共键仅企业42可回读，旧个人键需验证账户企业归属，首次保存写入新键；实际写入及审计同事务，新版本不因值改回而复用。/me.name可使用显示名称，身份ID、企业、角色和范围不变。

### 应用编辑与发布确认（第十二轮）

草稿PUT继续提交点击时快照与expected_draft_revision；成功审计application.draft.save与草稿版本同事务提交。客户端保存期间新增的修改保留为未保存状态。

发布检查继续使用check_id、draft_revision、valid_until；客户端绑定本地快照和expected_current_release_id，过期或本地配置变化后要求重新检查。POST发布仍由服务端校验所有者、当前版本、当前发布与期限。客户端不能把网络失败解释为未提交，不自动重复发布，需核对服务端历史。没有新增接口或字段。

## 对话历史管理补充（2026-11-16）

以下是F/G前后端接口增量，不新增A–E调用。

| 方法与路径 | 参数 | 返回与约束 |
| --- | --- | --- |
| `GET /api/v1/sessions` | `app_id`必填；`query`可选，去空格、不区分大小写标题子串，最多256字符；`limit`默认20、1–100整数；`cursor`可选 | `{items,next_cursor}`；只返回当前租户、当前用户、指定可用应用的会话元数据，messages=null。按最近活动降序，同时间按session_id降序。终页next_cursor=null。上述参数不可重复。 |
| `PUT /api/v1/sessions/{id}` | JSON `{title,expected_revision}`均必填；标题trim后1–80 Unicode字符 | 返回会话元数据；版本冲突409；无权应用403；非本人/跨租户404。标题、随机新版本、自定义标题标记与session.rename审计同事务提交；真正无变化不写新版本/审计。 |
| `POST /api/v1/cognitive/apps/{app_id}/sessions` | 既有可选title，trim后最多80字符 | 空标题默认“新对话”；自定义标题受保护；新增created_at/updated_at/revision元数据。 |
| `GET /api/v1/sessions/{id}` | 既有include_messages=false支持保留 | session新增revision与可用的活动时间；旧记录不伪造创建时间，最近活动从有效消息时间回填到响应；旧标题派生确定性初始版本。 |

游标绑定租户、用户、应用、规范化query与过滤后元数据快照，不是授权凭据；每次请求重新检查权限。列表在翻页前发生标题、活动或成员变化时返回400并提示刷新，客户端保留已显示页且不自动拼接新快照。游标不保证历史快照可持续读取。limit可变更。历史标题不包含消息内容搜索。

首次聊天仅在默认标题且非自定义时生成标题并变更revision；后续消息追加只更新updated_at，不引起重命名冲突。用户已改标题不会被首次聊天覆盖。重命名冲突保留输入，关闭窗口并刷新列表、重新打开后才能保存；不会自动覆盖服务端。


## 数据库选型补充（2026-11-16）

F/G生产关系数据库确定采用MySQL，与A—E技术选型统一。现有前后端及跨服务HTTP路由、参数、身份/委托、资源权威及事件幂等语义不变。双方独立逻辑库、账号与迁移所有权；不以共享表/跨库直连替代契约。本次不新增MySQL运行接口，现有PostgreSQL验证实现也不等于MySQL已接入。目标与验收见[数据库选型决议](../architecture/fg-database-decision.md)。

## MySQL v2审计查询实现补充（2026-11-16）

GET /api/v1/cognitive/governance/audit的参数、错误信封、游标及返回结构不变。MySQL v2改为租户/sequence_no范围分批读取，管理员权限与历史空租户映射保持；搜索/结果/时间仍使用原Go语义。v1游标可在相同条件下用于迁移后的v2列表。新增事件不改变已定位游标之后的旧页；未知或不可访问锚点400要求刷新。稀疏筛选仍可能扫描多批，超时返回错误而非不完整成功列表。

审计SQL筛选补充（2026-11-16）：MySQL v2将outcome和可表示的UTC时间范围作为SQL候选条件，原Go筛选作最终复核；参数、游标、错误和响应结构不变。DATETIME微秒桶与NULL候选不会替代原始事件时间的纳秒/时区判断，历史日期继续可查。不改变事件接收契约，也不新增数据库迁移。

## 应用模板复制的兼容扩展（2026-11-17）

既有 POST /api/v1/cognitive/apps 保持路由与原字段；新增可选 expected_template_revision，绑定用户预览的模板草稿。新界面在 TEMPLATE 模式始终提交此字段。

| 字段 | 类型 | 约束 |
|---|---|---|
| creation_mode | string | 既有 BLANK 或 TEMPLATE |
| name | string | 既有非空，最多80个Unicode字符 |
| description | string | 既有业务描述 |
| template_id | string | 既有 TEMPLATE 来源应用标识，同租户且当前有构建权限 |
| expected_template_revision | string，可省略 | 新增；提供时仅用于 TEMPLATE，且非空；对应 GET 应用详情的 draft_revision |

服务端在创建事务中先检查来源存在/租户，再比较模板草稿版本并复制配置、插入新应用。版本不符返回409 VERSION_INCOMPATIBLE，不创建应用；未知/外租户来源404，非法版本字段或用在BLANK时400，非构建角色403。省略或null保留旧调用语义：复制事务内当前模板草稿，不提供预览版本保证。

成功响应仍为新 Application：独立 app_id/agent_id/draft_revision；name/description使用输入，其余配置复制来源草稿；无当前发布、历史发布、会话或授权继承。该变更不涉及 A–E 内部 HTTP 契约、服务版本或数据库 schema。

模板目录通过已有 GET /apps?purpose=MANAGE&limit=100 按原游标完整读取，独立于管理页搜索和分页；选择后 GET /apps/{id} 获取版本与预览。409要求刷新预览后重新确认；网络/5xx/无效成功响应阻止直接重提，先刷新应用列表核对。接口尚无创建幂等键，不宣称跨重试、跨进程精确一次创建。


## 2026-11-24 实现补充：普通执行恢复授权（R14）

适用于D/E `POST /internal/v1/execution-requests/lookup` 不含async_task_id的分支。
请求operation为DIRECT_EXECUTION或SERVICE_EXECUTION；idempotency_key为1—256字符，
request_digest为sha256:加64位小写十六进制。沿用execution_recovery身份用途。

| 条件 | HTTP及结果 |
|---|---|
| 本主体不存在对应完成记录 | 200 UNKNOWN，safe_to_resubmit_same_key=false |
| 可信记录归属不匹配、缺少主体或资源动作绑定 | 404 ASSET_UNAVAILABLE，不返回历史结果 |
| 当前资源权限撤销 | 403 AUTHORIZATION_DENIED |
| 已授权但摘要不一致 | 409 IDEMPOTENCY_CONFLICT |
| 参数格式无效 | 400 INVALID_REQUEST |
| 已授权且摘要一致 | 200 COMPLETED及原结果，不重新执行业务 |

服务恢复检查service.invoke；直接指标恢复检查execution.invoke及asset.context.read；
纯输入规则恢复检查execution.invoke。资源ID与动作取自执行时保存的可信记录，
不采用恢复请求携带的资源或主体。普通恢复不使用调用方execution_id/service_execution_id
提示来查询取消意图。旧记录无可信关联时不自动认领、不建议换键重放，需人工核实。
async_task_id分支继续按异步任务归属及当前服务授权恢复，本补充不改变其Schema。

FGX-14入口在认证后校验operation、idempotency_key与request_digest核心字段；为兼容
现有异步与恢复调用，另校验可选的async_task_id、execution_id、
service_execution_id。async_task_id必须匹配`atask_`加24位小写hex，提示ID须为
1—128字符；其他未知字段拒绝。非法请求在恢复或异步任务查询前返回
`INVALID_REQUEST`。普通lookup仍不得使用调用方execution_id提示进行授权或结果选择。

FGX-14的UNKNOWN成功响应通过ExecutionLookupResponse Schema，DeError及普通Exception
返回固定安全错误信封。该入口现按通用协议强制合法X-Request-ID：认证后、请求体校验
及恢复/异步任务查询前，缺失、超长或含非法字符的请求ID返回INVALID_REQUEST固定
错误信封。Go公共认知客户端已统一生成该请求头；Python异步、恢复、取消关联和订单
测试调用方均已同步。请求ID只用于追踪，不作为身份、授权或恢复凭据。


## 2026-11-24 实现补充：执行取消可信授权（R14）

适用于D/E FGX-15与FGX-16两个取消入口；沿用execution_cancel用途与原请求头。
取消前必须找到可信完成记录或带完整绑定的进行中服务记录，校验完整主体并重新判权。
授权规则复用普通恢复：直接指标检查execution.invoke及asset.context.read，
直接规则检查execution.invoke，服务及所属子执行检查service.invoke。

取消请求在认证后先校验reason为1—256字符。当前Go stop还发送可选session_id与
message_id各1—128字符，D/E为兼容现链路接受这组字段，但要求二者同时出现并拒绝
单边字段或其他额外字段；正式
`CancelRequest`仍只声明reason且禁止额外字段，因此本兼容扩展保持OPEN，需联合
版本化契约后收口。非法取消请求不得查找记录、写意图或生成幂等响应。

FGX-15/16错误响应使用固定ErrorEnvelope，普通Exception返回安全INTERNAL_ERROR；
成功响应通过正式CancelResponse并经X-Request-ID门禁。取消入口在认证后、请求体和
执行记录处理前要求1—128位`[A-Za-z0-9_-]`请求ID；缺失或非法值返回INVALID_REQUEST。
响应只保留cancel_request_id、target_id、status和可选message，不允许兼容期
`downstream_abort_signaled`等额外字段。

| 情况 | 响应/行为 |
|---|---|
| 未知、跨租户/用户/应用、旧无绑定、错误入口的执行ID | 404 ASSET_UNAVAILABLE，无取消副作用 |
| 当前权限撤销 | 403 AUTHORIZATION_DENIED，已有取消缓存也不能绕过 |
| 已完成且有权 | ALREADY_TERMINAL，不执行也不新增用量 |
| 已授权的进行中服务，协作中止关闭 | ACCEPTED并保存取消意图；不表示已经终止 |
| 已授权的进行中服务，协作中止开启 | ACCEPTED并发送协作信号；不表示已经终止 |
| 同主体、同入口、同幂等键、同目标 | 重新授权后重放原取消响应 |
| 同主体、同入口、同键换另一个已授权目标 | 409 IDEMPOTENCY_CONFLICT |

旧缓存的CANCEL_RECEIVED/CANCEL_ACCEPTED投影为ACCEPTED，
NO_OP_ALREADY_COMPLETED投影为ALREADY_TERMINAL；旧额外字段不返回。无法映射的
旧状态、缺失或非法关联ID返回安全INTERNAL_ERROR，不以畸形成功响应放行。

取消幂等键按完整可信主体及入口计算哈希命名空间；不同主体和入口不共享响应。
旧未隔离的取消缓存不自动迁移。服务子执行ID可走直接取消入口，按所属服务判权，
协作信号指向所属服务执行ID。当前运行跟踪仅覆盖服务路径；未登记的直接执行不会被
臆测为可取消。JSON验证存储不等同生产多实例原子受理，崩溃残留和中断恢复仍待验收。

本地单进程实现对完整主体/入口/幂等键使用引用计数键锁，在重新授权和目标查找后，
串行执行replay、取消副作用和幂等响应记录。同一键并发取消不同已授权目标只能生成
一个目标响应，其余请求返回409 IDEMPOTENCY_CONFLICT并不得修改取消状态。无幂等键
时按入口与目标串行。该锁不等同跨进程/MySQL原子幂等，生产多实例仍需数据库门禁。


## 2026-11-24 实现补充：异步队列进程中断恢复（R14-1A）

在DE_FG_ASYNC_TASKS启用时，fg_api启动先取得数据目录的Linux文件独占锁，
再核对遗留PENDING/RUNNING；共享该JSON目录的第二运行实例启动失败，禁止并发恢复。
锁由已接收worker持有副本，应用退出后worker未结束也继续保护。

| 启动核对情况 | 持久任务状态与行为 |
|---|---|
| 存在完整主体、服务、摘要、执行ID均匹配的可信完成记录 | SUCCEEDED，恢复已保存结果；不重跑业务 |
| 无可信完成记录或关联不完整/不匹配 | FAILED，error.retryable=false，detail.recovery_required=true、safe_to_resubmit_same_key=false |
| 原来已经SUCCEEDED/FAILED/CANCELED | 保留终态，不重新写入 |

FAILED表示此任务无法继续管理原执行，不证明外部业务没有成功。客户端保留原幂等键，
lookup并核实提供方状态，不通过换键或重启自动重提。提交同键同载荷返回现有失败任务。
轮询、async_task_id恢复和提交重放仍执行归属与当前service.invoke检查，不因启动恢复放行。
未新增状态枚举，lookup继续返回FAILED及原错误，safe_to_resubmit_same_key=false。
启动前取消与worker认领在同一锁中提交，迟到worker不得重置CANCELED为RUNNING。
该范围仅为Linux单进程JSON验证队列；Go Turn/同步执行/生产多实例恢复另验收。

异步任务记录持久化为PENDING后，worker租约获取或线程启动失败不再遗留永久PENDING。
实现关闭已取得的租约副本，将同一任务记录写为FAILED/INTERNAL_ERROR，
retryable=false，detail.admission_failed=true、recovery_required=true、
safe_to_resubmit_same_key=false，并只返回固定安全错误信息，不回显原始异常。HTTP
受理失败不证明业务已经执行或未执行；同键同载荷重放返回该失败记录，继续要求核对原状态，
不自动重跑或换键。

异步RUNNING任务取消始终先保存取消意图，协作式中止仅作为后续可选能力：
CANCEL_RECEIVED表示意图已记录但未声称中止，CANCEL_ACCEPTED才表示已保存并发出
协作信号。按async_task_id恢复会带入任务已有的service_execution_id；IN_PROGRESS
等非终态响应可标注cancel_intent_recorded=true，但不改变任务状态或结果，也不作为
重放授权。意图存储失败返回INTERNAL_ERROR且recorded=false；中止信号失败返回
INTERNAL_ERROR且recorded=true、downstream_abort_signaled=false，不回显原始异常。

异步任务扩展的提交、轮询和取消三个HTTP入口均先完成服务认证与委托认证，再强制
合法X-Request-ID。非法请求不读取任务、不调用当前service.invoke、不创建任务或
写取消状态；合法请求ID只用于关联追踪，不替代归属、授权或幂等键。
三入口的未预期异常统一返回固定安全INTERNAL_ERROR，不返回异常类型、文本、堆栈
或存储细节。DeError保留既有错误码与HTTP分类，但HTTP响应只含
request_id/code/message/retryable，stage/detail不进入错误信封。


## 2026-11-24 实现补充：Go服务轮次只读恢复（R14-1B第一切片）

新增浏览器接口：POST /api/v1/sessions/{session_id}/recover，请求体为{}，
沿用会话登录与所有权检查。调用方不得指定主体、服务、幂等键或摘要；未知字段400。
当前用于validation-only供应链服务调用路径，不宣称模型驱动多工具轮次已完整恢复。

Go调用服务前，先持久化原Turn、发布、幂等键、请求摘要及消息关联。网络错误或中断后
保留恢复凭据和ActiveTurnID，后续新聊天409。恢复按原委托调用FGX-14，只查询不执行。

| 条件 | 行为 |
|---|---|
| 非本会话所有者/外租户 | 404，不调用提供方 |
| 应用或服务授权撤销 | 403，不披露结果 |
| 本Go宿主仍有执行、旧活动轮次缺可信凭据 | 409 REFERENCE_NOT_READY |
| lookup未知/未完成、无有效SUCCESS结果 | 409，保留待恢复状态，禁止重放 |
| 已确认原成功结果 | 200 state=COMPLETED、turn_id、message_id、safe_to_resubmit_same_key=false |
| 无待恢复轮次 | 200 state=NO_PENDING_RECOVERY、safe_to_resubmit_same_key=false，不查询或重新执行 |

完成消息、审计及已启用的outbox沿原事务提交；ActiveTurnID CAS保证并发恢复与原请求
不会各追加一次。恢复成功后继续流接口重放保存消息，不新增业务执行。停止接收仅取消
本地接收/按已有证据请求远端取消，不清除结果未知的服务恢复凭据。
原凭据只在服务端存储，不从浏览器会话读取、列表或重命名响应返回。
Go硬退出、模型多工具调用日志、同步D/E残留及生产MySQL/多实例另验收。


Go stop向D/E发起取消时，使用可信会话app_id、消息application_release_id和turn_id重建
委托上下文；取消幂等键固定为该assistant消息关联，重复stop不换新键。


## 2026-11-24 验证补充：Go强制退出后的恢复

在Linux Go子进程实际SIGKILL、D/E保持运行时，原服务轮次恢复协议已通过JSON/SQLite
四场景验证。提供方已保存成功结果但Go尚未收到时，重启只查询原键并完成原消息；
服务尚未转发提供方时lookup返回UNKNOWN，Go继续保留活动轮次并拒绝新聊天。
未转发只是故障注入条件，业务代码仍不将UNKNOWN视为“没有执行”。
MySQL schema5—9会话增量检测已纳入活动Turn和完整恢复凭据，不依赖UpdatedAt变化
触发写入。真实MySQL/多实例SIGKILL、模型多工具及硬件断电仍另行验收。


## 2026-11-24 实现补充：模型工具执行持久检查点

不增加新的D/E操作：仍通过FGX-05/06派发指标和服务。Go在网络请求前先持久化工具调用
ID、原幂等键、SHA256请求摘要、操作及资源，绑定原应用/发布/Turn/消息。
工具参数、模型凭据与原始返回不写入检查点；读取目录/资产上下文保持只读，不创建执行检查点。

| 检查点状态 | 语义 |
|---|---|
| STARTED | 调用身份已持久化，可即将发送或已经发送；不证明远端已受理 |
| RESPONSE_RECEIVED | 已收到HTTP响应，业务状态仍由原工具校验 |
| UNCERTAIN | 网络、超时、响应解析等失败，不能据此认定远端未执行 |

记录先写入失败则不派发；结果检查点写入失败也不继续模型工具派发。记录结果使用独立
有界上下文，停止接收不能丢掉先前已保存的STARTED。最多八个执行检查点，绑定/状态
改变必须满足同一次原请求；成功服务缓存命中不重复记检查点。
正常消息提交与清除PendingToolTurn处于同一会话事务；错误或中断保留活动Turn。
目前浏览器recover对于此模型检查点返回409 REFERENCE_NOT_READY，不自动选取最后结果
生成模型结论，不清除、不换键重跑。stop也不释放未知模型轮次；其他主体仍404。
该字段从会话读取/列表/重命名响应隐藏。原单服务验证路径的recover行为保持。
逐条工具lookup、模型续推理、真实模型/多实例恢复另行验收。


## 2026-11-24 模型工具原执行状态查询

新增 `POST /api/v1/sessions/{session_id}/tool-executions/lookup`，请求体严格为 `{}`。
只允许原会话所有者，并检查当前应用使用权限；其他用户/租户404。
浏览器不能选择调用、原发布、资源、请求摘要或幂等键，未知字段400。
服务端从持久检查点重建原应用/发布/Turn及 execution_recovery 委托，沿原操作、原键、
原摘要逐条调用 FGX-14。此接口只观察，不派发业务、不调用模型、不保存工具返回或修改会话。

| 字段 | 语义 |
|---|---|
| state | TOOL_EXECUTION_STATUS |
| turn_id | 原轮次ID |
| calls[].index | 该检查点内从1起的调用顺序，不返回内部调用ID/幂等键 |
| calls[].operation | SERVICE_EXECUTION 或 DIRECT_EXECUTION |
| calls[].resource_type / resource_id | 原SERVICE/ASSET资源 |
| calls[].checkpoint_state | 原STARTED、RESPONSE_RECEIVED或UNCERTAIN，不因查询改写 |
| calls[].execution_state | 提供方UNKNOWN或COMPLETED；COMPLETED仅表示有原执行记录，不表示业务SUCCESS |
| safe_to_resubmit_same_key / reasoning_resumed | 均固定false |

整个调用列表先校验可信绑定、唯一调用、原发布存在及当前资源权限，再查询提供方。
服务需service.invoke；指标需execution.invoke和asset.context.read。查询完再核对归属、
应用使用权限、活动Turn、完整检查点及资源权限，防止查询途中撤权或轮次变化后输出旧快照。
任何一个查询失败，整次返回错误，不输出部分结果。原键、摘要、模型凭据、参数和业务结果均不输出。
无模型检查点、凭据损坏、本宿主原轮次尚在运行返回409；当前资源撤权403；
提供方操作不符或非法状态502；损坏JSON由既有连接器归为503。上游授权/冲突等错误沿现有映射。

重复查询不会解除ActiveTurnID，不追加消息/用量/成功事件。即使所有调用COMPLETED，
原recover仍对模型轮次409，新聊天仍409。完成模型推理需要单独的可信模型上下文恢复协议，
不将最后一个工具结果当最终模型结论。同步D/E残留、多实例恢复和真实数据库仍另验收。


## 2026-11-24 同步D/E中断日志与取消边界

F/G联调进程启动时先取得同步执行JSON日志的Linux独占运行锁，再恢复遗留记录。
该锁不依赖异步队列开关；同步请求和已受理异步worker持有租约直到退出，防止旧工作
尚未停止时另一个实例把它标为中断。该实现限定单实例JSON验证部署，不提供生产水平扩展。

| 同步日志状态 | 语义与行为 |
|---|---|
| RUNNING | 当前运行中；按原授权允许既有协作式取消语义，但不承诺任意下游强制中止 |
| INTERRUPTED | 独占启动后发现的RUNNING/旧无状态记录，不能确认原结果；保留原主体、资源、ID |
| UNCERTAIN | 调用抛出异常且没有正常退出；不能认为业务未执行，保留原记录 |

同执行ID重复认领在进程内互斥；存在日志时不再次派发。认领后复查完成缓存，覆盖
“最初查无缓存、另一请求先完成、当前请求稍后认领”的竞争窗口。普通正常返回后移除日志，
异常保留UNCERTAIN；日志写入采用临时文件、fsync与原子替换，写入失败不丢弃旧完整文档。
无效JSON/结构阻止启动并保留字节；不据此进行自动删除或重放。

对未有可信完成缓存的INTERRUPTED/UNCERTAIN，服务原键重提及原目标cancel均返回
409 VERSION_INCOMPATIBLE，retryable=false，detail.recovery_required=true，
detail.safe_to_resubmit_same_key=false；cancel先检查原归属与当前资源权限，再拒绝，
不返回之前缓存的CANCEL_ACCEPTED、不记录新取消意图或发送中止信号。
非原主体404，撤权403。FGX-14同步lookup仍只依赖可信完成缓存：无完成记录为UNKNOWN，
safe_to_resubmit_same_key=false；不将中断日志推断为成功/失败或安全重试。
已有可信完成缓存时继续沿原键/摘要返回原结果；取消遵循既有完成记录语义与授权检查。
Go未知轮次继续保留ActiveTurnID，新聊天和recover不得据UNKNOWN释放轮次。

范围：本批覆盖同步服务路径；直接D执行的完整中断日志、模型上下文/续推理及生产多实例
恢复仍待验收。文件锁和原子替换不构成硬件断电完整性保证，不以重启状态识别代替业务补偿。


## 2026-11-24 直接D执行中断日志

POST /internal/v1/executions 在进入D handler前，复用同步JSON日志持久认领DIRECT_EXECUTION。
内部请求ID由原tenant/application/actor及幂等键确定，不含发布或Turn；与完成缓存归属一致，
换发布或Turn不能绕过未知原键的阻止。该ID只用于请求认领，kind=DIRECT_REQUEST，
不会冒充D3执行ID，不向调用方暴露，也不接受其作为executions/{execution_id}/cancel目标。
日志只保存主体、操作、资源/所需权限和状态，不保存工具参数或模型凭据。

请求仍需execution.invoke；BASIC_METRIC另外在首次派发和完成缓存返回前检查asset.context.read。
同键完成缓存先于业务派发返回；认领成功后再次核对缓存/摘要冲突，防止缓存读取与认领间的竞态。
仅在原完成结果成功写入FGX-14缓存后确认清除直接请求日志。D handler异常、非200返回或
完成缓存保存失败时保留UNCERTAIN；重启后RUNNING转INTERRUPTED，重复原键请求409
VERSION_INCOMPATIBLE，retryable=false，detail.recovery_required=true，safe_to_resubmit_same_key=false。
同进程同键同时提交只有一个认领，已完成同键仍复用原结果；不同主体/操作保持隔离。

FGX-14 lookup继续仅认可信完成缓存：没有完成记录就UNKNOWN，不因D平台库已有执行记录
推断可以恢复或重放。真实HTTP测试已覆盖D实际完成、但F/G缓存尚未保存时SIGKILL：
原平台执行数保持1，重启提交拒绝且lookup UNKNOWN，不拿不完整记录自动补造成功结果。
完成缓存的读—改—写现有原子替换之外增加进程内互斥，服务/直接请求并发完成不互相覆盖。
仍限定单运行实例JSON验证部署，直接D查询状态不等于模型续推理或业务补偿已验收。


## 2026-11-24 已完成模型答案的准备态恢复

PendingToolTurn增加服务端prepared_answer及disable_title。模型引擎正常完成、全部受控
调用已收到响应且工具原成功校验通过后，在提交消息前单独持久保存完整待提交assistant消息。
这会保存已经验证的最终模型文本、原权威result、执行/发布/Turn/消息ID及资源使用清单；
原ToolCallReceipt仍不保存工具参数、模型凭据、原始中间推理或完整工具输出序列。
与已有最终消息一样受会话租户/所有者及当前资源权限保护，不向会话/列表/改名响应输出准备态。

POST /api/v1/sessions/{session_id}/recover 仍严格接受{}。有prepared_answer时，只有当前
Go宿主没有执行中任务、原发布存在、用户/assistant/Turn/执行/成功result绑定完整、调用
全部RESPONSE_RECEIVED且资源使用清单覆盖原调用时，才提交原消息。提交前和消息事务内
均复核当前应用和资源授权；消息事务比较原检查点及ActiveTurnID，防止并发完成或状态变更。
准备态一旦写入，不再接受该轮次的工具检查点更新。

| 情况 | recover行为 |
|---|---|
| 所有者/租户不符 | 404 |
| 应用或任一结果资源权限撤销 | 403，不展示结果、不清除准备态 |
| 原发布删除、检查点被改变 | 409 VERSION_INCOMPATIBLE |
| 无准备态、原工具未确认、消息/结果绑定不完整 | 409 REFERENCE_NOT_READY，禁止业务重放 |
| 可信准备态完整 | 200 COMPLETED，原turn_id和message_id；reasoning_resumed=false、safe_to_resubmit_same_key=false |
| 已完成后重复recover | 既有NO_PENDING_RECOVERY，不重复消息/审计/业务/模型 |

此恢复不请求D/E lookup或业务执行，也不请求模型；可以在模型注册表为空时完成。
原disable_title在恢复中保持，原发布与当前发布可不同但必须仍存在。完成后沿原消息/审计/
已启用outbox事务清除准备态。停止接收、原模型工具结果未知时的行为保持。
MySQL关系会话的比较覆盖准备态，事务快照深拷贝prepared_answer、资源切片和result字节；
SQLite兼容SQL落盘及真实MySQL schema5专项分别维护，不将前者当真实库验收。

该能力只提交已经完成且保存的答案；未完成模型推理、只留下工具结果或旧无准备态记录，
不能据此续推理，也不能把最后一个工具结果当模型最终结论。此类上下文持久化和恢复仍待开发。


## 2026-11-24 工具结果之后的受限模型续答

仅在全部业务工具已成功验证、原请求日志完整且下一次模型请求前，F/G保存Version=1的
ModelContinuation：原普通文本消息序列（含工具参数/已授权工具输出）、权威最后结果、
原执行ID、资源清单、已派发调用数。该内容属于服务端会话私有恢复数据，不从读取/列表/
改名响应输出；不保存模型API凭据。专用reasoning_content、reasoning_signature、provider
metadata、图片/多模态及不完整工具配对不支持此恢复，不截断/丢弃后冒充完整上下文。
不能保存时不发起下一模型请求；不支持的协议则清除旧续答边界，原正常引擎执行不变。
新业务调用在STARTED事务中先清除旧Continuation，UNKNOWN不会持有可重用的过期边界。

recover仍请求{}。PreparedAnswer存在时优先沿原提交恢复，不调用模型；否则满足可信
Continuation和全部原RESPONSE_RECEIVED记录时，可进行一次工具禁用的最终说明请求。
请求使用原发布的model_id及当前服务端凭据，保留原消息/发布/Turn/资源，不重新启动
AgentEngine、不向D/E请求lookup或业务执行。消息上下文发出前检查原所有者、当前应用及
所有使用资源权限；提交前再次在事务中检查授权和原检查点。返回模型工具调用、截断、
错误流、未结束或空答案均拒绝，不执行工具。允许模型说明当前数据不足，不保证其总能完成结论。

| 限制/状态 | 行为 |
|---|---|
| 同宿主仍有原请求/恢复 | 409，阻止并发模型恢复 |
| 原发布/当前权限/上下文不符 | 沿既有404/403/409，不发模型请求 |
| 每次恢复 | 模型请求前持久递增resume_attempts，最多3次；模型配置缺失/失败也消耗该次尝试 |
| 模型请求 | 最多8192完成token、60秒、无工具定义；客户端可能省略无工具时的tool_choice字段 |
| 请求模型进一步工具调用/输出不完整 | 503，保留上下文，不派发新工具 |
| 达到尝试上限 | 409，无模型/工具请求；无浏览器清零或换键重跑入口 |
| 最终说明成功 | 先保存PreparedAnswer，再同事务提交原消息/审计；COMPLETED，reasoning_resumed=true、tools_enabled=false、safe_to_resubmit_same_key=false |
| 准备态已保存但消息提交失败 | 后续recover优先提交原准备态，不再进行一次模型说明 |

原disable_title保持。续答期间原上下文改变则409；撤权则403，不提交答案。
模型说明请求允许在明确恢复请求中重新推理，业务请求始终不重放；中断模型请求不构成
模型提供方计费去重保证。生产多实例的恢复租约/模型调用去重须另验收，本批保证消息CAS
且恢复路径没有业务工具执行器，不声称任意阶段重启/多轮工具继续/专有思考状态已支持。


### 2026-11-25 最终权限与历史边界核验

原模型实际加载的最近20条历史消息，其已跟踪资源依赖一并纳入本轮资源清单，续答前
复核这些历史权限；历史资源撤权时不能向模型再次发送已保存内容。模型输入中的旧版本
assistant消息如缺少完整授权来源，则替换为来源缺失占位内容，并禁用该轮次的续答快照。
检查点保存失败后，原模型客户端的后续重试同样拒绝，不能绕过持久化门禁。


## 2026-11-25 受限续答的持久恢复租约

在ModelContinuation续答尝试递增事务中，同时保存原轮次的resume_lease_id和
resume_lease_until_unix_ms（90秒租约）。原恢复请求在本宿主运行表之外，还检查事务
共享存储的当前租约：有效租约返回409，不发模型请求、不消耗下一次尝试。原有最多3次、
单次模型60秒/8192token限制保持；租约期大于模型请求上限，但不是外部模型计费幂等承诺。

只有租约为空或完整且已到期时才可认领新随机租约ID。ID或到期字段缺失、到期非法时
保守409，不能把损坏记录当空闲。到期接管同时消耗下一次预算，不清零尝试次数。
模型返回后，保存PreparedAnswer事务比较完整原检查点、尝试数、租约ID和期限，且拒绝
已到期旧租约。准备态保存成功时清除续答上下文和租约；后续只需提交原答案。

失败/取消请求用独立5秒上下文尝试释放租约，但只允许释放同所有者/租户/Turn下的原
租约ID。旧宿主迟到不能清除新宿主租约；释放写入失败保留原记录，后续等待到期处理。
新业务STARTED同时废弃旧续答上下文及租约，使旧恢复答案无法提交。
进程SIGKILL没有正常释放：重启后有效租约仍409，期满可用原上下文按新租约续答。
调用方仍只传{}，不能指定、清除或覆盖租约；会话读取/列表/改名不输出内部租约。

互斥依赖事务共享存储；本批分别以两个独立Store/Server共享SQLite验证，JSON仍仅用于
单宿主持久化，不支持各进程独立JSON缓存形成的多实例。MySQL关系会话字段落盘专项
维护但需真实DSN另验收。租约覆盖recover续答阶段，不等于原始聊天运行租约、任意工具
执行租约、混合版本部署或生产水平扩展已验收。


## 2026-11-25 原始聊天运行租约与恢复隔离

聊天认领ActiveTurnID时同事务生成Session.run_lease_id及run_lease_until_unix_ms，90秒期限。
原请求每10秒续期一次，续期写入使用5秒上下文，必须仍拥有同一Turn/租约且原租约未过期；
失去所有权或续期失败时取消原请求上下文。普通退出只释放自己的租约：有原工具/服务凭据
时保留ActiveTurnID，不能因接收取消或HTTP错误声称远端业务未执行。

模型请求前、业务STARTED/结果记录、模型边界快照、准备态和最终消息提交均复核原租约。
旧宿主租约到期/被接管后不得新增业务派发记录或提交迟到消息。已派发远端业务可能仍在
运行，原请求身份/UNKNOWN保护继续有效，本批不声称可强制中止任意下游。

recover在读取可信准备态或续答上下文前，先在事务中检查原聊天租约。有效租约409，
不调用模型、lookup或业务；损坏字段409。已到期租约只清除原运行所有权，继续沿原轮次
和凭据进行既有恢复/恢复租约认领，不换键重跑。无可信原凭据的活动轮次仍409，不自动解锁。
因此Go进程退出后不保证立即恢复，须等待原运行租约到期；测试可推进持久期限，生产无提前
过期/清租约入口。旧无运行租约记录沿已有保守行为处理，不能推断新旧混合版本安全。

另一宿主的stop不能直接清除持有运行租约的ActiveTurnID；本宿主仍可取消其接收上下文，
并按原已保存执行证据请求远端取消。会话读取、列表和改名响应隐藏运行租约；改名不修改
持久运行租约。MySQL增量比较纳入ID/期限，确保仅续期而UpdatedAt不变也会落盘。

本批以共享SQLite双宿主及实际Go/D/E进程验证。JSON仍仅单宿主；MySQL真实DSN、跨机
时钟、混合版本及业务整体多实例扩展另验收。租约与持久凭据共同隔离结果提交，不替代
跨系统业务事务、补偿或模型计费幂等。


## 2026-11-26：recover可证明的首次业务派发前中断

补充上一节的无凭据阻断规则：仅新宿主生成的内部租约ID
chat_journal_v1_<24位小写十六进制>标识“所有业务派发前均持久写入受租约保护凭据”
协议。该ID仍不向浏览器返回，无新DDL。未知/旧版本ID不推断同等保证。

POST /api/v1/sessions/{session_id}/recover，严格空对象请求、当前所有者及应用权限，
在同一个Session事务复核原Turn、租约过期及PendingServiceTurn/PendingToolTurn均nil。
全部满足才清除ActiveTurnID与运行租约，200返回：

```json
{"state":"ABANDONED_BEFORE_EXECUTION","turn_id":"原TurnID","safe_to_resubmit_same_key":false}
```

含义为原轮次没有取得任何业务派发凭据，已放弃；不表示原模型网络请求未消耗额度，
也不授权沿原幂等键重放业务。恢复不调用模型、lookup或业务，无成功消息/用量事件；
用户可以发起新轮次。重复recover返回NO_PENDING_RECOVERY。有效租约、损坏字段、
未知版本或任何已有Pending记录不能通过此路径释放。原进程晚到仍按Turn/租约拒绝。

该证明依赖受支持的一致部署和可信存储，不能外推老版本/混合写入、跨机时钟或生产
MySQL多实例已通过验收。JSON仅单宿主，SQLite双宿主用于本次并发专项。


## 2026-11-26：真实D/E的资产上下文契约与就绪状态校正

POST /internal/v1/assets/context继续使用既有AssetContextRequest/Response，无Schema扩展。
asset_refs为1—20个仅包含asset_id的对象（字符串长度1—128）；level必填，可选SUMMARY、
STANDARD、EXECUTION_CONTEXT。缺字段、类型不符、未知字段、字符串简写及version字段
返回400 INVALID_REQUEST。AssetRef没有客户端版本锁定字段；不静默忽略请求版本。
响应不再含Schema以外的item.level，resolved_version保持服务端解析的版本。

真实D/E的chip-gap-metric目前仅有F/G验证目录上下文，没有受支持的正式指标执行桥接。
所有级别在rules/integrated模式均返回NOT_READY，usage_constraints说明尚未接通；
inventory-policy保持NOT_APPLICABLE。上下文回执不表示运行已就绪或执行已授权。
直接BASIC_METRIC目标chip-gap-metric返回503 CAPABILITY_UNAVAILABLE、retryable=false，
不调用D处理器、不认领执行日志、不生成缓存或业务用量。native D的其他指标未作改动。

授权仍先于资产上下文读取；授权通过后资产不可用404、撤权或回调不可达403，整批不签发回执。
该验证目录不是A/B/C生产资产生命周期接口；退役/版本锁定及回执消费另行联调。
mockae里的READY/指标成功仅为协议测试替身，不能推断真实D/E已接通。


## 2026-11-26：D/E事件outbox本地并发与恢复语义

不修改audit-events/usage-events请求或业务event_id；新增outbox_id仅为D/E本地队列
记录身份，不发送给G。队列旧格式在投递前持久分配该ID，独立flusher按快照投递，
回写时与当前队列合并；同event_id的新记录也不会被误删。网络期间允许并发入队。
入队、迁移及确认回写通过临时文件fsync+原子替换，失败保留原队列；损坏文件不清空。
outbox加载与入队同时校验事件/header JSON只含有限数值、嵌套不超过64层，
event_id和outbox_id不超过128字符；NaN、Infinity或过深结构使队列失败关闭，
不得继续投递，也不以清理队列方式掩盖损坏。

HTTP成功到本地删除之间退出可能重复发送原event_id和Idempotency-Key；G仍须按
既有事件身份去重。8次重试上限、退避、未来next_at和失败记录留存不变。
并发flusher调用直接返回0，不代表队列已空或投递已完成，须继续观察pending指标。
本次没有新增后台定时调度，重试触发仍沿既有接口调用路径。

适用范围为现有独占数据目录的单D/E运行实例；不支持多进程共享JSONL，不声称硬件
断电完整性、严格业务回执、远端消费或跨系统exactly-once。业务成功到初次入队的
事务缝隙、MySQL同事务及生产多实例仍需后续验证。


## 2026-11-26：D/E消费EventReceipt后确认发送完成

沿用现有EventReceipt，无Schema或G端点变更。D/E发送审计/用量事件时，只有HTTP200
且JSON对象恰含event_id、receipt_status，event_id等于原事件ID、receipt_status为
ACCEPTED或DUPLICATE才确认接收。空/坏JSON、错事件、缺/多字段、未知状态及202/204
不能确认。初次投递收到错误回执沿原事件入队；outbox重试失败保留原记录，按既有8次
上限/退避处理。业务event_id和Idempotency-Key不变，不新造事件以绕过接收去重。

收到合法DUPLICATE也可确认：它表示G已接收相同事件，避免响应丢失后的重复计量。
确认后仍通过本地原子回写删除队列记录；该回写前退出可再投同ID，由G去重。
EventReceipt只说明该接收端的接受/去重结果，不是其他下游已消费或跨系统exactly-once
保证。JSON/SQLite重开验证不替代真实MySQL、生产身份、多实例与消费环境验收。
每次outbox投递还生成新的安全`X-Request-ID`（`event_`+32位hex），用于关联本次
HTTP尝试；业务event_id与Idempotency-Key继续稳定，不因request_id变化而重造事件。


## 2026-11-26：完成审计/用量事件组先落盘再投递

D/E不再逐条直接发送完成事件，而是将同组AuditEvent、UsageEvent在一次本地原子
outbox提交中保存，再调用既有flusher尝试发送。两条事件内容/业务ID生成一次并落盘，
重启只投递保存的记录，不重新生成完成事件。请求/回执Schema与G接收端无变化。

任一入队写盘失败时，原队列保持完整，两条新事件均不发回调。成功入队后，单条
回调失败仅保留该条；若在整批确认回写前进程退出，两条可同时重投，已被G接收的
同ID事件按DUPLICATE确认，另一条正常接收。首次网络失败现在计入队列的8次尝试
上限，后续仍按退避触发。若flusher正忙，事件组已持久但本次可以不立即发送。

该原子提交只覆盖事件组文件，不包含之前业务执行的数据库事务或之后G接收事务；
业务成功到首次入队之间仍有窗口。生产MySQL、整体业务事务及多实例需后续验收。
继续沿用单D/E独占目录与调用路径触发重试，不新增后台调度或跨系统exactly-once保证。


## 2026-11-29：服务/直接执行完成事件与完成缓存两阶段恢复

服务成功以及直接执行SUCCESS后的AuditEvent/UsageEvent先在内存生成一次，与可信完成结果一起写入
完成缓存原子文档的`pending_completion_events`。完成缓存写入失败时不发送任何事件；
写入成功后才原子入队outbox。入队成功后立即清除待入队标记，再按既有flusher尝试
网络投递。

直接执行生成`execution.completed`审计事件与`CALL`用量事件，producer为D，审计
资源为`EXECUTION/{execution_id}`，结构以冻结AuditEvent/UsageEvent为准。
正式结果状态通过冻结`outcome`枚举投影：SUCCESS和EMPTY为`success`，PARTIAL为
`partial`，FAILED为`failed`；用量记录一次实际能力调用`count=1`。EMPTY表示能力
成功完成但无匹配数据，不表示数值0，也不把失败或部分结果伪报为success。
服务执行使用相同状态映射；只有在已有稳定子执行ID时才生成关联审计/用量事件，
缺少该ID时保留正式服务结果并等待该结果的可追溯语义，不伪造执行ID。
直接执行与服务执行完成事件的`correlation.turn_id`为可选字段；可信principal缺少
Turn时省略该键，不写入空字符串或伪造Turn，避免产生不符合ID约束的事件。

若完成写入后、outbox入队前进程退出，启动恢复和事件worker继续扫描待入队标记；
启动只负责持久入队，网络投递由worker或既有flusher执行，避免启动被外部回调阻塞。
若outbox已持久但清除标记前退出，恢复按`(kind,event_id)`跳过已有事件，再清除标记，
避免本地重复append；event_id和Idempotency-Key保持稳定。恢复过程不重执行E业务。
完成缓存健康检查同时校验待入队批的kind/event/event_id结构；损坏标记使完成缓存
和总健康明确UNAVAILABLE，不允许恢复流程静默跳过。
完成缓存、context receipt、中止信号、取消请求、取消意图、异步任务和in-flight
journal共用严格本地JSON读写：
拒绝重复对象键、NaN/Infinity、非字符串键、未知值类型和超过64层嵌套；非法写入
不替换原文件，损坏读取使对应健康检查失败关闭。
SQLite `de_task`、`de_evidence`、`de_service`和`de_release`的JSON列使用同一严格
加载/序列化器；任务回放、证据读取、服务定义和发布策略不再接受重复键或非有限值。
平台库健康使用只读URI，每张表最多抽样100行的JSON列，任一非对象根、重复键、
非有限值或超深结构均使数据库状态UNAVAILABLE；探测不创建或修复数据库。
业务场景库健康按当前数据源核对全部必需表：本地CSV使用单数表集合，上游模式
核对已映射业务表并允许缺少可选document补充表；任一所需要表缺失即UNAVAILABLE。
证据清理保留期只接受0—3650的显式整数；环境配置非法时F/G与原生API启动失败，
直接`d3.purge`调用也在访问存储前拒绝负数、布尔、小数和超上限值。
上游SQLite库强制重建使用同目录临时库，DDL、数据导入和可选文档表全部完成后
再原子替换旧库；中途失败清理临时库并保留上一份可用数据库。
本地CSV回退业务库同样使用临时库构建，全部表和CSV读取成功后才原子替换；
读取或建表失败不会删除上一份场景库。
角色策略、资产目录、冻结契约、bootstrap示例服务和审计JSONL同样使用共享严格
读写器，配置歧义或非标准数值在消费前失败关闭。
上游接入状态缓存使用同一严格原子写入；非法上游统计不会覆盖最近一次有效状态。
`/healthz`的`completion_event_recovery_pending`只返回待恢复批数量；完成缓存不可读时
返回null而不是伪报零。计数存在不使健康自动降级，实际投递状态仍以outbox和
completion_cache_status为准。D/E烟测要求该计数为明确零，避免恢复悬挂时全链仍通过。
outbox按`(kind,event_id)`去重时若已有事件内容不同，返回本地冲突并保留原记录与
待入队标记；同ID不同内容不能被静默跳过、覆盖或计作恢复成功。
完成缓存、同步执行日志、异步任务、取消请求/意图、中止信号和上下文回执照的私有
读/写入口均自带可重入进程锁，外层事务性调用通过RLock安全重入；Windows原子替换
不再依赖调用方恰好持有锁。

该两阶段保护当前覆盖服务执行完成、直接执行SUCCESS完成事件和D/E本地JSON完成缓存，关闭单机独占目录下
“业务完成写入与首次outbox入队”之间的事件丢失/先发后失败缝隙。它不是完成缓存、
outbox与MySQL业务库的单事务；直接执行非成功事件、其他业务事件、真实MySQL同事务、
多实例竞争、断电完整性和跨系统exactly-once仍需后续验收。


## 2026-11-26：入队后投递失败与业务完成结果隔离

完成事件组的首次持久入队仍是强制边界：失败不发送回调，异常继续交给业务完成流程
处理。成功入队后的尽力投递/确认若发生存储或队列读取错误，则保留原队列并记录
pending警告，不反向否定已经完成的业务结果；调用方继续写入原成功完成缓存。
完成缓存可用时同键请求只读缓存，不生成新事件或重执行业务。重启后队列仍沿原ID
重试，G可返回DUPLICATE，本地按原子确认机制清除。

这不保证真实磁盘故障下完成缓存也可写入：若其自身落盘失败，既有UNCERTAIN保护
仍生效。也不改变严格EventReceipt、8次上限/退避、首次入队事务缝隙、单D/E目录和
生产MySQL/多实例验收边界。只抑制成功入队后的已知投递/确认错误，不吞任意编程错误。


## 2026-11-26：D/E outbox健康快照与耗尽状态

GET /healthz增加以下只读汇总，原outbox_pending语义保留；业务事件/回执Schema不变。

| 字段 | 语义 |
|---|---|
| outbox_total | 文件内所有记录数，包含耗尽记录 |
| outbox_pending | 未达到8次上限的记录数，包含退避等待 |
| outbox_retry_ready | pending中next_at不晚于本次采样时间的记录数 |
| outbox_retry_waiting | pending中next_at晚于本次采样时间的记录数 |
| outbox_exhausted | 已达8次或以上的留存记录数 |
| outbox_delivery_status | EXHAUSTED优先，其次PENDING；无记录才CLEAR |

计数来自同一锁内快照；total=pending+exhausted，pending=retry_ready+retry_waiting。
ready仅代表到期，可能已有flusher正在发送；并非记录认领/远端消费状态。进程存活的
status=UP与投递健康独立，不能用UP或pending=0代替CLEAR。
队列读取/解析失败返回503 {"status":"DEGRADED","outbox_delivery_status":"UNAVAILABLE"}，
不提供伪造零计数；不包含事件、凭据、文件路径或原始异常详情。快照不改队列也不触发
重试。联调脚本要求CLEAR且全部五个计数明确为整数零，旧缺字段快照不能通过。

启用`DE_FG_ASYNC_TASKS`时，`/healthz`同时只读检查异步任务文档。文件损坏、
不可读、根节点非对象或任务记录非对象返回503 DEGRADED及
`async_task_store_status=UNAVAILABLE`；功能关闭返回DISABLED且不读取文件，
可用文档返回AVAILABLE。该探针不修复、重写或迁移任务，也不返回路径、任务内容、
凭据或原始异常。

`/healthz`还只读检查同步执行日志与可信完成缓存，分别返回
`sync_journal_store_status`和`completion_cache_status`。文件有效或尚不存在为
AVAILABLE；损坏、不可读、根节点非对象或记录非对象为UNAVAILABLE，并使总状态
返回503 DEGRADED。探针不修改文件，也不返回记录主体或原始异常。

取消幂等记录、取消意图与协作中止信号同样纳入只读健康检查，分别返回
`cancel_request_store_status`、`cancel_intent_store_status`和
`abort_signal_store_status`。执行上下文回执库返回
`context_receipt_store_status`；文件有效或尚不存在为AVAILABLE，损坏、不可读、
根节点非对象、记录/principal/versions/level结构错误或到期时间非法为UNAVAILABLE。
前三者要求记录对象、取消请求body如存在须为对象，
中止信号值必须为布尔；协作中止关闭时中止信号状态为DISABLED且不读取旧文件，
启用时结构不符或不可读才使总状态返回503 DEGRADED。健康探针
不改变取消状态或远端中止语义。回执健康探针只做内存校验，不清理或重写过期记录；
过期清理仅在签发或执行校验时发生。

D/E烟测在启动和SO1002全链结束都要求服务status=UP、outbox CLEAR且五项计数明确
为零；异步任务存储须为DISABLED或AVAILABLE，完成缓存、同步日志、取消请求、
取消意图、执行上下文回执库和平台数据库须为AVAILABLE，中止信号须为
DISABLED或AVAILABLE，
`completion_event_recovery_pending`须为明确整数零。字段缺失、类型错误或UNAVAILABLE
均阻止烟测成功，不能用outbox=0代替其他关键存储健康。

`/healthz`对平台SQLite使用`mode=ro`只读URI和有界`de_service`表探针，返回
`platform_database_status`。库缺失、损坏、不可读或缺必需表为UNAVAILABLE并返回
503 DEGRADED；探针不创建、修复或迁移数据库，也不返回路径或原始SQL错误。

集成模式还对实际业务SQL使用只读`customer_orders`探针，返回
`scenario_database_status`；优先UPSTREAM DB，否则本地CSV DB。规则模式为
NOT_REQUIRED，集成模式缺失/损坏/缺表为UNAVAILABLE并使总状态503 DEGRADED。
烟测在集成模式要求AVAILABLE，规则模式接受NOT_REQUIRED或AVAILABLE。


## 2026-11-26：D/E本机只读排障输出

新增本机脚本ontoexec/scripts/fg_outbox_inspect.py，不增加FGX HTTP业务接口；要求
操作者已有数据目录读取权限。--state可选EXHAUSTED（默认）、READY、WAITING、ALL，
--outcome可选success/accepted/denied/failed/partial/canceled，只匹配审计事件；
--limit默认50且为1—200，--offset为非负整数。JSON包含summary、采样时间、筛选状态、
outcome_filter、matched_count、items、offset/limit/next_offset。summary与items来自同一文件读取和
时钟采样。每条item只含outbox_id（旧记录可null）、event_id、kind、attempts、state、
next_at_unix_seconds；审计事件在字段通过正式枚举/长度校验时额外投影event_type、
producer和outcome，便于定位partial/failed未投递事件。用量事件不复制审计字段。
仍不透出事件主体、认证头、关联上下文或其他任意字段。

读取成功退出0，即使存在失败记录；不代表已投递，须查看summary和items。输入错误
或队列不可用时非零退出，队列错误stdout为空且stderr为固定无敏感提示，不回传文件
内容/路径/原始异常。缺文件返回空快照而不创建目录；目录路径/权限/解析错误不视为空。
检查不修改记录、不认领、不重试、不重置次数。跨页调用间队列可能变化，next_offset
不承诺稳定快照游标。既有health汇总与业务事件/回执Schema不变，目录故障返回503。


## 2026-11-26：可选D/E事件定时重试生命周期

环境变量DE_FG_EVENT_OUTBOX_INTERVAL_SEC为0—3600整数，默认0关闭；1—3600显式
启用定时消费原事件队列。首次tick在启动初始化完成、经过一个间隔后，之后每轮完成
再等待间隔。启动时读取，无效配置拒绝启动。业务事件/回执、health汇总和只读CLI
输出契约不变；health与CLI仍不会触发投递。

定时器与请求触发的flusher共享互斥，按next_at/8次上限消费原事件ID，不重放业务或
生成替代事件。每轮异常仅记录固定警告，队列保留。关闭取消等待，并在当前网络回调
结束后停止新回调；已完成回执仍按现有原子合并确认。线程持有运行锁副本，等待6秒
后若仍排空，不提前释放目录所有权。网络请求不是被强制终止，真实关闭时间可能更长。

本能力仅在既有单D/E独占数据目录内启用，不增加共享JSON多进程写入支持。默认0
保持既有请求/完成触发投递模式；开启不代表生产告警、身份轮换、MySQL同事务或
下游消费已验收，也不改变有限重试耗尽后的人工处置边界。


## 2026-11-26：FGX-10/12服务认证与历史队列迁移

FGX-10 audit-events、FGX-12 usage-events沿用既有ServiceAuth；每次事件HTTP请求
从当前进程COGNARA_SERVICE_TOKEN构造Authorization，不继承原请求的认证头或
X-Delegation-Token。只允许这两类事件目标，其他业务委托授权链路保持原契约。
生产更新服务配置通常须同步更新G/D/E并重启；本批不新增令牌热更新API。

新队列记录headers固定为空对象，保留旧格式键以兼容读取。旧headers在正常入队
写入或有效配置的投递准备中原子清理，清理落盘成功后才回调。业务event_id、主体、
重试次数和退避时间不因清理改变，G仍按原ID去重。迁移失败保留旧文件且不发请求。
缺少当前URL/令牌时不回退历史认证，不增加尝试次数；旧文件直到后续有效路径才迁移。
只读健康/排障不触发迁移。当前队列逻辑文件的清理不代表历史备份清理或生产身份
轮换平台已验收，R09企业SSO/JWT双身份不在本批交付范围。


## 2026-11-26：D/E事件单轮尝试上限

DE_FG_EVENT_OUTBOX_BATCH_SIZE默认20，允许1—200整数，无效值在初始化前拒绝
启动；配置变更须重启进程。前台触发与可选后台tick共享此限制，每次flush最多尝试
该数量事件，成功/失败均计入，未来重试和耗尽记录跳过。剩余记录不增加次数，保持
原ID供后续触发继续；完成审计/用量组已持久化也可能因旧积压而尚未回调。

不修改FGX-10/12主体/回执、health或只读CLI Schema。flush返回值仍为本轮成功数，
不是尝试数或全队列已排空证明。interval默认0仍关闭后台重试；未开启时需要后续
业务触发。批量仅限制尝试数，全文件读取、每请求耗时、吞吐/延迟SLO另行验收。


## 2026-11-26：G服务认证缺配置默认拒绝

G内部路由的ServiceAuth必须配置非空且非纯空白的服务令牌，并收到恰好一个
Authorization值，与既有Bearer格式完全匹配；不做空令牌回退，不接受重复认证头。
未通过返回既有401 AUTHENTICATION_REQUIRED，在存储访问/业务体解析前拒绝。
仅同一服务认证通过后才允许沿用合法X-Request-ID；该编号仍不是授权依据。

现有委托HMAC在签名密钥为空时不签发令牌（Sign返回空串），Verify拒绝；身份
introspect维持200 active=false，authorization/check维持401。认知HTTP客户端
缺服务令牌或签名密钥时本地失败，不向D/E派发。G镜像发送/回执探测缺服务令牌
也不发HTTP，不能当投递成功。该规则不是生产JWT/SSO方案，也未新增密钥强度
或轮换平台验收。审计/用量接收仅需服务身份，不因缺用户委托签名密钥被阻断。
既有JSON Schema、事件ID/ACCEPTED与DUPLICATE回执及业务权限边界不变。

D/E在identity/introspect成功后校验principal_context：tenant_id必须为1—20位、
首位非0且不超过uint64的规范十进制；actor_user_id必须为1—128字符字符串；
application_id/application_release_id/turn_id如存在也必须为1—128字符。直接、
同步和异步服务执行额外要求非空application_id。结构错误默认拒绝，不将数字、
数组或其他类型字符串化后用于owner key。该边界不等同共享SSO/JWT或生产撤销。


## 2026-11-26：浏览器演示身份默认关闭

Go API Server.AllowDemoIdentities零值false；受保护浏览器路由默认返回既有401
AUTHENTICATION_REQUIRED，不访问存储或解析业务体。服务凭据配置不启用此选项，
请求头/请求体也不能启用。cognara-dev在已有--demo检查后显式开启；测试夹具
需要显式设置。其他宿主若此前依赖隐式演示身份，必须调整装配，不能直接用于生产。

显式开启仍仅接受单个Authorization: Bearer <既有demo账户>，不接受裸账户字符串、
其他认证方案或重复Authorization值。该选项不赋予额外权限，不改变角色/租户映射。
内部ServiceAuth与浏览器身份独立；关闭demo不阻断合法审计/用量回调。公开健康/
就绪探针不作为身份配置或生产就绪证明。未新增SSO/JWT验证器、登录接口或身份
提供方，不把此选项命名为生产身份模式；既有响应Schema/下游委托协议不变。


## 2026-11-27：G对端事件HTTP请求期限

G镜像发送及回执查询每次使用10秒子context；调用方已设置的较早期限/取消继续
优先，结束后取消子context。既有ServiceAuth、原event_id/幂等键和回执含义不变。
响应体不完整/超时不作为送达成功，不等于撤销远端已接收的事件；后续重试仍沿
原身份，由接收端按既有策略去重。已有reconcile上层10秒聚合期限保持。

此限制适用于遵守context的标准net/http请求和响应体读取，不是业务执行取消、
全轮flush时限或整个队列排空承诺，不新增HTTP接口/字段或生产SLO。


## 2026-11-27：G镜像消费冻结EventReceipt

G audit.mirror发送端只在HTTP200、恰有event_id和receipt_status的单个JSON对象、
event_id与原发送审计ID一致、状态为ACCEPTED/DUPLICATE时确认DELIVERED。
重复JSON成员、未知字段、错误类型、多值/畸形JSON及超过1MiB的响应拒绝；不
跟随重定向（请配置最终对端URL），其他2xx也不是当前契约的成功回执。

不新增响应Schema或改变G接收权威。无效/错误回执保留原待投递记录并按既有
G退避路径重试；超时或回执错误不证明对端未接收，重试必须保持原event_id和
Idempotency-Key，允许对端返回DUPLICATE后确认。错误信息不透传对端正文/
任意字段。确认只表示对端回执，不代表所有下游消费或跨系统事务已完成。


## 2026-11-27：G投递回执查询与对账判定

GET /internal/v1/delivery-receipts/{event_id}沿用现有服务认证与查询响应
event_id/receipt_status=PRESENT/producer=G，区别于写入的ACCEPTED/DUPLICATE
EventReceipt。probe仅在HTTP200、原ID匹配及完整单个三字段对象时计matched。
未知/重复成员、错误类型、多值/畸形、超过1MiB或其他非404状态码计unreachable，
404计missing；不跟随重定向、不将对端正文放入错误信息。服务端响应未变。

对账异常在无缺口时按原规则恢复；已RESOLVED后新缺口重新OPEN并更新版本/
发生时间，ACKNOWLEDGED不被重写。错误回执不能使其恢复。对账是接收回执
观察，不重新投递事件、不保证所有下游消费；就绪降级仍需原配置显式开启。


## 2026-11-27：对账汇总与明细共用观察

公开对账响应的checked/matched/missing/unreachable/reconcile_alert与items
使用一次本地Outbox快照，对每条符合条件记录仅查询一次后共同生成。并发新增
记录留给下一调用；其他租户/其他kind排除，未投递/无引用为SKIPPED。原字段、
空items行为、认证/严格回执/10秒期限与异常规则不变。此为同一响应内的一致
观察，不承诺所有远端在同一瞬间读取，也不承诺跨调用快照稳定。


## 2026-11-27：取消投递与已知结果确认

G HTTP镜像flush在已取消时不开始存储/投递，每条派发前检查调用方取消。对已
尝试的回执/失败结果，用独立5秒持久化context合并；取消后不推进未尝试记录。
保存成功的delivered计数可大于0，同时仍返回调用方取消；保存失败不当确认，
返回零计数与存储错误。未改变HTTP/回执Schema、ServiceAuth或原事件幂等身份。
此为投递元数据确认，不是继续业务或强制取消远端已接收事件；后续仍沿原ID重试。

自动对账父context取消时不开始或发布新快照/改异常，避免不完整观测替换旧状态；
自身探测10秒期限与现有错误分类保持。持久化context期限依赖存储支持，不保证
强制中止文件写入、进程硬退出后的确认或整个flush/队列排空耗时。


## 2026-11-27：Go后台投递生命周期契约

内部Go入口StartOutboxWorker(ctx, interval)新增只读完成通道返回值。每次启动
分别持有通道；禁用、未配置PlatformURL或启动时已取消会直接关闭。宿主须保留
返回值，先取消ctx，再等通道关闭，最后关闭Store。已开始tick的投递元数据提交、
worker状态记录及自动对账调用退出之后才发出完成信号。旧式直接调用语句仍能
编译，但忽略返回值不能保证宿主关闭顺序；方法类型使用方需适配新增返回值。

无公开HTTP、事件回执、服务认证、租户/授权或跨模块写入权威变更。完成信号
不是投递成功回执，不清空所有PENDING、不保证下游消费或限时排空；硬退出及
底层永久阻塞不在保证范围。开发宿主已接入，正式宿主接入/生产SLO仍待验收。


## 2026-11-27：G后台MySQL租约结果与清理

内部RunWithOutboxWorkerLease沿用(ran, error)返回：GET_LOCK=0时ran=false且
error=nil表示明确占用；连接/查询错误或NULL/非法结果返回错误且不执行flush。
已获得锁后沿原连接，用保留context值但脱离父取消的5秒context查询释放结果。
仅RELEASE_LOCK=1视为清理确认；其余结果丢弃可能持锁的物理连接，并将清理
错误与callback错误合并。callback panic保留原传播，defer仍释放/丢弃连接。

worker只把明确占用记mysql_lease_busy；数据库故障记tick错误。若flush已提交
但释放失败，保留已提交delivered计数并返回错误，不伪报投递回滚。清理context
期限不是进程硬退出期限；不改变ServiceAuth、事件ID/回执、公开HTTP及跨模块
写入权威。SQL驱动夹具不构成真实MySQL或双实例验收。
