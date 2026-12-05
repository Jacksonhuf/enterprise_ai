# 业务图谱导出契约（D/E → 证据链展示）

> 面向 F/G、G2 与审计：把一次回答/一步执行背后的**业务对象与关系**以只读格式导出。
> 状态：P1 已实现（2026-12-05，issue #402）。**不改变 F/G 现有调用**。

## 1. 端点

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/d/v1/graph` | 按证据集合导出；可带组合结果 `data`；也可用 `plan_step_key` |
| GET | `/d/v1/evidence/{evidence_id}/graph` | 导出该证据所属任务的图谱 |

### 请求示例（按证据 + 组合结果）

```json
{
  "evidence_ids": ["evd_...", "evd_..."],
  "title": "SO1002 加到 350",
  "data": { "gaps_basis": {}, "gaps": [], "load": [], "commitment": {} }
}
```

### 请求示例（按 F/G 计划步骤）

```json
{ "plan_step_key": "step_orders:dc1" }
```

`plan_step_key` 与 `TaskEnvelope.correlation_context.plan_step_key` 一致；
服务端按该键收集证据（最多 200 条）再导出。

### 响应

```json
{
  "graph_id": "deg_0123456789ab",
  "nodes": [{"id": "...", "type": "物料", "content": "芯片 · 缺口 276.6", "properties": {}}],
  "edges": [{"source_id": "...", "target_id": "...", "type": "缺口影响", "weight": 1.0}],
  "refs": [{"evidence_id": "evd_...", "task_id": "...", "asset": "...", "capability": "BASIC_RULE"}],
  "stats": {"nodes": 16, "edges": 18, "evidence": 4, "decisions": 1}
}
```

## 2. 契约

JSON Schema：`ontoexec/contracts/business_graph.schema.json`（服务端每次导出都会校验）。

- `graph_id`：`deg_` + 12 位十六进制
- 节点上限 500，边上限 1000；单次证据上限 20（`evidence_ids`）或 200（`plan_step_key`）
- 节点 `type` 约定：`订单与需求`、`成品`、`业务对象`、`物料`、`工作中心`、`业务规则`、`decision`
- 边 `type` 约定：`需求`、`BOM 用量`、`缺口影响`、`负荷影响`、`判定依据`、`承诺对象`
- `decision` 节点带 `category/scenario/reasoning/outcome/confidence/timestamp`，可直接作为 Semantica 决策记录

## 3. 保证与边界

- **只读**：不写证据、不改任务、不影响执行链路
- **不脱敏之外的数据**：只包含业务对象、关系、数值摘要，不含 SQL/物理表列/JWT
- **不影响 F/G**：F/G 现有 `evidence_refs` 调用保持不变；本接口为新增可选能力
- 失败语义：证据不存在/参数非法 → `INVALID_REQUEST` 或 `ASSET_UNAVAILABLE`，不会返回空成功

## 4. 在 Semantica 中打开

导出的 JSON 可直接作为 Semantica Explorer 的图文件：

```bash
# 直接用官方入口（因果链可能为空，见下）
python -m semantica.explorer --graph business_graph.json --port 8765

# 推荐：用 D/E 的启动器，进程内修复邻接表
python ontoexec/tools/serve_semantica.py --graph business_graph.json --port 8765
```

启动器只在本进程内给 `ContextGraph.load_from_file` 打补丁（加载后重建邻接表），不改上游代码；
决策节点已带“依据”出边，Explorer 的“因果链”页签可以正常展示。

已知限制：Semantica 以文件加载时邻接表未重建，决策“因果链”页签会为空（PROV 谱系页正常）；
console 内置的关系图/谱系视图不受影响。
