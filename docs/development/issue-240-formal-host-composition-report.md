# #240 · 正式宿主装配与执行依赖联调报告

日期 2026-12-06，Asia/Shanghai。A/B/C 已有宿主和 INT-02 工厂继续作为唯一共享装配入口。本轮完成了有现有权威依据的预生产接缝修正及隔离验证。**真实专业资产、真实 MySQL/Ontop 和 D/E 联验仍待有权环境，#240、#391、#388 保持开放。**

## 基线与范围

`git fetch origin` 核实远端 `main` 为 `cea2f2d45e164df06053f1b5febe142d62b9b06f`。原 `C:\team-project` 工作树 `HEAD` 为 `5bee543d7ae5d10b6dcd8beb9a6bcb7c6326b4dd`，保留了此前的 #390 工作文件及本地报告。已有独立交付工作区 `0174111892d88ed52c633717f8a5522e97c29343` 与最新 main 相比仅差 D/E 的控制台文件。开始时按 Git blob 核对本轮涉及的工厂、宿主、A4、BE-08 及回归用例，原工作区内容与远端对应文件一致。此次在指定的 `C:\team-project` 修改必要接缝，未切换分支，使用最新 main 的原始归档叠加本轮五个源码/测试文件做隔离回归。 [远端核对点](https://github.com/Jacksonhuf/enterprise_ai/commit/cea2f2d45e164df06053f1b5febe142d62b9b06f) [#390 交付提交](https://github.com/Jacksonhuf/enterprise_ai/commit/0174111892d88ed52c633717f8a5522e97c29343) [正式基线](../00_current_project_baseline_index.md)

本轮重读 #240/#391 评论。历史空目录由 A6 事件与专业审核证明不一致触发；后来 D/E 自建宿主把应用 evidence 与种子专用 evidence 混用，在查 C2 依赖时被拒。旧标题中只有 `/health` 的状态已过时。当前有 `TrustedHostBindings`、`TrustedHttpRuntime`、`AbcProviders`、`/readyz`、A4 GET/POST Facade 和 `POST /c2/v1/semantic-query`。历史 WSL、Ontop、种子及预生产记录提供排查线索，其结果不作为本轮真实运行证据。 [#240 讨论](https://github.com/Jacksonhuf/enterprise_ai/issues/240) [#391 讨论](https://github.com/Jacksonhuf/enterprise_ai/issues/391) [INT-02](../../modules/ontologymodel/contracts/INT-02_abc_provider_composition_contract.md) [#390 纠偏记录](issue-390-architecture-correction-report.md)

## 根因与本轮修正

| 接缝 | 发现与修正 |
| --- | --- |
| 身份与权限 | 预生产适配器原在首个 HTTP 边界验签，但后续仅凭 `WeKnoraEvidence` 类型接受身份。现有适配器在消费 evidence 时重新验证证明、期限及身份绑定，直连 access token 同时复核 SQLite 中的撤销状态。临时签名委托继续按现有签名、受众、期限和显式权限核验；生产委托撤权、JWKS、租户和发布版资产范围仍需正式 G1。 |
| A4 候选与知识供给 | 用现有显式策略中的 User 与 Application/Agent 可见资产及 A123/A6 权限计算候选交集，替代全表枚举。仍受 32 项上限及原 A4 逐资产业务授权。预生产同一主体配置多个 B1 模型时保留每个已明示的读范围。#390 消费入口、治理和执行层级边界沿用既有契约。 |
| B1 审核至 A6 | 原预生产审核文件只可对应审核 1，支持精确指定 `review_revision` 后，核验仍限定同一专业键、摘要、实际 SQL 审核行、审核者、时间和授权号。旧未指定修订的文件限首次审核。A4 和 C2 继续将实际审核三元组与 A6 生效事件比对。通过测试复现 2 号审核有效，以及审批号不一致、撤销后隐藏资产。 |
| 执行引用与 C2 | `PreprodC2Ports.bind` 原使用直接查状态表作为执行依赖来源。现用同一受信 evidence 调用公开 `providers.c2_status`，走 C2 的授权、B1/A6、A5、C1、部署绑定重验，并与批准 manifest 的配置、绑定和依赖摘要一致后才返回兼容引用。manifest 的确定性兼容标识沿用已有预生产接缝，生产仍须接正式证明权威。共享 readiness 继续保留。 |
| C2 Scope 与回执 | 预生产 Scope 在已配置用户与应用名单之上核对双方租户前缀，继续绑定配置、固定类项和允许的主体 IRI。C2 实际查询沿用独立 G1 校验和正式版本重验。HTTP 现有回执提供结果、ConfigRef、Scope，Python Port 另提供调用号与分页标志。 |

