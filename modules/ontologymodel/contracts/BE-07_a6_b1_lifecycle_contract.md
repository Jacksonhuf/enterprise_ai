# BE-07 A6 内部契约

依据 CAP-006、DEC-037、产品 V1.1 §12、技术架构 V0.3 §4.3 和 BE-07 V1.1。`a_assets.a6_service.LifecycleService` 按 A1 稳定 `asset_id` 管理通用生命周期，使用 `ProfessionalVersion(ref: ProfessionalRef, version: str)` 表示专业版本。`B1LifecycleAdapter` 是首期唯一专业适配，按 `ref` 的领域、模型和确切版本读取 B1。C1/A5 适配后置。

## 操作与授权

首参数 `evidence` 由可信身份提供方核验。沿用 BE-02 `AccessControl.authorize(evidence, AccessRequest)`。所有操作使用资源 `a6.lifecycle` 和精确 `a1/asset/<asset_id>` 范围，同时通过 A1 公共 `get_asset` 检查 `a123.read`。委托调用的实际 User 和 Application/Agent 均须各自覆盖完整范围。生效与消费同时检查 A6 动作和 B1 确切包范围，B1 读取另行检查 `b1.read`。A3 Owner 无附带操作权限。缺少可信身份或策略提供方时拒绝。

| 操作 | 输入和输出 | G1 动作 |
|---|---|---|
| `activate` | `asset_id`、`ProfessionalVersion`、预期 A6 修订、原因。返回生效事件。 | `a6.activate` |
| `deactivate` | `asset_id`、预期 A6 修订、原因。返回从已生效转换为停用的事件。 | `a6.deactivate` |
| `get_lifecycle` | `asset_id`。返回最近的 A6 管理事件；尚无事件返回 `None`。 | `a6.read` |
| `history` | `asset_id`、`after_revision`、`limit`（1—100，默认 50）。返回按修订递增的管理事件。 | `a6.history` |
| `resolve_effective` | `asset_id`、包含资源类型、对象 ID 和确切修订的 `ConsumerDependency`。成功返回 `AssetVersion` 供单次执行记录。 | `a6.resolve` |

初始预期修订为 `0`。每次显式生效或停用追加一条事件，`LifecycleEvent.revision` 递增。停用事件保留原版本及其 `AssetVersion.lifecycle_revision`，恢复须以最新事件修订再次显式生效并复核专业证据。历史含前一状态、可信主体摘要、时间、原因和 `request_id`，前一版本可由同资产前一事件读取。两项写操作都接受可选的 32 位小写十六进制非敏感 `request_id`，省略时生成新值。TTL、专业校验和审核历史由 B1 所有。

## 专业证据、兼容性和并发

- 生效要求候选包的逻辑模型匹配 A1 绑定，由 B1 `read_package` 返回相同确切版本。B1 校验 1–3 层必须通过，第 4 层通过或由 B1 标明不适用。B1 的最新专业审核须为 `APPROVED`。未授权、资产或包缺失、绑定不符统一 `AuthorizationDenied`。缺校验或审核分别返回 `B1_VALIDATION_REQUIRED`、`B1_APPROVAL_REQUIRED`。
- A6 调用方暂定 `ReviewerAuthorizationVerifier.verify(ReviewClaim)`。声明由 B1 公开读取的确切包、摘要、审核修订、审核时点构造。可信提供方须以声明定位其审核链，核实审核主体和其在该审核时点对于该包的权限、凭证有效性及撤销状态。仅接受完全匹配的 `ALLOW` 和稳定、非敏感的证明引用。`DENY`、`UNKNOWN`、`UNAVAILABLE`、缺少组件、错配或故障均返回 `REVIEWER_AUTH_UNVERIFIED`。B1 `provenance` 标签与审核人当前权限无法提供该证明。真实交付须确认现有 B1 审核投影对应的权威主体引用、时区和策略／撤销语义。测试替身仅存在于测试文件。
- 消费查验最新 A6 事件。缺失或停用返回 `ASSET_UNAVAILABLE`。复读确切 B1 包并核验当前专业审核和审核时证明，要求摘要、审核修订及证明引用与生效时一致。变化返回 `PROFESSIONAL_EVIDENCE_CHANGED`，接受新证据须显式生效。A1/B1 来源故障转换为 `SOURCE_UNAVAILABLE`。管理读取保留已发生的状态和证据。
- `CompatibilityChecker.check(evidence, dependency, version)` 由可信装配注入，负责查验已授权的确切下游依赖快照并判断兼容性。A6 只接受绑定相同依赖及完整 `AssetVersion` 的肯定 `CompatibilityProof`。调用方可选择依赖，兼容结果只能由装配的可信提供方返回。缺失、错配、未知、不兼容或故障统一返回 `VERSION_INCOMPATIBLE`。单个依赖拒绝消费时，A6 生效事件保持有效。停用或拒绝消费均无自动回退。
- A6 在一个写事务中比较当前修订并追加事件，`(asset_id, revision)` 主键约束同一个后继修订；竞争冲突映射为 `WRITE_CONFLICT`。Connector 在写事务提交时报告失败会尝试回滚并返回 `COMMIT_OUTCOME_UNKNOWN`，调用方按资产、预期修订及已知 `request_id` 受控读回后再决定是否重试。消费完成专业与兼容核验后复读当前 A6 事件，变化即返回 `WRITE_CONFLICT`。专业、授权及兼容核验跨各模块的读边界执行，BE-08 需固定单次执行的依赖快照并记实际采用的版本。

`AssetVersion` 交付 `asset_id`、确切 `key`、`digest`、`review_ref`、`review_revision` 和生效时 `lifecycle_revision`。BE-08 接续 A5/C1/C2 确切依赖、兼容判断与运行证据。连接工厂由内部装配提供，A6 DDL 需同库 `a1_asset` 并经 G2-DB 许可手工执行。真实 G1、真实审核证据联调、真实下游兼容以及 REST 装配仍待后续专项。
