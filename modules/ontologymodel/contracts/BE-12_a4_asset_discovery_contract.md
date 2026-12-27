# BE-12 A4 统一发现与精确引用契约

本方 Python 及兼容 HTTP 增量适用于 BE-12。现有公开路径与可信身份来源见 [BE-09](BE-09_a4_discovery_context_contract.md)。专业供给、审核和版本引用见 [BE-11](BE-11_cognitive_asset_contract.md)。F/G、D/E 联合接线为 PROPOSED / PENDING_PEER_CONFIRMATION。

BE-13 接入实际 `B32_METHOD` 和 `B3.2` 供给，沿用本契约的检索控制和精确引用。C1 直接筛选仍受正式接线门控。多资产正文接口见 [BE-13 契约](BE-13_b3_2_and_context_contract.md)。

## 入口及输入

| 能力 | Python | 已有 HTTP |
|---|---|---|
| Discover | A4Service.discover(evidence, DiscoverQuery(...)) | GET /api/a4/assets |
| Get Context | A4Service.get_context(evidence, asset_id, *, level, view, exact=None) | GET /api/a4/assets/{asset_id}/context |
| 专业供给 | A4Service.search_projection(evidence, asset_id, *, after=None, limit=12) | 内部调用 |
| 维护 | refresh_projection(asset_id)、rebuild_projection(asset_ids) | 内部调用 |

Discover 保留 view/domain/kind/category/technical_type/tag/status/after/limit。基础请求仍返回 items 和资产 ID next_after。增强请求使用 CONSUMER 和 cursor。

| 参数 | 意义及界限 |
|---|---|
| query | 可选原始自由文本/确切 ID/IRI，1–1024 字符。 |
| clues、expanded | 原始业务线索、F 推测扩展，各至多 8 条，每条 1–100 字符。Python 为 tuple，HTTP 参数为一次编码的 JSON 数组。 |
| prefer_kinds | 最多 8 个，现有 AssetKind 名称或 B2.x/B3.x 偏好。B2.1/2/3 分别映射 TERM/METRIC/RULE。 |
| unit_kind | B1 的 CLASS、DATATYPE_PROPERTY、OBJECT_PROPERTY 硬筛选。 |
| include_related | 可选布尔值，默认 true。HTTP 使用小写 true 或 false。 |
| cursor | 上一页 next_cursor，连同原参数、筛选、分页大小原样重发。参数有变更时从首页搜索。 |

domain 按 A2 业务领域，专业领域单列。硬筛选约束关联种子与候选两端。增强请求硬筛选 C1_RESOURCE 时，在正式有效性接线可用前返回 503。单次有权目录默认至多 32 个资产，受信范围提供方显式声明 `batched_discovery=True` 的 CONSUMER 至多 64 个。总计至多 1024 个专业条目，limit 1–20。HTTP 查询字符串最多 2048 字节。认证证据由可信装配注入，委托调用须同时满足 User、Application/Agent 和实际应用允许资产的交集。DiscoveryScope.asset_ids 提供完整有界范围。

分批由 A4 在内部完成。A123 和 A6 每次至多 32 项，归并后以同一授权集合查询 A5 活动关联，保留跨批端点。整体复核、排序、消歧、游标签名与 2 秒预算均跨批。超限拒绝，禁止截断后推断唯一。HTTP 没有扩容参数，治理视图和维护批量上限不变。

## 输出、分页与失败

