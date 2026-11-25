# BE-08 A/B/C 确切版本消费内部契约

适用范围为 BE08-D01—D06 的首期只读、非流式关系型查询。`cognitive_platform.be08_integration.IntegrationService` 是内部调用方协调层。A1 拥有资产绑定，B1 拥有 TTL 包和专业审核，A6 拥有正式生效事件，A5 拥有 Mapping，C1 拥有资源，C2 拥有运行配置和执行，G1 拥有身份与授权。该契约为 BE-08 调用方要求，外部 G1、C1 可用状态和 C2 提供方须按各自权威确认正式接口。

## 调用和版本绑定

- `execute(evidence, asset_id, mapping_id)` 接收不透明身份凭证、稳定 A1 资产 ID 和 A5 Mapping 选择。服务装配时指定一个 `FixedQuery(query_id, digest, expected)`，输入不含任意查询语句、配置修订、授权证明或兼容结论。`expected` 是获批基线的一行非负整数聚合，按固定查询的列顺序比较。
- 先读取 A1 当前绑定和 A6 当前事件，再通过 A5 `get_effective_revision` 选择正式修订，以 `derivation_input` 读取确切依赖。匹配运行配置前复核正式选择。A6 `resolve_effective` 独立核验 B1 审核、审核时证明与兼容性。A1/B1/A5/C1/A6 各自沿用 `AccessControl`。
- `MappingRevision.approval_ref` 必须等于 A5 正式代次证明，并与 C2 的 `mapping_approval_ref` 一致。证明纳入依赖指纹，同修订撤销后重发也必须重新验证兼容性。未发布为 `MAPPING_NOT_PUBLISHED`，撤销为 `MAPPING_REVOKED`，读取故障为 `DEPENDENCY_UNAVAILABLE`。
- `DependencySnapshot` 记录 A1 资产 ID、A6 生效修订、B1 包锚点与摘要、审核修订与证明引用、A5 修订、排序后的 C1 资源/来源修订、结构摘要以及 C2 配置 ID、修订、摘要、验证引用和固定查询指纹。`references()` 是该快照的证据投影。对投影作确定性 JSON 编码后取 SHA-256，映射为现有 A6 `ConsumerDependency` 的 `revision`，其 `resource` 为 `be08.query`，`object_id` 为固定查询 ID。
- 执行前和返回前均检查快照、A6 消费资格、兼容证明及当前授权。仅执行一次固定查询，实际回执须与快照、配置、授权引用和预期聚合一致。发现漂移、停用、授权失效或不兼容时拒绝返回结果，不自动查询历史配置或版本。外部查询是独立读操作，复核与证据写入之间仍有观察窗口，跨域原子读或取消由各提供方能力决定。

## 提供方 Port

| Port | 调用方约束 |
|---|---|
| `ResourceAvailability.is_available(evidence, resource)` | 根据授权后的当前资源及来源精确修订提供可信可用状态。C1 现有公开投影只有修订与供给方式。缺权威状态、错配或不可用时关闭。S1 用明确标记的合成状态。 |
| `CompatibilityRegistry.find(evidence, dependency, version)` | 从可信验证组合读取绑定完整依赖令牌和当前 `AssetVersion` 的有效批准及稳定证明引用。未知、撤销或不兼容返回空。`ExactCompatibility` 同时装配至 A6 的 `CompatibilityChecker` 和 BE-08，调用方不能提交批准。S1 仅用预置合成组合。 |
| `QueryAuthorizer.authorize(evidence, request, dependency, *, call_id, configuration)` | 动作 `be08.query`、资源 `c2.runtime`。请求范围含资产、Mapping、实际 C1 资源、C2 配置及查询。可信提供方核验 BE-02 双身份，并以同一调用 ID 和确切 C2 请求绑定授权及范围引用。前后复核使用同一个 ID。正式 G1 及真实事实范围落实仍需联调。 |
| `ControlledQueries.describe(evidence, mapping_id, query_id)` | 独立授权配置读取，返回当前已验证、激活且有效的配置版本、摘要、验证引用、精确输入和查询指纹。不可用、失效或错配关闭。 |
| `ControlledQueries.execute(evidence, snapshot, authorization, *, call_id)` | `C2CountQueries` 绑定一个已批准的模型资产、Mapping 和受控计数。将 BE-08 调用 ID 传给 C2，只接受相同调用 ID、完整配置投影及相同范围引用。读取 C2 的唯一 `xsd:integer` 计数后交 BE-08 核对独立预期。 |
| `EvidenceWriter.append(record)` | 追加单次证据，并在完整落地后返回相同 `call_id`。调用方只写一次。提交不明或其他写入失败返回 `EVIDENCE_UNAVAILABLE`，不会重发查询。唯一 ID 禁止覆盖，不把返回 ID 当作跨请求去重承诺。 |
| `EvidenceReader.read(evidence, call_id, snapshot)` | 读取前检查 `be08.evidence.read`，授权范围包括记录、资产、Mapping、资源、配置和查询。仅在证据依赖与确切 `DependencySnapshot` 一致时返回。A4 可先从 `IntegrationService.describe_dependencies` 读取当前依赖，按自身契约独立裁剪证据 ID。 |

## 返回和证据

- 成功返回 `QueryResult(evidence_id, snapshot, counts)`。失败抛 `IntegrationError`，只提供固定错误码和本次调用 ID。访问拒绝为 `AUTHORIZATION_DENIED`，确切依赖无效、不兼容或漂移分别返回对应固定错误，缺权威 C1/C2 或审核证明时关闭。运行故障为 `QUERY_UNAVAILABLE`，执行证据或预期结果错配为 `EXECUTION_MISMATCH`。证据写入失败优先返回 `EVIDENCE_UNAVAILABLE`。
- `RuntimeEvidence` 记录调用 ID、开始/结束 UTC 时间、`SUCCEEDED` / `DENIED` / `FAILED`、固定失败码、已核验依赖、兼容及授权引用与成功结果摘要。成功的范围证明引用以 `data_scope_ref` 保存在既有依赖 JSON 中。排除 TTL、SQL/SPARQL、完整结果、实际范围内容、凭据及原始异常。`MySQLEvidenceStore` 复用 BE-08 自有表，实际提交、跨连接读回、权限和保留策略须经真实数据库专项验收。
- A4、D、E、F 后续可引用稳定 `asset_id`、本次依赖和证据 ID。D3 和 G2 可按证据 ID 关联各自记录。E2 服务版本和 F3 应用版本由各自模块管理。BE-10 提供 C2 配置及数据访问能力后单独联调，`ABC_BACKEND_E2E` 另行验收。
