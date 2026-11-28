# BE-13-1 B3 五类专业管理及 A4 供给契约

此文件记录仓库内 Python 应用服务。与 F/G、D/E 的生产接缝为 PROPOSED / PENDING_PEER_CONFIRMATION。BE-13 的旧入口详见 [BE-13 契约](BE-13_b3_2_and_context_contract.md)。

## 专业身份与管理

| 类别 | A1 及检索 kind | 定义类型 |
|---|---|---|
| `B3.1` | `B31_EXPERIENCE` | `Experience` |
| `B3.2` | `B32_METHOD` | 既有 `b32_model.Definition` |
| `B3.3` | `B33_JUDGMENT` | `Judgment` |
| `B3.4` | `B34_DECISION` | `Decision` |
| `B3.5` | `B35_ACTION` | `Action` |

A2 业务分类为 `B3`，技术类型与 A1 kind 相同。专业主键为类别和 `object_id`，精确定位加版本与摘要。A3 Owner 继续独立管理。专业内容为结构化字段和限长自然语言；构建新定义时参见 `domains.b_cognition.b3_model`。四个新增类型的字段名称分别为：

- Experience 的 `background`、`insights`、`applicability`。
- Judgment 的 `questions`、`scenarios`、`evidence_basis`、`reasoning`、`conclusions`。
- Decision 的 `questions`、`scenarios`、`factors`、`evaluation`、`principles`。
- Action 的 `situations`、`objectives`、`recommendations`、`constraints`、`implementation`、`risks`。

四类均含基本定义和来源限制字段。

`B3Service(repository, access=..., references=...).for_kind(kind)` 返回共用类别服务。调用者提供受信 `evidence`，业务输入提供定义、对象键及选择器。B3.2 的实际 facade 签名及既有 `Snapshot` 保持。新增类别用含 `kind` 的 `ClassifiedSnapshot`。

| 方法 | 结果 |
|---|---|
| `create(evidence, object_id, definition)` | 首版快照。相同首版摘要幂等，同键异内容冲突 |
| `edit(evidence, object_id, definition, expected_revision=N)` | 追加 N+1。等价后继重试幂等 |
| `get(evidence, object_id, revision=None)` | 确切或当前管理快照，允许相符管理权限的草稿 |
| `exact(evidence, object_id, revision, digest)` | 匹配摘要的确切专业快照 |
| `validate(evidence, object_id, definition)` | 校验类别、专业内容和真实引用后产生摘要 |
| `dependencies(evidence, object_id, revision, digest)` | 确切版本声明的 `ReferenceUse` 序列 |
| `list(evidence, domains, query=None, after=None, limit=20)`、`history(evidence, object_id, after=0, limit=20)` | 授权管理快照及可见分页锚点 |

B3.2 沿用 `b32.*`、`b32.method`、`b32/method/<object>`、版本与领域范围。其它四类使用 `b3.*`、`b3.knowledge`、`b3/<kind>/<object>`、其 `/version/<revision>`、`b3/domain/<domain>` 及 `b3/<kind>/catalog`。默认拒绝，无权与不存在同样举出 `AuthorizationDenied`。专业输入、冲突和存储错误继续使用 `B32Error`（资源内可用 `B3Error`），含 `INVALID_INPUT`、`INVALID_DEFINITION`、`INVALID_REVISION`、`WRITE_CONFLICT`、`STORAGE_ERROR`、`COMMIT_OUTCOME_UNKNOWN`。提交不确定时按同一确切版本或幂等重试读回。

## 真实依赖与正式审核

`ReferenceUse(target, position, purpose, necessity, mode, condition=None)` 支持 B1 包/确切 IRI、B2 已实现类型、`B3Reference(kind, object_id, revision, digest)` 和 C1 资源。B3.2 保留 `method`、输入/输出、视角和步骤位置。其它类型使用整项 `asset` 或实际专业字段名。新增类别的条件依赖需有参考条件。编写时查证目标类型、版本及权限，普通消费解析正式有效、授权的当前版本。EXACT 不更换版本，LATEST_COMPATIBLE 只有在受信证明绑定声明和实际版本时才采用新版本并返回其精确身份。

A6 B3 激活核对 `AnalysisApprovals`。B3.2 保留旧 `MethodApproval` 和提供方。新四类使用 `b3_reviews.read(evidence, B3Reference)` 返回 `B3Approval(reference, review_revision, evidence_ref)`。必需专业依赖按实际 A1/A6 及专业权威复核，拒绝在当前观察下形成的 B3 必需循环。标注和 C1 正式资源效力使用各自独立可信提供方。C1 供给脱敏元数据和引用。生效后通知 `maintain_projection`，旧的投影物理记录仍按当前权威复核。G1 双身份及应用实际范围、各专业和端点权限仍独立核验。

## Discover、Get Context 和 F 消费

旧 `GET /api/a4/assets` 及 `GET /api/a4/assets/{asset_id}/context` 的状态、no-store、签名游标及响应结构沿用。Discover 可用 `kind` 硬筛或 `prefer_kinds=("B3.5",)` 软偏好。专业来源页供给识别、业务字段、真实关系、版本及管理字段。绑定保护段由 Context 评估授权。旧 Get Context 的 `STANDARD` 仍为原结构专业摘要。

`get_context_bundle(evidence, ContextQuery(...))` 继续支持单主或多主、`SUMMARY`、`STANDARD`、`EXECUTION_CONTEXT` 及 CONSUMER/GOVERNANCE。专业正文保持各自字段组，受限引用绑定段随授权结果裁剪。B3.2 支持步骤与视角；其它四类请求该选择时为 INVALID_REQUEST。正文明示角色、端点、来源、实际版本、可见关系及 `followup`。默认深度一，最大二。扩展请求上限为 24 内容单元、64 关系、196,608 UTF-8 JSON 字节、15 秒。必要超限为 RESPONSE_LIMIT，主要/必要版本或权限失效拒绝，权威故障可返回 UNAVAILABLE。G1 受信注入、独立专业授权、同步前后观察和可选安全交集保持。缺 BE-08 确切运行证明时执行返回 NOT_READY。

```python
from cognitive_platform.domains.a_assets.a4_model import (
    ContextQuery, ContextReference, DiscoverQuery, ExactReference,
)

hits = a4.discover(
    trusted_evidence,
    DiscoverQuery(kind="B35_ACTION", query="重点客户交付异常应对建议", prefer_kinds=("B3.5",)),
)["items"]
choice = hits[0]  # 演示 F 对有权候选的显式选择
bundle = a4.get_context_bundle(trusted_evidence, ContextQuery((
    ContextReference(choice["asset_id"], ExactReference(**choice["exact_reference"])),
), depth=2))
```

F 负责意图、条件取舍、资产选择、分析路径、Prompt、Token、任务规划及解释。把专业正文作为参考资料处理。G1 接缝需确认生产身份、应用范围、专业审核及撤销、标注、C1 有效性、独立维护身份和游标密钥。G2 候选审计关联动作、请求关联 ID、确切版本和实际处理结果。

## D/E 与 BE-14

D1 独立验证授权、实际数据范围及结构化任务。D2 保持五类受控能力。D3 的实际证据和 G2 审计独立，E 固定服务继续使用已批准的编排。事实访问沿 A5 Mapping、D/C1/C2 专业链路。C2 当前受控形状限单类、单属性或一跳及有界范围。完整 OTD 仍需真实授权下的多字段多边、每单最新承诺及并列择取、跨期比较、分组比率和空值语义。BE-14 联验真实 F、生产 G1/审核、C1 正式资源、A5/C2 正式配置、D2 执行与 G2/D3 回执。
