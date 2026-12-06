# #391 A/B/C 执行契约专项收口

## 基线与交付范围

2026-12-06（Asia/Shanghai）。恢复交付时从 `C:\team-project` 执行 `git fetch origin`，首轮确认远端 `main` 为 `49467d4d42247f547e797d6247a9d24f1ad769aa`，推送前进到 `d329cf8080c9f1648b48c2b0aca9284ebe2861d7` 后按授权重试一次。最终复验基线为 `d329cf8`，包含 #390 的 `0174111892d88ed52c633717f8a5522e97c29343` 和 #240 的 `b7055d3a579fcca6b406f23e00cb037e85bad558`。原团队工作树仍在 `5bee543d7ae5d10b6dcd8beb9a6bcb7c6326b4dd`。原 #391 分支及本地提交 `3321d74ce8581763a242615b1a0c253f30b5aafe` 独立保留。首轮独立工作树 `issue-391-main-delivery` 保留。最终工作树 `issue-391-main-retry` 基于 `d329cf8` 重新移植原提交并仅更新本报告，最终提交 SHA 与远端核验另列。 [最终复验基线](https://github.com/Jacksonhuf/enterprise_ai/commit/d329cf8080c9f1648b48c2b0aca9284ebe2861d7) [#240 基线](https://github.com/Jacksonhuf/enterprise_ai/commit/b7055d3a579fcca6b406f23e00cb037e85bad558) [#390 基线](https://github.com/Jacksonhuf/enterprise_ai/commit/0174111892d88ed52c633717f8a5522e97c29343)

#240 之后的 D/E 和进度记录更新由 `fc894ec`、`5c8b1d9`、`49467d4`、`d329cf8` 带入。对照最新 resolver、D1/D2/D3 以及同一 Provider 的 HTTP/inproc 验证后，A/B/C 改动继续沿用 BE-08/09/10、现有 INT-02 装配签名与 #390 consumer v1。D/E 已有的消费差异记录在下文。 [D1/D2 补强](https://github.com/Jacksonhuf/enterprise_ai/commit/fc894ec55663017873f36a761e19e3998d84f784) [团队进度记录](../../docs/issues/PROGRESS-20261129.md)

| 项目 | 状态及证据层级 |
| --- | --- |
| C2 HTTP 实际回执、受信 A4 Execution Context 复核 | **PASS**，最新基线隔离 Python 单元、契约及同宿主 HTTP/inproc 测试。 |
| D/E 代码与消费契约 | **PARTIAL**。主线含候选选择、query_spec、D3 证据断言、SSE 和历史回放代码。仍有已复现的字段和形状差异。 |
| 通用 Mapping 候选与目标解析 | **PARTIAL**，正式候选来源及受信 A5 逻辑投影草案待确认，已知精确目标可走现有 Provider。 |
| 真实 MySQL/Ontop/G1/G2 和联合执行 | **NOT_VERIFIED**。真实宿主、正式 ACTIVE 配置和对账前置条件见末节。 |

差异限于 `c2_http.py`、`c2_model.py`、`c2_service.py`、`a4_service.py`、`test_be09_a4_contract.py`、`test_trusted_host.py`、BE-09、BE-10 及本报告，共 9 个文件。D/E、F/G 与部署仅作核查依据。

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

重新获取 #391 正文及全部 9 条评论。最新 `7454714960` 报告 D1 候选消歧和 inproc `query_spec` 测试。`fc894ec` 在主线，新增两项逻辑及对应测试；`49467d4` 补充 D3 证据字段断言。`d329cf8` 新增 D1/D3 透传已有的 `scope_ref` 和 D/E 证据比对。 [Scope 引用与证据比对](https://github.com/Jacksonhuf/enterprise_ai/commit/d329cf8080c9f1648b48c2b0aca9284ebe2861d7)团队反馈的证据链、对话、流式及历史回放有主线代码证据，真实部署验收仍待 #240。 [#391 最新评论](https://github.com/Jacksonhuf/enterprise_ai/issues/391#issuecomment-7454714960) [D1/D2 补强](https://github.com/Jacksonhuf/enterprise_ai/commit/fc894ec55663017873f36a761e19e3998d84f784) [D3 证据断言](https://github.com/Jacksonhuf/enterprise_ai/commit/49467d4d42247f547e797d6247a9d24f1ad769aa)