实际改动为 `weknora_preprod_host.py`、`preprod_c2.py`、`test_weknora_preprod_host.py`、`test_preprod_c2.py`、`test_trusted_host.py` 及本报告与接入指南。工厂签名、A4/C2 HTTP 形状和真实部署保持原状。 [预生产受信适配器](../../modules/ontologymodel/backend/src/cognitive_platform/weknora_preprod_host.py) [C2 预生产端口](../../modules/ontologymodel/backend/src/cognitive_platform/preprod_c2.py) [正式宿主接入指南](issue-240-trusted-host-integration-guide.md)

## 正式端口与独立权威

| 端口 | 当前实际装配与判定 |
| --- | --- |
| `IdentityProvider.authenticate`、`PolicyProvider.grant`、`DiscoveryScope.asset_ids` | 工厂对 A/B/C 复用同一身份与策略。预生产路径使用本地验签、耐久 access token 校验、文件显式授权及消费候选交集。正式 IdP/G1 及实际应用发布范围的运行证据 **NOT_VERIFIED**。 |
| B1 `ReviewerAuthorizationVerifier` 与版本兼容 `check/proof_ref` | B1 使用独立批准文件与 B1 审核行，服务再校验 A6 事件。执行兼容使用受限静态清单、实际当前依赖与现有 ExactCompatibility 接口。生产审批与兼容注册的正式签收 **BLOCKED**。 |
| B2 `B2Dependencies`，B3 `B3Dependencies` | 工厂签名已支持专用连接及 B2 审批 `read_approval`、B3.2 审批 `method_reviews.read`、其余 B3 `reviews.read`。B2.1/2.2/2.3 与 B3.1–3.5 在替身专业审批和实际业务服务组合下完成回归。仓库内预生产入口缺这些正式证明权威接线，正式资产读取 **BLOCKED**。 |
| C1 `resource_effectivity` 与兼容证明 | 工厂在 B3 装配时接受资源生效证明和专业兼容权威。C1 元数据与正式资源生效证明分别校验。预生产 manifest 中用于 C2 的 `resource_readiness` 为限定 SQL 资源，不能代替 B3 专业依赖的 C1 有效性。真实专业资源有效性 **BLOCKED**。 |
| `structure_reader`、`resource_readiness`、`deployment_resolver` | 预生产按清单核对 C1 结构、资源与已批准部署绑定。正式只读凭据、可用性证明、Ontop 实例与真实姿态 **NOT_VERIFIED**。 |
| `confirmation_authority`、`scope_authority`、`audit_port` | 配置激活确认端口由控制面提供，当前请求宿主未开通激活确认。预生产范围及本地追加审计属于受限实现。正式范围下推和 G2 对账 **NOT_VERIFIED**。 |
| `ExecutionReferences.read` | 旧 BE-08/09 路径接现有授权 C2 状态。受信 Execution Context 向允许的消费者供给确切执行依赖、可选 ConfigRef 和兼容标识。缺真实绑定或证据时 `NOT_READY`。A4 Bundle 继续供给语义与获权专业内容。 |

## 可复现的离线验证与真实数据差距

同一 `TrustedHostBindings` 实例使用同一证据，验证 Discover 返回正式资产、Bundle 保留带 IRI 的 Exact，旧受信 Execution Context 按确切版本和验证过的 C2 依赖返回 `COMPATIBLE`。通过正式 A5 发布选出类项，向同一 C2 Provider 分别用进程内和 HTTP 发起受控 COUNT。夹具结果为 `2`，ConfigRef 和 Scope 一致。进程内进一步核对了请求调用号和 LIST 分页，撤销 Scope 后拒绝再次调用，审计拒绝事件含对应调用号。撤销 Mapping 后执行上下文返回 `NOT_READY`。A4 专业回归分别使用合成订单语义与不同的馆藏展陈语义，覆盖有正式 C1 依赖的知识及与 Mapping 无关的知识。A4/A5/C2 和宿主代码是真实应用实现。仓储、审批与 Scope 资料及 Ontop 传输使用测试替身；RDFLib 仅用于替代查询。 [同一宿主夹具](../../modules/ontologymodel/backend/tests/unit/test_trusted_host.py) [专业资产组合](../../modules/ontologymodel/backend/tests/contract/test_a4_consumer_bundle.py)

