# BE-10 C2 运行配置与查询提供方契约

状态为 C2 实现契约。下表的跨模块消费适配与联合验收由对应团队确认。入口均为模块化单体内的应用服务。

| 提供方 | 消费方 | 接口与责任 |
|---|---|---|
| C2 | A5 | `prepare_runtime_config(evidence, key)`、`validate_runtime_config(evidence, ref)`、`activate_runtime_config(evidence, ref, expected_current=..., confirmation=...)`。A5 提供正式 Mapping 修订与授权确认凭据，用户确认绑定配置与预期当前指针。 |
| C2 | 运维配置提供方 | `export_candidate(evidence, ref)` 读取准确的候选 OBDA 与派生 TTL。操作要求独立 `c2.provision` 权限与有效依赖。凭据注入及组件部署需专项授权。 |
| C2 | D2 | `execute_semantic_query(evidence, request)` 以确切 `ConfigRef` 和 D2 关联 ID 执行受控 IR。D2 提供可信身份链，D3 自行写入执行证据。 |
| C2 | A4 / BE-08 | `get_runtime_status(evidence, key, ref=None)` 提供一个当前或确切历史投影。当前有效性需状态为 `ACTIVE`，并按请求核对完整引用。 |
| C2 | A5 发布编排 | `get_runtime_pointer(evidence, key)` 读取本地实际指针与最后配置序号。`get_publication_candidate(evidence, key, operation_id=..., revision=...)` 在同一只读事务读取指针及该操作的候选记录。两者要求 `c2.read`。运行有效性另由 `get_runtime_status` 复核。 |
| A5 | C2 | `get_effective_revision(evidence, mapping_id)` 读取正式修订及代次证明，`derivation_input(evidence, mapping_id, revision=...)` 读取确切派生输入。保存草稿不会改变正式选择。 |
| C1 | C2 | `UpstreamReadiness.resource(evidence, ref)` 需要权威可用性和撤销判断，最终签名待 C1 确认。 |
| B1 / A6 | C2 | `read_package`、`get_lifecycle`、`read_approval` 核对模型、包成员、正式生命周期修订与当前审核。审核证明走已发布的审核适配，正式审核授权提供方待交付。 |
| A5 | C2 | `ConfirmationAuthority.verify(evidence, config, expected_current, confirmation)` 验证由 A5 用户确认流程签发的授权。协议待 A5 确认。 |
| G1 | C2 | 复用 BE-02 身份与策略执行抽象。另需 `ScopeAuthority.resolve(evidence, context, request)` 返回可信且具有效期的数据范围。正式 Port 待 G1 确认。 |
| G2 | C2 | `AuditPort.record(evidence, event)` 返回可查证、幂等的事件引用和确切事件回执。正式 Port 待 G2 确认。 |
| 私有 Ontop 部署装配 | C2 | `DeploymentResolver.resolve(configuration, connection)` 绑定不可变部署、实际端点、OBDA/TTL/连接摘要、独立只读身份和范围下推证明。需在隔离 PoC 验证后接入。 |

## 版本与控制面

`RuntimeKey` 由 A6 稳定资产 ID 与 A5 Mapping ID 组成。A5 正式修订与代次证明、B1 包、C1 来源和资源、A6 生命周期及审核共同形成依赖快照。C2 在取派生输入后再次核对 A5 正式选择。A5 未发布返回 `MAPPING_NOT_PUBLISHED`，明确撤销返回 `MAPPING_UNAVAILABLE` 并可使旧配置失效。读取故障返回 `DEPENDENCY_UNAVAILABLE`，拒绝当次操作且不将其视为撤销。C1 可用性证明绑定资源修订，明确停用返回空，临时故障与授权拒绝应抛出。C2 在验证、激活前后和查询前后观察上游现状。A6 和 B1 查询用于确认正式状态与审核，BE-08 自己管理兼容消费。

`ConfigRef` 由 key、递增修订和配置摘要组成。同一依赖与生成器产生相同摘要。发布和持久化均使用完整引用。C2 只保存配置、生成的文件、摘要和证明引用。激活使用预期当前引用和存储锁比较切换。检查失败时原指针尚未切换，仍有效且同依赖的 Runtime 可以保留。漂移触发 `STALE`，权威撤销或停用触发 `INVALIDATED`。读取为只读，必要时即时投影失效，控制或查询链路在确认变化并取得 G2 回执后持久化失效并清除当前指针。

G2 事件携带配置引用、依赖摘要、关联 ID 或确认引用。使用 `ACTIVATION_AUTHORIZED` 表达提交获准，C2 已提交指针表达实际切换。D3/G2 以该指针、配置引用与 G2 回执交叉核对。G2 故障阻止激活提交和应审计的失败响应交付。数据库与 G2 无跨模块事务，数据库提交失败后 G2 可能保留授权回执。对账时以指针与引用共同确认。

D01-B 为 `prepare_runtime_config` 增加可选 `publication=PublicationGuard`。在 C2 槽位锁内比较原指针及最后序号，并核对正式 Mapping 修订、摘要和 A5 证明。旧指针如由本次准备清除，失效事件带操作 ID。候选的 `publication` 记录同一 ID 和准备后的确切预期指针。对该候选，显式激活要求确认绑定操作 ID、确切 `ConfigRef`、预期指针和有效期，并确认本地没有介入的后续候选。验证后，由 A5 可信确认提供方签发一次性进程内凭证。激活事件关联操作与确认，启用以指针及确切配置读回为准。常规准备及原有确认接口继续适用常规候选。

## D2 查询调用示例

