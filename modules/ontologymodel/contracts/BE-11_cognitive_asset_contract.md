# BE-11 认知资产供给与专业版本契约

A4 可将此处专业供给用于持久化投影、统一匹配和精确引用消费。批量供给及归属边界见 [BE-12 契约](BE-12_a4_asset_discovery_contract.md)。

适用于 BE-11 V1.1。A/B 本方接口为仓库内 Python Application Service。D/E/F/G 联合接线及证明接口处于 `PROPOSED / PENDING_PEER_CONFIRMATION`。验证状态见执行报告。

BE-13 通过 B1/B2 公开专业服务和确切选择器复用本契约，新增独立 B3.2 引用和 A4 组合读取。见 [BE-13 契约](BE-13_b3_2_and_context_contract.md)。

## 服务与类型

| 提供方 | 实际入口 | 输入与输出 |
|---|---|---|
| B1 | `B1Service.read_search_index(evidence, key, digest, iri=None)` | 读取确切模型包版本的派生索引。原始 TTL 文本项、语种、类型及实际结构来自索引。空 IRI 参数读取版本索引。 |
| B1 | `B1Search.unit(evidence, B1Reference)` | 核验模型、版本、包摘要、IRI 和预期类型，返回 Class、DatatypeProperty 或 ObjectProperty 及实际结构。IRI 的授权粒度沿用 B1 版本。 |
| B1 | `B1Search.page(..., label, after, limit)` | 第一页包含模型级单元，后续按真实 IRI 排序。空字符串是模型级单元之后的游标。标注由确切包版本、摘要、IRI 与修订定位。候选证明接口缺失、失败或修订撤销时仅提供 TTL 内容。 |
| B2 | `B2Service.create / edit / get / list / search_terms / term_conflicts` | `Key(kind, object_id)` 标识逻辑对象。创建相同键及相同初版正文可幂等重试。编辑提交 `expected_revision`，成功追加新版本。列表按有权领域和对象读取，术语查询匹配名称/别名，附名称、领域、定义摘要与匹配字段。 |
| B2 | `B2Service.get(evidence, key, revision=n)` | 精确读取不可覆盖的 `Snapshot(key, revision, digest, definition)`。管理读取允许有权人员读取历史，正式消费须经 A6。公开内部 `dependencies` 返回存储的依赖选择器，消费方另行复核目标身份、授权、有效版本和摘要。 |
| A1/A2/A3 | `prepare_registration / register_asset / get_asset` | `ProfessionalRef(B2_TERM/B2_METRIC/B2_RULE, object_id)`，逐对象显式登记，首次登记须可信 Owner。A2 与 B2 名称、领域分开，A2 可独立维护。 |
| A6 | `activate / deactivate / get_lifecycle / history / resolve_effective` | B2 `ProfessionalVersion.version` 为正整数修订的十进制字符串。激活绑定摘要、可信审核修订和证据引用。消费执行解析仍需与确切版本绑定的兼容证明。 |
| A5 | `AssociationService.add / outgoing / withdraw` | `OrdinaryAssociation(kind, source, target)`。端点由 A1 资产 ID、版本、摘要和可选 B1 IRI/类型组成。正向一条关系的 ID 为规范内容 SHA-256。相同活动关系重试返回同 ID，撤回后同 ID 重试返回冲突。 |
| A4 | `A4Service.search_projection(evidence, asset_id, after=None, limit=12)` | 内部按需供给。由现有资产、生命周期、专业内容和关联服务生成，带可选 B1 游标。读取前后复核权限和材料，必需内容变化时失败关闭。 |

## 供给结构与兼容

| 信息 | 实际位置及来源 |
|---|---|
| 资产识别 | `asset` 来自 A1/A2/A6，`units[].professional_type/object_id/domain/version/digest` 来自专业服务。B1 `unit.iri` 是包内定位，B2 专业对象在资产级供给。 |
| 业务理解 | `units[].sections[]` 含 `kind/text/source/language`。TTL 标签和注释、已核验标注与 B2 各专业字段分别保留来源。专业段类别开放扩展。 |
| 认知关联 | `unit` 的 `domains/ranges/superclasses` 与具名 ObjectProperty 来自 B1 TTL。普通关系的 `authority=A5/ordinary`、端点与方向来自 A5。B2 声明及表达依赖投影为 `source=B2/definition`，携带目标资产、版本、摘要与可选 IRI。 |
| 系统管理 | `asset.version` 含 A6 激活修订。B1 条目含可选 `annotation_revision`。Owner 单独授权后返回，凭据与授权证据内容不进入供给。 |

BE-09 的 Discover 筛选、游标、三层 Context 和旧 B1 `package_version` 字段继续可用。显式装配 B2 时启用 B2 类型与 `professional_version`，其 EXECUTION_CONTEXT 返回 `NOT_READY`。旧 B1 的 BE-08 只读执行引用继续走原路径。现有 A4 核心在 S0 仅启用 B1。C1、A5 的筛选枚举保持兼容，C1 正式供给仍待资源有效性权威接线，历史工作台不可充当该权威。BE-11 供给入口保持 Python 内部调用。

授权沿用 BE-02 的可信身份与双主体交集。新 B2 动作含 `b2.create/edit/read/list/check_conflicts/confirm_conflicts`，请求在对象、专业版本、领域上声明范围。A4 供给还要求 `a4.projection.read` 和既有摘要权限。A5 普通关联分 `a5.association.write/read/withdraw`，含两端资产及关系范围，A4 对目标另做发现和关联授权。读取范围无权、身份未知或引用隐藏时使用通用拒绝。专业服务的输入、冲突、存储错误为脱敏代码。公开 HTTP 继续遵循 BE-09 无权时的 404 语义。

