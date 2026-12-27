# P4-3 · A5 图映射与 C1 授权邻接读取

**已确认的 ABC 增量**　[工作台基础接口](A5_workbench_provider.md) · [C1 清单](C1_workbench_provider.md) · [V0.14 原型](../docs/07-optimization/target-design/asset_workbench_v0_14.html#L969) · [实测](../docs/07-optimization/workbench-v0.14/P4-3-graph.md)。使用相同的 Bearer、JSON、请求跟踪和错误结构。所有路径均为 POST，除 J07 外前缀为 `/api/a5/workbench`。保持既有根协议、C1 消费入口和关系型请求兼容。

## F10 四步交互

| 步骤 | 提交内容与回显 | 协作约定 |
|---|---|---|
| 检查映射 | 先调 J07 `/api/c1/workbench/resources/structure`，传来源和资源 ID 及双修订。取 GRAPH 的 digest、load_batch_id、nodes、edges。再向 `/check` 交下文 Form | 清单只来自获授权宿主。端点选 B1 对象 IRI，谓词选对象属性 IRI。标签、两端有序业务键、物理关系类型、存储方向和属性从获权清单选取 |
| 保存候选 | `/save` 同 Form。首次省略 expected_revision，编辑必须带打开时的修订。成功可退出，`/read` 传 mapping_id 和可选 revision，`/catalog` 指定 kind=PROPERTY_GRAPH | 不传 kind 的目录保留关系型默认值。清单失效时重新发现。旧 graph_import 可查阅，不能在原编号上改写、发布或用新入口取数 |
| 核对版本 | `/verify` 传 key、revision、mapping_digest、selections，返回 formal、expected_generation。key 包括 B1 asset_id 和 mapping_id | 复核 B1 当前生效版本、包字节、C1 修订、批次和清单摘要。首次代次为 0，候选修订独立递增 |
| 发布 | `/execute` 传 intent、consent、selections。intent 明确 action=PUBLISH_GRAPH、operation_id、key、revision、mapping_digest、expected_generation、expires_at，省略 before。可信宿主按双身份和完整意图确认 | 成功状态 PUBLISHED。图不展示启用、运行指针或 Ontop。状态不明按 operation_id 调 `/operation`。回执描述该次动作。另读当前 formal 核对修订及代次。撤销调 `/revoke`，传 kind=PROPERTY_GRAPH、mapping_id、expected_generation |

P4-3 采用一个明细对应一个图资源、一个语义谓词。多个谓词分别维护映射。A5 保存配置，C1 拥有图资源、来源与读取。图装载独立执行，发布不会增加或改写任何图实例。

## 候选明细

沿用 Form 的 mapping_id、candidate、selections 和可选 expected_revision。selections 是唯一 resource_id 到本次授权清单 digest 的字典。candidate 使用 name、kind=PROPERTY_GRAPH、b1、resources 和 graph。b1 的 domain/model/version/digest 必须精确。resources 仅一项，含 source_id、source_revision、resource_id、revision，最后一项取 C1 resource_revision。禁止混用关系型 items 或旧 graph_import。

以下为图书馆样例的 graph 部分。摘要为示意，实际使用 J07 回值。

```json
{
  "manifest_digest": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "load_batch_id": "v5",
  "start": {"iri": "urn:lib:Book", "label": "Volume", "keys": ["isbn", "part"]},
  "end": {"iri": "urn:lib:Writer", "label": "Person", "keys": ["person_id"]},
  "predicate": "urn:lib:author",
  "relationship": "WROTE",
  "direction": "IN",
  "fields": [
    {"owner": "START", "name": "title", "datatype": "string", "iri": "urn:lib:title"},
    {"owner": "EDGE", "name": "rank", "datatype": "integer"}
  ]
}
```

- start/end 是业务方向，分别校验 B1 domain/range 和父类。存储方向 OUT 表示物理边从 start 指向 end，IN 表示反向。上例为书籍找作者，实际存储为作者写书。查询的 direction 沿业务方向解释。
- 节点属性 owner 为 START 或 END，必须指定 B1 数据属性 iri 并满足归属和类型。EDGE 是原生边属性，省略 iri。禁止把边属性记作端点的数据属性。可选类型为 string、integer、decimal、date。C1 清单只证明字段名，实际值和类型在访问时复验。日期和十进制沿用 C1 字符串表示。
- 诊断用 issues[].item_id 标识 START、END、predicate、relationship 或从 0 开始的 field.N。注意 INVALID_GRAPH_ENDPOINT、INVALID_GRAPH_EDGE、INVALID_GRAPH_FIELD、INVALID_GRAPH_OWNER、DUPLICATE_GRAPH_FIELD、DOMAIN_MISMATCH、RANGE_MISMATCH。切换资源、批次、模型或物理方向后清除不匹配的选项和检查结果。

## 图访问与授权

新增 `/graph/inspect` 和 `/graph/read`。两者均传 source_id、source_revision、resource_id、resource_revision、mapping_id、revision（A5 正式修订）、generation、start（节点实例 IRI）、predicate、direction（OUT/IN）、depth（1–8）。服务端限定节点、边、超时和响应大小。禁止传 Cypher、连接、授权切片、额外字段列表和预算。

返回 key、proof、observed_at、complete、kind、nodes、edges。key 中 revision 为 C1 资源修订、mapping_revision 为 A5 修订。STRUCTURE 返回获准属性及其逻辑类型，FACTS 返回获准值。节点 key 为单键值或按映射顺序排列的组合值。边 start/end 始终按业务方向表达，反向遍历不会改写端点。有权起点无邻边可返回该节点和空边集。proof 用于核对读取依据，不能充当新的查询授权、装载证明或业务审批。

| 失败 | 处理 |
|---|---|
| 400 / 401 / 403 | 修正请求、重新认证或申请范围。无权不返回部分数据 |
| 409 | 刷新正式代次、资源和清单，核对 GRAPH_VERSION_MISMATCH、GRAPH_CHANGED、GRAPH_INCOMPLETE、GRAPH_CYCLE 或 GRAPH_TYPE_MISMATCH |
| 422 / 429 | 根据诊断修正配置，或缩小深度和获权范围 |
| 503 / 504 | 组件、授权清单不可用或超时。保留输入，不回退任意图查询 |

Go/G 分别授予 a5.catalog/read/validate/create/revise/publish/revoke、B1 和 A6 的必要读取、c1.read、c1.physical、c1.graph.manifest、c1.graph.inspect、c1.graph.read。复核真实用户和应用，按授权清单和当前选择授予字段、实例、边、方向、批次和限制。浏览器不签发确认或证明。C1 工作台返回的结构清单不授予实例读取权。

## 宿主接线与边界

[工作台装配](../backend/src/cognitive_platform/abc_provider.py)在关系工作台依赖之外提供 C1 graph_manifest 和 [GraphDependencies](../backend/src/cognitive_platform/graph_workbench.py)。policy.resolve 按请求证据和准确 GraphKey 返回 GraphGrant。需固定当前 candidate_digest、批次、物理边、允许的节点键值和属性、过期时间和范围证据。双向读取须显式授权。服务端核对当前 B1/A5/C1、允许字段子集、端点类型和键，读取前后都复核。未注入可信端口时禁止取数。

[Neo4jGraphReader](../backend/src/cognitive_platform/domains/c_resources/c1_neo4j.py)接收基于来源安全引用解析的只读 driver_for。按登记数据库与子图标签、稳定 iri、授权版本属性做固定参数查询，假设投影遵守这些命名约定。其他存储约定由宿主实现 [GraphReader](../backend/src/cognitive_platform/domains/c_resources/c1_graph_access.py)，不可向页面提供自由查询。已有 `/c1/v1/graph-query` 继续由可信宿主解析资产及预算。D/E 仅消费获准的正式引用和结果，复杂路径、算法、资格判定不进入此编辑器。
