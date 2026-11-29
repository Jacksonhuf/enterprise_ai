# A/B/C 模块跨团队联调交接指南

## 1. 文档说明

本指南供 D/E、F/G、前端及共享集成环境维护人员使用，覆盖 A1–A6、B1–B3、C1–C2 和已有的版本消费接缝。快照日期为 **2026-11-29（Asia/Shanghai）**，分支 `master`，HEAD `43e4538bb99ae027ec540a2f6fbcba396ef43ffb`。文档状态为 **BE-14-PREP 工程交接快照**。共享环境、实际装载数据和端到端联调状态为 `NOT_VERIFIED`。

正式设计依据为项目基线索引中的业务蓝图、能力目录和决策日志 V1.2，产品设计 V1.1，技术架构及工程参考 V0.3，以及 H03 和技术架构交接。本文按当前源码和契约记录接口形状，按历史报告记录当时的实测范围。联合生产接缝仍为 `PROPOSED / PENDING_PEER_CONFIRMATION`。 [正式基线索引](../../00_current_project_baseline_index.md) · [项目指令](../../../AGENTS.md) · [本轮核验报告](../reports/BE-14-PREP-INT-01_execution_report_20261129.md)

## 2. 模块职责与调用边界

A、B、C 是一个 Python 模块化单体中的逻辑业务模块。浏览器和外部应用通过经受信装配开放的 HTTP 入口调用。单体内通过 Application Service、Port 或 Contract 直接调用，禁止 HTTP 回环和跨域访问 Repository、ORM 或表。

| 模块 | 写入权威 | 当前供给与依赖 |
| --- | --- | --- |
| A | A1 稳定资产身份和专业绑定，A2 分类及通用元数据，A3 责任，A4 派生搜索投影，A5 普通关联和 Mapping，A6 正式状态和版本事件 | A4 经授权聚合 A1/A2/A3/A6、A5 和 B 的专业供给。A5 从 B1 和 C1 取确切输入，受信编排调用 C2。A3 Owner 仅表示责任。 |
| B | B1 原始 TTL 模型包、校验、审核及标注，B2 术语/指标/规则，B3 五类专业知识及版本 | 专业管理走 B 服务，下游正式发现与上下文走 A4。B 通过装配的只读接缝核验专业引用。A6 持有通用生效状态。 |
| C | C1 数据源、资源、Document 及来源元数据，C2 派生配置、运行指针及查询回执 | C2 经公开服务读取 A5 正式 Mapping、B1/A6 审核及版本和 C1 有效资源，交 Ontop 执行受控关系查询。外部业务事实由源系统或授权的样板库维护。 |

受保护调用传入服务器核验链上的不透明 `evidence`。直接模式需要真实 User，委托模式还需要 Application/Agent，各主体均须覆盖动作、资源及范围，应用允许资产和专业权限也须满足相应接缝。`SecurityContext` 是核验后值类型，服务进程身份只用于底层连接。默认缺少可信提供方时拒绝。D/C 对实际事实范围独立校验。 [模块契约](../../../contracts/BE-02_abc_module_contracts.md) · [G1 安全契约](../../../contracts/BE-02_g1_security_contract.md)

## 3. 接口清单

### 3.1 已挂载 HTTP

当前业务 HTTP 有 **2 条，均属 A4**。下表同时列出 1 条基础探活。B、C，以及 A1/A2/A3/A5/A6 的管理服务、多资产 Context 和 A4 投影服务，使用下文列出的同进程接口。默认入口 `cognitive_platform.main:app` 已挂载 A4，但 `a4_request()` 默认返回空，受保护调用会先返回 `503 UNAVAILABLE`。成功调用需受信装配提供 `A4Request(service, evidence)`，认证协议、网关和对外开放范围由联调环境确认。FastAPI 的 `/docs` 和 `/openapi.json` 可确认路由，完整业务查询字段以 Router 和契约为准。

