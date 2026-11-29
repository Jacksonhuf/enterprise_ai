# R19 空行级约束失败关闭专项（2026-11-29）

## 背景

G1 `ROW_FILTER`由D层合并进查询条件。此前空允许值列表会形成空`IN`条件，最终投影为
通用`INVALID_REQUEST`；显式`in`过滤与授权范围没有交集时也可能进入空条件路径。二者都应
在数据层明确失败关闭，不能被误认为参数问题或继续执行。

## 实现

- `scope`中任一允许值数组为空时返回`AUTHORIZATION_DENIED`，原因
  `empty_scope_values`；
- 已有`in`过滤与授权集合交集为空时返回`AUTHORIZATION_DENIED`，原因
  `empty_filter_intersection`；
- 非空交集继续只保留允许值；
- 原有`eq`越权条件仍收回到授权集合，不扩大范围；
- 不改变G1调用、权限决策或数据适配器边界。

## 验证

```text
Obligation fail-closed: 5/5
Complete discovery: 407 tests
OK (skipped=3)
```

`compileall`、`pip check`和`git diff --check`通过。

## 边界

- 使用Mock G1决策和本地受控数据；
- 未执行真实G1、MySQL或多实例；
- R19/R12保持开发中。
