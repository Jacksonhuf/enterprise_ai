# BE-10 阶段签收与跨模块交接

2026-11-23，北京时间。**建议签收 C2 阶段交付，BE-10 整体与 `POC-ONTOP-01` 均维持 `PARTIAL`。** 阶段签收覆盖 C2 实现、L1/L2、隔离 MySQL 仓储、Ontop 合成事实组件验证和受影响离线回归。L4 正式联调和 L5 真实端到端仍待对应团队共同签认。 [最终验收报告](BE-10_acceptance_report_20261123.md)

## 一致性复核

| 核对范围 | 本轮结论 |
|---|---|
| S0 与工作区 | `master`，HEAD `6cb8a7e90a7aef839b94361312322dcb0b4298ec`，暂存区为空。原有 `main.py` 两行改动归 BE-09。C2 代码与证据在当前工作区，签收对象按工作区清单识别。 |
| S1 与 Provider Contract | C2 实现了精确配置引用、准备/验证/显式激活、状态/证明读取、受控查询及范围和审计端口。A5 确认、C1 可用性、G1/G2、部署绑定及消费者装配是下轮输入。本轮现有 C2 单元与契约测试退出 0，51 项通过。 |
| S2 与实际回执 | `C2_DB_REAL=PASSED` 限隔离仓储读回、并发修订和回滚。`ONTOP_COMPONENT_FIXTURE=PASSED` 限 Ontop 5.5.0 与固定合成事实，含五条查询、实际 SQL 范围约束、坏候选失败后原端点仍可查询。脱敏回执 SHA-256 与原报告一致。实际 C2 激活指针与真实 Ontop 仍缺同次联证。 |
| S3、S4 与 AC 矩阵 | S3 的责任分工属于后续联合验收，当前状态以其行项为准。AC-12/17/18/19 保持 `BLOCKED`，AC-03/04/06/08/13/14/20 保持 `PARTIAL`，其余通过项沿用原证据范围。S4 的 BE-01—09 离线 379 项通过继续有效。 |

本轮复测使用项目 Python 3.13.8，禁用 dotenv、外部 pytest 插件和实库开关。命令为 `python -B -m pytest backend/tests/unit/test_be10_c2_runtime.py backend/tests/contract/test_be10_c2_contract.py -q -p no:cacheprovider`。S0—S4、原验收矩阵及隔离 JSON 保留，真实 MySQL、Ontop 和 G1 均使用已有证据或保留原状态。 [S0](BE-10_s0_readonly_inventory_20261123.md) · [S1](BE-10_s1_offline_execution_report_20261123.md) · [S2](BE-10_s2_ontop_poc_report_20261123.md) · [S3](BE-10_s3_cross_module_integration_report_20261123.md) · [S4](BE-10_s4_affected_regression_report_20261123.md)

## 最小接口交接清单

| 负责人 | 待确认或交付的 Contract 与责任 | 最小联合场景及验收证据 |
|---|---|---|
| A5 | 提供当前正式 Mapping 修订、可用/撤销证明，确认 `get`、`derivation_input`、`UpstreamReadiness.mapping` 的修订选择与故障语义。通过 `ConfirmationAuthority.verify` 向 C2 提供绑定 `ConfigRef`、`expected_current`、操作者与确认引用的凭据。C2 负责准备、验证及提交激活指针。 | 验证成功后指针尚未切换，经明确确认后切换。验证伪造确认、错误指针、并发切换、仅新增候选、正式修订推进和撤销。提交正式修订/确认引用、切换前后指针、失效状态与原因。 |
| G1 | 提供可信 User + Application/Agent 与 `c2.query` 范围授权，确认 `ScopeAuthority.resolve` 的确切请求、有效期、范围引用、主体 IRI、关系目标 IRI 和撤销语义。C2 负责将范围落实到查询。 | 两组互斥范围同时验证类、属性、关系和计数。验证任一身份缺失或拒绝，空、过期、错绑和不可下推范围，及查询期间撤销。提交授权引用、范围证明、脱敏实际 SQL、允许/越权结果及拒绝时点。 |
| G2 | 提供 `AuditPort.record → AuditReceipt`、幂等及持久读回。C2 提供事件内容和提交后指针。 | 核对 `ACTIVATION_AUTHORIZED`、`ACTIVATION_FAILED`、`LAST_GOOD_RETAINED`、`STALE`、`INVALIDATED` 和已到审计分支的 `QUERY_REJECTED`。验证回执错配、审计故障和授权回执发出后 C2 提交失败。提交事件读回、确切配置、依赖摘要、相关 ID 与指针对账。 |
| D2 / D3 | D2 实现 `execute_semantic_query(evidence, QueryRequest)` 消费，传入确切 `ConfigRef`、`call_id` 及受控 IR，保留可信委托身份。D3 负责一次执行证据与错误映射。 | 实际 D2 成功调用和错绑、撤销、超时拒绝。验证 D3 证据写入失败后仅重试写证据。提交同一调用 ID 的 D2 请求、C2 结果或错误、D3 记录、可关联的 G2 引用及 Ontop 调用次数。 |
| A4 | 负责 `ExecutionReferences.read` 到 C2 `get_runtime_status(evidence, key, ref=None)` 的授权适配，按现有 `EXECUTION_CONTEXT` 和 BE-08 兼容证明语义投影。已有 `evidence_id` 独立校验披露权限。 | 当前 `ACTIVE`、确切历史、错摘要、失效、撤销和无证据权限。提交调用者权限、C2 证明引用或错误、A4 `COMPATIBLE` / `NOT_READY` 与裁剪后的返回。全程使用只读入口。 |
| BE-08 | 负责将 C2 `ConfigRef(key, revision, digest)` 映射到既有 `RuntimeConfiguration`，在 `ControlledQueries.describe/execute` 保留固定 `query_id/query_digest`、兼容快照及授权绑定。确认 C2 `scope_ref` 与 BE-08 授权/范围引用的对应关系，以及固定聚合是否由当前受控 IR 表达。 | 精确配置与固定查询证明成功，摘要/修订/授权错配、撤销和证据重试时关闭。提交适配映射、兼容与授权证明、C2 实际返回配置、BE-08 证据 ID 和聚合对照。固定聚合表达或引用口径未达成一致时，该场景保持阻塞。 |

