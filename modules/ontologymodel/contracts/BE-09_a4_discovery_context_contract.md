# BE-09 A4 资产发现与授权上下文

原路径兼容增强查询、带签名分页和精确专业引用。可选字段及装配要求见 [BE-12 契约](BE-12_a4_asset_discovery_contract.md)。

BE-13 为该入口增加已发布 `B32_METHOD` 的专业摘要，并在同进程 Python 服务内新增组合正文读取。原路径、默认层次与响应边界见 [BE-13 契约](BE-13_b3_2_and_context_contract.md)。

2026-11-23。依据 BE-09 V1.1、CAP-004、DEC-037、A-API-01—10、T-ARCH-07 以及 BE-02/06/07/08 公开契约。此契约对应当前后端。F、E 和外部 Agent 可持有 A1 的稳定 `asset_id`，并按权限即时取得 A4 视图。

## REST

| 操作 | 请求 | 成功响应 |
|---|---|---|
| Discover | `GET /api/a4/assets`。查询参数可选 `view`、`domain`（A2 业务领域）、`kind`（登记专业类型）、`category`、`technical_type`、`tag`、`status`、`limit`、`after`。 | `items` 和 `next_after`。条目含 `asset_id`、`kind`、`name`、`domains`、`categories`、`technical_types`、`tags`、`status`、`lifecycle_revision`。 |
| Get Context | `GET /api/a4/assets/{asset_id}/context`。查询参数 `level` 默认 `SUMMARY`，`view` 默认 `CONSUMER`。 | `level`、`asset` 以及所选级别的附加字段。 |

- `CONSUMER` 仅返回当前 A6 `EFFECTIVE`。`GOVERNANCE` 可按授权查看 `EFFECTIVE`、`INACTIVE` 或 `REGISTERED`（A1 登记且无 A6 事件）。治理模式也只在 `EFFECTIVE` 时提供专业或执行上下文。
- 当前资产适配为 `B1_MODEL`。`C1_RESOURCE` 和 `A5_MAPPING` 为既有 A1 种类，筛选时返回空，等待对应正式生效与可用性入口。C1 原始资源清单不进入目录。
- 排序为可见资产 ID 的固定字典序，页上限 20。用前页 `next_after` 作为相同筛选条件下的 `after`。锚点为已返回的资产 ID，也可作为字典序下界使用，服务不会按锚点读取或确认对象。无总数，`next_after: null` 表示当前观察未发现更多匹配项。资源、授权、状态变化可影响下一页。
- `400 INVALID_REQUEST` 对应格式、未知或重复查询参数，`404 NOT_FOUND` 同时覆盖无权和不存在，`503 UNAVAILABLE` 对应缺受信装配、必需读取故障或无法完成版本复核。响应超限返回 `503 RESPONSE_LIMIT`，Discover 可用更小 `limit` 重试。错误均为 `{"error":{"code":"..."}}`，成功及错误使用 `Cache-Control: no-store`。

## 响应级别

- `SUMMARY` 的 `asset` 在发现条目上补充 `description`、`professional_ref`（领域和对象 ID）、可选 `owner`（主体种类及经授权的引用）和 `version`（包版本及激活修订）。未激活的登记资产 `version` 为空。停用资产的版本代表最近一次激活，`status` 和当前事件修订仍按 A6 返回。
- `STANDARD` 增加 `professional`（B1 模型名、确切包摘要、技术校验状态、审核修订），以及 `associations`。B1 版本从同一 A6 观察取得，在 B1 复核精确版本、技术校验、最新审批和审核时权限。TTL、审核主体及原始记录、专业错误和凭据均不进入响应。A5 关联只投影 `kind`、`target_asset_id`，有界一跳。`VISIBLE_ONLY` 表示授权裁剪结果，`UNAVAILABLE` 表示未取得此投影，两种情况都可以返回空数组，且均无整体关联计数。
- `EXECUTION_CONTEXT` 增加 `execution`，包含 `status`、`references` 和固定 `hint`。有经过 BE-08 精确证明查询核实的依赖时可返回 `COMPATIBLE`，引用包含 `dependency`、`compatibility_ref`、可选已有 `evidence_id`，以及受同一资产/依赖绑定后的可选 `config_ref`。`config_ref` 只暴露 key、revision 和 digest，不暴露连接或秘密；调用方仍须在执行时重新核权并复核当前依赖。缺少、未知或变化的证明返回 `NOT_READY`、`references: null`。两次观测的可选 `config_ref` 也须一致，包括键、修订、摘要及是否存在。始终没有配置引用时，仍按既有证明判定兼容。证据 ID 缺少披露权限或期间撤销时为空。D 或其他执行层须独立复核操作权限、实际数据范围和版本。
- 返回前再次读取必要权限、A1/A6 状态，并复核 B1 摘要、版本、审核及可选投影。聚合由跨权威的离散观察组成。观察间隔之后仍可能发生变更。无旧版本回退。

