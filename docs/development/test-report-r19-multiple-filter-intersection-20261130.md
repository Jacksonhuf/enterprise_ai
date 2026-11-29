# R19 同属性多过滤条件授权交集（2026-11-30）

## 问题

G1 `ROW_FILTER` 合并时，旧实现只查找同一属性的第一个已有过滤条件。若查询同时包含
同属性多个 `eq`/`in` 条件，后续条件未经过授权集合交集检查，可能绕过 G1 数据范围。

## 修复

- 对当前属性存在的全部过滤条件逐项应用授权集合；
- 任一 `eq` 值越权或任一 `in` 集合与授权集合无交集时，整个执行拒绝；
- 仅在属性没有任何已有过滤时才新增 `in` 约束；
- 保持原查询摘要和已通过授权的过滤 operator/value 形状。

## 验证

```text
ROW_FILTER/obligation tests + C2/G1 TCP adapter    21 passed
ontoexec full pytest                               734 collected, PASS
```

新增回归构造同属性两个 `eq` 条件，其中一个越权，确认返回
`AUTHORIZATION_DENIED/empty_filter_intersection`，不再只检查首条过滤。

## 边界

本轮只覆盖已冻结的 ROW_FILTER 语义。`ROW_LIMIT`/`TIME_WINDOW` 仍未冻结，不自行
实现；真实 G1、MySQL 多实例和生产 UAT 仍需独立验收。
