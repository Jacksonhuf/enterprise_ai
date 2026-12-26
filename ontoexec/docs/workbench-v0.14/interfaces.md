# P0-06 · D/E 接口差异与兼容清单

## 供应链 P2 · 本机记录及 F/G 验收入口

[发布与复验记录](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/supply-chain-P2-release.md) · [资产索引](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/supply-chain-P2-catalog.json) · [业务用例与期望结果 HTML](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/supply-chain-P2-business-cases.html)。6 项 FACTS 和 1 项 RESULT 指标已完成工作台绑定及回读，8 项规则比较已核对的输入。即时可用量不含在途，不能代替预计可用量。当前 B3.2 为两步核查方法，原六步作为扩展验收目标。F 经 A4 确认身份与输入，D 只接收结构化单能力请求。运行时复核授权、来源与批次，缺少证据即停止。真实应用调用与 D 执行回执另验，排程、分配、预测和评分待后续 E 专题。

## 查询专题 P1 · 交 F/G 评审

[P1-3 调用顺序及能力边界](P1-semantic-query.md)已按提供方验收结果更新。F/G 接入重点为双版本选择、游标续取、授权复核和可信步骤凭据。真实组件与隔离样本的验证范围见[验收记录](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/P1-3-acceptance.md)。

**复杂关联查询由谁拆分？** 建议 F 借助 A4 和 LLM 确定业务目标、路径和输出粒度。针对同一对象集合，D 接受一次结构化查询，由 C 核权并完成存在性过滤、主体去重和指定的多值展开。跨能力或正式前序依赖由 F 分步调用。缺少完整覆盖时不能用空结果证明不存在。

详见[工厂清单、报修明细、能力边界与 F/G 协作事项](P1-semantic-query.md)及[ABC 适配结果](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/P1-A4-provider.md)。P1-2 复用原单能力入口，显式选择 query_version 2 才进入集合查询。两条 D 适配通路已通过隔离验证。F 按粒度和回执分页，G 与受信范围提供方落实逐项许可和完整覆盖。旧请求与根契约保持原义。

## 已有提供方与交接记录

[D 专项三 · 跨步骤消费与专题验收](D3-execution.md)说明 V3 标量、带键结果、判定证据及 F/G 的协作边界。

[D 专项二 · 通用指标与正式规则](D2-execution.md)记录动态范围、按键分组、输入绑定和受信调用示例。

[D 专项一 · F 调用 A4、LLM 组织参数及 D 单能力执行](D1-execution.md)记录当前实现、调用样例、READY 和 Go 工具差异。

[P7-3 进程内增量](P7.md)使用受信 step 参数，按正式方法选择具体指标和规则。不修改外部任务信封、服务接口或 Go 契约。

[总体方案](README.md) · [ABC 对端差异](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/interfaces.md) · [根 API](../../../contracts/api/fg-ae-v0.3.json) · [运行兼容表](../../../contracts/api/fg-ae-runtime-compat-v1.json)

根 API 及 Go 调用端由 F/G 维护。D/E 维护 [任务](../../contracts/task_envelope.schema.json)、[结果](../../contracts/task_result.schema.json)、[授权决定](../../contracts/g1_decision.schema.json)、[服务定义](../../contracts/service_definition.schema.json)和内部实现。HTTP 外层与领域任务分别适配。源码可定位不代表已部署或已通过跨进程验证。

| 项目 | 现有接口与证据 | 目标差异、责任及反例 |
|---|---|---|
| J01 · DE-V1 | D/E 回调 G 的 POST `/internal/v1/identity/introspect`、`/internal/v1/authorization/check` | F/G 负责真实凭据、签名委托、用途和策略。D/E 验租户、真实用户、应用发布、授权范围、请求 ID。缺身份、回调不可用、撤销或上下文不一致拒绝。 |
| J10/J11 · 候选匹配 | [P1 验证](P1.md)中 [A4 Resolver](../../app/asset_resolver.py#L183) 已检查 B2 处理器及版本证据。[D1](../../app/d1.py#L121) 与 D2 拒绝错配。 | [内部匹配](../../app/b2_binding.py)未形成正式跨工程证明。拟由 D 说明能力版本与约束，ABC 核专业定义及获准依赖，在生效前汇合。禁止候选借用 execution 请求，未增加 URI。 |
| J11 · DE-V2 上下文 | F 读 POST `/api/a4/context-bundle`，D 通过 GET `/api/a4/assets/{asset_id}/context` 读 EXECUTION_CONTEXT | 保留旧调用。将请求与权威回读的资产、专业版本、摘要、激活修订逐项核对。Bundle v1 无法无损提供新表达时明确拒绝，不能将缺失理解为无依赖。 |
| J11 · DE-V2 数据 | D 通过 POST `/c2/v1/semantic-query` 和 `/c1/v1/graph-query` 访问受信提供方 | 核对实际部署、配置、call_id、scope_ref、分页、图方向和批次。RESULT/FACTS 的领域方法不自动成为 HTTP。正式调用不得退到演示适配或自由 SQL。 |
| J11 · DE-V2 执行 | POST `/internal/v1/executions` → [D1](../../app/d1.py) → [D2](../../app/d2.py#L107) | 区分 rules 纯输入规则与 integrated 能力。按目标正式绑定核对能力及 payload 引用，不能让同名或不同引用改变处理器。错用途、错粒度、缺绑定返回已有兼容错误，不能输出零或业务否定。 |
| J11 · DE-V3 | POST `/internal/v1/execution-requests/lookup`；GET `/internal/v1/executions/{id}/evidence` | 结果未知按原操作查证。证据读取需独立授权。复核 [D3](../../app/d3.py) 实际依赖与 D2 部分固定版本记录，区分定义版本和实现版本。相同键不同体冲突；重放先复核权限。 |
| J12 · DE-V4 发现 | POST `/internal/v1/services/discover`，INTERNAL_APPLICATION | 区分 application_configuration 和 application_turn。运行时检查当前应用发布、所选服务和调用权。验证旧发布、未选服务、撤权、合法访问。 |
| J12 · DE-V4 服务 | POST `/internal/v1/service-executions`；GET `/internal/v1/service-executions/{id}` | [E 调用](../../app/e.py#L455) 可见声明依赖及逐步目标；[回执](../../app/fg_service_invoke.py#L32) 有快照引用。须验证实际解析版本对所有步骤一致，不能只核声明摘要。退役、错误渠道及中途漂移均须验证。 |

## 交接与回退

- 输入记录正式目标、业务用途、单位、时间、粒度、键和来源，记录请求 ID 及约定幂等键。输出核对 execution_id、status、result、actual_dependencies、evidence_ref、error；E 另核服务版本、service_execution_id、dependency_snapshot_ref 和 step_executions。只交脱敏样本。
- 旧路径、严格 Schema 和错误形状保持兼容。增量先记录逐跳差异、对端修订、权限影响、旧调用样本和回退，再经双方评审。异步仅在使用时核对[异步约定](../../contracts/fg_async_tasks.md)。
- 先更新兼容提供方，消费方验证后再切换。若新匹配失效，停止相关新发布与调用，保留已确认的兼容路径和历史证据；严禁为恢复可用性关闭鉴权或切换 Mock。
