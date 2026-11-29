# R18 治理筛选空态恢复专项（2026-11-29）

## 问题

审计、异常、用量和授权列表支持查询、状态、结果、单位与时间范围筛选。筛选后没有
匹配记录时，空态只说明“仅展示实际接收到的记录”，没有提供就地恢复路径；用户必须
回到顶部寻找清空操作。

## 实现

修改：

- `frontend/src/cognara/views/Governance.vue`
- `frontend/scripts-check-ui-states.mjs`
- `frontend/scripts-smoke.mjs`

改动：

- 增加 `hasActiveFilters`，统一判断查询、状态、结果、单位和时间范围是否处于筛选状态；
- 顶部“清空筛选”在没有筛选条件时禁用，只有存在筛选时才可操作；
- 空态在有筛选条件时显示“清除筛选条件”，就地恢复完整治理列表；
- 清除后通过 polite live region 播报“治理筛选条件已清除”；
- 保持现有 220ms 防抖、分页游标重置、分区加载和权限边界不变。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 通过，145 tests，0 failed |
| 前端入口闭包 | 通过，58 files |
| UI 状态契约 | 通过，9 views + App shell，88 anchors |
| Cognara TypeScript | 通过 |
| `vite build` | 通过，3454 modules |
| bundle | 通过；startup/largest 261622 bytes，total JS 795142 bytes |
| `scripts-smoke.mjs` 语法及新增回归 | 通过 |
| 目标文件 `git diff --check` | 通过 |

真实 Chromium，Windows Chrome，管理员身份，本机 Go 验证服务：

| 场景 | 结果 |
|---|---|
| 审计无筛选 | 顶部“清空筛选”禁用，空态不显示清除按钮 |
| 审计输入无匹配查询 | 显示“没有匹配记录”和“清除筛选条件” |
| 清除审计筛选 | 查询清空、顶部按钮禁用、空态按钮消失，播报正确 |
| 授权列表 `5→0→5` | 筛选后 0 条，空态清除后恢复 5 条真实记录 |
| 浏览器控制台 | error 为空 |

截图：

- [审计筛选空态](D:/congnara/enterprise_ai/docs/development/artifacts/r18-governance-filter-empty-1280.png)
- [审计筛选清除后](D:/congnara/enterprise_ai/docs/development/artifacts/r18-governance-filter-cleared-1280.png)

## 边界

- 本轮只调整前端筛选恢复，不改变治理查询 API 或数据范围；
- 仍只展示实际接收到的记录，不用固定数据填充空状态；
- 授权、异常状态迁移、审计真实性及生产权限链不变；
- R18 全页面视觉、读屏和最终人工签收仍未完成。

## 结论

治理多条件筛选已具备顶部与空态双入口的清空操作，并完成真实记录的
`5→0→5` 恢复验证。R18 保持开发中。