| 数据层 | 最小可用数据和现有材料 | 实际状态 |
| --- | --- | --- |
| 元数据与 B1 | A1–A3、B1、A4、A6 对应迁移；A1 登记、B1 导入及已批准的版本、相同审核三元组的 A6 生效事件，显式候选权限、匹配的审批文件或正式审核端口。现有 `scripts/seeds/a1_minimum_trusted.py` 提供 B1 示例检查/写入流程。 | 迁移与工具存在，真实库、迁移状态与可用资产 **NOT_VERIFIED**。 |
| B2/B3/C1 | B2、B32/B3、C1 模块的迁移和 A1 类型绑定迁移存在；准备 B2.1–2.3、B3.1–3.5 各一个正式版本、各类签发的审核、A6 生效及授权专业引用。至少一个 B3 声明授权 C1 依赖，另一个独立知识资产不需要执行 Mapping；兼容跟随另需真实证明。旧 B3.2 数据切换应按已有迁移运行手册处理。 | 所见专业数据为脚本/测试样例，本轮没有环境证据显示已落地正式审核或种子。正式读取 **BLOCKED**。 |
| 关系型执行 | 已授权的业务事实库，仅需一条与预期业务 IRI 匹配的有界查询。C1 有效资源及来源、A5 已发布 Mapping 修订及 item ID、相同 `RuntimeKey(asset_id,mapping_id)` 下的 C2 ACTIVE `ConfigRef`、Ontop 绑定及 G1 双身份 Scope。 | 已有 C2 迁移和单场景种子/激活工具，未连接任何未授权数据库或 Ontop 服务。真实结果与回执 **NOT_VERIFIED**。 |

### 待授权步骤与责任

