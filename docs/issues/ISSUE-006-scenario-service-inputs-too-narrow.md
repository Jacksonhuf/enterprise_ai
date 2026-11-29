# ISSUE-006 · 场景服务入参不足以表达用户问题（插单量 / 延迟天数 / 负荷工时）

| 项 | 内容 |
|---|---|
| 收件人 | **D/E 责任人**（E 服务定义） |
| 提出方 | D/E 联调测试组 |
| 日期 | 2026-11-29 |
| 类型 | 契约缺口 |
| 严重度 | 中高 |

## 1. 三个服务的 input_schema 装不下业务问题

实测 `GET /e/v1/services/{id}`：

| 服务 | 现有 input_schema | 用户问题里必须表达的量 | 结果 |
|---|---|---|---|
| `svc.scenario.rush-insert` | `order_id`、`plant_id` | **插单 300 台** | 无法表达 → 只能按原订单量算，返回 `gap=160`（参考应为 480 目标 / 460 需产） |
| `svc.scenario.material-delay` | `item_id`、`required_date`、`supplier` | **延迟 3 天** | 无法表达 → `eta=null`，只能给通用在途判定 |
| `svc.scenario.capacity-bottleneck` | `work_center`、`load_hours`、`overtime_hours` | **本周爆满（负荷 20h）** | 需调用方自己算出负荷传入；不传时 `overloaded=false` |

## 2. 影响

- 真实 LLM 拿到这些 schema 后**无法把用户原话映射进来**（"插单 300 台"无处可放）
- 缺参时服务不报错，返回"看起来正常"的结果（见 ISSUE-004）
- 业务问的是"加 300 台能不能交"，系统答的是"原订单缺 160 件"——**答非所问**

## 3. 建议

| 服务 | 建议新增入参 |
|---|---|
| rush-insert | `insert_quantity`（必填）、`requested_date`（可选） |
| material-delay | `delay_days`（必填）、`delay_item_id` |
| capacity-bottleneck | `period_start` / `period_end`（可选，默认本周）、或由服务内部按工单推算负荷 |
| qty-increase | 已有 `new_qty`，建议补 `requested_date` 以支持改期 |

同时建议：**参数缺失时按 ISSUE-004 的约定直接拒绝**，不要静默按默认值跑。
