# BE-13 B3.2 与 A4 Context 契约

BE-13-1 保留本契约的 B3.2 入口和精确引用，将专业版本切换至共用存储并增加四类专业供给。见 [BE-13-1 契约](BE-13-1_b3_professional_asset_contract.md)。

Issue #390 的受信 HTTP 消费投影沿用本契约聚合能力，接口和示例见 [A4 Context Bundle 消费契约 v1](a4.context-bundle.consumer.v1.md)。

本方接口为 Python 模块化单体内公开应用服务。BE13-D01—D12 为 CONFIRMED。正式 G1、G2、F 和 D/E 联合适配为 PROPOSED / PENDING_PEER_CONFIRMATION。可信证据由调用装配注入，客户端只传业务选择器。

## B3.2 管理与生效

`domains.b_cognition.b32_service.B32Service(repository, access=..., references=...)` 使用 `Definition`、`Perspective`、`Step`、`ReferenceUse`。`object_id` 是独立专业稳定键，`B32_METHOD` 是 A1 绑定类型，`B3` 是 A2 分类，`B3.2` 是检索专业类型。A2 目录名和领域独立于 B3.2 定义的名称和领域，A3 保存 Owner。

| 方法 | 返回 | 边界 |
|---|---|---|
| `create(evidence, object_id, definition)` | `Snapshot(object_id, revision, digest, definition)` | 首版从 1 开始。同键、同首版摘要幂等 |
| `edit(evidence, object_id, definition, expected_revision=N)` | 新的 `Snapshot` | 只追加 N+1。同一 N+1 已保存相同摘要时幂等。其它版本冲突为 `WRITE_CONFLICT` |
| `get(evidence, object_id, revision=None)` | 有权快照 | 管理读取默认最新草稿 |
| `exact(evidence, object_id, revision, digest)` | 有权确切快照 | 摘要必须匹配 |
| `validate(evidence, object_id, definition)` | 内容摘要 | 校验结构、作者权限和真实目标版本 |
| `dependencies(evidence, object_id, revision, digest)` | `tuple[ReferenceUse, ...]` | 原始专业引用，仅管理或授权消费方使用 |
| `list(evidence, domains, query=None, after=None, limit=20)` | `(snapshots, next_object_id)` | 有权领域及当前管理快照，名称/别名匹配 |
| `history(evidence, object_id, after=0, limit=20)` | `(snapshots, next_revision)` | 已核验快照，按修订递增 |

专业动作使用 `b32.method` 资源，按对象、版本和专业领域校验 `b32.*`。未授权和查无对象统一抛 `AuthorizationDenied`。输入或存储错误使用 `B32Error.code`，包括 `INVALID_DEFINITION`、`REFERENCE_UNAVAILABLE`、`STORAGE_ERROR`、`COMMIT_OUTCOME_UNKNOWN`。在提交结果未知时可用同一预期修订和内容重试或读回；等价修订与摘要才构成幂等成功。

专业引用包含 `target`、`position`、`purpose`、`necessity`、`mode`。位置可为 `method`、`inputs`、`outputs`、视角 ID 或步骤 ID。B1 使用包身份、版本/摘要以及可选 IRI、语义类型和标注修订。B2 使用类型、对象、修订和摘要。C1 使用实际资源标识、修订和类型。`EXACT` 只接受精确有效版本。默认 `LATEST_COMPATIBLE` 在当前版本不同于声明时要求受信 `CompatibilityProof` 同时绑定原引用、实际引用和证据标识。既有 B2 表达引用维持原确切契约。

`AnalysisApprovals` 通过 `b32_reviews.read(evidence, object_id, revision, digest)` 读取 `MethodApproval`。A6 激活前检查精确审核及全部直接 `REQUIRED` 引用。示例装配可传 `formal=lambda evidence, use: formal_refs.resolve(evidence, use)`，由正式 A1/A6/B/C 权威提供事实。A6 生效后提交回调接入 `A4Service.maintain_projection`，复用现有 A2/A6 通知、投影代次和 `rebuild_projection`。

C1 参考通过真实 `C1Service.describe_resource` 读取。该接口只输出 `resource_id`、`kind`、`title`、`supply_mode` 和 `revision`。正式融合还要求 `resource_effectivity.read(evidence, resource_id)` 返回绑定实际引用的 `ResourceEffectivity`。缺少证明时正式参考拒绝。A1 绑定通过 `AssetService.find_by_professional_ref` 查询。供给仅有元数据，无凭据、物理位置、事实或文档正文。

## Discover 与多资产 Get Context

`DiscoverQuery(kind="B32_METHOD", prefer_kinds=("B3.2",))` 使用原检索算法、过滤、关联、参数格式和签名游标。正文段中可绑定专业引用的位置由组合入口核验，Discover 在专业文本投影中排除这些绑定段。已经校验的正式 B1/B2 版本可参与 B3.2 的授权检索关系。C1 直接 Discover 仍受 BE-12 的正式接线门控。`search_projection` 保留 BE-12 的 5 秒观察预算。