## 授权和只读提供方

REST 的 `a4_request` 默认无装配。受信应用装配可注入 `A4Request(service, evidence)`，请求体、查询参数和客户端自报的身份头均不能装配服务或认证。本次应用挂载仅用于拒绝默认请求与离线验证。正式 G1 集成交付须另批。

内部 `A4Service.discover(evidence, query)` 和 `get_context(evidence, asset_id, *, level, view)` 接收与主体绑定的同一份不透明证据。BE-02 对直接调用的 User 及委托调用的 User 和 Application/Agent 分别核验。A4 使用以下明确范围。

| 动作 | 资源 | 最小范围 |
|---|---|---|
| `a4.discover`、`a4.discover.governance` | `a4.catalog` | 分别核验 `a4/catalog/consumer` 或 `a4/catalog/governance`，并核验相同动作的 `a1/asset/<id>`。 |
| `a4.context.summary`、`a4.context.standard`、`a4.context.execution_context`、`a4.context.governance` | `a4.asset` | `a1/asset/<id>`，较高层级还需较低层级权限，治理模式另需治理权限。 |
| `a4.owner.read` | `a4.asset` | 资产及 A3 返回的主体范围，Owner 本身没有额外授权。 |
| `a4.associations.read` | `a4.asset` | 根资产、目标资产及 `a4/link/<root>/<kind>/<target>`，目标另需普通发现和 A123/A6 读取权限。 |
| `a4.execution.references`、`a4.execution.evidence` | `a4.asset` | 资产及 `a4/dependency/<resource>/<object_id>/<revision>`，披露证据时还需 `be08/evidence/<call_id>`。 |

A123、A6、B1 服务仍独立核验各自资源和专业范围。下列窄接口由受信装配提供，调用方不可提交候选范围、证明或运行回执。

| 提供方 | 读取约束 |
|---|---|
| `DiscoveryScope.asset_ids(evidence, view)` | 对 User 与受托方取当前完整的发现、A123、A6 交集，再枚举范围。默认最多 32 个 A1 ID。仅受信提供方显式声明 `batched_discovery=True` 的 CONSUMER 允许至多 64 个。不能完整安全表达时报告不可用。A4 在业务查询前再次检查每个 ID 的显式权限，随后经 A123 批量读和 A6 状态检查分页。范围提供方的延迟必须受已授权范围约束。 |
| `DirectAssociations.read_direct(evidence, asset_id, limit=8)` | 从 A5 权威读取根的一跳可见关系，先应用关系授权再限量。A4 再校验根、边和目标，二次观察只保留两次均可见的结果。缺提供方时 `UNAVAILABLE`。 |
| `ExecutionReferences.read(evidence, version)`、BE-08 `ExactCompatibility.proof_ref` | 前者提供已授权的确切依赖及可选已有证据。证据必须已按当前主体、确切版本和依赖验证可见。后者确认依赖及版本绑定的现有证明。缺任一提供方时 `NOT_READY`。A4 只调用上述读接口。 |

A123 与 A6 每批最多 32 个 ID。完整候选范围由上表限定，禁止按页截断授权范围。硬上限为 20 个结果/页、8 个一跳关系、2 KiB 查询字符串和 64 KiB UTF-8 JSON 响应。A4 为一次聚合设置 2 秒观察预算，在同步调用前后检查。受信提供方须配置自己的 I/O 时限，A4 无法中断已阻塞的同步调用。权限范围与来源、审核、状态以及兼容权威保持独立。A4 无持久写入。
