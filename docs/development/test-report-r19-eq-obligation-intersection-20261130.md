# R19 G1 等值过滤器与授权范围交集（2026-11-30）

## 问题

`apply_obligations` 合并 `ROW_FILTER` 时，已有查询过滤为 `eq` 且值不在 G1 允许
集合中，旧实现会把用户原值改写成允许集合第一项。该行为会放宽用户原查询，与
“合法 obligation 不得放宽原查询”的契约不符，属于授权边界缺陷。

## 修复

- `eq` 原值与允许集合无交集时返回 `AUTHORIZATION_DENIED`；
- 固定错误原因为 `empty_filter_intersection`；
- 失败前不修改输入 payload；
- `eq` 原值在允许集合内时保持原 operator/value，不改成 `in`。

`ROW_LIMIT`/`TIME_WINDOW` 仍不实现：其 obligation 数据结构和语义尚未冻结，不能
自行发明生产契约。

## 验证

```text
ROW_FILTER/obligation tests + C2/G1 TCP adapter    20 passed
ontoexec full pytest                               733 collected, PASS
```

覆盖：

- 原 `eq` 值越权时拒绝且 payload 保持不变；
- 原 `eq` 值在范围内时保留原过滤；
- 既有 `in`、空范围、未知属性、非法 operator 等回归继续通过。

## 边界

本轮只修复已冻结的 ROW_FILTER 交集语义，使用本地单元和真实本机 TCP 适配测试；
不代替真实 G1、真实业务 SQL、MySQL 多实例或联合 UAT。
