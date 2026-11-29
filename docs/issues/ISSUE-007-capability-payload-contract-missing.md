# ISSUE-007 · 能力目录不返回 payload 契约，调用方只能猜参数结构

| 项 | 内容 |
|---|---|
| 收件人 | **D/E 责任人**（D1/D2 契约、能力目录） |
| 提出方 | D/E 联调测试组（扮演 F/G，真 LLM 调用） |
| 日期 | 2026-11-29 |
| 类型 | 契约缺口 |
| 严重度 | 中高 |
| 现象 | 56 题发散问答中有 3 题直接 `INVALID_REQUEST`，原因都是"能力参数结构未知" |

## 1. 现状

```http
GET /d/v1/capabilities
```

返回每类能力只有三个字段：

```json
{"type":"RELATIONAL_SEMANTIC_QUERY","version":"1.0.0","status":"ENABLED","handler":"relational_semantic_query"}
```

**没有 `payload_schema`**。调用方（尤其 LLM）无法知道：

- `target` 该放 `asset_id` 还是别的
- `payload` 里是 `entity_type` 还是 `query`
- `filters` 是数组还是对象、字段名叫 `property` 还是 `field`

## 2. 实测：LLM 只能猜，猜错就 INVALID_REQUEST

**题 3「芯片到底到没到？」**

LLM 提交：

```json
{"capability_type":"RELATIONAL_SEMANTIC_QUERY",
 "payload":{"query":"查询物料芯片的到货/在途状态，确认是否已入库",
            "filters":{"item_name":"芯片"},
            "metric_refs":["metric.inventory.available"],
            "rule_refs":[]}}
```

D/E 期望（从手册与样例推断，非目录给出）：

```json
{"entity_type":"Inventory",
 "filters":[{"property":"itemId","operator":"eq","value":"COMP_CHIP_X1"}]}
```

结果：`FAILED` / `INVALID_REQUEST`。

同类还有题 8、题 34（问 BOM 层数、问台与件），都因字段名不对直接失败。

## 3. 影响

| 影响 | 说明 |
|---|---|
| **任何新接入方都要读文档猜字段** | 契约不机器可读，自动化对接不可能 |
| LLM 尤其吃亏 | 它没有"经验"，只能从 catalog 里学 |
| 失败信息不指向具体字段 | `INVALID_REQUEST` 只说"不符合契约"，不说是哪个字段错了 |

## 4. 期望

| # | 期望 | 说明 |
|---|---|---|
| 1 | `/d/v1/capabilities` 每项增加 `payload_schema`（JSON Schema） | 与 `contracts/task_envelope.schema.json` 同源 |
| 2 | 或提供 `GET /d/v1/capabilities/{type}/schema` | 单独可取 |
| 3 | `INVALID_REQUEST` 的 `detail` 带上 `field` / `expected` / `actual` | 便于调用方自纠 |

## 5. 参考：五类能力当前的 payload 形状（供校对）

| 能力 | 关键字段 |
|---|---|
| `RELATIONAL_SEMANTIC_QUERY` | `entity_type`、`filters[{property,operator,value}]` |
| `BASIC_METRIC` | `metric_ref` + 指标入参 |
| `BASIC_RULE` | `rule_ref` + `inputs{}` |
| `GRAPH_QUERY` | `start{entity,id}`、`relations[]`、`depth` |
| `DOCUMENT_RETRIEVAL` | 检索词 / 文档类型 |

如果这张表有误，正好说明**目录里应该有机器可读的版本**。