```python
from cognitive_platform.domains.c_resources.c2_model import Query, QueryRequest

status = c2.get_runtime_status(trusted_evidence, key)
result = c2.execute_semantic_query(
    trusted_evidence,
    QueryRequest(config=status.ref, call_id=execution_id,
                 query=Query(object_item="order", field_item="flag", limit=page_size)),
)
assert result.call_id == execution_id and result.config.ref == status.ref
```

查询形状为一个映射类及可选的单个正式数据属性或一跳关系。可按已授权 subject IRI 精确筛选、稳定排序与分页，或仅对类执行有范围的 `COUNT(DISTINCT subject)`。字段均为已登记 A5 item ID。输入严格拒绝额外字段。查询结果以 RDF URI、带可选数据类型或语言的字面值及 `has_more` 表示。结果同时返回原 call ID、G1 范围引用、实际配置与依赖快照、验证实例与激活审计引用。D3 在写入前需核对实际调用 ID、配置和证据引用。C2 的控制权限定在派生运行配置与执行回执。

G1 范围绑定可信双身份、完整查询请求、有效期与稳定范围引用。范围采用有界的正式行 IRI；关系访问另外需要允许的目标行 IRI，并由 G1 确认该关系查询及其事实访问范围。C2 在 SPARQL 中强制加入源和目标 `VALUES`，真实部署证明需覆盖类、属性、关系和聚合各启用形状的 SQL 实际约束。激活要求该证明，凭据、版本或实例变化需重新核验。回执与范围不符时整批拒绝。G1 策略表达范围超出 C2 可落实形状时返回拒绝，调用方不能自行提供范围。退回整批响应属于接收完整性检查，执行前仍要求实际下推。

错误采用 `AuthorizationDenied` 或 `C2Error.code`。无权、绑定或范围失败时禁止读取事实。典型错误为 `CONFIG_NOT_FOUND`、`CONFIG_NOT_ACTIVE`、`ACTIVATION_CONFLICT`、`DEPENDENCY_CHANGED`、`ASSET_INACTIVE`、`RESOURCE_INACTIVE`、`CREDENTIAL_UNAVAILABLE`、`QUERY_DENIED`、`SCOPE_UNENFORCEABLE`、`SCOPE_RESULT_MISMATCH`、`PAGE_LIMIT`、`RESULT_LIMIT`、`RESULT_BYTES_LIMIT`、`ONTOP_TIMEOUT`、`ONTOP_UNAVAILABLE`、`AUDIT_UNAVAILABLE`。调用方以错误码和关联 ID 关联自身证据。D3 持久化失败仅重试证据写入，避免再次发起语义查询。

## 受信 HTTP 回执

`POST /c2/v1/semantic-query` 复用同一 Provider。请求的 `query_ir` 包含 `QueryRequest` 的确切 `config`、`call_id`、`query`。成功时原有 `rows`（RDF 值的字符串投影）、`row_count`、`columns`、`meta.duration_ms`、`meta.config`（实际 `ConfigRef`）和 `meta.scope_ref` 保持原形状。`meta.call_id` 和 `meta.has_more` 来自 Provider 实际回执。`has_more` 用于 LIST 分页，COUNT 始终为 false。调用方须核对实际调用号、配置和范围引用，再记录对应任务回执。错误沿用原 HTTP 状态及 `{"error":{"code":"..."}}` 形状。

| 字段或摘要 | 含义 |
| --- | --- |
| `meta.config.digest` | C2 运行配置摘要。 |
| `meta.generated.sparql_digest` | 兼容保留，仍与配置摘要同值。新消费方使用 `meta.config.digest` 读取配置摘要。 |
| `meta.generated.submitted_sparql_digest` | 有可信来源时提供。与进程内 `QueryResult.submitted_sparql_digest` 一致，对成功查询提交给 Ontop 适配器的 SPARQL 请求体 UTF-8 原始字节取 SHA-256 小写十六进制。没有可信来源时，进程内为空，HTTP 省略此键。此值标识 C2 发出的 SPARQL。Ontop 内部改写及实际 SQL 未在此接口证明。 |
| 请求摘要、结果摘要 | 分别标识上层结构化请求及结果，由各自有权的证据契约定义，例如 BE-08 固定查询摘要与 BE-08/D3 结果摘要。它们有独立的计算对象。 |

回执只给引用、摘要和已授权结果。原始 SPARQL、SQL、物理 Mapping、G1 范围内容及凭据留在各自受信边界内。

## A4 与 BE-08 交接

只读投影含完整配置引用、来源资源修订、依赖摘要、生成器、OBDA 与 TTL 摘要、验证实例/版本、失效原因和审计引用。包含旧配置的确切引用时可识别未知、摘要错配、已替换、过期和撤销。A4 可裁剪证明以适应上下文访问权限。BE-08 需确认如何将 `ConfigRef` 映射到既有 `RuntimeConfiguration`，并把自己管理的固定 query ID、query digest、兼容和证据契约绑定到该引用。C2 形状绑定与旧消费接口适配需 BE-08 按其权威实现。

## 运行约束和验证边界

MySQL 按 runtime key 串行化 C2 激活与查询，同一保护窗口覆盖 C2 的本地指针和真实查询。上游域各自提交，现有公开接口没有跨域一致性租约；查询前后检查能拒绝已观测漂移与进行中的撤销，真实跨域竞态仍需联合验证。Ontop Adapter 约束 HTTP 总时间和响应字节，结果投影另有字节检查。部署方需配置同一隔离范围的 JDBC/服务器查询预算和所有受信提供方的 I/O 时限。生产阈值、服务端取消和并行容量由真实 PoC 确认。