旧 `GET /api/a4/assets`、`GET /api/a4/assets/{asset_id}/context` 和对应 Python 方法沿用原默认、响应、`no-store` 及 400/404/503 和游标 409 语义。B3.2 在旧单资产 STANDARD 供给原协议中的专业摘要字段。新组合方法也支持仅请求一个资产，返回该资产范围内的专业正文。旧单资产仍使用 64 KiB、2 秒和既有限额。

`A4Service.get_context_bundle(evidence, ContextQuery(references, level=STANDARD, depth=1, include_related=False, budget=ContextBudget(), view=CONSUMER))` 仅供进程内使用。请求含 1 到 8 个明确主引用 `ContextReference(asset_id, exact=None, steps=(), perspectives=())`。范围 ID 仅用于 B3.2 STANDARD 或 EXECUTION_CONTEXT，同一资产的重复请求须使用相同范围。SUMMARY 仅供摘要与身份。GOVERNANCE 遵循旧接口的授权与状态语义，可按 ID 查看登记/停用摘要。专业正文仍须当前 EFFECTIVE，输入 exact 仅用于 CONSUMER。依赖深度为 0 到 2；B1 局部结构每单元最多 8 项；A5 普通关系由主要资产起始，授权后最多一跳，每个主要资产最多 8 条。C1 作为已声明专业引用消费。无新增 REST。

返回 `status`、`level`、`view`、`observed_at`、`depth`、`scope`、`completeness`、`limits`、`primary`、`contents`、`relations` 和 `followup`。内容项有 `reference`、`roles` 和适用时的摘要与 `professional`。关系保存方向、确切端点及权威，专业声明关系包含位置、目的、必要性及可披露兼容证明。未选择的条件依赖在端点和关系均有权时可供 `REFERENCE_ONLY`，F 可继续按需选择。B1 的 TTL 结构与有效标注分源，B2 保留指标/规则结构，B3.2 保留六组内容和已获准的步骤/视角。C1 使用资源修订与有效代次引用。预算上限为 24 个内容单元、64 条关系、196,608 UTF-8 JSON 字节和 15 秒，可以请求更小值。计时为同步调用前后检查，服务提供方另需 I/O 时限。

必需身份/依赖无权或不可核验时整体拒绝。A4 `INVALID_REQUEST` 用于错误形状，`RESPONSE_LIMIT` 用于必需供给超限，权威故障或观测差异可返回 `UNAVAILABLE`。可选部分按两次观测安全交集提供，绑定段随受限引用一并裁剪。获准补取的端点在 `followup` 中给出。在 EXECUTION_CONTEXT，每个有内容的资产可独立附 `execution`。没有现有精确兼容证明时为 `NOT_READY` 且 `references` 为 null。Bundle 仅代表已观测到的授权正式知识。

## F 确定性调用示例

```python
from cognitive_platform.domains.a_assets.a4_model import (
    ContextQuery, ContextReference, DiscoverQuery, ExactReference,
)

items = a4.discover(
    trusted_evidence,
    DiscoverQuery(query="订单履约及时性分析方法与路径", kind="B32_METHOD"),
)["items"]
# F 根据问题及授权搜索结果选定一项。此处演示明确的承诺调查范围。
selected = items[0]
request = ContextQuery((ContextReference(
    selected["asset_id"], ExactReference(**selected["exact_reference"]), steps=("S4",),
),), depth=2)
bundle = a4.get_context_bundle(trusted_evidence, request)
```

F 决定意图、主要资产、步骤、条件是否满足、Prompt、Token 和结构化任务。工具侧只把 `ContextQuery` 作为 Get Context 输入，系统装配提供证据。应将 Bundle 作为参考数据使用。G1 提供真实 User 与 Application/Agent 授权、应用实际资产范围、审核/撤销和有效性证明。维护证据、签名游标密钥及调用主体分开管理。G2 候选审计关联使用请求关联 ID、确切资产/专业/生效修订及处理结果，域外事件与存储交 BE-14 确认。

## D/E 与 BE-14

继续使用 [BE-08 版本和执行证据](BE-08_abc_integration_version_consumption_contract.md) 与 [BE-10 C2 公开契约](BE-10_c2_runtime_provider_contract.md)。D1 独立验证调用与实际数据范围，D2 使用现有五类结构化执行入口，D3 记录实际调用、配置和回执。E 根据已批准的固定步骤编排。C2 现有查询形状支持映射类、单个属性或一跳关系、受控 IRI 范围、分页和受限计数。完整 OTD 所需多字段多边、最新承诺和并列择取、跨期比较、分组、比率和空值语义未在本轮联通。BE-14 需联验真实 F/G1、审核与撤销、C1 正式有效性、A5/C2 正式配置与范围下推、D1/D2/D3 实际证据及 E 固定服务。候选签名及生产权限映射待对方确认。