- 每项含目录摘要、允许的 professional_name / professional_domain、exact_reference、score、type_preferred、match_kind、matches 和 associations。A2 名称与专业名分开。仅具备摘要权时，专业字段和确切引用为空。专业正式有效证明无法核验时排除该资产。
- match_kind 为 DIRECT、RELATED 或 FILTERED。matches.reference 精确到包或 IRI，evidence 含线索、QUERY / ORIGINAL / EXPANDED、命中字段、来源和匹配方式。associations 含权威来源、方向、原类型、具备版本与摘要的源/目标，A5 普通关系另含 association_id。反向查询的 INCOMING 保留原源和目标。
- 直接命中优先，随后按得分降序、A1 ID 升序。多个有权候选确切匹配同一原始名称、ID 或别名时 ambiguous=true，候选分开保留。只从直接结果向外展开一跳。
- status 为 MATCHES 或 NO_MATCH，completeness=COMPLETE 表示候选集合在预算内复核完成。evidence_completeness=LIMITED 及对应 matches_truncated 表示分页内单资产解释超过各 8 条的上限。必要权威故障、超时或候选超限返回 UNAVAILABLE，响应字节超限返回 RESPONSE_LIMIT，均为 HTTP 503。输入错误 400，拒绝或隐藏引用 404。
- next_cursor 使用运行时密钥的 HMAC，绑定可信主体、请求、排序协议、可见资料及关系。跨查询、跨主体或相关授权/版本变化返回 CURSOR_STALE（409）。同一次调用前后权威变化时拒绝返回，从首页重试可重新观测。

## 精确 Get Context

保留 SUMMARY、STANDARD、EXECUTION_CONTEXT 与既有 package_version / professional_version。把 Discover 返回的资产 ID 用在 Context 路径，并传入 version、digest、activation_revision。B1 单元另传 iri、semantic_kind，有标注修订时传 annotation_revision。Python 使用 ExactReference，HTTP 省略为空的可选项。返回前再次复核正式范围、内容、版本、摘要、IRI、类型和标注修订。已失效引用返回 404。只传资产 ID 时按 A6 读取当前版本。执行准备度仍按既有可信证明，B2 静态校验仅说明静态验证。

## 本方维护和权限接缝

B1Search.contents 批量供给精确包内容，exact_annotation 核验确切单元及当前有效标注修订。LifecycleService.get_lifecycles 接收至多 32 个 ID，核验 A6/A123 读权限并返回现存事件映射，由调用方校验绑定。AssociationService.active_for_discovery 在有权范围返回活动 A5 记录，A4 对两端、关联和确切版本另行核验。增强装配使用 projection、projection_evidence、identity_provider、cursor_key。没有可信装配时返回 503。维护权限通过服务器注入的证据校验，GET 参数只接收查询和引用。

~~~powershell
$env:PYTHONPATH='backend/src'
.\.venv\Scripts\python.exe -B -m scripts.poc.be12.rebuild <trusted_module>:<factory> <authorized_asset_id>
.\.venv\Scripts\python.exe -B -m scripts.poc.be12.isolated_run
~~~

## F / Agent 工具描述与示例

工具“发现正式认知资产”接收业务原文、可追溯原始线索、可选改写和类型建议，返回授权候选及精确引用。有权候选来自 A4，遇歧义保留备选，必要时由使用者选择。B1 供业务对象、属性和关系定位。B2.1 供术语消歧，B2.2 供统计口径，B2.3 供操作判断规则。B2.4/2.5、B3 类型可作未来偏好。C1 正式供给待有效性与授权接线。

~~~json
{
  "query": "KA 客户的 OTD 为什么下降",
  "clues": ["KA", "客户", "OTD"],
  "expanded": ["订单履约", "交付及时性"],
  "prefer_kinds": ["B2.1", "B2.2", "B1_MODEL"],
  "include_related": true,
  "limit": 10
}
~~~

候选中选择资产或 B1 单元，将确切引用传给独立 Get Context。409 重启分页，503 按依赖不可用处理，NO_MATCH 表示当前权限和筛选内无匹配。统计周期、客户口径和结论由应用按业务输入与后续执行证据处理。

D2 维持 RELATIONAL_SEMANTIC_QUERY、GRAPH_QUERY、DOCUMENT_RETRIEVAL、BASIC_METRIC、BASIC_RULE。D1/G1 继续核验执行权限及版本，D3 提供执行证据，E 保持独立目录及固定流程。F/G 的正式范围、维护身份、B1/B2 生产证明接线待负责人确认。BE-13 可消费多个精确引用进行 Context 组合，BE-14 承接联合执行验证。
