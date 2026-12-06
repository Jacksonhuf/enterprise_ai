# INT-02 A/B/C 提供方装配契约

本文件定义本仓库已实现的组装与消费入口。团队宿主、跨团队字段映射、G1/G2 生产适配和证据联验为 `PROPOSED / PENDING_PEER_CONFIRMATION`。业务语义沿用 [BE-02 模块](BE-02_abc_module_contracts.md)、[G1](BE-02_g1_security_contract.md)、[A4](BE-09_a4_discovery_context_contract.md)、[C2](BE-10_c2_runtime_provider_contract.md)、[精确 A4](BE-12_a4_asset_discovery_contract.md) 和 [Bundle](BE-13_b3_2_and_context_contract.md)。

## 构造与生命周期

由受信 Python 宿主显式调用 `cognitive_platform.abc_provider.build_abc_providers`。`connections=AbcConnections(a123,a4,a5,a6,b1,c1,c2)` 每项都是该域的惰性 MySQL 连接工厂。必需端口为 `identity_provider`、`policy_provider`、`discovery_scope`、`reviewer_verifier`、`structure_reader`、`resource_readiness`、`deployment_resolver`、`confirmation_authority`、`scope_authority`、`audit_port`，另需 C2 `c2_limits`。各端口签名和可选组合见 [交接说明](../docs/development/handoffs/INT-02_abc_provider_integration.md)。

省略必需实参或提供缺少必要方法的端口时，构造抛出 `TypeError`。不合法的组合或游标密钥抛出 `ValueError`。形状检查只验证注入接缝，可信性和授权由运行时服务验证。导入与构造只组装对象和连接工厂。宿主掌管资源、配置、组件部署及请求级 evidence。工厂实例没有全局身份、授权或数据缓存，域仓储按调用管理连接和事务。

## AbcProviders

| 消费入口 | 现有输入、结果与权限 |
|---|---|
| `a4.discover(evidence, query=DiscoverQuery())` | 授权目录投影。基本返回 `items/next_after`，增强发现另含可选 `exact_reference`、`next_cursor`。 |
| `a4.get_context(evidence, asset_id, *, level=SUMMARY, view=CONSUMER, exact=None)` | `ExactReference` 的核心为 `version/digest/activation_revision`。`SUMMARY` 返回 `level/asset`，传 `exact` 时也返回 `exact_reference`。按目录、资产、内容层次、当前生效和专业审核授权。 |
| `a4.get_context_bundle(evidence, query: ContextQuery)` | 进程内正式专业读取。`STANDARD` 可按已装配的 B1/B2/B3 权威返回 `contents/relations`、实际版本及裁剪后的正文。B2/B3 需分别提供正式专业审核。 |
| `resolve_effective(evidence, asset_id, *, dependency: ConsumerDependency)` | A6 独立授权的消费版本解析。返回包含专业键、确切摘要、生效和审核引用的 `AssetVersion`。精确兼容证明缺失或不符时按既有语义拒绝。 |
| `authorize(evidence, request: AccessRequest)` | G1 现有判权。输入动作、资源和非空范围，授权成功返回相同请求，失败为 `AuthorizationDenied`。C2 事实行范围仍通过独立 `ScopeAuthority` 核验。 |
| `c2_status(evidence, key: RuntimeKey, *, ref: ConfigRef \| None = None)` | 受权读取 `RuntimeStatus`。正式查询使用当前有效 ACTIVE 引用。指定历史引用读取到的状态不提供查询资格。 |
| `c2_query.execute_semantic_query(evidence, request: QueryRequest) -> QueryResult` | 输入确切 `config/call_id/query`。成功包含 `status=OK/call_id/config/scope_ref/rows/has_more`。拒绝为 `AuthorizationDenied` 或 `C2Error.code`。`OK` 空集是已授权查询结果。 |

公开集合面向消费，仅供已有的授权读取和查询方法。A4 入口复用 `A4Request`。默认 Router 在缺少受信请求装配时返回 503，已装配业务拒绝转 404。`/health` 为探活。C2 正式供给采用同进程 `QueryProvider`。

标准装配通过现有 A5 关联服务和 A4 读取投影提供普通关联。边和目标仍经 A4 及 A5 授权和精确版本复核。受信宿主提供候选范围和请求证据。缺少必需权威时按现有契约关闭。

受信宿主消费入口见 [A4 Context Bundle v1](a4.context-bundle.consumer.v1.md)。完整类型覆盖使用原有 `B2Dependencies`、`B3Dependencies` 及 C1 资源有效性端口，审核、正式性和兼容证明由相应宿主权威提供。

宿主可通过 `AbcConnections(..., a5_associations=connect_a5_associations_readonly)` 注入普通关联专用的惰性 MySQL 连接工厂。连接指向同一 A5 元数据库，只需读取 `a5_ordinary_association` 的 `association_id`、`source_asset_id`、`association_json`、`withdrawn_at` 列。显式注入时，普通关联始终使用专用连接；连接故障按现有契约关闭投影。省略该工厂时，沿用 `connections.a5` 的只读事务。Mapping 和 C2 的原有依赖仍使用 `connections.a5`。

宿主可选传入已有 `execution_references: ExecutionReferences`。启用时同一 `version_compatibility` 端口须同时提供 `check` 和 `proof_ref`，后者确认正式依赖与资产版本的精确证明。装配只校验接口形状。执行引用的提供方负责通过正式读接口验证当前依赖并按请求证据授权，A4 按 BE-09 独立复核引用和证明。有证明时沿用 `COMPATIBLE`，缺证据或依赖已失效时返回 `NOT_READY`。消费者继续独立校验执行权限及实际数据范围。

B2.4/2.5、图/文档运行查询仍超出本工厂范围。D3 关联和 G2 审计沿用 [BE-10](BE-10_c2_runtime_provider_contract.md#L20)，[BE-08 Reader](BE-08_abc_integration_version_consumption_contract.md) 限其固定场景。