| 团队反馈引用 | 主线核实 |
| --- | --- |
| `c264468` | 团队仓库本地对象与 GitHub API 均未解析此短 SHA，不能确认它的提交身份。可分别验证决策记录与历史回放 `2615584672`、真 SSE 与工具步骤 `a505641f07` 均已进入主线。 |
| `e3cb1d0` | 同样无法直接解析。团队进度第 38 节明确配对远端 `843d201195`，后者已进入主线，包含 D1 精确引用与 D3 字段变动。 |
| `0f59a4b26c` | 已进入主线，内容为 #390/#391 进度记录。 |

[历史回放](https://github.com/Jacksonhuf/enterprise_ai/commit/2615584672fca8720e0d4511b7e8b87bb433dd6f) [真 SSE](https://github.com/Jacksonhuf/enterprise_ai/commit/a505641f075f806a7e50b0cc1bdecda62622b1ad) [D1 远端等价记录](https://github.com/Jacksonhuf/enterprise_ai/commit/843d2011955c964d17578c14a36931d6f8a953e5) [进度提交](https://github.com/Jacksonhuf/enterprise_ai/commit/0f59a4b26c26058f1ec54bcd30e6e7f354100a2e)

| 项目与正式供给路径 | 最新实况 | D/E 联合验收 |
| --- | --- | --- |
| 资产种类与版本。`asset.kind`、`asset.version.{package_version\|professional_version,activation_revision}`，`professional.{package_digest\|definition_digest,review_revision}`。请求以 `version,digest,activation_revision` 传 Exact，B1 单元可加 `iri,semantic_kind,annotation_revision`，回显 `exact_reference`。 | **部分完成**。resolver 读取文本版本和生效代次，但实际 GET 只传 `level/view`，丢弃 `asset.kind` 和 Exact 回显。D1 仍用 `kind="B1"`，`_c_version` 只比较文本版本，B2/B3 的 `definition_digest` 未按型别消费。D3 使用 resolved 的 kind，其入口仍可由任务值覆盖。 | 透传并核对可信 Exact，保持正式 kind 和对应专业摘要。测试同文本版本但摘要/生效代次不同、错 IRI 或语义类型。 |
| 执行依赖与证明。`execution.status`、`execution.references.{dependency,compatibility_ref,evidence_id,config_ref}`。A4 配置引用为扁平 `{asset_id,mapping_id,revision,digest}`。 | **部分完成**。resolver 将 `COMPATIBLE` 映射为 `READY`，并验证后归一化为 C2 `{key:{asset_id,mapping_id},revision,digest}`，但 `execution` 中只保留这一项。D1 看 `execution.version_compatibility.proof_ref`，实际投影未提供。测试替身提供的该形状覆盖了部分 D1 行为。 | 保留完整 `execution.references` 及 `dependency.{resource,object_id,revision}`，兼容证明用正式路径。`evidence_id` 可按授权留空，它表示既有可披露证据。查询回执关联本次实际 `call_id`。 |
| D1 候选选择与 A5 发布修订。A4 BE-09 没有 `execution.candidates` 或 `mappings` 的供给承诺。 | **部分完成**。`_pick_mapping` 拒绝多候选无匹配或不唯一，单候选却会跳过提示检查，多候选在一个字段相等时即可纳入匹配，能选中与其他提示冲突的候选。无候选返回空选择，D1 继续沿用现有单条配置或空配置。真实 resolver 不供候选，选中 Mapping 与配置键没有共同复核，`mapping_version` 仍填写 ID。 | 先获取正式、有界且完整的获权候选集，同一候选满足所有已给约束及配置键一致性后才执行。无候选、歧义、提示冲突按契约关闭。`mapping_id`、A5 发布修订及 C2 运行修订独立留存。确切单 Mapping 执行可以用已有端口。 |
| D2 请求形状与 ACTIVE 复核。正式 C2 HTTP `query_ir:{config,call_id,query}` 与进程内 `QueryRequest` 同形，`query` 承载 `object_item,field_item,subject,operation,descending,limit,offset`。 | **部分完成**。`query_spec` 已保留 COUNT/LIST、subject、排序、分页参数，并拒绝所读取那一层的多个 `select`。它接受扁平逻辑 `query_ir`，但对完整 `query_ir.query` 找不到 `object_item`。嵌套 filters 被忽略。默认或 ctx 强制的 limit 会让正式 COUNT 因 `QUERY_SHAPE_UNSUPPORTED` 拒绝，LIST 的请求 limit 也可被 ctx 覆盖。inproc 以 `mapping_version` 构造 key，只查当前 ACTIVE，未对照 D1 已审定 ConfigRef。 | 正规化同一受信请求，按操作验证语义，COUNT 不注入分页，分别测试 LIST 的页大小/末页和 subject。明确拒绝嵌套 filters、多字段和不支持形状。执行前核对 ACTIVE 完整引用、A5 发布修订和已审定依赖。 |
| D2/D3 实际回执。HTTP `meta.{call_id,config,scope_ref,has_more}`，进程内 `QueryResult.call_id/config.ref/scope_ref/has_more`。 | **部分完成**。HTTP 可转发完整请求并读行，仍只用旧摘要形成 `raw_ref`，丢弃实际回执。inproc 已把四个值带到 `c2`，但配置为字符串、缺调用号时回退请求值。D3 新测覆盖已有 Mapping ID、代次、证明和运行版本。`d329cf8` 增加顶层 `scope_ref` 的条件透传，来源是资产投影，实际 resolver 未供该值；顶层 `config_ref` 仍为计划态修订文本，HTTP 路径的完整回执未进入 D3。新 `compare` 比较 `scope.digest`，没有比较正式 `scope_ref`。 | 验证并存储同一任务的实际调用号、结构化配置、Scope 引用及 `has_more`。旧 `sparql_digest` 仍为配置摘要，新 `submitted_sparql_digest` 标识 C2 提交给 Ontop 适配器的 SPARQL 字节，实际 SQL 与结果摘要按各自证据契约记录。 |

在隔离工作树用实际 D/E resolver、HTTP/inproc 适配器和 A/B/C Provider 做非破坏性探针。对 A4 HTTP 投影使用符合 BE-09 形状的替代响应，对 C2 使用 TestClient 和 RDFLib 替代传输。确认单候选提示冲突、唯一部分匹配、正式 QueryRequest 被 inproc 拒绝、嵌套 filters 被忽略、COUNT 被附带 limit 后遭拒，以及 LIST 在已审定 ConfigRef 不符时仍采用当前 ACTIVE。HTTP 可读正式查询行，但没有传递实际 `meta` 回执。D3 证据断言及 `d329cf8` 新增的两个证据比对用例用进程内字典替换存储完成验证。两份证据仅正式 `scope_ref` 不同仍被判作一致，真实 G1/G2 对账需要独立核对该引用。未访问数据库。上述差异来自未修改的 D/E 接缝。 [实际 resolver](../../ontoexec/app/asset_resolver.py#L77) [D1](../../ontoexec/app/d1.py#L62) [inproc](../../ontoexec/app/c2_inproc.py#L40) [HTTP](../../ontoexec/app/adapters_http.py#L42) [D3](../../ontoexec/app/d3.py#L111)

B2.2 指标和 B2.3 规则按正式定义、A6 版本和专业权限处理。E 固定服务以自身发布定义逐步解析依赖。B3 内容按类型供认知使用或由明确专业能力消费。仅声明关系查询的步骤需要 C2 依赖。当前 D1 正式路径统一要求 `READY`，既有 BE-08 引用层只面向已装配的 B1 依赖，其他专业和 E 步骤需按各自契约联验。

## 测试与范围验收

- **先失败再通过。** 修复前，下面两个测试节点共 6 个用例失败：5 个配置变化误报 `COMPATIBLE`，1 个 HTTP 回执缺 `call_id`。修复后同命令 6 passed。之后加入同宿主上游故障断言，再执行下列定向与全量回归。
- **最新主线复验，定向 345 passed、全量 744 passed**。两组均 0 failed、0 skipped，各有一条 Starlette TestClient 的 httpx 弃用提示。D/E 在关闭 fixture bootstrap 后复验 `test_d1_exact_context.py` 及 `test_c2_inproc_spec.py`，8 项通过，0 failed、0 skipped。另用内存存储替代运行 D3 证据断言及两项证据比对，共 3 项通过。
- 同宿主 HTTP/inproc 套件覆盖 Exact 配置漂移、COUNT/LIST、subject、分页、撤权和故障。另在本轮用真实 C2 Facade 与 D/E HTTP 适配器对照了实际 Provider 元数据，确认 D/E 的现有投影差异。Provider 无可信摘要时 HTTP 省略该可选字段，旧 `sparql_digest` 保留配置摘要。
- 使用既有虚拟环境 Python 3.13.8、FastAPI 0.161.1、Pydantic 2.13.5、pytest 9.1.1、RDFLib 7.6.0、httpx 0.28.1、mysql-connector-python 26.7.0。仓库声明 Pydantic 2.14.1，此版本 **NOT_VERIFIED**。本轮再次比对隔离工作树的固定 TTL 与 Git blob，LF 原始字节一致。SHA-256 为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`，匹配正式摘要。
- 运行的是真实 A4、C2、INT-02 组件和 HTTP Facade，使用合成持久化、身份/授权和 RDFLib 替代传输。未连接正式 MySQL/Ontop，也未写审批、授权或生产回执。交付前 `git diff --check` 和 9 文件清单均通过核对。

前两个测试节点用于实施轮复现及修复验证。恢复交付轮执行以下定向与全量命令。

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
& $python -m pytest -q --tb=short -p no:cacheprovider -o addopts='' tests/test_d1_exact_context.py tests/test_c2_inproc_spec.py
```

## #240 真实联验前置条件

| 负责方 | 最小前置条件 |
| --- | --- |
| #240 宿主及联调负责人 | 确认联调部署、测试租户、可对照的用例数据和预期行数、MySQL 元数据/事实库和迁移版本、获准只读连接及允许的审计写入。按 INT-02 在同一宿主注入 `ExecutionReferences` 和兼容端口，用同一请求 evidence 观察 A4 `COMPATIBLE` 并复核正式依赖。已有宿主和接入说明见 [#240 接入指南](issue-240-trusted-host-integration-guide.md)。 |
| A/B/C 与 G1 | 准备一条生效且已审核的 B1 Exact、当前 A5 PUBLISHED 修订及正式 item ID、有效 C1 资源、同一 `RuntimeKey` 的确切 ACTIVE C2 ConfigRef 和已验证的 Ontop 绑定。G1 提供同租户真实用户/应用双身份、可撤销委托、请求绑定的正式 `scope_ref` 和实际范围下推证明。正式通用候选供给与 B2/B3/C1 的完整专业装配另按相关权威确认。 |
| #391 D/E 与 G2 | 先以一个已授权任务核对同一 Exact、Mapping 修订、ConfigRef、Provider call ID、Scope 引用、分页和预期行，再验证撤权、漂移、故障及 D3/G2 同任务对账。用 HTTP/inproc 对照确认上述实际回执，补齐字段及 QueryRequest 差异后完成 #240/#391 联验。 |

## #391 评论要点

> A/B/C 已完成受信 Execution Context 两次 ConfigRef 比对，以及 C2 HTTP 实际回执和已提交 SPARQL 字节摘要。D1 候选逻辑、D2 query_spec 和 D3 证据已有主线进展。D1/D3 已可传递已有 Scope 引用并比对证据快照，正式 Scope 来源和引用对账仍待联验。实际 resolver 仍需透传 Exact 并保留 asset.kind 和完整 execution.references，D2 仍需对齐两种接缝的正式 QueryRequest、实际 ACTIVE 引用及回执。A5 候选权威和安全逻辑投影待共同确认。真实宿主、ACTIVE 配置、Ontop、G1 Scope 与 D3/G2 对账为 #240/#391 联合验收前置条件。