## 表达、版本与就绪

`Term` 提供名称、可选业务定义、领域、别名和确切专业引用。术语冲突按当前可见对象提示，同域别名与同名、跨域同名可确认继续，跨域同别名可并存，确认独立授权。指标业务口径和规则的适用、判断条件、结果、依据与可选受限表达分别存储。引用同一专业对象的多个版本需使用确切选择器。

[P3-2 术语工作台](B21_workbench_provider.md#p3-2-接口增量)要求保存与发布都选择主体和名称来源。选名和工作修订溯源仅写入新专业版本的可选 origin 字段，旧版本不补写，A4 正文不输出该字段。术语定义未填时返回空串，不生成空检索段。专业管理可查当前修订，正式检索另以 A6 生效版本及精确审核为准。

表达 V1 仅接收类型化结构，输入和字段支持 `date/string/integer`。条件支持 `EQ/LT/LE/GT/GE`，字符串仅支持等值。对象关系连接必须有真实域/值域，条件字段必须属于已绑定类。指标可描述统计粒度、按版本与 ID 降序选一条、时间字段、过滤、分组、`COUNT` 或 `PERCENT_OF_ELIGIBLE`，含空值排除与零分母无值。规则可描述适用条件和单个异常条件，缺值为 `UNDETERMINED`。字段、参数、字面值和表达结构均受静态校验。引用指标可作为专业语义依赖。跨指标算术和运行时组合待 D 确认支持范围。

无表达为 `KNOWLEDGE_ONLY`，通过静态校验的表达为 `STATIC_PASSED`。两类版本的 `readiness` 均为 `NOT_READY`，直至正式执行消费者提供可信的兼容、权限和运行证据。B2 审核证明候选口 `read_approval(evidence, B2Reference)` 返回绑定同一键、版本、摘要的 `B2Approval`，缺失或不可核验则拒绝激活及正式消费。B1 标注候选证明口 `effective_revision(evidence, key, digest, iri)` 只允许被验证的版本级标注修订。两个证明口都需要生产提供方与撤销规则。

## D2/C2 能力覆盖

| 样板操作 | 能力与既有实证 | BE-11 差距 |
|---|---|---|
| 订单与客户、承诺关联 | RELATIONAL_SEMANTIC_QUERY。BE-10/ABC-VAL 有一条受控关联及范围下推实证。BE-11 夹具通过 C2 编译器生成受界 SPARQL，Ontop 探测覆盖订单→客户。 | C2 Query 每次一类加一字段或一条边，缺少同一授权观测下为 OTD 取完整多关联事实的合同。提议由 C2 与 D 确认最小有界字段、关联和时间读取方式。 |
| 主体与边目标权限 | C2 已支持双端 IRI 范围、界限与排序。BE-11 Ontop 用隔离范围证明只返回允许的 Key 关系。 | 正式 G1 双身份、实时撤销和授权范围下推待联合验证。 |
| 每单最大承诺版本及确定性平局键 | BASIC_METRIC。B2 记录粒度与选择键，固定样板有两条并列最大版本。 | C2 `COUNT(DISTINCT subject)` 覆盖简单去重。分区选行、读取与实际执行证据由 D2/C2 确认。 |
| 两周期、按等级分组、比率、精度和空分母 | BASIC_METRIC。B2 静态表达与样板预期明确，C2 实际只支持受限 LIST/COUNT。 | BASIC_METRIC 的联表后过滤、选行、分组和百分比运行能力待 D 验证。优先扩展既有能力的受控输入。 |
| 同日/迟交、缺失日期、适用性 | BASIC_RULE。B2 校验 date 比较，固定样板有四类结果。 | C2 目前没有比较形状。D2 必须对授权、确切版本输入和空值处理实测。 |
| 可用性与证据 | A6 负责生效，C2 负责运行配置，BE-08/D3 保留执行证据。 | D1 确认精确表达、兼容和依赖版本，D3 返回实际 A6/B2/B1/Mapping/Runtime 版本与证据，G2 供审计。 |
| 图与文档 | GRAPH_QUERY、DOCUMENT_RETRIEVAL 沿用原职责与既有接口。 | 本轮订单履约样板仅用关系事实，未增加图、文档运行要求。 |

保留五类 D2。D1 接受结构化单能力任务并验证版本与权限，D2 执行，D3 出证。E 用固定组合引用正式资产。F 组织动态任务。正式指标歧义、无权、不可用或未就绪保持拒绝状态。现有正式合同版本与变更批准流程继续适用。

## 联合验证与交接

- **D/E 负责人**确认 V1 表达的可执行子集、未支持操作符、范围内选行顺序、计算证据，以及 E 固定服务消费与版本失效测试。
- **F/G 负责人**确认 BE-11 新权限动作、B1 标注与 B2 审核证明及撤销、可信双身份、拒绝时结果边界。F 使用 B2.1 消歧并保持正式/未就绪语义。
- **BE-12**使用按需供给构建 Discover，覆盖别名、领域、权限过滤、停用后索引刷新。**BE-13**承接 B3.2 与增强上下文，保持分层访问。**BE-14**验证双身份和真实 D/C2/G 端到端，包含版本不兼容、组件失败和审计。