1. 负责人提供明确获准的隔离宿主、数据集和预期结果，指定元数据/事实库和已部署迁移版本，交接只读访问方式、正式生效资产与配置键。凭据通过现有安全通道交付。若需种子/迁移，先确认资产清单、审批来源与数据库目标，再单独授权。B1 可以先用现有 `python -m scripts.seeds.a1_minimum_trusted --check --approval-evidence-ref <approved-ref>` 在获准宿主计划检查。确需写入时，仍由负责人确认 `--apply --confirm-database <isolated-db>`；未在本轮执行任何上述命令。C2 已有 `scripts.seeds.c2_minimum` 的 `prepare`、`activate`，应只在已批准的隔离配置流程中使用。已 ACTIVE 的配置通过受信状态与查询验证。
2. G1/B/C 负责人提供 B2/B3 专业审核、C1 正式有效性及适用的兼容证明。G1/运维提供真实委托签发与撤权、应用允许资产、请求绑定 Scope、Ontop 只读部署绑定，以及允许的正常回执/审计写入授权。共享 readiness 拆分仍属后续专项。
3. #391 接受端基于现有执行契约消费事实。先确认正式 `mapping_id` 与修订的来源，基于受信候选对 B1 Exact/IRI/语义类型作确定匹配。已经选定 Mapping 时可用 A5 `get_effective_revision` 和授权的精确 `derivation_input`，其现有 `list` 也要求有界候选 ID。没有通用「从任务推导 Mapping」公开入口，候选选择或一个最小的受信读取接口需 D/E 和 A5/C2 确认。实际 C2 接收已发布的 `item_id`，不接受把 IRI 或映射修订号充当查询项或 Mapping 标识。 [A5 发布和读取](../../modules/ontologymodel/backend/src/cognitive_platform/domains/a_assets/a5_service.py#L186) [C2 契约](../../modules/ontologymodel/contracts/BE-10_c2_runtime_provider_contract.md)
4. D/E HTTP 可继续透传现有嵌套 `query_ir`，进程内继续通过 `c2_status` 和 `c2_query` 使用同一受信证据。当前 D1 丢失完整 Exact/Mapping/ConfigRef/兼容证明并写死 B1，inproc 仍依赖其资产 `mapping_version` 并采用不同的参数形状，HTTP 适配器尚未完整保留 C2 运行范围和绑定用于 D3。同一任务的 D3/G2 证据仍待对账。C2 HTTP 的现有 `generated.sparql_digest` 取配置摘要，不能当作实际执行语句摘要。正式宿主未获准，D/E 联合调用 **NOT_VERIFIED**。 [D1](../../ontoexec/app/d1.py#L61) [D/E inproc](../../ontoexec/app/c2_inproc.py#L61) [D/E HTTP 投影](../../ontoexec/app/adapters_http.py#L133) [A/B/C C2 HTTP](../../modules/ontologymodel/backend/src/cognitive_platform/c2_http.py#L46)

## 实际测试

复用本地 Python 3.13.8，FastAPI 0.161.1、Pydantic 2.13.5、pytest 9.1.1、RDFLib 7.6.0、httpx 0.28.1、mysql-connector-python 26.7.0。仓库声明 Pydantic 2.14.1，该版本未在本轮复验。固定 TTL 在原工作树为 CRLF，SHA-256 为 `0c065092a0f3595c2dab973102637d7aefc155f3e6823b0466b7f06731551927`。隔离归档使用 Git 的原始 LF 字节，SHA-256 为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`，匹配固定摘要。未修改原 TTL、摘要和依赖环境。

- 工作树宿主定向测试 **110 passed**，含修复后的审核、证据、候选、正式执行引用及联合夹具测试。一次编写用例时发现测试仓储字段名不匹配，已改用夹具的正常追加方法并重跑。初始化试跑的该错误已经消除。
- 最新 main 隔离归档的以下定向测试 **333 passed**。在隔离模块目录下设置 `PYTHONPATH=backend/src` 与 `PYTHONDONTWRITEBYTECODE=1`，使用既有 Python 运行。

```powershell
python -m pytest -q --tb=short -p no:cacheprovider `
  backend/tests/unit/test_weknora_preprod_host.py backend/tests/unit/test_preprod_c2.py `
  backend/tests/unit/test_trusted_host.py backend/tests/contract/test_int02_abc_provider.py `
  backend/tests/contract/test_opt04_a4_provider.py backend/tests/contract/test_a4_consumer_bundle.py `
  backend/tests/unit/test_be08_integration.py backend/tests/contract/test_be08_integration_contract.py `
  backend/tests/unit/test_be09_a4_service.py backend/tests/contract/test_be09_a4_contract.py `
  backend/tests/unit/test_be10_c2_runtime.py backend/tests/contract/test_be10_c2_contract.py `
  backend/tests/contract/test_be11_contract.py backend/tests/contract/test_be13_context_contract.py `
  backend/tests/unit/test_b32_definition.py backend/tests/contract/test_be131_b3_contract.py `
  backend/tests/unit/test_c1_metadata.py backend/tests/contract/test_c1_contract.py
```

- 同一隔离目录运行 `python -m pytest -q --tb=short -p no:cacheprovider backend/tests/unit backend/tests/contract`，**739 passed**。定向和全量各有一条 Starlette TestClient 的 httpx 弃用提示。
- 真实凭据、数据库、部署配置、迁移、种子、激活、外部消息及其他模块均保持原样。

## #240 验收结论

| 验收项 | 状态 | 证据层级 |
| --- | --- | --- |
| 可复用正式工厂与受信端口装配 | **PASS（代码与隔离测试）** | 同一组 Provider、一次请求证据、HTTP 和进程内消费，保留现有拓扑。 |
| 正式 B2/B3/C1 读取 | **BLOCKED（正式环境）** | 离线夹具验证现有专业装配与组合，缺正式 B2/B3 审核、C1 有效性权威和实际数据。 |
| EXECUTION_CONTEXT 真实性 | **PASS（隔离） / NOT_VERIFIED（部署）** | 权限、Manifest、实际活动配置、依赖失效和向模型的隔离均有代码/测试证据。 |
| 真实 C2 关系型查询及回执 | **NOT_VERIFIED** | 同一套代码经 TestClient/进程内 Port 与 RDFLib 替代传输通过，真实环境、Scope 及审计授权待提供。 |
| 同一任务的 D/E 消费与 G2 对账 | **BLOCKED** | 已有公开接缝，正式联调依赖宿主签收、#391 执行字段衔接及正式 Scope/G2。 |
