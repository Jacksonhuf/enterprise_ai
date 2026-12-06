# #391 A/B/C 执行契约专项收口

## 基线与交付范围

2026-12-06（Asia/Shanghai）。交付预检在 `C:\team-project` 执行 `git fetch origin`，核实 `origin/main` 为 `b7055d3a579fcca6b406f23e00cb037e85bad558`（#240），并确认包含 #390 的 `0174111892d88ed52c633717f8a5522e97c29343`。原工作树始终停在 `5bee543d7ae5d10b6dcd8beb9a6bcb7c6326b4dd`，其已有 #390/#240 改动保留。复用上轮创建的独立工作树 `issue-391-abc-contract`，路径为 `C:\Users\Richard\.codex\worktrees\issue-391-abc-contract\team-project`。其 HEAD 与交付基线一致，只交付经复审的 9 个文件。最终提交 SHA 和推送核验另列于交付结果。 [#240 基线](https://github.com/Jacksonhuf/enterprise_ai/commit/b7055d3a579fcca6b406f23e00cb037e85bad558) [#390 基线](https://github.com/Jacksonhuf/enterprise_ai/commit/0174111892d88ed52c633717f8a5522e97c29343)

| 项目 | 状态及证据层级 |
| --- | --- |
| C2 HTTP 实际回执、受信 A4 Execution Context 复核 | **PASS**，隔离 Python 单元、契约及同宿主 HTTP/inproc 测试。 |
| 通用 Mapping 候选与目标解析 | **PARTIAL**，源码与契约核查已完成。已知精确目标可走现有 Provider。D/E 通用发现缺正式候选来源及受信 A5 逻辑投影，接口草案待确认。 |
| D/E 正式消费 | **PARTIAL**，已核对源码及 D1 替身测试。实际 HTTP 路径的 Exact、完整引用及回执仍有缺口。 |
| 真实 MySQL/Ontop/G1/G2 和联合执行 | **NOT_VERIFIED**。当前任务未授权连接数据库或修改部署。正式环境联验前置条件见末节。 |

差异限于 `c2_http.py`、`c2_model.py`、`c2_service.py`、`a4_service.py`、`test_be09_a4_contract.py`、`test_trusted_host.py`、BE-09、BE-10 及本报告，共 9 个文件。`#390 consumer.v1` 与 INT-02 装配签名保持现有契约。D/E、F/G 和部署仅作为核查依据。

## A. C2 HTTP 实际回执

