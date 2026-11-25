# BE-08 A/B/C 确切版本消费内部契约

适用范围为 BE08-D01—D06 的首期只读、非流式关系型查询。`cognitive_platform.be08_integration.IntegrationService` 是内部调用方协调层。A1 拥有资产绑定，B1 拥有 TTL 包和专业审核，A6 拥有正式生效事件，A5 拥有 Mapping，C1 拥有资源，C2 拥有运行配置和执行，G1 拥有身份与授权。该契约为 BE-08 调用方要求，外部 G1、C1 可用状态和 C2 提供方须按各自权威确认正式接口。

## 调用和版本绑定

- `execute(evidence, asset_id, mapping_id)` 接收不透明身份凭证、稳定 A1 资产 ID 和 A5 Mapping 选择。服务装配时指定一个 `FixedQuery(query_id, digest, expected)`，输入不含任意查询语句、配置修订、授权证明或兼容结论。`expected` 是获批基线的一行非负整数聚合，按固定查询的列顺序比较。
- 先读取 A1 当前绑定和 A6 当前事件，再通过 A5 `get` 与 `derivation_input` 复核 Mapping 当前修订、关系结构、C1 资源和来源修订及 B1 确切包。A6 `resolve_effective` 独立读取并核验 B1 审核、审核时证明与兼容性。A1/B1/A5/C1/A6 各自沿用现有 `AccessControl` 检查。
- `DependencySnapshot` 记录 A1 资产 ID、A6 生效修订、B1 包锚点与摘要、审核修订与证明引用、A5 修订、排序后的 C1 资源/来源修订、结构摘要以及 C2 配置 ID、修订、摘要、验证引用和固定查询指纹。`references()` 是该快照的证据投影。对投影作确定性 JSON 编码后取 SHA-256，映射为现有 A6 `ConsumerDependency` 的 `revision`，其 `resource` 为 `be08.query`，`object_id` 为固定查询 ID。
- 执行前和返回前均检查快照、A6 消费资格、兼容证明及当前授权。仅执行一次固定查询，实际回执须与快照、配置、授权引用和预期聚合一致。发现漂移、停用、授权失效或不兼容时拒绝返回结果，不自动查询历史配置或版本。外部查询是独立读操作，复核与证据写入之间仍有观察窗口，跨域原子读或取消由各提供方能力决定。

## 提供方 Port

| Port | 调用方约束 |
|---|---|
| `ResourceAvailability.is_available(evidence, resource)` | 根据授权后的当前资源及来源精确修订提供可信可用状态。C1 现有公开投影只有修订与供给方式。缺权威状态、错配或不可用时关闭。S1 用明确标记的合成状态。 |
| `CompatibilityRegistry.find(evidence, dependency, version)` | 从可信验证组合读取绑定完整依赖令牌和当前 `AssetVersion` 的有效批准及稳定证明引用。未知、撤销或不兼容返回空。`ExactCompatibility` 同时装配至 A6 的 `CompatibilityChecker` 和 BE-08，调用方不能提交批准。S1 仅用预置合成组合。 |
| `QueryAuthorizer.authorize(evidence, request, dependency)` | 暂定动作 `be08.query`、资源 `c2.runtime`。请求范围含资产、Mapping、实际 C1 资源和 C2 配置、查询。可信提供方按现有 BE-02 双身份语义校验，并返回绑定原请求及依赖的授权引用和实际数据范围引用。授权证明须关联本次真实主体和约束，撤销或范围变化须反映在返回结果。S1 中 BE-02 只核验显式范围，实际事实约束待 G1/C2 联调。 |
| `ControlledQueries.describe(evidence, mapping_id, query_id)` | 独立授权配置读取，返回当前已验证、激活且有效的配置版本、摘要、验证引用、精确输入和查询指纹。不可用、失效或错配关闭。 |
| `ControlledQueries.execute(evidence, snapshot, authorization)` | 按冻结配置执行固定查询，在实际访问层落实授权和范围，返回执行实际使用的配置、授权引用、依赖令牌和聚合。真实可执行实现由 C2 提供。BE-05 固定 PoC 可作为受独立批准的技术复验依据，未在 S1 装配。 |
| `EvidenceWriter.append(record)` | 追加单次证据，并在完整落地后返回相同 `call_id`。调用方只写一次。提交不明或其他写入失败返回 `EVIDENCE_UNAVAILABLE`，不会重发查询。唯一 ID 禁止覆盖，不把返回 ID 当作跨请求去重承诺。 |

## 返回和证据

- 成功返回 `QueryResult(evidence_id, snapshot, counts)`。失败抛 `IntegrationError`，只提供固定错误码和本次调用 ID。访问拒绝为 `AUTHORIZATION_DENIED`，确切依赖无效、不兼容或漂移分别返回对应固定错误，缺权威 C1/C2 或审核证明时关闭。运行故障为 `QUERY_UNAVAILABLE`，执行证据或预期结果错配为 `EXECUTION_MISMATCH`。证据写入失败优先返回 `EVIDENCE_UNAVAILABLE`。
- `RuntimeEvidence` 记录调用 ID、开始/结束 UTC 时间、`SUCCEEDED` / `DENIED` / `FAILED`、固定失败码、已经核验可引用的依赖、兼容及授权引用与成功结果摘要。排除 TTL 内容、SQL/SPARQL、完整结果、实际数据范围、凭据和原始异常。失败证据的依赖可能为空。DDL 草案只维护 BE-08 自有证据，实际提交、读回、权限和保留策略须经 G2-DB 验收。
- A4、D、E、F 后续可引用稳定 `asset_id`、本次依赖和证据 ID。D3 和 G2 可按证据 ID 关联各自记录。E2 服务版本和 F3 应用版本由各自模块管理。BE-10 提供 C2 配置及数据访问能力后单独联调，`ABC_BACKEND_E2E` 另行验收。
