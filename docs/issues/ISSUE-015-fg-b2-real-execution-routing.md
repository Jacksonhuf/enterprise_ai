# ISSUE-015 · F/G 对话未触发真实 B2 资产执行

| 项 | 内容 |
|---|---|
| 收件人 | **F/G 责任人** |
| 提出方 | D/E 联调测试组 |
| 日期 | 2026-12-12 |
| 类型 | 能力缺口 |
| 严重度 | 高（真实 B2 已具备，F/G 入口仍走演示路径，无法端到端验收） |

## 1. 现象

A/B/C 真实 B2 资产已可用：

```text
asset_id = 6e06968946e1884650d4a753851ec88d
object_id = metric-shortage-qty
kind = B2_METRIC
```

真实 A4：

```text
GET /api/a4/assets/6e06…/context?level=EXECUTION_CONTEXT → 200
```

D/E 真实 C1 处理器已接通：

```text
metric-shortage-qty → metric.shortage-qty.real
```

真实结果：

```text
SO1002 demand=200, available=20, gap=180
ontoexec/tests/test_b2_d1d2.py → 5 passed
```

但 F/G 对话仍走 `replenishment-gap` 演示服务路径：

```text
backend/platform/internal/platform/api/chat.go
service_ref = replenishment-gap
arguments = {order_id, target_quantity}
```

请求中没有：

```text
target.asset_id = 6e06968946e1884650d4a753851ec88d
capability_type = BASIC_METRIC
```

因此页面上的 B2 缺口回答仍可能是演示口径 `276.6`，不是真实 C1 口径 `180`。

## 2. 复现

A4 真实资产：

```bash
curl -s -H "Authorization: Bearer <real-weknora-token>" \
  'http://127.0.0.1:18082/api/a4/assets?kind=B2_METRIC'
```

D/E 真实处理器：

```bash
cd ontoexec
PYTHONPATH=. /opt/abc/venv/bin/python -m pytest tests/test_b2_d1d2.py -q
```

F/G 侧：

```text
在 http://127.0.0.1:5173/ 提问：
SO1002需求增加到350后，有多少物料缺口？
```

实际走 `replenishment-gap`，没有带真实 B2 `asset_id`。

## 3. 影响

- 真实 B2 资产能力无法从 F/G 正式入口验收
- 页面结果与 D/E 真实 C1 结果可能不一致
- #406 的端到端验收无法完成
- 证据链无法关联真实 B2 digest/activation_revision

## 4. 期望

F/G 对 B2 指标类问题应走：

```text
A4 Discover/Context 选择真实 B2 asset
→ cognitive_execute 携带 target.asset_id
→ D/E D1/D2 使用 A4 B2 + C1
→ D3 证据回读
```

判据：

- 请求包含真实 `target.asset_id`
- `capability_type=BASIC_METRIC`
- D/E 返回 `gap=180`（SO1002 / FG_A100 当前快照）
- F/G 证据面板可看到 B2 asset、digest、C1 来源

## 5. 责任划分

| 方 | 责任 |
|---|---|
| F/G | 对话意图路由、资产选择、`cognitive_execute` 参数、证据展示 |
| D/E | 真实 B2 handler 已交付，配合证据字段 |
| A/B/C | 真实 B2 资产与 A4 context 已交付 |
