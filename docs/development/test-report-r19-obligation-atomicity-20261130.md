# R19 Obligation 合并失败原子性（2026-11-30）

## 问题

`apply_obligations` 对 payload 使用浅拷贝。多个同属性过滤条件中，前一条可能已被
授权范围收窄，后一条随后因无交集失败；此时调用虽收到错误，但输入 payload 已被
部分修改，形成失败后的部分副作用。

## 修复

- obligation 合并从输入 payload 的深拷贝开始；
- 成功时只返回新的 payload；
- 任一过滤检查失败时，调用方原始 payload 保持逐值不变。

## 验证

```text
ROW_FILTER/obligation tests + C2/G1 TCP adapter    22 passed
ontoexec full pytest                               735 collected, PASS
```

新增回归使用两个同属性 `in` 条件：第一条本可收窄、第二条无交集并触发拒绝，断言
原始 payload 两个 values 均保持原值。

## 边界

本轮只修复已冻结 ROW_FILTER 合并的失败原子性；未实现结构未冻结的
`ROW_LIMIT`/`TIME_WINDOW`，也不代表真实 G1、MySQL 多实例或生产 UAT 验收。
