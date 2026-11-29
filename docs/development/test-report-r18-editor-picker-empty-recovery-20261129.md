# R18 编辑器能力筛选空态恢复专项（2026-11-29）

## 问题

应用配置“能力引用”的资产和服务选择抽屉在筛选无结果时只提示“调整搜索条件”，
没有直接恢复完整目录的路径；用户需要手动清空输入，键盘操作路径也不连续。

## 实现

修改：

- `frontend/src/cognara/views/Editor.vue`
- `frontend/scripts-check-ui-states.mjs`
- `frontend/scripts-smoke.mjs`

改动：

- 资产和服务选择器共用明确的空态结构；
- 有搜索条件且无结果时显示“没有匹配的可选项”和“清除能力筛选”；
- 目录本身为空时显示“暂无可选内容”，不误导用户继续调整搜索；
- 清除筛选后恢复当前有权发现的完整目录，并保留已经勾选的资产或服务；
- 清除后焦点回到筛选输入框，并通过 polite live region 播报
  “能力筛选条件已清除”；
- 资产和服务筛选输入分别获得“筛选认知资产”“筛选服务版本”的上下文名称；
- 选择、确认、分页、版本校验和后端接口保持不变。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 通过，145 tests，0 failed |
| 前端入口闭包 | 通过，58 files |
| UI 状态契约 | 通过，9 views + App shell，85 anchors |
| Cognara TypeScript | 通过 |
| `vite build` | 通过，3454 modules |
| bundle | 通过；startup/largest 261622 bytes，total JS 794828 bytes |
| `scripts-smoke.mjs` 语法及新增回归 | 通过 |
| 目标文件 `git diff --check` | 通过 |

真实 Chromium，Windows Chrome，应用开发者身份，本机 Go 验证服务：

| 场景 | 结果 |
|---|---|
| 资产筛选无结果 | 显示空态、说明和清除按钮；可选项数为 0 |
| 清除资产筛选 | 恢复 2 项，仍保留“已选 2 项”，输入值为空且焦点回到筛选框 |
| 服务筛选无结果 | 显示同一恢复入口；可选项数为 0 |
| 清除服务筛选 | 恢复 1 项，仍保留“已选 1 项”，焦点和 live region 正确 |
| 浏览器控制台 | error 为空 |

截图：

- [资产筛选空态](D:/congnara/enterprise_ai/docs/development/artifacts/r18-editor-picker-empty-1280.png)
- [资产筛选恢复后](D:/congnara/enterprise_ai/docs/development/artifacts/r18-editor-picker-recovered-1280.png)

## 边界

- 空态恢复只影响本地筛选，不新增目录请求，也不改变已选能力；
- 仍只展示当前有权发现的内容，运行时继续重新鉴权；
- 不改变 A–E 契约、F/G 发布规则或 WeKnora Runtime；
- R18 全页面视觉与最终人工签收仍未完成。

## 结论

编辑器的资产和服务筛选已具备明确空态、清除恢复、焦点回归和播报闭环。
R18 保持开发中。