| 模块 / 能力 / 名称 | 类型、方法和路径 | 请求与版本 | 成功输出 | 身份与授权 | 状态与证据 |
| --- | --- | --- | --- | --- | --- |
| A / A4 / Discover | HTTP API，`GET /api/a4/assets` | 查询参数见下文。CONSUMER 正式资产按 A6 当前生效版本，增强结果可返回精确引用。 | 基础 `items, next_after`。增强另含 `next_cursor, status, completeness, ambiguous, evidence_completeness`，`next_after` 为 null。 | `a4.discover` 或 `a4.discover.governance`，目录和逐资产授权，叠加 A123、A6 和对应专业读取。增强检索依赖有界授权枚举、投影和签名密钥。 | Router 已实现，默认关闭受保护访问。 [Router](../../../backend/src/cognitive_platform/domains/a_assets/a4_rest.py#L56) · [BE-12 契约](../../../contracts/BE-12_a4_asset_discovery_contract.md) |
| A / A4 / Get Context | HTTP API，`GET /api/a4/assets/{asset_id}/context` | A1 的 32 位小写十六进制 ID。`view`、`level` 可选。精确消费用 `version,digest,activation_revision`，B1 单元还传 `iri,semantic_kind`，有标注修订时传 `annotation_revision`。 | `level, asset`，精确请求另含 `exact_reference`。STANDARD 增加 `professional, associations`，EXECUTION_CONTEXT 再增加 `execution`。 | 逐资产按层授权，高层需要低层权限，治理另需治理权限。Owner、关系、执行引用及证据 ID 独立授权。精确引用需可发现及投影权限、当前版本有效。 | Router 已实现，默认关闭受保护访问。 [Router](../../../backend/src/cognitive_platform/domains/a_assets/a4_rest.py#L86) · [BE-09 契约](../../../contracts/BE-09_a4_discovery_context_contract.md) |
| 平台 / 探活 / health | HTTP API，`GET /health` | 无业务入参、资产版本或业务身份要求。 | `200 {"status":"ok"}`。仅反映 HTTP 进程能响应。 | 匿名。 | 已实现。 [健康处理器](../../../backend/src/cognitive_platform/api/health.py) |

**Discover 查询与响应。** `view=CONSUMER` 为默认，另有 `GOVERNANCE`。基础筛选支持 `domain, kind, category, technical_type, tag, status, after, limit`。`domain` 指 A2 业务域。基础分页按资产 ID 排序，`after` 取上页 `next_after`。增强模式用 CONSUMER，支持 `query`（1–1024 字符）、`clues, expanded, prefer_kinds`（每项最多 8 条，HTTP 用 JSON 数组单次 URL 编码）、`unit_kind`（B1 的 `CLASS / DATATYPE_PROPERTY / OBJECT_PROPERTY`）、`include_related`（默认 `true`，用小写布尔字面量）、`cursor`。增强分页沿用原参数并传 `next_cursor`，授权、版本、查询或绑定主体变化时重新从首页读取。每页 1–20，授权候选最多 32 个 A1 ID。增强搜索硬筛 `C1_RESOURCE` 返回 503，既有基础筛选枚举可用，但常规 CONSUMER 缺正式供给时为空。 [查询类型](../../../backend/src/cognitive_platform/domains/a_assets/a4_model.py) · [搜索实现](../../../backend/src/cognitive_platform/domains/a_assets/a4_service.py#L324)

基础条目含 `asset_id, kind, name, domains, categories, technical_types, tags, status, lifecycle_revision`。增强条目增加 `professional_name, professional_domain, exact_reference, score, type_preferred, match_kind, matches, associations, matches_truncated`。专业字段和精确引用可因权限为空。`ambiguous=true` 时需保留候选交由授权使用者或业务流程消歧，`NO_MATCH` 只说明本次授权范围与筛选内无结果。 [排序与结果投影](../../../backend/src/cognitive_platform/domains/a_assets/a4_rank.py) · [BE-12 契约](../../../contracts/BE-12_a4_asset_discovery_contract.md)

**Get Context 层次。** 默认 `SUMMARY / CONSUMER`。`asset` 增加简介、专业键、可授权披露的 Owner 及版本。B1 保留 `package_version`，B2/B3 用 `professional_version`，均带生效修订。治理 SUMMARY 可见有权的未生效登记或停用记录，高层正文仍要求当前 `EFFECTIVE`。`STANDARD` 给专业摘要和有界一跳关联，关联可见性为 `VISIBLE_ONLY` 或 `UNAVAILABLE`。`EXECUTION_CONTEXT` 的 `execution={status,references,hint}` 只有 B1 已装配且精确 BE-08 兼容证明可核验时才可能为 `COMPATIBLE`。无证明时为 `NOT_READY`、`references:null`，可选证据 ID 独立裁剪。执行侧始终重新核验。 [A4 服务](../../../backend/src/cognitive_platform/domains/a_assets/a4_service.py#L599) · [脱敏响应样例](../validation/abc_val_samples/a4_context_responses.json)

| HTTP | 错误 JSON 中的 `error.code` | 调用方处理 |
| --- | --- | --- |
| 400 | `INVALID_REQUEST` | 修正未知或重复参数、无效范围、数组格式或不完整精确选择器。查询串上限 2048 字节。 |
| 404 | `NOT_FOUND` | 未找到、无权或精确引用已失效使用同一响应。必要时重新 Discover。 |
| 409 | `CURSOR_STALE` | 丢弃原游标，从首页重新获取。 |
| 503 | `UNAVAILABLE`、`RESPONSE_LIMIT` | 核对受信装配和依赖，响应过大时缩小请求。单资产和 Discover 的响应预算 64 KiB、同步观察预算 2 秒。 |

两条 A4 路由的业务错误统一为 `{"error":{"code":"..."}}`，成功与业务错误均带 `Cache-Control: no-store`。框架自身的 404/405 等响应仍遵循 FastAPI。 [HTTP 实现](../../../backend/src/cognitive_platform/domains/a_assets/a4_rest.py)

**本机 ABC-VAL 工具。** `GET /abc-val`（HTML）、`GET /api/abc-val/status`（可选 `case=vip|key`）、`POST /api/abc-val/query`（JSON `case` 与 `operation=places|orders|chain|count_orders`）、`GET /api/abc-val/evidence/{evidence_id}`（32 位 ID、可选 `case`）共 4 条隐藏路由。状态给运行就绪摘要，查询给固定场景结果和受权证据引用，证据读口给脱敏记录。要求本机回环、显式挂载和本机操作者认证，POST 另检查 Origin 和约定头，默认 `503 NOT_READY`、原因 `WORKBENCH_DISABLED`。无权证据使用 `404 NOT_FOUND_OR_DENIED`。该工具供本机 PoC 使用，跨团队联调使用 A4 业务路由或同进程服务。 [本机工具契约](../../../contracts/ABC-VAL-06_workbench_contract.md) · [路由实现](../../../backend/src/cognitive_platform/abc_val_rest.py)

### 3.2 A 模块的 Python Application Service

以下各表的接口类型为 **Application Service 或明确标注的专业供给适配**，无 HTTP Method/Path。除类型选择器外，首参均为受信 `evidence`，表中省去。`IMPLEMENTED` 表示源码已有该接口，所需装配与验证范围见第 7–9 节。内部异常使用类型及固定 `.code`，各团队按自己的公开合同映射，A4 的 HTTP 映射见上。

| 模块能力 / 接口名 | 输入 → 输出 | 权限、版本与错误 | 状态 / 证据 |
| --- | --- | --- | --- |
| A1 `AssetService.prepare_registration / register_asset` | `ProfessionalRef`，新登记带 `Responsibility(owner, maintainer?)`。预检返回建议元数据、已有 ID 和缺项，登记返回稳定 `asset_id`。 | `a1.register / a1.read`、专业读取及新建的 `a3.assign` 和主体目录。A1 保持专业逻辑键唯一。缺 Owner 为 `OWNER_REQUIRED`，无权/无匹配为 `AuthorizationDenied`。 | IMPLEMENTED。 [BE-06 契约](../../../contracts/BE-06_a123_asset_management_contract.md) · [服务](../../../backend/src/cognitive_platform/domains/a_assets/a123_service.py) |
| A1–A3 `AssetService.find_by_professional_ref / get_asset / list_assets` | 专业键或一组显式 A1 ID（最多 32），可选元数据筛选。返回绑定 ID/空、`Asset` 或资产元组。 | `a1.read` 或逐 ID `a123.read`。实际类型包括 B1、B2 三类、B3 五类、C1 及 A5。资产投影包含专业快照、A2、A3 各自修订，未找到可为 `NOT_FOUND`。 | IMPLEMENTED。 [模型](../../../backend/src/cognitive_platform/domains/a_assets/a123_model.py) · [来源适配](../../../backend/src/cognitive_platform/domains/a_assets/a123_sources.py) |
| A1/A2/A3 `AssetService.refresh_professional_snapshot / update_metadata / update_responsibility / responsibility_history` | 刷新用 A1 ID/A1 预期修订。A2 传 `Metadata`，A3 传 `Responsibility` 及更新原因，写入都用各自 `expected_revision`。返回相应新修订。历史按 `after_revision,limit` 读事件元组。 | `a1.refresh` 及专业读取、`a2.update`、`a3.update/assign`、`a3.history` 分别核验，A3 核验责任主体。典型 `WRITE_CONFLICT / SOURCE_UNAVAILABLE / STORAGE_ERROR`。 | IMPLEMENTED。 [服务](../../../backend/src/cognitive_platform/domains/a_assets/a123_service.py#L244) |
| A4 `A4Service.discover / get_context` | `DiscoverQuery` 或 A1 ID 加 `level,view,exact`（`ExactReference`）。返回第 3.1 节业务响应。 | 目录、内容层次和端点授权分开，精确选择器绑定当前正式版本、摘要、生效修订及可选 B1 单元。无权抛 `AuthorizationDenied`，其他为 `A4Error.code`，如 `CURSOR_STALE / UNAVAILABLE`。 | IMPLEMENTED，HTTP 装配另需。 [源码](../../../backend/src/cognitive_platform/domains/a_assets/a4_service.py) |
| A4 `A4Service.get_context_bundle` | `ContextQuery` 含 1–8 个 `ContextReference`，可带确切版本、深度 0–2、预算和关系偏好。返回 `primary,contents,relations,followup`、层级、观察及完整性。 | 各主资产和必需依赖都须获准，B3.2 才可选步骤/视角。缺证明的执行位为 `NOT_READY`。输入错误 `INVALID_REQUEST`，必要供给超限 `RESPONSE_LIMIT`。 | IMPLEMENTED。 [组合实现](../../../backend/src/cognitive_platform/domains/a_assets/a4_bundle.py) · [BE-13 契约](../../../contracts/BE-13_b3_2_and_context_contract.md) |
| A4 `A4Service.search_projection` | A1 ID、可选 `after,limit`（默认 12，上限 32）。返回 `asset,owner,units,next_after,relationships`。 | `a4.projection.read` 加摘要和专业读取，复核当前版本和关系，同步观察预算 5 秒。适用 `AuthorizationDenied / A4Error`。 | IMPLEMENTED，受权专业供给读取。 [源码](../../../backend/src/cognitive_platform/domains/a_assets/a4_service.py#L663) |
| A5 `A5Service.validate / create / revise / get / list` | A5 ID 加 `Candidate` 做静态验证或保存，修订带 `expected_revision`。读取可传确切修订，列表带显式 ID（最多 32）和筛选。返回诊断、`Snapshot` 或快照集合。 | `a5.validate/create/revise/read` 及 C1/B1 范围。默认 `get` 读最新已保存修订。`A5Error.code` 如 `WRITE_CONFLICT`，静态通过只说明候选通过校验。 | IMPLEMENTED。 [BE-05 契约](../../../contracts/BE-05_a5_mapping_contract.md) · [服务](../../../backend/src/cognitive_platform/domains/a_assets/a5_service.py) |
| A5 `A5Service.get_formal_revision / get_effective_revision / publish / revoke` | Mapping ID，发布带确切候选修订，写入带 `expected_generation`（首次 0）。返回 `FormalRevision` 含修订、代次、状态与 `approval_ref`，`get_formal_revision` 未发布可为空。 | 区分 `a5.read/publish/revoke` 并核验涉及资源，代次冲突 `WRITE_CONFLICT`。有效读仅接受 `PUBLISHED`，未发布和撤销为 `FORMAL_REVISION_NOT_FOUND / FORMAL_REVISION_REVOKED`。 | IMPLEMENTED。 [正式版本服务](../../../backend/src/cognitive_platform/domains/a_assets/a5_service.py#L186) |
| A5 `A5Service.derivation_input` | Mapping ID 与必填 `revision`。返回 `DerivationInput(snapshot,relations,members)`。 | `a5.read/derive` 及专业读取。限定关系型，复核 C1 资源/来源修订、结构指纹、B1 包和成员摘要。异常包括 `NOT_RELATIONAL` 及依赖版本错误。 | IMPLEMENTED，给 C2 的内部派生输入。 [服务](../../../backend/src/cognitive_platform/domains/a_assets/a5_service.py#L286) |
| A5 `AssociationService.add / withdraw / outgoing / active_for_discovery` | `OrdinaryAssociation(kind,source,target)` 或关系 ID/源 A1 ID/显式候选 IDs。返回稳定关系 ID、撤回结果或授权关系集合。 | `a5.association.write/withdraw/read`，带两端资产与关系范围。端点用确切版本/摘要及可选 B1 单元。发现批读的 `check_access` 由可信 A4 装配。失效、冲突和拒绝按 A5 内部错误。 | IMPLEMENTED。 [关系服务](../../../backend/src/cognitive_platform/domains/a_assets/a5_associations.py) · [BE-11 契约](../../../contracts/BE-11_cognitive_asset_contract.md) |
| A5/C2 `PublishAndEnableService.execute / get_status` | 用户确认 `consent` 或操作 ID。返回 `PublishStatus`，含 `NOT_PUBLISHED / PUBLISHED_NOT_ENABLED / ENABLED / STATE_UNKNOWN`、失败与读回信息。 | 受信意图绑定主体、候选摘要、正式代次、C2 指针和序号及有效期。分别授权 A5 正式发布、C2 配置验证和激活。同操作再次提交只对账。拒绝抛 `AuthorizationDenied`，阶段失败见 `failure_code`。 | IMPLEMENTED，场景装配已存在。 [编排](../../../backend/src/cognitive_platform/a5_publish_enable.py) · [BE-05 契约](../../../contracts/BE-05_a5_mapping_contract.md) |
| A6 `LifecycleService.activate / deactivate / get_lifecycle / get_lifecycles / history` | A1 ID，写入用 `expected_revision,reason`，可带 `request_id`，生效还带 `ProfessionalVersion(ref,version)`。返回事件、批量事件映射或历史。 | `a6.activate/deactivate/read/history` 及 A123 权限。B1/B2/B3 各自核验专业审批，B3 核验必需依赖。内部 `AssetError` 例 `WRITE_CONFLICT / COMMIT_OUTCOME_UNKNOWN`，后者先按请求/版本读回。 | IMPLEMENTED，C1/A5 通用生命周期适配待接线。 [服务](../../../backend/src/cognitive_platform/domains/a_assets/a6_service.py) · [BE-07 契约](../../../contracts/BE-07_a6_b1_lifecycle_contract.md) |
| A6 `LifecycleService.resolve_effective` | A1 ID、`dependency=ConsumerDependency(resource,object_id,revision)`。返回确切 `AssetVersion`（专业键、摘要、审核引用/修订、生效修订）。 | `a6.resolve` 加专业范围。停用或缺状态 `ASSET_UNAVAILABLE`，审核漂移 `PROFESSIONAL_EVIDENCE_CHANGED`，缺精确可信证明 `VERSION_INCOMPATIBLE`。 | IMPLEMENTED，兼容证明来源待正式接线。 [服务](../../../backend/src/cognitive_platform/domains/a_assets/a6_service.py#L304) |

A4 的 `refresh_projection / rebuild_projection / maintain_projection` 属维护或提交回调，使用受信维护证据。普通伙伴走 Discover、Context 或授权投影读。增强 Discover 在配置了维护证据时可触发本域投影修复。投影仍按专业权威复核，投影表仅归 A4 使用。 [维护实现](../../../backend/src/cognitive_platform/domains/a_assets/a4_service.py#L376)

### 3.3 B 模块的 Python Application Service

| 模块能力 / 接口名 | 输入 → 输出 | 权限、版本与错误 | 状态 / 证据 |
| --- | --- | --- | --- |
| B1 `B1Service.register / catalog` | `Model(domain,model)` 和标签，或显式模型元组。返回登记记录或授权模型投影。 | `b1.register/read` 以模型为范围，版本另行授权。典型错误为 `MODEL_CONFLICT` 或拒绝。 | IMPLEMENTED。 [B1 契约](../../../contracts/BE-03_b1_business_semantic_contract.md) · [服务](../../../backend/src/cognitive_platform/domains/b_cognition/b1_service.py) |
| B1 `B1Service.import_package / read_package / browse / rebuild_index` | `Version(Model,version)`。导入传 `Member(name,content)` 元组及可选外部目标版本。输出包摘要与校验、确切成员字节及摘要、审核史或派生语义索引。 | `b1.import/read/rebuild` 以确切版本为范围。同版同字节导入幂等，异字节 `VERSION_CONFLICT`。失败可含逐层诊断，如 `VALIDATION_FAILED / VALIDATION_BLOCKED / SOURCE_INTEGRITY_ERROR`。 | IMPLEMENTED。 [版本服务](../../../backend/src/cognitive_platform/domains/b_cognition/b1_service.py#L103) |
| B1 `B1Service.annotate / annotation_history / record_review` | 确切版本、IRI 及显示名/别名/说明，或审核结果 `APPROVED / REJECTED / CHANGES_REQUESTED`。返回追加标注修订、历史或审核记录。 | `b1.annotate/read/review`，均独立于原 TTL。审核记录仍须经受信审核时授权核验才可供 A6。典型 `NOT_FOUND / STORAGE_ERROR`。 | IMPLEMENTED。 [服务](../../../backend/src/cognitive_platform/domains/b_cognition/b1_service.py#L164) |
| B1 `B1Service.search / outgoing / incoming / read_search_index` | 显式版本与 `text` 或 `iri`，或源/目标确切版本，或确切版本加包摘要和可选 IRI。返回授权命名类命中、引用投影或专业索引。 | `b1.read`，仅已授权显式范围，外部引用固定绑定。错误如 `INVALID_SEARCH`、`AuthorizationDenied`，隐藏目标不披露绑定。 | IMPLEMENTED。 [服务](../../../backend/src/cognitive_platform/domains/b_cognition/b1_service.py#L154) · [BE-11 契约](../../../contracts/BE-11_cognitive_asset_contract.md) |
| B1 专业供给适配 `B1Search.unit / exact_annotation / page / contents` | `B1Reference`（包版本/摘要与 IRI/类型），或 `Version,digest,label` 加分页/数量。返回 `SemanticUnit`、有效标注修订/空、专业内容页或有界批量供给。 | 底层独立 `b1.read`，标注另从可信来源验证确切修订，缺可信证明只供 TTL。错误如 `INVALID_SEARCH / SEARCH_LIMIT` 或拒绝。 | IMPLEMENTED。`B1Search.context` 仅供已取证的内部装配使用。 [适配](../../../backend/src/cognitive_platform/domains/b_cognition/b1_search.py) |
| B2.1–2.3 `B2Service.create / edit / get / list` | `Key(kind,object_id)`，种类 `TERM / METRIC / RULE`。写入相应定义，编辑带 `expected_revision`，读可指定 `revision`，列表用有权领域和可选锚点。返回 `Snapshot(key,revision,digest,definition)` 或分页。 | `b2.create/edit/read/list` 绑定对象、版本和领域，校验真实引用。冲突 `WRITE_CONFLICT`、无权或对象隐藏为 `AuthorizationDenied`。管理读可取草稿，正式消费绑定 A6 正式版本。 | IMPLEMENTED。 [服务](../../../backend/src/cognitive_platform/domains/b_cognition/b2_service.py) · [BE-11 契约](../../../contracts/BE-11_cognitive_asset_contract.md) |
| B2.1 `B2Service.search_terms / term_conflicts` | 授权领域、文本、分页，或 `Key` 与 `Term`。返回别名命中、定义摘要及锚点，或可见冲突。 | 搜索沿用 `b2.list/read`，冲突检查/显式继续有各自 `b2.check_conflicts / b2.confirm_conflicts`。缺确认时写入可报 `TERM_CONFLICT`。 | IMPLEMENTED。 [术语服务](../../../backend/src/cognitive_platform/domains/b_cognition/b2_service.py#L92) |
| B2.1–2.3 `B2Service.dependencies / content` | `Key,revision`。返回专业定义及表达的精确引用去重集合，或 `ProfessionalContent`（版本、摘要、领域和段落）。 | `b2.read` 绑定对象/版本/领域，消费方独立验证目标及正式版本。内部错误 `B2Error.code`，声明的用例另受输入及表达限制。 | IMPLEMENTED。 [专业供给](../../../backend/src/cognitive_platform/domains/b_cognition/b2_service.py#L173) |
| B3.1–3.5 `B3Service.for_kind`、兼容 `B32Service` | `B3.1` 至 `B3.5` 选择类别服务。B3.2 也沿既有 facade。后续方法拿到类别隐式或显式绑定的快照。 | 选择类别本身无需业务证据，数据方法全程受权。无效类别为 `INVALID_INPUT`。 | IMPLEMENTED。 [共用入口](../../../backend/src/cognitive_platform/domains/b_cognition/b3_service.py) · [BE-13-1 契约](../../../contracts/BE-13-1_b3_professional_asset_contract.md) |
| B3.1–3.5 类别服务 `create / edit / validate` | `object_id,definition`，编辑要求 `expected_revision`。返回 `Snapshot`、新增类别的 `ClassifiedSnapshot` 或校验所得摘要。首版 1，后继只追加，等价重试可幂等。 | B3.2 保留 `b32.* / b32.method`，其余用 `b3.* / b3.knowledge`。均检查对象、修订、领域和真实目标。例 `INVALID_DEFINITION / REFERENCE_UNAVAILABLE / WRITE_CONFLICT / COMMIT_OUTCOME_UNKNOWN`。 | IMPLEMENTED。 [类别服务](../../../backend/src/cognitive_platform/domains/b_cognition/b32_service.py) |
| B3.1–3.5 类别服务 `get / exact / dependencies / list / history` | 对象+可选修订，或对象+修订+摘要，或领域和锚点。返回管理/确切快照、`ReferenceUse` 序列、分页快照及对象/修订锚点。 | 同上，查无或无权抛统一 `AuthorizationDenied`。确切摘要不匹配拒绝，管理读可见草稿。正式消费者经 A4/A6 读。 | IMPLEMENTED。 [BE-13-1 契约](../../../contracts/BE-13-1_b3_professional_asset_contract.md) · [类别服务](../../../backend/src/cognitive_platform/domains/b_cognition/b32_service.py) |

### 3.4 C 模块及 BE-08 的 Python Application Service

| 模块能力 / 接口名 | 输入 → 输出 | 权限、版本与错误 | 状态 / 证据 |
| --- | --- | --- | --- |
| C1 `C1Service.register_source / update_source / list_sources / get_source` | `DataSource(source_id,kind,title,host?,port?,credential_ref?)`，更新传 `expected_revision`，列表传显式 ID 与可选查询。写返回新修订，读返回对应元数据。 | `c1.register/update/read`、`c1.metadata`，以 `c1/source/<id>` 授权。来源类型不可变，例 `IMMUTABLE_KIND / WRITE_CONFLICT / NOT_FOUND`。凭据引用及定位仅给有权服务。 | IMPLEMENTED。 [服务](../../../backend/src/cognitive_platform/domains/c_resources/c1_service.py#L36) · [BE-04 任务](../BE-04_c1_data_and_knowledge_resources.md) |
| C1 `C1Service.register_resource / update_resource / list_resources / get_resource` | `DataResource(resource_id,source_id,title,location,origins)`，更新传预期修订。读用显式资源、可选来源和相关 ID，列表支持种类/持有模式/文档/文本。返回新修订或权限裁剪的资源记录。 | `c1.*` 覆盖对应资源及显式相关范围。默认目录仅列主要类型，源 ID、Document ID 和血缘按许可遮蔽。错误如 `INVALID_ASSOCIATION / IMMUTABLE_KIND / WRITE_CONFLICT`。 | IMPLEMENTED。 [资源模型](../../../backend/src/cognitive_platform/domains/c_resources/c1_model.py) · [服务](../../../backend/src/cognitive_platform/domains/c_resources/c1_service.py#L101) |
| C1 `C1Service.describe_resource` | 明确资源 ID。返回 `resource_id,kind,title,supply_mode,revision`。限定 `RELATIONAL / GRAPH / DOCUMENT`。 | `c1.read`，只供元数据，无物理定位、凭据引用或正文。未授权抛 `AuthorizationDenied`，记录缺失可为 `NOT_FOUND`。正式供给还需独立有效性证明。 | IMPLEMENTED。 [源码](../../../backend/src/cognitive_platform/domains/c_resources/c1_service.py#L133) · [BE-13 契约](../../../contracts/BE-13_b3_2_and_context_contract.md) |
| C2 `C2Service.prepare_runtime_config / export_candidate / validate_runtime_config` | `RuntimeKey(asset_id,mapping_id)`，可附 `PublicationGuard`。后两项给确切 `ConfigRef(key,revision,digest)`。返回候选状态、`Configuration`（受控 OBDA/TTL）或验证状态。 | `c2.prepare/provision/validate`，范围含 A1 资产与 A5 Mapping。复核 B1/A6/审核及 C1 依赖，验证绑定真实部署和受限身份。例 `MAPPING_NOT_PUBLISHED / MAPPING_UNAVAILABLE / DEPENDENCY_CHANGED / CREDENTIAL_UNAVAILABLE`。 | IMPLEMENTED，正式部署装配待接。 [C2 Provider 契约](../../../contracts/BE-10_c2_runtime_provider_contract.md) · [服务](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py) |
| C2 `C2Service.activate_runtime_config` | `ConfigRef`、预期当前指针 `expected_current`、受信 `confirmation`。成功返回 `RuntimeStatus(ACTIVE)`。 | `c2.activate`、确切候选验证、用户确认、范围下推证明、审计回执和 CAS。例 `ACTIVATION_CONFLICT / CONFIG_NOT_VALIDATED / SCOPE_UNENFORCEABLE / AUDIT_UNAVAILABLE`。正式启用以已提交指针为准。 | IMPLEMENTED，受信提供方按环境接入。 [激活源码](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py#L237) |
| C2 `C2Service.get_runtime_status / get_runtime_pointer / get_publication_candidate` | key 加可选确切 `ref`、或查询本地指针、或按 `operation_id,revision` 对账。返回 `RuntimeStatus`、`RuntimePointer` 或指针与操作候选二元组。 | `c2.read`。对运行有效性查状态及确切引用，本地指针本身不能证明有效。例 `CONFIG_NOT_FOUND / DEPENDENCY_UNAVAILABLE / RUNTIME_STORE_UNAVAILABLE`。 | IMPLEMENTED。 [C2 Provider 契约](../../../contracts/BE-10_c2_runtime_provider_contract.md) · [状态读取](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py#L315) |
| C2 `C2Service.execute_semantic_query` | `QueryRequest(config,call_id,query)`。`Query` 含 `object_item,field_item?,subject?,operation=LIST,descending=False,limit?,offset=0`，字段为 A5 item ID。返回 `QueryResult(call_id,status,config,scope_ref,rows,has_more)`，行由 RDF URI/字面值组成。 | `c2.query`、可信双身份、有效的源/目标数据范围和 ACTIVE 确切配置。只支持单类、单字段或一跳边及受限类计数。内部错误如 `QUERY_DENIED / SCOPE_UNENFORCEABLE / SCOPE_RESULT_MISMATCH / CONFIG_NOT_ACTIVE / ONTOP_TIMEOUT / ONTOP_UNAVAILABLE`。 | IMPLEMENTED，正式范围需联合验证。 [模型](../../../backend/src/cognitive_platform/domains/c_resources/c2_model.py) · [查询入口](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py#L361) |
| A/B/C 内部集成 `IntegrationService.describe_dependencies / execute` | A1 资产 ID、A5 Mapping ID。读取 `DependencySnapshot`，或执行装配时固定的 `FixedQuery` 后返回 `QueryResult(evidence_id,snapshot,counts)`。 | 按 A6/B1、A5、C1、C2 精确快照及 `be08.query` 判权，前后复核，固定受限计数。`IntegrationError` 含 `code,call_id`，例 `VERSION_INCOMPATIBLE / EXECUTION_MISMATCH / EVIDENCE_UNAVAILABLE`。 | IMPLEMENTED，ABC-VAL 有专项场景装配。 [BE-08 契约](../../../contracts/BE-08_abc_integration_version_consumption_contract.md) · [编排源码](../../../backend/src/cognitive_platform/be08_integration.py) |
| A/B/C 内部集成 `EvidenceReader.read` | `call_id,snapshot`，返回获准且精确匹配的证据回执或空。 | `be08.evidence.read` 覆盖记录及依赖，拒绝抛 `AuthorizationDenied`。只允许授权读口，其他域保留自身 D3 或 G2 记录。 | IMPLEMENTED。 [证据读口](../../../backend/src/cognitive_platform/be08_evidence.py#L38) |

### 3.5 Port 和跨模块 Contract

这些接缝供服务器受信装配，状态列区分已有签名、可复用适配与正式提供方。客户端不能传入授权决策、连接工厂、审核、兼容性证明或部署绑定。

| 接缝 / 类型 | 签名、输入 → 输出 | 授权、版本与失败 | 状态及证据 |
| --- | --- | --- | --- |
| G1 → A/B/C，Port | `IdentityProvider.authenticate(evidence) → SecurityContext 或 None`，`PolicyProvider.grant(principal,request) → Grant 或 None`，经 `AccessControl.authorize` 返回原约束。 | 直接单主体、委托双主体，精确动作/资源及非空数据范围取交集。提供方缺失、错配或故障拒绝。 | Port 和默认拒绝 IMPLEMENTED，企业身份/策略接入 CONTRACT_ONLY。 [G1 源码](../../../backend/src/cognitive_platform/domains/g_governance/access_control.py) |
| B/C/A5 → A1、G → A3，Port | `ProfessionalReader.read(evidence,ref)` 读有界专业快照，`ResponsibilityDirectory.eligible(evidence,subject)` 核验 Owner/维护者。 | 只读已授权精确专业键。无匹配或主体不可核验时拒绝。 | `ProfessionalSources` 适配 IMPLEMENTED，正式责任主体目录待接。 [A123 来源](../../../backend/src/cognitive_platform/domains/a_assets/a123_sources.py) · [BE-06 契约](../../../contracts/BE-06_a123_asset_management_contract.md) |
| B1/B2/B3、G → A6/A4，审核/兼容/引用 Port 或约定 | `ProfessionalEvidenceReader.scope/read_approval`、`ReviewerAuthorizationVerifier.verify(ReviewClaim)`、`CompatibilityChecker.check(evidence,dependency,version)`。各类审批包括 B2 `read_approval(evidence,B2Reference)`、B3.2 `b32_reviews.read(evidence,object_id,revision,digest)`、新增类别 `b3_reviews.read(evidence,B3Reference)`。此外有标注 `effective_revision(evidence,key,digest,iri)`、专业引用兼容、C1 `resource_effectivity.read(evidence,resource_id)`。 | 专业类型、对象、修订、摘要、审核权限和撤销各自就位。只接受实际匹配确切版本的证明。缺必需证明拒绝，标注缺失则用 TTL。 | 相应消费者与适配 IMPLEMENTED，生产证明源 CONTRACT_ONLY / NOT_READY。 [A6 接缝](../../../backend/src/cognitive_platform/domains/a_assets/a6_service.py) · [专业接缝](../../../backend/src/cognitive_platform/domains/a_assets/be13_professional.py) |
| G/A5/BE-08 → A4，Port | `DiscoveryScope.asset_ids(evidence,view)`、`DirectAssociations.read_direct(evidence,asset_id,limit=…)`、`ExecutionReferences.read(evidence,version)` 分别返回授权 A1 ID、可见一跳关系、确切执行候选。 | 安全授权枚举上限 32，关系需端点/关系权限，执行还需精确兼容和证据披露许可。无必要范围 `UNAVAILABLE`，无运行证明 `NOT_READY`。 | Port 已有，A5/BE-08 有场景适配，正式范围及组装待接。 [A4 类型](../../../backend/src/cognitive_platform/domains/a_assets/a4_model.py) · [BE-08 读适配](../../../backend/src/cognitive_platform/be08_a4.py) |
| C1/B1 → A5 → C2，Port/Contract | A5 `StructureReader.read(evidence,ref) → RelationStructure 或 None`，C2 `UpstreamReadiness.resource(evidence,ref) → 证明引用或 None`。A5 `get_effective_revision / derivation_input`，C2 `DependencyReader.observe(evidence,key)` 聚合正式配置输入。 | 严格绑定 C1 来源及资源修订、列结构、A5 正式代次及 B1/A6 精确生效与审核。缺结构、效力不足或发生撤销时关闭。 | `PublicDependencies` 已实现。共享结构快照和正式可用性提供方待确认。 [A5 结构约定](../../../contracts/BE-05_a5_mapping_contract.md) · [C2 依赖适配](../../../backend/src/cognitive_platform/domains/c_resources/c2_dependencies.py) |
| A5 编排、G1/G2、部署 → C2 / C2 → D2，Port | `IntentAuthority.resolve`、`CandidateProvisioner.load`、`ConfirmationAuthority.verify`、`DeploymentResolver.resolve`、`ScopeAuthority.resolve(evidence,context,request) → Scope 或 None`、`AuditPort.record(evidence,event) → AuditReceipt`、`QueryProvider.execute_semantic_query`。 | 必须绑定完整确切请求/激活指针、可信主体、范围有效期、部署及只读身份、下推证明与审计事件。缺失或错配关闭。 | C2 已实现接口和执行路径，生产装配与 D/G 合同待双方确认。 [C2 Port](../../../backend/src/cognitive_platform/domains/c_resources/c2_model.py) · [Ontop 适配](../../../backend/src/cognitive_platform/domains/c_resources/c2_ontop.py) · [发布编排](../../../backend/src/cognitive_platform/a5_publish_enable.py) |
| A6/C1/C2/G → BE-08，Port/Contract | `ResourceAvailability.is_available`、`CompatibilityRegistry.find`、`QueryAuthorizer.authorize`、`ControlledQueries.describe/execute`、`EvidenceWriter.append`，配合 `EvidenceReader.read`。 | 绑定实际版本、固定查询指纹、执行 ID、范围和证据授权。证据写失败时保留错误，不重发查询。 | 固定场景适配和独立证据落地 IMPLEMENTED，正式 D3/G2 联证待验。 [BE-08 契约](../../../contracts/BE-08_abc_integration_version_consumption_contract.md) · [C2 计数适配](../../../backend/src/cognitive_platform/be08_c2.py) |

`*_mysql.py`、私有 `_Store`、事务、SQL、验证器、排名器、TTL 解析器、C2 编译器及凭据解析与部署均属实现或运维接缝。Repository Protocol 仅用于本域装配。对端按该用例的服务或窄 Port 消费。 [分层契约](../../../contracts/BE-02_abc_module_contracts.md)

## 4. 数据库与环境

### 4.1 逻辑库和配置

MVP 可在同一 MySQL 实例使用两个逻辑库。**平台元数据**由各服务连接工厂明确选择，17 份版本化 SQL 定义 29 张表，包含 1 张 B3.2 旧表。**模拟业务事实**保存客户、供应商、订单等事实。样板 SQL 使用 `Ontology_Demo_Database` 名称，BE-04 脚本从 `ontology_demo_database` 向 `cognitive_platform_data` 复制选定子集。根模板的 `MYSQL_DATABASE=Ontology_Demo_Database` 用于基础连接的示例。共享元数据/事实库名及实例均待环境负责人确认。 [数据库连接](../../../backend/src/cognitive_platform/db.py) · [根模板](../../../.env.example) · [BE-04 数据准备说明](../../../scripts/data_prep/be04/README.md)

| 配置名或装配项 | 类型、用途和要求 |
| --- | --- |
| `APP_NAME`、`LOG_LEVEL` | 可选字符串，默认 `Enterprise Cognitive Platform`、`INFO`。根 `config.py` 执行 `load_dotenv()`，进程环境优先。 |
| `MYSQL_HOST`、`MYSQL_PORT` | 基础连接的主机字符串与整数端口，默认 `127.0.0.1`、`3306`。连接数据库前须确认批准的目标和准入。 |
| `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_PASSWORD` | 基础连接的库名及身份、秘密字符串。使用批准的本地值和安全注入。此单连接配置未装配各模块业务 Service。 |
| 各模块连接工厂 | 受信进程装配，传入模块专用最小权限连接。A4 可使用自己的投影仓储，通过公开服务取授权源数据。迁移身份与服务身份分开，B3 正常版本角色可仅 SELECT/INSERT。 |
| C1 `credential_ref` 与 C2 部署 | C1 来源登记保存引用和必要定位。C2 部署适配核验端点、实际连接及版本摘要，Ontop 查询身份必须独立只读，实际范围证明绑定部署。JDBC 属性与秘密由获准装配按环境注入。 |
| BE-04 MySQL 数据准备 | `BE04_MYSQL_HOST/PORT`（字符串/整数），以及 `BE04_MYSQL_{SOURCE,TARGET_READ,TARGET_WRITE,GRAPH_SOURCE}_{USER,PASSWORD}` 按脚本角色配置。仅用于离线数据准备。 [模板](../../../scripts/data_prep/be04/mysql.env.example) |
| BE-04 Neo4j 数据准备 | `NEO4J_URI`（也支持 `NEO4J_BOLT_URI`）、`NEO4J_DATABASE`、`NEO4J_USER`（也支持 `NEO4J_USERNAME`）、`NEO4J_PASSWORD`，图加载使用 `BE04_NEO4J_WRITE_USER/PASSWORD`。图查询和加载身份分开。 [模板](../../../scripts/data_prep/be04/neo4j.env.example) |
| A4/G1/G2 装配项 | 可信身份、策略和有界 Discovery 范围，必要的审核/撤销/有效性和审计提供方。增强检索使用可信 `cursor_key`（至少 32 字节）和独立维护身份。正式部署配置入口、密钥托管及轮换由联调确认。 |

Python 依赖以 [requirements.txt](../../../requirements.txt) 为准。当前固定 FastAPI 0.161.1、Uvicorn 0.54.0、Pydantic 2.14.1、HTTPX 0.28.1、mysql-connector-python 26.7.0、RDFLib 7.6.0、python-dotenv 1.2.4、Neo4j 驱动 6.4.1、Semantica 0.7.0、pytest 9.1.1。历史运行证据记录 Python 3.13.8、MySQL 8.4.11，Ontop 5.5.0 搭配 Temurin 17.0.20.1 和 Connector/J 26.10.0，Neo4j 5.26.32 Community。B1 当前基础解析使用 RDFLib，PySHACL 按可信 Shape 配置启用，依赖清单未固定 PySHACL，Semantica 的版本声明仅提供依赖信息。共享组件版本需现场确认。 [环境与启动](../../../README.md#8-开发环境及启动) · [Ontop 实测](../reports/BE-10_s2_ontop_poc_report_20261123.md) · [Neo4j 实测](../reports/BE-04_execution_report_20261120.md)

### 4.2 数据归属清单

下列平台表均为本域私有。其他模块一律通过最后一列消费服务。显式 DDL 与版本升级由授权维护方按目标库和迁移顺序执行，普通 FastAPI 启动仅挂载 Router。

| 逻辑位置 / 所属 | 表或资源 | 写入来源与用途 | 消费入口 |
| --- | --- | --- | --- |
| 元数据 / A1–A3 | `a1_asset, a2_asset_metadata, a3_asset_responsibility, a3_asset_responsibility_history` | A 的登记事务、快照和独立 A2/A3 修订，责任历史追加。DDL 为 A123 001–004，增量扩大 B2、B3 绑定。 | `AssetService` 或 A4。 |
| 元数据 / A4 | `a4_search_projection` | 从各权威读口生成的有界派生索引，维护及提交后通知更新。 | `A4Service.discover/get_context/get_context_bundle/search_projection`。 |
| 元数据 / A5 | `a5_mapping, a5_mapping_revision, a5_mapping_formal, a5_publish_operation, a5_ordinary_association` | A5 保存指针和候选、正式指针和代次、发布操作对账、独立普通关联。DDL 为 A5 001–004。 | `A5Service`、`AssociationService`、`PublishAndEnableService`。 |
| 元数据 / A6 | `a6_asset_lifecycle_event` | A6 按资产和修订追加生效/停用、确切专业版本及审核证据引用。 | `LifecycleService` 或 A4。 |
| 元数据 / B1 | `b1_model, b1_version, b1_member, b1_entity, b1_annotation, b1_review, b1_reference` | B1 导入原 TTL 包并派生索引、保留标注、审核及确切引用状态。 | `B1Service`、`B1Search`，正式授权上下文走 A4。 |
| 元数据 / B2 | `b2_object, b2_version, b2_term_guard` | B2 结构化定义与追加版本，守卫行用于术语写并发，DDL 定义其初始行。 | `B2Service` 或 A4。 |
| 元数据 / B3 | `b3_version, b32_version` | 共用表按类别/对象/修订存 JSON 和摘要。旧表用于显式同库复制及原版升级演练，正常切换后的装配使用 `b3_mysql.MySQLRepository`，保留旧表。 | `B3Service.for_kind`、兼容 `B32Service`、A4。 |
| 元数据 / C1 | `c1_source, c1_resource, c1_resource_origin` | C1 来源、定位、资源修订及派生/来源关系，只存凭据引用。 | `C1Service`，正式融合还需有效性证明。 |
| 元数据 / C2 | `c2_runtime_slot, c2_runtime_config` | C2 派生配置、验证、实际激活指针和过期/撤销状态。 | `C2Service`。 |
| 元数据 / BE-08 | `be08_runtime_evidence` | BE-08 追加本场景调用证据，记录实际版本、证明引用及结果摘要。 | `EvidenceReader` 或有权 A4 执行引用，D3/G2 管理自己的原据与审计。 |
| 模拟事实 / 样板源或获准目标 | 客户、订单、物料、供应商、工单、工序、库存、采购、BOM、承诺等 | 原始种子、专用场景 Fixture 或 BE-04 离线复制提供。源系统仍持有外部引用数据的更新权威。 | C1 提供登记元数据，关系事实按 A5 → C2/Ontop 专业路径读取。业务团队禁止直连或自由 SQL。 |
| 图 / Neo4j | BE-04 选择性业务实例、关系与载入批次 | 独立离线工具按源表、源键、来源 ID 与批次加载，原始模型和全量关系事实留在各自权威。 | 目前仅 C1 图资源描述和获批运维核验。运行图查询 Provider 待交付。 |

迁移证据来自 [DDL 目录](../../../scripts/migrations/) 和 [BE-13-1 同库报告](../reports/BE-13-1_execution_report_20261129.md)。A123 001→002→003→004、A5 001→002→003→004 应按各自编号及跨表依赖安排，A6 依赖 A1。存量 B3.2 升级涉及新建共用表、受控复制并核对旧快照、核验扩展约束、切换连接工厂及 A4 投影。`copy_b32.py` 提供迁移入口函数及 `verify_only`，现有运行器用于获批的专项隔离演练。DDL 和复制 DML 有各自提交点，旧表保留不意味着切换后的新版本会同步回写。 [B3 迁移工具](../../../scripts/migrations/b3/copy_b32.py) · [实施与回退边界](../BE-13-1_b3_design_changes.md)

### 4.3 共享环境信息待填写

| 项目 | 当前状态 / 提供方 |
| --- | --- |
| 后端基址、网络准入、部署版本、OpenAPI 或前端联调入口 | `NOT_VERIFIED`，由环境负责人发布。 |
| 共享元数据/事实逻辑库、DDL 版本、模块运行角色、Ontop 和 Neo4j 版本 | `NOT_VERIFIED`，由环境维护方提供脱敏部署回执。 |
| G1 可信登录与委托身份、允许的 App/Agent、测试主体和范围 | `NOT_VERIFIED`，由 G 团队通过批准渠道提供。指南仅登记引用。 |
| 正式 B1/B2/B3 资产清单、真实 A1 ID、A6 修订、C1 效力、A5 Mapping 与 C2 激活引用 | `NOT_VERIFIED`，由 A/B/C 和环境维护方提供脱敏清单。 |
| G2/D3 证据查阅及范围下推对账、请求关联 ID 约定 | `NOT_VERIFIED`，由 D/G 和 C2 联合确认。 |

## 5. 数据集目录

`SEED_DEFINED` 表示脚本定义种子或确定的初始化结构，`FIXTURE_DEFINED` 表示测试或 PoC 夹具，`DB_VERIFIED` 必须绑定实际核验目标，本轮共享数据库均为 `NOT_VERIFIED`。表中的样例标识来自仓库合成数据。历史行数见各报告，不能用于推断当前数据库存量。

| dataset_id / 名称 | 来源文件 / 初始化方式 | 领域、对象类型与关系 | 数据状态 / 用途与限制 |
| --- | --- | --- | --- |
| `SC-SEED` 供应链基础样板 | [create-database.sql](../../../scripts/data_setup/mysql/create-database.sql)，原始 SQL 定义结构及数据。 | 客户→订单→成品，工单→订单及工序，库存/在途→物料，物料↔供应商，BOM→组件/替代件，工艺路线→工序，承诺→订单。例 `SO1001`、`SO1002`。 | `SEED_DEFINED`。供语义、资源与事实准备。部分班次、切换、维护、工艺依赖只有结构。脚本无 `USE` 且有 `/NO INSERT/` 原始标记，获批初始化须先审阅，避免直接作为共享启动脚本。 |
| `SC-BE04-FACTS` BE-04 复制子集 | [目标 SQL](../../../scripts/data_prep/be04/mysql_target_schema.sql) · [列映射](../../../scripts/data_prep/be04/mysql_mapping.json) · [复制工具](../../../scripts/data_prep/be04/mysql_copy.py)。 | 库存、在途、采购、工作中心日历/班次/维护、ATP 承诺共 7 表，由授权源端快照派生。 | `SEED_DEFINED`（结构及复制规则）。历史指定本机目标 `DB_VERIFIED`，本轮目标 `NOT_VERIFIED`。覆盖子集的数据读取、来源和幂等对账。[历史验收](../reports/BE-04_execution_report_20261120.md) |
| `SC-BE04-GRAPH` 选择性实例图 | [图映射](../../../scripts/data_prep/be04/neo4j_mapping.json) · [加载](../../../scripts/data_prep/be04/neo4j_load.py) · [约束](../../../scripts/data_prep/be04/neo4j_target_constraints.cypher) · [来源模板](../../../scripts/data_prep/be04/neo4j_sources.example.json)。 | 14 张源表的选择性投影。例如客户、订单、物料、供应商、BOM、路线和工序，关系保留源键和批次。 | `SEED_DEFINED`（转换及约束）。历史 Neo4j 加载和幂等为指定目标 `DB_VERIFIED`。示例来源 ID 需代入获权登记值，不能充当正式 C1 注册。旧 `scripts/data_setup/neo4j/load_graph.py` 为空。 [历史验收](../reports/BE-04_execution_report_20261120.md) |
| `B1-SC-TTL` 供应链业务语义 | [原始 TTL](../../../backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl)，通过 B1 模型登记和确切包导入。 | 模型声明版本 `1.1.0`，示例领域模型 `abc-val/supply-chain`。含 `CustomerOrder`、`ATPCommitment` 等类、属性及关系。 | `SEED_DEFINED`。用于 B1 导入、语义单元、A4、A5 Mapping。无交易实例，实际模型 ID 及正式包摘要由目标返回。 |
| `B1-RDF-FIXTURES` TTL 验证样例 | [B1 测试夹具](../../../backend/tests/fixtures/b1/)，由 B1 单元/契约测试装配。 | `source.ttl / target.ttl / relations.ttl / invalid.ttl`，覆盖模型成员、跨域关系和非法输入。 | `FIXTURE_DEFINED`。用于离线解析、授权及精确引用验收。 |
| `ABC-VAL-ORDERS` 三表受控链 | [fixture.sql](../../../scripts/poc/abc_val/fixture.sql) · [场景与 Mapping](../../../scripts/poc/abc_val/scenario.py) · [内存夹具](../../../backend/tests/fixtures/abc_val.py)。 | 合成客户→订单→成品，C1 来源和三资源，A5 `abc-val-chain`，B1 v1.1.0、A6 和 C2 确切引用。VIP 与 KEY 各读一条独立链，固定计数各 1。 | `FIXTURE_DEFINED`。历史隔离 MySQL、Ontop 与 BE-08 实测，合成安全提供方。适合 D2 单边/计数与 A4 B1 的形状对照。 [历史回执](../validation/ABC-VAL-04_s2_s3_real_integration_report.md) · [脱敏样例索引](../validation/abc_val_samples/README.md) |
| `C2-BE10-IR` Ontop 查询夹具 | [BE-10 fixture.sql](../../../scripts/poc/be10/fixture.sql) 和专项运行器，使用合成 `orders(id,parent_id,flag,status)`。 | 自引用父订单、布尔属性和两组授权主体，覆盖对象、单字段、一跳和受限计数。 | `FIXTURE_DEFINED`。真实历史组件范围验证，不能沿用历史库、账号和端点。 [专项证据](../reports/BE-10_s2_ontop_poc_report_20261123.md) |
| `B2-BE11-OTD` 履约专业定义和事实 | [专业样板](../../../scripts/poc/be11/sample.py) · [事实增量](../../../scripts/poc/be11/fixture.sql)，复用原 TTL 和选定关系事实。 | 重点客户 `be11-ka`、OTD 术语与指标各有 `be11-otd`（kind 区分）、`be11-delivery-exception`。增量覆盖同单并列承诺、迟交、提前和跨周期。 | `FIXTURE_DEFINED`。F 可做术语/指标发现，D 可做静态表达及确切选择器验证。历史隔离仅联到小范围 Ontop 单边。 |
| `A4-BE12-SEARCH` 检索对照样例 | [evaluation.py](../../../scripts/poc/be12/evaluation.py) 与 [BE-12 隔离报告](../reports/BE-12_execution_report_20261128.md)。 | 20 条固定查询覆盖 KA、OTD、别名、业务域、IRI、结构、类型及授权裁剪。 | `FIXTURE_DEFINED`。适合对照发现和分页。共享 ID、顺序及数据权限按现场观察。 |
| `B3-BE13-METHOD` B3.2 分析方法与 C1 文档 | [方法样板](../../../scripts/poc/be13/sample.py) · [C1 装配夹具](../../../backend/tests/integration/test_be13_mysql.py)。 | `be13-order-fulfilment-analysis` 五视角六步骤，S4 调查承诺，引用 B1 承诺语义、B2 规则及 C1 `be13-otd-sample` 文档。 | `FIXTURE_DEFINED`。T01–T06 覆盖发现、选定步骤、可选资源裁剪和停用回退条件。文档为元数据样例。 |
| `B3-BE131-CROSS` B3 五类与互引 | [新增四类样板](../../../scripts/poc/be131/sample.py) · [升级及跨类测试](../../../backend/tests/integration/test_be131_mysql.py)。 | 四项 DEMO 串联 B3.5→B3.4→B3.3→B3.1，并可补取 B3.2。继续引用 B1、B2 与 C1 文档。 | `FIXTURE_DEFINED`。T07–T12 用于多主正文、资源/审核撤销、确切与兼容版本。当前共享初始化及 B3 资产行未核验。 |

## 6. 认知资产与版本消费

- **B1。** 一个模型对应统一版本的 TTL 包。原字节与包摘要为主，RDFLib 做有界解析，外部引用使用明确候选版本。索引、有效标注和审核各自可追溯。专业审核需经 A6 激活链验证才能成为正式消费版本。
- **B2。** 术语给定义和别名，指标给口径及可选 V1 类型表达，规则给适用条件、判断和结果。已有静态表达含字段、日期比较、选行、分组及计数/比率描述。`KNOWLEDGE_ONLY` 或 `STATIC_PASSED` 的定义仍可为 `NOT_READY`。B2.4 流程规范和 B2.5 制度与业务知识在本快照没有 A/B 专业管理入口。 [B2 契约](../../../contracts/BE-11_cognitive_asset_contract.md)
- **C1。** `DataSource` 支持 MySQL、Neo4j 和文档来源。`Relational` 支持表/视图和 `HELD / REFERENCED`。`Graph` 保存图定位及批次，`Document` 保留稳定身份及存储引用，`Derivative` 支持 `CHUNK / VECTOR / INDEX` 的元数据和来源关联。`describe_resource` 可供 C1 正式引用的描述，必须另核验效力。Graph/Document 的事实或正文访问、现场连接、检索和回写未由这些方法提供。
- **A5/C2。** `Candidate` 绑定 B1 版本/摘要、C1 资源和来源修订、映射项/关联。关系型允许 `CLASS / DATA_PROPERTY / OBJECT_PROPERTY`，包括受限的一跳等值映射。属性图候选只保存来源清单、摘要、版本和兼容声明。C2 使用正式指针读取精确候选，再派生 OBDA/TTL，验证后经显式确认与审计激活。新增草稿不改变正式选择。旧配置仅可在仍有效、未撤销且同依赖时保留。实际事实查询中 C2 在源与目标注入受控 IRI 范围，Ontop 转 SQL，调用方禁止自由 SQL、SPARQL、Cypher。
- **A4。** 先 Discover，再选择精确引用取 Context。单资产 STANDARD 是专业摘要，Bundle 给有权专业正文与关系，按主资产/专业依赖/辅助关联标示角色、去重并支持 `followup`。默认 `STANDARD`、深度 1，最大 2，预算为 24 内容单元、64 关系、196,608 UTF-8 字节和 15 秒，可缩小。主项/必需依赖失败关闭，可选段随其引用裁剪。A4 从当前正式观察返回知识，D 执行时单独核验。

### B3 五类定义和升级兼容

| 专业类别 | A1 kind / 专业 Schema | 类型特有正文及可用样板 |
| --- | --- | --- |
| B3.1 业务经验 | `B31_EXPERIENCE / Experience` | `background, insights, applicability`。交期承诺变更分析经验。 |
| B3.2 分析方法与路径 | `B32_METHOD / b32_model.Definition` | 目标、场景、问题、适用、输入输出、`Perspective / Step`、来源和限制。订单履约及时性分析方法与路径，支持步骤/视角选择。 |
| B3.3 业务推理判断 | `B33_JUDGMENT / Judgment` | `questions, scenarios, evidence_basis, reasoning, conclusions`。履约下降原因判断方法。 |
| B3.4 决策逻辑与方法 | `B34_DECISION / Decision` | `questions, scenarios, factors, evaluation, principles`。履约异常处理优先级决策。 |
| B3.5 业务行动知识 | `B35_ACTION / Action` | `situations, objectives, recommendations, constraints, implementation, risks`。重点客户交付异常应对建议。 |

新增四类共用名称、领域、定义、摘要、别名、来源、限制与引用字段。专业身份为类别和 `object_id`，确切版本再加正整数修订和摘要。A2 统一分类 `B3`，A3 Owner 独立管理。BE-13-1 共用追加表，保留 B3.2 旧 facade、A1 绑定、权限动作、摘要规范及既有 A6/审核/关联端点。新写入将追加共用版本。审核须绑定类别、对象、版本、摘要、审核修订及证据，A6 启用前复核真实依赖并拒绝必需互引循环。发布后通过已装配的通知更新 A4。 [B3 定义](../../../backend/src/cognitive_platform/domains/b_cognition/b3_model.py) · [B3 契约](../../../contracts/BE-13-1_b3_professional_asset_contract.md)

`ReferenceUse(target,position,purpose,necessity,mode,condition)` 可声明 B1 包或精确 IRI、B2 正式定义、B3 类别版本及 C1 元数据资源。`EXACT` 只消费当前仍有效的指定版本。`LATEST_COMPATIBLE` 只有受信证明匹配声明和实际两端版本时允许改用当前版本，消费者保留实际引用。B3.2 保留方法/输入输出/视角/步骤位置，其余类别用 `asset` 或真实字段名，条件依赖须有条件。F 选择是否满足条件和是否补取，知识正文不触发自由执行。

## 7. 跨模块调用指南

### 7.1 联调依赖矩阵

下列入口限当前 A/B/C 所提供的能力。D/E/F/G 的团队内部 API、合约映射和生产策略由相应负责人签认。

| 消费方 / 提供方 | 当前入口与输入 → 输出 | 身份、依赖和版本 | 当前可测场景 / 需补提供方或证据 |
| --- | --- | --- | --- |
| D1 / A、B | A4 Context 取授权引用，需执行资格时 `LifecycleService.resolve_effective` 取 `AssetVersion`，由精确 B1/B2 服务取必要专业定义。 | 真实 User/Client、D 操作与数据权限、A6 生效、确切专业版本和下游兼容证明。 | 可用现有契约对照版本、静态表达与拒绝。正式 D1 任务校验、从 Context 到受控输入的映射和生产兼容源待确认。 |
| D2 / C1、C2、A5 | `C1Service.describe_resource` 给受权元数据，`C2Service.get_runtime_status` 选确切当前配置，`execute_semantic_query` 给结构化事实及实际配置、范围引用和调用 ID。 | 以 B1 生效 A1 ID 与正式 Mapping 组成 `RuntimeKey`。依赖 C1 来源/资源、A5 正式代次、部署绑定及 G1 真实数据范围。 | 可用 ABC-VAL 的一类、单字段/一跳、计数对照。真实 D2、共享 Ontop 激活、范围下推及撤销需同次取证。图和文档目前只有登记或离线数据证据。 |
| D3 / C2、BE-08、G2 | D3 引用实际 C2 `QueryResult`、`scope_ref`、配置/依赖与关联 ID。BE-08 授权证据需 `EvidenceReader.read(evidence,call_id,snapshot)`。 | 保存可追溯的同一调用 ID 和确切实际版本，证据读取独立授权。 | BE-08 的场景证据已有历史实测。D3 原据与 G2 联合落地、证据写失败只重试证据的验证待办。 |
| E / A、D、G | A4 Context 及 A6 有效兼容版本供服务固定步骤选定资产。事实执行交 D。 | E 自管服务版本及渠道权限，一次服务调用保留实际依赖快照。需 E 服务授权、G1 数据授权和 D 真实执行。 | 可用 A4/A6 形状及样例进行契约对照。E 服务合同、固定步骤联调和版本替换/撤销证据待团队交付。 |
| F / A、B、E、D、G | `A4Service.discover` → 精确 `get_context/get_context_bundle`，必要时按 `followup` 补取。组合保留 B1/B2/B3 内容、C1 脱敏引用和执行提示。 | F 输入原问题、线索、类型偏好与选中的资产、步骤或视角。G 验证真实 User+App/Agent、实际应用资产范围、专业读取和审核撤销。 | 可先对照 KA/OTD 与 B3 的固定选择样例。真实 F 规划、歧义处理、受控任务交 D/E 与解释证据待联验。 |
| G1 / A、B、C、D | 向 `AccessControl` 提供真实身份/策略，为 A4 供有界目录授权范围，为 C2 供精确 `Scope`，参与可信责任、审核、撤销、应用范围确认。 | 权限按操作、资源、范围与时间绑定。真实审核、标注、有效性与兼容来源由相应权威提供，G 协同确认撤销与可信来源。 | 默认拒绝和合成提供方负测有历史证据。正式身份、实际数据范围、撤销和下推仍待提供方。 |
| G2 / C2、BE-08、D3、E/F | C2 调用 `AuditPort.record`，提交返回的事件回执及 C2 实际持久化指针。跨域可用调用 ID、确切版本和 D3 证据引用关联。 | 可信服务端审计接缝、事件回执匹配、幂等/读回权限。G2 仅持有审计记录。 | C2 和场景回执机制已有，G2 实际持久/对账、提交失败窗口与留存待联合验证。 |
| 前端 / A4、G | 两条 A4 GET。用受信会话发现，消费精确引用或兼容的旧 ID-only Context。 | G1 登录/委托机制与批准基址由集成环境提供。A4 目录、摘要、正文和治理分层授权。 | 可先按脱敏 JSON 做界面字段和错误联调。成功 HTTP 需团队装配。管理、Bundle、执行和本机工作台没有供前端使用的正式 URL。 |

D2 沿用 `RELATIONAL_SEMANTIC_QUERY / GRAPH_QUERY / DOCUMENT_RETRIEVAL / BASIC_METRIC / BASIC_RULE` 五类受控能力。D1 验证单能力结构化请求，D2 执行，D3 出证。E 做获批的有限固定步骤，F 负责意图、条件取舍、知识选择、任务组织和解释，G 负责授权与治理。 [技术架构](../../03-architecture/03_platform_technical_architecture_consolidated_v0.3.md) · [B2 联合边界](../../../contracts/BE-11_cognitive_asset_contract.md) · [B3 联合边界](../../../contracts/BE-13-1_b3_professional_asset_contract.md)

### 7.2 F 的同进程调用示例

以下示例要求已装配 `a4` 和 `trusted_evidence`，已启用 B3 供给以及相应授权范围。候选由业务确认后传入第二个函数。请求 B3.2 时可显式选择 `steps=("S4",)`，其他类别保持无步骤/视角参数。

~~~python
from cognitive_platform.domains.a_assets.a4_model import (
    ContextQuery, ContextReference, DiscoverQuery, ExactReference,
)

hits = a4.discover(
    trusted_evidence,
    DiscoverQuery(
        query="重点客户交付异常应对建议",
        kind="B35_ACTION",
        prefer_kinds=("B3.5",),
        limit=10,
    ),
)

def read_selected(candidate):
    exact = ExactReference(**candidate["exact_reference"])
    request = ContextQuery(
        (ContextReference(candidate["asset_id"], exact=exact),),
        depth=2,
    )
    return a4.get_context_bundle(trusted_evidence, request)
~~~

只将有权且带 `exact_reference` 的候选传入 `read_selected`。检查 `contents` 的真实版本、可见关系和 `followup`。若要从固定的专业知识继续执行，从接入方已批准的结构化能力入口发起。

### 7.3 D2 的同进程调用示例

下例适用于确认启用了 ABC-VAL 形状的集成场景。`key` 为该环境获准的 `RuntimeKey`，`execution_id` 为 D 侧本次执行关联 ID。模型中 `customer` 和 `places` 是样板 Mapping 项 ID，其他环境以经批准的 Mapping 为准。

~~~python
from cognitive_platform.domains.c_resources.c2_model import Query, QueryRequest

active = c2.get_runtime_status(trusted_evidence, key)
if active.status != "ACTIVE":
    raise RuntimeError("C2 configuration is not active")

result = c2.execute_semantic_query(
    trusted_evidence,
    QueryRequest(
        config=active.ref,
        call_id=execution_id,
        query=Query(object_item="customer", field_item="places", limit=10),
    ),
)
assert result.call_id == execution_id
assert result.config.ref == active.ref
~~~

调用方核对实际配置引用与 `scope_ref`，按自身契约关联 D3 证据和 G2 事件。若要对同一类做范围计数，使用 `Query(object_item="customer", operation="COUNT")`，省略字段及分页。C2 生成固定形状 SPARQL，G1 负责在服务端产生已绑定本次请求的范围。 [场景配置](../../../scripts/poc/abc_val/scenario.py) · [C2 查询契约](../../../contracts/BE-10_c2_runtime_provider_contract.md)

## 8. 联调快速开始

1. **先对齐环境。** 从环境负责人领取一个获准的非生产目标、当前 commit、角色和资产清单。按第 4.3 节填写非敏感信息。合作方先取得两个可验证互斥数据范围的主体，用于正例及越权例。
2. **先验证无数据库依赖的 HTTP 探活。** 在仓库根目录使用已配置的项目 Python。以下为本地开发命令，默认装配时可观察探活与 A4 关闭状态。`PYTHON_DOTENV_DISABLED` 供这一无库冒烟使用。

   ~~~powershell
   $env:PYTHON_DOTENV_DISABLED = '1'
   .\.venv\Scripts\python.exe -B -m uvicorn cognitive_platform.main:app --app-dir .\backend\src --host 127.0.0.1 --port 8000
   ~~~

   在另一终端执行。

   ~~~powershell
   Invoke-RestMethod http://127.0.0.1:8000/health
   curl.exe -i 'http://127.0.0.1:8000/api/a4/assets?limit=1'
   ~~~

   预期依次为 `200 {"status":"ok"}`、`503 {"error":{"code":"UNAVAILABLE"}}`。部署装配和业务授权由相应负责人提供。 [README 启动说明](../../../README.md#84-启动后端) · [A4 默认依赖](../../../backend/src/cognitive_platform/domains/a_assets/a4_rest.py#L30)
3. **准备最小资产集合。** 只做 A4 时，环境方提供一个 A6 已生效、正式审核可核验、可发现的 B1 模型或 B2/B3 样板以及对应精确字段，另外打开恰好所需的 A4 读取权限。要验证 B3 五类正文与 C1 裁剪，从 `B3-BE131-CROSS` 取样板选择器。要验证关系执行，从 `ABC-VAL-ORDERS` 取三表数据、C1 资源、A5 及已激活 C2。初始化、迁移及部署是环境维护任务，按单独授权执行。
4. **受权后调用真实 HTTP。** 使用团队下发的环境会话，对批准的后端基址请求下列相对路径。QUERY 参数按 UTF-8 URL 编码，版本和资产 ID 从实际授权结果获取。

   ~~~http
   GET /api/a4/assets?query=OTD&prefer_kinds=%5B%22B2.1%22%2C%22B2.2%22%5D&limit=5
   GET /api/a4/assets/{asset_id}/context?level=STANDARD&version={version}&digest={digest}&activation_revision={activation_revision}
   ~~~

   B1 精确单元按返回项追加 `iri / semantic_kind / annotation_revision` 的非空字段。检查已选候选是否有专业授权，再确认 `asset.version` 和返回的精确引用。前端可用 [实际脱敏 JSON](../validation/abc_val_samples/a4_context_responses.json) 先校对基础响应。增强检索和 Bundle 字段以第 3 节及相应契约为准。
5. **验证一条确定性执行。** A/B/C 与 G 先对齐 C1 效力、A5 正式版本、C2 已激活配置和双主体范围，再由 D 调用第 7.3 节。逐一核对同一关联 ID、允许行、实际范围下推、C2 回执、D3 和 G2。然后验证另一主体、过期或撤销、版本不兼容与端点故障。E 固定组合和 F 真实规划在该最小路径签认后接入。

| 联调观察 | 先检查 |
| --- | --- |
| 探活成功，A4 503 | `a4_request` 是否已有生产可信装配。若已装配，检查授权范围提供方、签名密钥、投影和专业上游预算。 |
| Discover `NO_MATCH` 或精确 Context 404 | 重新检查本次可见目录、A6 正式状态、请求层次、精确版本/摘要与标注，以及双身份和应用范围。 |
| 409 `CURSOR_STALE` | 原参数、主体、权限或版本已变化，从第一页重新开始。 |
| Context `NOT_READY` | 当前可供知识仍可展示。执行面需确认兼容证明、C2 状态及证据可见性。 |
| C2 无法执行或返回 `QUERY_DENIED / SCOPE_UNENFORCEABLE` | 检查真实双身份、完整请求绑定及过期时间、源/目标 IRI 范围、C2 激活证明及数据实际下推。 |
| C2 端点超时或不可用 | 按 D 错误契约回传本次状态，检查实例、配置摘要、验证绑定和只读身份。保持受控执行路径。 |

## 9. 能力状态与未完成事项

`IMPLEMENTED` 为当前代码已实现，`VERIFIED` 只用于有注明环境的历史证据，`PARTIAL` 表示能力存在但覆盖或接线不完整，`CONTRACT_ONLY` 表示只有约定或接缝，`NOT_READY` 表示关键输入或证明未就绪，`NOT_VERIFIED` 表示本轮无法核验，`DEFERRED` 表示正式后置。

| 能力 | 当前实现及历史证据 | 共享环境 |
| --- | --- | --- |
| A1/A2/A3、A6 | `IMPLEMENTED`。`VERIFIED`（BE-11/13/13-1 隔离 MySQL，显式登记、Owner、并发、旧版和生命周期）。 | `NOT_VERIFIED`。正式责任目录、审核源、兼容及撤销需接线。 |
| A4 Discover、单资产及 Bundle | `IMPLEMENTED`。BE-09 离线通过，BE-12 五项隔离及 20 个固定查询，BE-13/13-1 验证正式样板、确切引用、授权裁剪及上下文兼容。`VERIFIED` 限这些装配。 | `NOT_READY / NOT_VERIFIED`。默认 A4 HTTP 503，缺正式范围、审核、维护密钥和身份装配。C1 直接发现仍受限。 |
| A4 执行引用与 BE-08 | `PARTIAL`。ABC-VAL 核心实际落地，早期 A4 高层触发预算，补缺有离线正负测。ABC-VAL-07 记载后续 KEY 工作台实测 `COMPATIBLE`，与本次运行证据 ID 一致。 | `NOT_VERIFIED`。需同一个持续可用的真实 C2 部署和可信执行证明。 |
| A5 Mapping、普通关联 | `IMPLEMENTED`，ABC-VAL 历史 `VERIFIED`（正式指针、候选隔离、显式发布/启用及负例），A5 普通边有隔离读取证据。图 Mapping 仅有限登记。 | `NOT_VERIFIED`。真实 C1 列结构、状态和发布确认生产路径待装配。 |
| B1、B2.1–2.3 | `IMPLEMENTED`。`VERIFIED`（BE-11 真库、原 TTL、定义和静态引用，BE-12 检索）。B2.4/2.5 `NOT_READY`。 | `NOT_VERIFIED`。B1 有效标注、正式审核撤销与指标/规则运行仍需实证。 |
| B3.1–3.5 | `IMPLEMENTED`。`VERIFIED`（BE-13-1 最终真实隔离升级 15 项、共用表旧场景 10 项，T01–T12、撤销、兼容、正文和五类管理）。生产证明相关验收为 `PARTIAL`。 | `NOT_VERIFIED`。共享导入、审批、版本兼容、C1 有效性和真实 F 所见范围未验证。 |
| C1 元数据 | `IMPLEMENTED`，`VERIFIED`（BE-04 隔离服务，BE-13/13-1 样板文档元数据、权限和引用裁剪）。 | `NOT_VERIFIED`。正式登记、效力及物理结构证明源待接。文档和图运行访问 `NOT_READY`。 |
| C2 / Ontop | `IMPLEMENTED`。BE-10 `PARTIAL`，已做真实组件夹具及隔离仓储。ABC-VAL 真 MySQL + Ontop 场景有核心链及范围下推证据，BE-11 小范围单边 PoC。 | `NOT_VERIFIED`。正式双主体授权、实时撤销、真实范围下推及 C2/D3/G2 同次证据待补。 |
| Neo4j | `PARTIAL`。BE-04 `VERIFIED` 限历史离线写入、独立读回和幂等。无线上运行查询适配的交付。 | `NOT_VERIFIED`。图访问范围及 Provider 待联验。 |
| WeKnora / RAG | `DEFERRED`。C1 保留 Document 和派生元数据。 | `DEFERRED`。 |
| G1/G2 与 D/E/F 接缝 | G1 本地授权抽象 `IMPLEMENTED`，企业身份、正式策略/范围、外部审计及对端联合适配为 `CONTRACT_ONLY` 或 `NOT_READY`。 | `NOT_VERIFIED`。 |

证据范围见 [BE-09](../reports/BE-09_acceptance_report_20261123.md)、[BE-10](../reports/BE-10_stage_closeout_and_handoff_20261123.md)、[BE-11](../reports/BE-11_execution_report_20261128.md)、[BE-12](../reports/BE-12_execution_report_20261128.md)、[BE-13](../reports/BE-13_execution_report_20261128.md)、[BE-13-1](../reports/BE-13-1_execution_report_20261129.md)、[ABC-VAL 真链](../validation/ABC-VAL-04_s2_s3_real_integration_report.md)、[执行 Context 补缺](../validation/ABC-VAL-05_a4_execution_context_fix_report.md) 与 [后续工作台冒烟](../validation/ABC-VAL-07_abc_storage_and_data_lineage_guide.md)。

BE-14 需优先补齐环境确认、G1 正式双身份/应用范围、专业审核/标注/资源效力和撤销、A4 可信装配、A5/C2 实际激活及独立只读身份。对完整 OTD，当前受控 IR 仍缺多字段多边、每单最新承诺及确定性平局、跨期比较、分组/比率和空值语义的联合实现与证据。验收须记录实际版本、许可和拒绝、运行故障、过期、D3 原据及 G2 审计。涉及 BE-10 历史报告提到的“读取最新保存候选”风险，现行 `PublicDependencies` 已改用 `get_effective_revision`。共享环境仍应复测草稿隔离和撤销。 [现行依赖源码](../../../backend/src/cognitive_platform/domains/c_resources/c2_dependencies.py)

C2 当前以显式激活、状态读取、失效处理和有效 last-good 保留提供控制面。`C2Service` 没有独立的回退公开方法。需要恢复时由 A5/C2 维护方按正式版本、确认与当前依赖重新核验。真实跨域并发和 JDBC 超时/取消也需在同一运行链验证。 [C2 Provider 契约](../../../contracts/BE-10_c2_runtime_provider_contract.md)

## 10. 文档维护

接口和行为以当前源码与对应 [契约目录](../../../contracts/) 为准，业务和架构原则以正式基线为准。调整入口、版本语义、授权、错误、数据集或部署装配时，更新此指南、部署回执和相关契约的对应段落。验证状态应注明环境、版本、授权范围及脱敏证据链接。本文记录当前工程快照，后续变更仍依项目的契约与签认流程推进。
