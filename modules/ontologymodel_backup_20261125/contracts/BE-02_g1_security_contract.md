# BE-02 G1 内部安全契约

2026-11-19。依据 BE-02 V1.0 §6/7/10、CAP-032、产品 V1.1 §2/11/17、总体架构 V0.3 及工程参考 G-SEC-01—09、ENG-SEC/ENG-INT。默认拒绝及双身份为 CONFIRMED 原则；下列 Python 表达仅供本次内部工程使用，不冻结外部协议。

## 公开内部边界与可信来源

`g_governance.access_control.AccessControl.authorize(evidence, request)` 是本次实际接口。调用方传入不透明核验证据与 AccessRequest；默认没有身份/策略提供方，必定抛 AuthorizationDenied。仅构造 SecurityContext、填写 source 或身份字符串均不构成认证；接口不接受 authenticated 布尔开关，也不直接信任传入的上下文。

IdentityProvider.authenticate 负责验证证据并返回 SecurityContext（未知返回 None）；PolicyProvider.grant 对每一个必要 Principal、同一动作及目标资源返回明确 Grant（拒绝返回 None）。提供方是可信装配边界，不能从请求体/头、LLM 或任意客户端装配；BE-02 没有生产实现、没有路由装配。受控替身仅定义在测试文件中，以对象同一性核验证据。未来生产来源、认证协议及适配须另行确认，不能直接部署这些测试替身。

Principal 区分 USER、APPLICATION、AGENT、SERVICE；CallMode 区分 DIRECT 与 DELEGATED。直接调用须有 User 且无 Client；代表用户调用须有 User 及 Application/Agent Client。Service Identity 只用于底层连接，不能占据 User/Client。无用户后台 Agent 默认拒绝，生产规则 OPEN。

## 请求、约束和错误

AccessRequest 表达非空操作、精确目标资源与非空不可变范围引用集合。范围是无解释的不透明内部约束引用，不是行列过滤、业务角色、通配符或正式 Scope Schema。未知/空范围不可代表全量。Grant 必须绑定对应 Principal、相同资源与相同动作；请求范围必须包含在每一必要主体授予的范围内，任一方不足则整体拒绝。不做并集、部分成功或自动扩大，成功返回原请求约束供下游保留。授予范围由显式策略证据给出，本次不实现范围授予算法。

无提供方、无来源、缺任一身份/授权、动作/资源不符、范围未知/越界、仅应用使用权、显式拒绝、异常或已报告 TimeoutError 都 fail-closed。同步 Port 没有后台线程/计时器，尚不提供对任意挂起适配的取消能力；未来外部提供方必须具备经批准的有界调用及故障策略，本次不接外部组件。

InvalidSecurityContext 表示不满足技术上下文约束；AuthorizationDenied 表示未获准；InternalCallError 是内部调用失败基类，未建立 HTTP 映射。错误使用固定非敏感消息，不携带输入或提供方异常；提供方异常在捕获块结束后转为拒绝，避免异常链携带秘密。不记录证据、身份内容、范围或凭据。类型 repr 隐藏主体、来源、资源及范围，调用方仍不得主动序列化敏感数据。

## 实际访问准入与真实性

允许决定只证明当前内存契约条件成立，不执行查询、不证明生产身份或数据库过滤。下游若无法在 C2、图或文档实际访问点落实不可绕过的资源/范围约束，必须拒绝实际执行；禁止把约束对象当作已实施过滤。不能新增受保护业务入口直到可信生产身份、双身份授权、真实资源和数据拒绝测试具备证据。

BE-02 单元/契约测试只调用实际 G1 接口并显式注入测试身份/策略；企业 IdP/Token、后台 Agent、MySQL、Ontop、Neo4j、文档检索及真实权限 PoC 均 NOT_RUN。G2 审计存储、D3 证据、权限下推算法、REST 路径/Schema/HTTP 映射、版本兼容算法仍 OPEN 或未实现；WeKnora 集成 DEFERRED。BE-03/04/05 复用类型与拒绝边界，真实业务 Port 随消费者建立，版本不兼容/撤销不得静默降级；本次不测试尚不存在的版本算法。