最新主线上的 HTTP 成功响应漏掉 `QueryResult.call_id` 和 `has_more`。先加同一任务的对照测试，旧实现因缺少 `meta.call_id` 失败。HTTP 现在从实际 Provider 返回值投影 `meta.call_id` 和 `meta.has_more`，保留 `meta.config`、`meta.scope_ref`、结果及错误语义。实际 C2 Provider 让调用号对应受信执行任务，HTTP 直接读取 Provider 回执。LIST 支持正式单跳、subject、排序和分页，COUNT 沿用 BE-10 的类计数限制。 [HTTP 投影](../../modules/ontologymodel/backend/src/cognitive_platform/c2_http.py#L29) [Provider 结果](../../modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_model.py#L174) [BE-10](../../modules/ontologymodel/contracts/BE-10_c2_runtime_provider_contract.md)

| 值 | 权威与迁移口径 |
| --- | --- |
| 配置摘要 | `meta.config.digest`。现有 D/E HTTP 适配器把 `meta.generated.sparql_digest` 当作 `raw_ref`，因此旧值和值域保留。新消费者按 `meta.config.digest` 读配置，旧别名的移除留待使用方迁移确认。 |
| 结构化请求摘要 | BE-08 固定查询摘要来自规范化查询定义，D3 上层请求摘要来自任务 payload。各自按正式契约记录。 |
| 实际提交的查询摘要 | C2 编译后把同一 SPARQL 交给受信 `OntopAdapter`，其请求体为 UTF-8 原始字节。查询成功且完成配置/范围复核后，Provider 返回该字节的 SHA-256 `submitted_sparql_digest`，HTTP 放在 `meta.generated.submitted_sparql_digest`。可选字段，Provider 无可信来源则为 `None`，HTTP 省略。该摘要证明 C2 提交的 SPARQL，Ontop 内部改写或实际 SQL 仍需独立来源。 |
| 结果摘要 | 由 BE-08 / D3 等证据拥有方对各自定义的结果计算。C2 HTTP 延续现有结果投影。 |

测试使用同一 INT-02 装配、同一受信身份及逐个请求相同的 HTTP/inproc 调用号和 QueryRequest。验证 COUNT、降序 LIST 的下一页与结束标记、精确 subject、行值、实际配置、Scope 引用及摘要与替代传输实际接收字节一致。另验证替代服务不可达时 HTTP 503 和进程内 `ONTOP_UNAVAILABLE`、撤权时 403 且没有发起传输。返回只含授权结果、引用及摘要。原始 SQL/SPARQL、物理 Mapping、Scope 内容和凭据留在各自边界内。 [Ontop 适配器](../../modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_ontop.py#L67) [同宿主测试](../../modules/ontologymodel/backend/tests/unit/test_trusted_host.py#L222)

## B. A4 既有受信 Execution Context

BE-08 的 `DependencySnapshot.dependency()` 将预生产所用 `RuntimeConfiguration` 及审核/生效数据纳入指纹。预生产 `ExecutionReferences` 从同一受信 evidence 经正式 `c2_status` 核对清单的配置、绑定和依赖修订；其兼容端口再次读取当前依赖。通用 A4 端口将 `config_ref` 作为可选的独立引用，`proof_ref` 的签名核对的是 `dependency` 与 `AssetVersion`。旧 A4 的两次观测只比较这两者投影出的依赖和 proof，无法独立发现通用供给端返回的附带配置变化。测试保持同一资产版本、依赖和 proof，分别改动配置所属资产、Mapping ID、修订、摘要或撤掉配置，旧实现均仍返回 `COMPATIBLE`。另用实际 HTTP Exact 路径验证修订变化后仍识别正确的资产 Exact。 [A4 ExecutionReferences](../../modules/ontologymodel/backend/src/cognitive_platform/domains/a_assets/a4_model.py#L230) [BE-08 指纹与兼容](../../modules/ontologymodel/backend/src/cognitive_platform/be08_integration.py#L89) [预生产装配](../../modules/ontologymodel/backend/src/cognitive_platform/preprod_c2.py#L159)

现有两次读取增加对 `config_ref` 整体相等的检查。引用缺失、配置漂移或证明不一致沿用 `execution.status=NOT_READY`、`references=null`；始终没有配置引用时仍按既有证明判定兼容。仅证据披露被撤销时，既有逻辑仍保留兼容并清空 `evidence_id`。未加入新的运行探测，也未改变 B2/B3 的专业读取、授权或 Exact 行为。联验仍需考虑两次观察后和执行前的跨域状态变化，C2 执行端需重新核权。 [A4 实现](../../modules/ontologymodel/backend/src/cognitive_platform/domains/a_assets/a4_service.py#L607) [BE-09](../../modules/ontologymodel/contracts/BE-09_a4_discovery_context_contract.md) [配置漂移用例](../../modules/ontologymodel/backend/tests/contract/test_be09_a4_contract.py#L291)

## Mapping 候选与目标解析

### 当前可复用能力

- A5 `list(evidence, mapping_ids, ...)` 只接受 1–32 个由调用方提供的有界 ID，逐项授权并过滤。实现读取每个 ID 的快照，候选入选仍须通过 `get_effective_revision` 确认当前 `PUBLISHED` 发布修订。`derivation_input(..., revision=...)` 对指定修订执行 derive 授权、重新验证 B1 与 C1 结构等，并返回包含物理派生数据的内部输入。当前 `AbcProviders` 未公开 A5 候选或 Mapping item 匹配 Port。A4 Discovery 的候选资产 ID 清单也没有 Mapping 完整性保证。 [A5 服务](../../modules/ontologymodel/backend/src/cognitive_platform/domains/a_assets/a5_service.py#L197) [A5 契约](../../modules/ontologymodel/contracts/BE-05_a5_mapping_contract.md) [AbcProviders](../../modules/ontologymodel/backend/src/cognitive_platform/abc_provider.py#L120)
- 已选 Mapping、正式 item ID、正确的资产 Exact 及获权状态是已知时，INT-02 的 `resolve_effective`、`c2_status(evidence, RuntimeKey)` 和 `c2_query` 可供 D 复核及调用。`c2_status` 所用内部依赖读取经 A6、正式 A5 修订、B1/C1 与 readiness 权威复核。使用当前 `ACTIVE` 引用并对照返回的依赖项，包括 A5 `mapping_revision`、`mapping_digest`、发布证明、B1 包及 C1 修订。历史引用能被读到时也不具备执行资格。查询仍使用相同 evidence 并由 C2 获取针对本次 QueryRequest 的 G1 Scope，同时检查绑定、查询形状、依赖及执行结果。 [C2 依赖读取](../../modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_dependencies.py#L45) [INT-02](../../modules/ontologymodel/contracts/INT-02_abc_provider_composition_contract.md)
- #240 的预生产 `ExecutionReferences` 给出限定清单的 BE-08 兼容引用。它可复核已知依赖，既没有对合法 Mapping 的完备枚举，也不承担从 IRI 或任务选择 Mapping 的职责。

### 最小契约草案，待 A/B/C、D/E 与 G1 确认

| 要素 | 提议 |
| --- | --- |
| 接缝与权威 | 如果部署已有正式、针对任务且具完整性保证的候选供应，可复用它。当前 INT-02 仍缺安全的 A5 item 逻辑投影，完整通用流程需要一个最小受信读取端口，归 A5。候选来源由 A5 正式发布索引结合 G1 双身份及租户候选授权，或由同等正式权威提供可复核的完整候选范围。C2 继续拥有 ACTIVE 配置和专业查询。D 根据任务筛选、判定唯一候选并校验实际引用。 |
| 输入 | 请求级受信 evidence、资产 ID 及 A6 Exact（版本、摘要、生效代次）、B1 业务 IRI 与 `semantic_kind`、逻辑操作及允许的资源/关系约束。可附来源受信的候选集合引用供复核，调用者提供的 ID 清单不单独证明完备性。 |
| 投影 | 仅返回授权且与已批准 B1/C1 匹配的逻辑候选。包含 `mapping_id`、当前 A5 `revision/digest/generation/approval_ref`、Exact 及匹配的正式 `item_id`、IRI/类型、所属类或所需关系目标和资源逻辑引用。由 D 接既有 `c2_status` 核对 `RuntimeKey` 和当前 ACTIVE `ConfigRef`、Mapping 修订/摘要及 B1/C1 依赖。执行时再用 `c2_query` 和 G1 Scope 核权。 |
| 边界与错误 | 读取仅给受信执行侧，禁止无界扫描。建议沿用 32 个候选的上限，超限或来源无法证明完整时关闭，避免截断后误判唯一。缺失、歧义、版本漂移、撤权、上游不可用均无可执行结果。可与负责人确认独立的受信诊断，如 `NOT_FOUND / AMBIGUOUS / DEPENDENCY_CHANGED / UNAVAILABLE`，对无权方合并拒绝，避免暴露不可见的候选。D 不按顺序选择，也不以历史配置兜底。 |
| 版本与传输 | 新 Port 单独审查版本和形状。复核 A5 发布代次与 C2 实际依赖，调用时用确切 `ConfigRef`，禁止静默换版本。部署可用本地 Port 或受信传输，不要求把选择逻辑放进 A4。物理派生输入、连接和 Scope 内容保留在正式所有方边界。 |

现有服务和公开投影可支持已选目标的执行，无需新增 C2 执行入口。泛化发现的候选完整性和受信 A5 投影为 **BLOCKED（实施待确认）**。本轮交付仅包括草案，未创建注册表、索引或新增接口。

## D/E 字段对照与验收要求

核对对象为主线 `843d201` 及当前实际调用链。D/E 替身测试对 D1 的输入已经是归一化形状，直接含 `execution.version_compatibility.proof_ref`。真实 resolver 从 A4 响应投影后只保留了重建的 `execution.config_ref`，因此替身通过不足以证明消费契约满足。 [同事的 #391 评论](https://github.com/Jacksonhuf/enterprise_ai/issues/391#issuecomment-7454204992) [D1 替身](../../ontoexec/tests/test_d1_exact_context.py#L12) [实际 HTTP resolver](../../ontoexec/app/asset_resolver.py#L148)

| 供给端实际路径 | 当前 D/E 路径及影响 | 建议验收 |
| --- | --- | --- |
| `asset.kind`（枚举名，如 `B1_MODEL`），`asset.professional_ref.{domain,object_id}` | resolver 保留 `professional_ref`，未投影 kind，`d1._c_asset` 仍写入 `kind="B1"`。 | 按实报资产型别映射 D 能力。对 B2/B3 做类型正例及不适用能力拒绝，禁止重造 B1 快照。 |
| `asset.version.package_version`（B1）或 `professional_version`（B2/B3）、`asset.version.activation_revision`；`professional.package_digest`（B1）或 `definition_digest`（B2/B3）、`professional.review_revision` | resolver 正确取文本版本并把生效代次写入 `professional_content.activation_revision`。D1 取 `package_digest` 或 `item.digest`，后者不由实际 resolver 提供，也未读 B2/B3 `definition_digest`。`_c_version` 只比较 `target.asset_version` 文本。独立 `validate_asset_reference` 用摘要／生效代次文本别名匹配 `contract_revision`，未把它变成 Exact。 | 留存类型对应的专业版本、摘要、生效代次，按能力校验。测试同文本版本但摘要或代次不同必须拒绝。 |
| GET 带 `version,digest,activation_revision` 时返回 `exact_reference`。B1 单元附 `iri,semantic_kind` 以及有值时的 `annotation_revision` | `asset_resolver._context` 只传 `level`、`view`，不发送 Exact，也不保留返回的 `exact_reference`。调用方当前无法通过该路径证明按请求 Exact 解析。 | HTTP 从可信任务透传 Exact，并核对回显。进程内同样使用 `ExactReference`。测试缺项、旧代次和错 IRI/类型拒绝。 |
| `execution.status`、`execution.references.dependency.{resource,object_id,revision}`、`compatibility_ref`、可选 `evidence_id`（后二者位于 `execution.references`） | resolver 将 `COMPATIBLE` 转成 `READY`，其余为 `NOT_READY`。`dependency/compatibility_ref/evidence_id` 被裁去。D1 找 `execution.version_compatibility.proof_ref`，实际 resolver 不提供；`execution_refs` 只装归一化 `execution`。 | 保留实际 `references` 和兼容引用，明确哪个 ID 可省略，核对同一请求及依赖。A4 旧 `evidence_id` 是可披露已有证据，不能充当本次查询 `call_id`。D3 记录实际兼容引用。 |
| `execution.references.config_ref.{asset_id,mapping_id,revision,digest}`；C2 回执 `meta.config.{key,revision,digest}` | resolver 将 A4 的扁平 ConfigRef 归一为带 `key` 的结构并检查形状。D1 把 `mapping_id` 同时写入 `mapping_version`；D/E inproc 再读取后者作 ID，并用 `c2_status` 最新 ref 构造请求，未比对 D1 保留的完整 config。 | 分开 A5 发布修订、Mapping ID 及 C2 运行修订/摘要。D2 核对当前 ACTIVE 与已审定依赖及实际回执。切换或失效关闭，避免静默换配置。 |
| C2 `QueryRequest={config,call_id,query}`。`Query` 支持 `object_item,field_item,subject,operation,descending,limit,offset`，形状由 BE-10 校验 | HTTP 投影 `payload.query_ir or payload`，只有内层确为完整 QueryRequest 才满足正式入口。inproc 从扁平 `payload` 取 `object_item/entity_type`、`field_item/select[0]`，由 ctx 取 limit；拒绝非空 filters，默认构造 LIST，丢弃 `operation/subject/descending/offset`，多个选择项可能被截为首项。 | 两种接缝用相同结构化查询、确切配置及调用号。COUNT/LIST、subject、分页及单跳应一致。对 filters、多列、多跳和不适用字段明确拒绝。 |
| HTTP `meta.{call_id,config,scope_ref,has_more}`；进程内 `QueryResult.call_id/config.ref/scope_ref/has_more` | HTTP 消费端只投影旧摘要 `raw_ref`、结果和耗时，4 个回执字段未传给 D3。inproc 项目部分保留但把 config 转字符串，允许回退请求 call ID，未核对真正返回值；D2 以 `row_count >= limit` 推断截断。D3 顶层 `config_ref` 用计划态的运行版本，`c2` 仅在 D2 传回时存在。 | 两种接缝逐项对照实际回执，D3 记结构化 ConfigRef、实际调用号、Scope 引用和 `has_more`，按同一执行号与 G2 对账。测试空集、恰满末页、配置更换、范围撤销、调用号不符及证据写入失败。 |

B2.2 指标和 B2.3 规则按各自正式定义、A6 版本和专业执行授权处理。E 固定服务以自身发布定义解析每一步所需的正式资产和授权。B3 专业内容按其类型提供认知内容或明确专业能力。这些场景使用 C2 时由实际步骤声明关系查询依赖。D1 当前对正式路径统一要求 `READY`，A4 的现有 BE-08 ExecutionReferences 则只面向已装配的 B1 依赖，因此 D1 会阻断某些独立专业消费。正式 B2/B3/C1 权威、对应执行接缝及 E 步骤联验在当前环境 **BLOCKED**。 [实际 D1](../../ontoexec/app/d1.py#L61) [inproc 适配](../../ontoexec/app/c2_inproc.py#L42) [HTTP 适配](../../ontoexec/app/adapters_http.py#L42) [D2 回执](../../ontoexec/app/d2.py#L74) [D3 证据](../../ontoexec/app/d3.py#L111)

## 测试与范围验收

- **先失败再通过。** 修复前，下面两个测试节点共 6 个用例失败：5 个配置变化误报 `COMPATIBLE`，1 个 HTTP 回执缺 `call_id`。修复后同命令 6 passed。之后加入同宿主上游故障断言，再执行下列定向与全量回归。
- **交付轮重新执行，定向 345 passed、全量 744 passed**。两组均 0 failed、0 skipped，各有一条 Starlette TestClient 的 httpx 弃用提示。D/E 在关闭 fixture bootstrap 后复跑 `test_d1_exact_context.py`，2 项通过，验证层级为现有替身。
- 另用 TestClient 和注入的测试 Provider 核对 HTTP 投影，返回 Provider 实际的调用号、配置、Scope 引用和分页标记。Provider 未提供可信 SPARQL 摘要时，HTTP 省略 `submitted_sparql_digest`，旧 `sparql_digest` 保留配置摘要。
- 使用既有虚拟环境 Python 3.13.8、FastAPI 0.161.1、Pydantic 2.13.5、pytest 9.1.1、RDFLib 7.6.0、httpx 0.28.1、mysql-connector-python 26.7.0。仓库声明 Pydantic 2.14.1，此版本 **NOT_VERIFIED**。本轮再次比对隔离工作树的固定 TTL 与 Git blob，LF 原始字节一致。SHA-256 为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`，匹配正式摘要。
- 运行的是真实 A4、C2、INT-02 组件和 HTTP Facade，使用合成持久化、身份/授权和 RDFLib 替代传输。未连接正式 MySQL/Ontop，也未写审批、授权或生产回执。交付前 `git diff --check` 和 9 文件清单均通过核对。

前两个测试节点用于实施轮复现及修复验证。定向与全量命令已在交付轮重新执行。

```powershell
# 在隔离工作树 modules/ontologymodel 下
$env:PYTHONPATH = (Resolve-Path backend/src).Path
$env:PYTHONDONTWRITEBYTECODE = '1'
$python = 'C:\Users\Richard\.venv\Scripts\python.exe'

& $python -m pytest -q --tb=short -p no:cacheprovider `
  backend/tests/contract/test_be09_a4_contract.py::test_execution_config_drift_fails_closed_with_same_dependency_and_proof `
  backend/tests/unit/test_trusted_host.py::test_same_trusted_binding_supplies_knowledge_execution_context_and_c2_query

& $python -m pytest -q --tb=short -p no:cacheprovider `
  backend/tests/unit/test_weknora_preprod_host.py backend/tests/unit/test_preprod_c2.py `
  backend/tests/unit/test_trusted_host.py backend/tests/contract/test_int02_abc_provider.py `
  backend/tests/contract/test_opt04_a4_provider.py backend/tests/contract/test_a4_consumer_bundle.py `
  backend/tests/unit/test_be08_integration.py backend/tests/contract/test_be08_integration_contract.py `
  backend/tests/unit/test_be09_a4_service.py backend/tests/contract/test_be09_a4_contract.py `
  backend/tests/unit/test_be10_c2_runtime.py backend/tests/contract/test_be10_c2_contract.py `
  backend/tests/contract/test_be11_contract.py backend/tests/contract/test_be13_context_contract.py `
  backend/tests/unit/test_b32_definition.py backend/tests/contract/test_be131_b3_contract.py `
  backend/tests/unit/test_c1_metadata.py backend/tests/contract/test_c1_contract.py `
  backend/tests/contract/test_a5_contract.py
& $python -m pytest -q --tb=short -p no:cacheprovider backend/tests/unit backend/tests/contract

# 在隔离工作树 ontoexec 下，复用同一解释器
$env:DE_SKIP_TEST_BOOTSTRAP = '1'
& $python -m pytest -q --tb=short -p no:cacheprovider -o addopts='' tests/test_d1_exact_context.py
```

## 真实联验前置条件

| 负责方 | 最小前置条件 |
| --- | --- |
| #240 宿主及联调负责人 | 确认获准的共享宿主、版本、测试租户与数据预期、MySQL 元数据/事实库和迁移版本、只读方式及允许的审计写入。使用同一 INT-02 装配及请求 evidence。 |
| A/B/C 与 G1 | 提供生效且获批的 B1 Exact、A5 当前 PUBLISHED 修订和正式 item ID、C1 正式可用资源，以及与其绑定的 ACTIVE C2 ConfigRef、已验证的 Ontop 实例和真实 Scope 下推证明。另确认通用 Mapping 候选权威及正式 B2/B3/C1 适用端口。 |
| #391 D/E 与 G2 | 修正上表字段消费和查询语义。先以一个授权任务对照同一 Exact、Mapping 修订、ConfigRef、call ID、Scope 引用和实际返回，随后验证撤权、漂移、故障及 D3/G2 同任务对账。 |

## #391 评论要点

> 核对 `b7055d3` 主线及当前 resolver 后，D1 的替身测试已保留部分精确引用，但实际 A4 HTTP 消费仍缺字段。请从 `asset.kind`、`asset.version.{package_version|professional_version,activation_revision}` 及 `professional.{package_digest|definition_digest}` 取权威值，透传请求 Exact 并核对 `exact_reference`。实际依赖在 `execution.references.dependency`，兼容证明在 `execution.references.compatibility_ref`，已有可披露证据在 `execution.references.evidence_id`。当前 resolver 只保留归一化 `config_ref`，D1 使用的 `execution.version_compatibility.proof_ref` 在真实投影中没有来源。`mapping_id`、A5 发布修订和 C2 运行修订请分别保存。
>
> A/B/C 交付树复验通过隔离定向 345 项、全量 744 项。受信 A4 会在两次观测的 ConfigRef 漂移时返回 `NOT_READY`，C2 HTTP 直接投影 Provider 的 `meta.call_id/has_more/config/scope_ref`。实际提交到适配器的 SPARQL 摘要使用新增 `meta.generated.submitted_sparql_digest`，旧 `sparql_digest` 别名仍为配置摘要。D2 两种接缝请校验完整 QueryRequest、实际回执并交给 D3。正式 Mapping 候选/逻辑投影仍需确认 A5 接缝，真实 MySQL/Ontop、G1 Scope 及 D3/G2 对账待 #240/#391 联验。`#390` 认知消费接口沿用现有契约。
