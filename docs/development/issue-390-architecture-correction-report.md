# Issue #390 · 架构纠偏与数据分析联调衔接报告

2026-12-06，Asia/Shanghai。

**A/B/C 纠偏完成，可以作为独立变更交负责人审核。** 通用 A4 Context Bundle 已与新增的 C2 运行目标探测解耦。在既有隔离夹具中，A4 提供的 B1 Exact 语义引用可由受信执行侧通过正式 A5 Mapping 对应到 C2 查询项，并执行受限的类 COUNT。真实 MySQL/Ontop、F/G Go 客户端、D/E 实际联合调用和真实模型消费尚待联验。#390、#388 的关闭条件仍未满足。

## Git 基线与范围

本地分支为 `main`，本地 `HEAD` 与本地跟踪引用 `origin/main` 均为 `5bee543d7ae5d10b6dcd8beb9a6bcb7c6326b4dd`。GitHub 只读核查到远程 `main` 为 `98d2c39a17b7fba6bfab6e839ed390abb33da6f2`，领先本地 6 个提交，路径集中在 D/E 决策、图导出、控制台及进度文档。远程改动与本轮 A/B/C 文件无交集。本地工作基线及已有未提交成果保留，联调源码结论以此工作基线为准。先前的设计、实施和架构复审报告保留为各阶段记录，本报告更新其中关于 C2 提示的实施结论。 [远程差异](https://github.com/Jacksonhuf/enterprise_ai/compare/5bee543d7ae5d10b6dcd8beb9a6bcb7c6326b4dd...98d2c39a17b7fba6bfab6e839ed390abb33da6f2)

依据为 CAP-004/005/006、产品设计中的 A4 与 D1/D2 边界、技术架构 §6/§7、BE-08/09/10/12/13/13-1 和 INT-02。输入是业务选择器和宿主委托证据，输出是获权的读视图。A/B/C 各自的正式数据与配置权威均沿用原契约。 [正式基线](../00_current_project_baseline_index.md) [技术架构 §6–7](../03-architecture/03_platform_technical_architecture_consolidated_v0.3.md#L331) [BE-13](../../modules/ontologymodel/contracts/BE-13_b3_2_and_context_contract.md#L32) [BE-10](../../modules/ontologymodel/contracts/BE-10_c2_runtime_provider_contract.md)

## 纠偏结果及实际变更

| 范围 | 结果 |
| --- | --- |
| A4 Facade 和正式知识 | **PASS**。保留受信 `POST /api/a4/context-bundle`、`CONSUMER` 的 `SUMMARY/STANDARD`、B1/B2/B3 内容、C1 已授权依赖、A5 普通关联、A6 Exact、双身份/租户授权、预算及完整性。保留业务 IRI、语义类型、专业定义、可披露参数语义和来源。 |
| A4 与运行配置解耦 | **PASS**。撤下 C2 回调、两次活动目标比较及 COUNT 专用 `execution_hints`。保持 BE-13 裁剪与最终响应字节校验，C2 运行时间及提示字节退出知识预算。已授权 Exact 在 C2 缺配、慢读或读故障的隔离反例下返回相同知识，必要的 A6/B/G1/C1 边界继续故障关闭。 |
| C2 新增解析入口 | **PASS**。检索工作树、本轮远程差异和关联 Issue，`resolve_c2_class_query` 与运行槽扫描仅服务于撤下的提示及其专用测试，未见已确认的独立消费者或已发布合同证据。撤下该公开字段、解析方法及扫描。C2 服务、MySQL 仓储与 `HEAD` 一致。原 A5、BE-08/09/10/13、`ExecutionReferences`、`get_runtime_status`、`execute_semantic_query` 继续适用。 |
| v1 合同 | **PASS**。在未见外部发布依据的工作树 v1 中同步修订 Pydantic、JSON Schema、OpenAPI 和示例。旧 GET 和 Python Port 保持兼容。Discovery/知识读取、正式执行依赖与实际执行鉴权仍各按现行合同。 |
| 逻辑目标的通用解析 | **PARTIAL**。已证明从选定的正式 Mapping 修订匹配 IRI 和类型后，可取得真实查询项并进入既有 C2 Provider。共享的执行侧按意图选择正确 Mapping、消歧和串联 D1/D2 的能力仍待 #391/#240。A4 继续供给正式的业务语义输入。 |

本轮增量修改为 `abc_provider.py`，`a4_service.py`、`a4_bundle.py`、`a4_consumer.py`，`c2_service.py`、`c2_mysql.py`（撤下新增段后与 Git 基线一致），两个契约测试 `test_a4_consumer_bundle.py`、`test_int02_abc_provider.py`，消费 v1 Markdown/JSON Schema、INT-02 契约以及本报告。最终工作树仍包含前轮已经完成的 A4 Router、受信宿主和 BE-13 入口指引。 [Facade](../../modules/ontologymodel/backend/src/cognitive_platform/domains/a_assets/a4_rest.py#L172) [消费契约与示例](../../modules/ontologymodel/contracts/a4.context-bundle.consumer.v1.md) [JSON Schema](../../modules/ontologymodel/contracts/a4.context-bundle.consumer.v1.schema.json)

## 数据分析联调的实际供给链

| 阶段 | 可用字段及权威 | 已实现的边界与剩余缺口 |
| --- | --- | --- |
| F 组织逻辑任务 | A4 的 `asset_id`、`reference.exact`（B1 版本、包摘要、A6 生效代次、语义 IRI/类型与选用的标注修订）。B1 提供类、属性、关系和范围，B2/B3 提供正式业务定义、业务参数语义及所用专业引用。 | 可作为选择业务对象、属性或关系的依据。分析目的、操作、用户给定条件与上下文预算由 F 表达。业务量具体可计算性仍取决于正式能力、数据范围和执行权威。 [B1/B2/B3 投影](../../modules/ontologymodel/contracts/a4.context-bundle.consumer.v1.md#L39) |
| 选择 Mapping 和查询项 | A5 `get_effective_revision` 给出已选 Mapping 的发布修订与授权依据，`derivation_input` 校验 B1/C1 并读正式候选。B1 类 IRI 与 `ClassItem.iri` 匹配，查询根来自该正式项的 `item_id`。属性和边同样由对应正式项、类型和所属主体限定。 | 由受信执行侧选定适用的 Mapping。A5 服务现有读取入口需要已选的 Mapping ID，`list` 也接收有界候选 ID。当前已验证「从已选正式 Mapping 得到查询项」，通用任务下「从获权候选中选择 Mapping」及歧义处理尚需 D1 和宿主衔接。 [A5 正式发布读取](../../modules/ontologymodel/backend/src/cognitive_platform/domains/a_assets/a5_service.py#L186) [A5 派生输入](../../modules/ontologymodel/backend/src/cognitive_platform/domains/a_assets/a5_service.py#L286) |
| 实际配置、依赖与版本 | 已知 `RuntimeKey(asset_id, mapping_id)` 后，可信消费者可按 BE-10 调用 `c2_status/get_runtime_status` 取得当前引用。C2 派生项来自 A5 映射项，依赖包含 A6/B1 正式状态、A5 发布、C1 资源/来源修订、可用性及绑定。受信 `EXECUTION_CONTEXT` 呈现经 BE-08 证明的依赖、兼容引用及可选 ConfigRef。 | 旧 A4 `ExecutionReferences` 分支当前限 B1 且需装配证明权威。预生产配置只提供清单场景，D 不能假定所有知识资产都已有通用 ConfigRef。即使取得引用，执行时仍需重验生效状态及依赖。 [BE-08 快照](../../modules/ontologymodel/contracts/BE-08_abc_integration_version_consumption_contract.md#L10) [受信执行引用](../../modules/ontologymodel/backend/src/cognitive_platform/domains/a_assets/a4_service.py#L549) [C2 上游复核](../../modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_dependencies.py#L76) |
| C2 受控查询与回执 | 现有 `QueryRequest(config, call_id, query)` 接收正式项 ID。C2 验证活动配置和双身份，G1 的 `ScopeAuthority` 针对完整请求给出范围，C2 以内置查询器构造有界 SPARQL，执行后复核范围和依赖。Provider 返回行、调用 ID、实际配置、Scope 引用和分页状态。 | 服务支持类 LIST、单属性、单跳关系及类 `COUNT(DISTINCT subject)`，按适用形状支持 subject 过滤和分页。当前联调证据为类 COUNT 及既有单跳离线测试。复杂多字段、跨期、分组统计、指标、规则和图 Provider 的实际执行仍待相应任务验证。 [正式查询形状](../../modules/ontologymodel/contracts/BE-10_c2_runtime_provider_contract.md#L44) [C2 编译器](../../modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_query.py#L20) [Provider 执行](../../modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_service.py#L361) |

单条验证使用现有 INT-02 隔离夹具。测试先从真实 A4 服务读取并校验 B1 类的 Exact IRI，再由真实 A5 服务从 **PUBLISHED** 修订读取派生输入，按类和 IRI 匹配 `ClassItem.item_id`。已选 Mapping 键来自受信夹具，查询项取自正式发布快照。同一 C1 资源修订、A6 生效代次和 A5 映射修订按正式服务校验。C2 通过既有端口读取 ACTIVE 配置、编译 Scope 约束的 COUNT，并核对结果中的实际 ConfigRef、Scope 与调用 ID。RDFLib 替代传输返回 `1`；撤销同一身份的 Scope 后，查询返回 `QUERY_DENIED`，无第二次传输。应用服务、权威检查与 SPARQL 编译执行代码为项目实现；仓储、治理证据、范围数据、连接与 Ontop 网络为替身。 [可复现契约测试](../../modules/ontologymodel/backend/tests/contract/test_int02_abc_provider.py#L120)

## F/G、D/E 与宿主联调前置

| 责任与状态 | 当前实际接缝 | 下一步与验收 |
| --- | --- | --- |
| **#390 / F/G · PARTIAL** | F/G Go 的资产 Context 走单资产 GET，直接 A4 客户端请求主要传层级/视图，版本响应读取偏向 B1 的 `package_version`。关系工具由 F 服务端经执行 Context 预取 ConfigRef，与模型提供的对象项参数组成嵌套查询。仓库内没有已发布 Bundle Go 消费的证据。 [Go A4 客户端](../../backend/platform/internal/platform/connectors/abc/client.go#L261) [版本投影](../../backend/platform/internal/platform/connectors/abc/client.go#L443) [关系工具](../../backend/platform/internal/platform/adapters/runtime/assets.go#L251) | 真实委托下调用 POST，服务端保留正式 B1/B2/B3 Exact 与语义选择，按发布许可筛选和投影。向 D 交结构化业务意图和语义引用，由受信执行侧取得具体配置和实际项。至少完成一轮真实 Go 消费。 |
| **#391 / D1 与 A5/C2 依赖交接 · BLOCKED** | Resolver 已能解析受信 `EXECUTION_CONTEXT` 中可选的 ConfigRef。D1 重新构造资产快照并写死 B1，版本校验只比较文本版本，未保留或交叉验证精确摘要、生效代次、Mapping ID、ConfigRef 和兼容证明。 [Resolver](../../ontoexec/app/asset_resolver.py#L148) [D1](../../ontoexec/app/d1.py#L61) | 将现行受信资产/专业版本/执行证明带入 D1。先从可信的、已选 Mapping 或已批准候选中解析，随后用 Exact IRI、语义类型和 Mapping 声明校验 `item_id`。唯一有效绑定才构造请求，歧义、缺配、撤权或漂移拒绝。若现有授权端口无法供给候选，D/E 与 A/B/C 再确认一个最小的受信执行读取接缝。 |
| **#391 / D2 HTTP 与 inproc · PARTIAL** | 现有 C2 HTTP 入口接收 `query_ir:{config,call_id,query}`，用宿主证据校验后调用既有 Provider。D2 HTTP 可转发 Go 当前提供的形状；inproc 要求宿主注入 `AbcProviders` 和 opaque evidence，从 `asset.mapping_version` 取 Mapping ID，读顶层项并自行构造有限字段，未保留同一嵌套请求的 COUNT、subject 等语义。本轮仅发现测试实际完成 inproc 注入。 [C2 HTTP](../../modules/ontologymodel/backend/src/cognitive_platform/c2_http.py#L25) [D/E HTTP](../../ontoexec/app/adapters_http.py#L42) [inproc](../../ontoexec/app/c2_inproc.py#L42) | 由 D2 将同一受信执行依赖和已校验语义任务规范化到同一 C2 请求，两种传输以同一 fixture/query 对照操作、范围、版本及故障。按能力接专业 Provider，保留图、文档、指标和规则的独立执行边界。 |
| **#391/#388 / Scope 与证据 · PARTIAL** | C2 先应用请求级 Scope，再核对回程结果和新授权。HTTP 响应元数据含配置与 Scope，D/E HTTP 投影只保留耗时和生成摘要；D3 顶层配置与 Mapping 字段来自资产快照。inproc 可形成额外 C2 回执，实际 D3/G2 同请求比对仍缺。 [C2 HTTP 回执](../../modules/ontologymodel/backend/src/cognitive_platform/c2_http.py#L46) [D/E HTTP 投影](../../ontoexec/app/adapters_http.py#L133) [D3 证据](../../ontoexec/app/d3.py#L111) | 绑定 D 任务、实际 C2 call ID、正式 A6 Exact、A5 修订、实际 ConfigRef 和请求 Scope。用同一关联 ID 在 D3 与 G2 查回结果、错误及撤权证据。 |
| **#240 / A/B/C 与运维 · BLOCKED** | WeKnora 预生产适配器仍基于可选固定 C2 清单，`PreprodC2Ports` 固定一组对象/配置及主体 IRI，并在共享 readiness 中探测 Ontop。正式 B2/B3 审核和 C1 专业资源有效性端口等待宿主接线。 [宿主装配](../../modules/ontologymodel/backend/src/cognitive_platform/weknora_preprod_host.py#L563) [Scope 清单](../../modules/ontologymodel/backend/src/cognitive_platform/preprod_c2.py#L256) [共享 readiness](../../modules/ontologymodel/backend/src/cognitive_platform/weknora_preprod_host.py#L599) | 提供明确授权的隔离 MySQL/Ontop 测试环境、只读查询主体、当前 Mapping/配置/作用域、回执检查条件及 B2/B3/C1 权威。共享 readiness 拆分是后续独立工作。 |
| **#388 / 真实跨模块和模型 · NOT_VERIFIED** | 历史已有固定 COUNT 的实际预生产记录。当前任务书和会话未提供可对现行部署运行查询的隔离环境及授权。本轮证据止于隔离 A/B/C 测试和跨模块源码核查。 [历史预生产证据](test-report-c2-preprod-execution-20261205.md) | 在已授权环境对同一语义任务完成 F3→D→专业 Provider，核对结果、真实范围和 D3/G2 证据。其他能力按对应权威独立验收。 |

## 本轮验证

Python 3.13.8，复用现有环境。FastAPI 0.161.1、mysql-connector-python 26.7.0、RDFLib 7.6.0、httpx 0.28.1、pytest 9.1.1。实际 Pydantic 为 2.13.5，仓库声明为 2.14.1。以下回归结果使用实际安装版本，声明版本的回归为 **NOT_VERIFIED**。现存环境和依赖声明均保留。

| 检查 | 命令或证据 | 结果 |
| --- | --- | --- |
| 定向单元和契约 | 模块目录中使用 `PYTHONPATH=backend/src`、`PYTHONDONTWRITEBYTECODE=1`，运行 `python -m pytest -q -p no:cacheprovider backend/tests/contract/test_a4_consumer_bundle.py backend/tests/contract/test_int02_abc_provider.py backend/tests/contract/test_opt04_a4_provider.py backend/tests/contract/test_be13_context_contract.py backend/tests/unit/test_trusted_host.py backend/tests/unit/test_be10_c2_runtime.py`。 | **PASS · 119 passed**。包括两种业务结构、多专业组合、C2 无活动槽/慢探测/故障对确切知识无影响、必要 C1/A6 故障关闭、B/G1/撤权、预算、旧契约及 C2 回归。 |
| 完整 A/B/C 单元与契约 | 将本地 `HEAD` 的 A/B/C 和测试所需根校验脚本归档到隔离目录，叠加当前模块差异，运行 `python -m pytest -q --tb=short -p no:cacheprovider backend/tests/unit backend/tests/contract`。 | **PASS · 734 passed**。TestClient 有一条 httpx 弃用提示。 |
| 固定 TTL 的工作区差异 | `git ls-files --eol` 及字节哈希比对。 | 工作区 CRLF 摘要为 `0c065092a0f3595c2dab973102637d7aefc155f3e6823b0466b7f06731551927`，Git LF 摘要为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`，与正式固定值一致。固定摘要校验需要 Git 原始字节，隔离归档复验保留了工作区 TTL。 |
| Schema / OpenAPI / 示例 | 对照三个 Pydantic 模型生成的 JSON Schema，使用 `Draft202012Validator` 和模型验证示例，检查受信宿主 OpenAPI。 | **PASS**。请求、成功与错误定义一致，示例通过。新 Schema 与 OpenAPI 中已移除执行提示和 COUNT 参数定义。 |
| D/E 兼容接口只读核查 | 使用当前 `EXECUTION_REQUEST_COMPAT.is_valid` 复现基础关系、图、文档、`plan/step` 和 `plan_step_key`。 | **PASS · 核查结果**。基础关系形状通过，其余四种形状被该兼容校验器拒绝。此证据限校验器。 |
| Git 差异 | `git diff --check`、对照当前未跟踪交付物，核对 C2 两个文件相对 `HEAD`。 | **PASS**。改动集中在授权的 A/B/C 代码、契约、测试及报告。 |

提交判断：当前本地变更可独立提审，不依赖同轮修改 F/G、D/E、部署或数据库。合入前由负责人核对远程基线、正式依赖版本和契约发布状态。真实 A/B/C 宿主连线、#391 的执行侧解析衔接以及真实 F/G 联验仍是关闭条件。