共同依据为 [C2 Provider](../../../contracts/BE-10_c2_runtime_provider_contract.md)、[A5 Mapping](../../../contracts/BE-05_a5_mapping_contract.md)、[G1 安全](../../../contracts/BE-02_g1_security_contract.md)、[A4 上下文](../../../contracts/BE-09_a4_discovery_context_contract.md) 和 [BE-08 版本消费](../../../contracts/BE-08_abc_integration_version_consumption_contract.md)。以上接口待对应负责人签认。

**A5 修订选择是联调前的明确决策项。** 现有 A5 `get` 在省略修订时读取最新存储修订。C2 随后检查其是否正式可用，证明为空时返回 `MAPPING_UNAVAILABLE`。若候选修订可先于正式发布落库，旧 `ACTIVE` 可能被提前判为不可用。A5/C2 应先签认正式修订读取方式，再用“旧正式版本有效、较新候选未批准”用例确认行为。 [A5 读取实现](../../../backend/src/cognitive_platform/domains/a_assets/a5_service.py#L167) · [C2 依赖观察](../../../backend/src/cognitive_platform/domains/c_resources/c2_dependencies.py#L71)

## 升级为 PASSED 的条件

**`POC-ONTOP-01`** 按任务书 §4.3 补齐同一获批场景的证据，复用 S2 已通过的组件专项结果。

1. 由 B1、A5、C1、A6 公开接口取得正式 TTL 包、Mapping 修订及可用性证明、资源及来源修订和凭据引用、生命周期和审核引用。将这些确切引用绑定到同一 C2 配置及 OBDA/TTL 摘要。
2. 使用正式确认与部署装配完成准备、验证和激活。提交真实 Ontop 实例/版本、独立只读身份、范围下推证明、G2 确切回执及 C2 持久化指针前后读回，证明仅验证时指针未变。
3. 以实际激活配置通过真实 Ontop 查隔离关系数据，核对对象、属性、关系和计数的独立预期及实际配置引用。按 S2 口径关联正式范围引用和实际 SQL，下推证据覆盖启用的查询形状。
4. 在同链路证明同依赖坏候选保留 last-good，正式版本漂移、撤销或资源失效后旧配置不可继续使用。记录真实查询限制、超时/故障行为、环境、许可、测试数据及脱敏结果。 [任务书 §4.3](../BE-10_c2_relational_semantic_virtualization_backend.md#43-poc-ontop-01) · [S2 已通过范围](BE-10_s2_ontop_poc_report_20261123.md)

**BE-10 整体** 在 PoC 通过后，还需 G1 真实双身份/范围/撤销、G2 真实事件读回和提交对账、D2/D3 实际消费与证据、A4 和 BE-08 实际只读证明消费全部通过。完成 BE-10 L5 端到端，补齐 AC-14 的实际 JDBC 超时/取消及限额证据，并由各负责人签认联合结果。复用 S4，按后续接口改动范围补做受影响回归。AC-20 记录 BE-10 联合结论及 ABC 独立验收状态，`ABC_BACKEND_E2E` 由项目另行组织。 [任务书 §9.4](../BE-10_c2_relational_semantic_virtualization_backend.md#94-整体签收条件)

## 后续联合验收待办

- [ ] A5 与 C2 签认正式修订、确认凭据和候选状态语义，B1/A6、C1、运维签认上游和实例证明。
- [ ] G 确认双身份、范围、撤销及事件读回契约，D、A4、BE-08 确认消费字段、错误和证据引用。
- [ ] 项目负责人按真实组合确认环境与门禁。真实 G1 另走 `GATE-G1-REAL`，需要数据库、Ontop、凭据或跨模块修改时按具体范围申请。
- [ ] 执行同场景 PoC、L4 和 L5，归档脱敏证据、关联 ID 与负责人签认。收到证据后逐项更新 AC 矩阵和阶段状态。
