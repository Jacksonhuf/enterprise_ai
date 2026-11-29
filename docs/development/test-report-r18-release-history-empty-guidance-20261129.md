# R18 发布历史空态首次发布引导专项（2026-11-29）

## 问题

应用详情“发布历史”在没有发布版本时只显示“请先编辑草稿并完成发布检查”，
没有直接操作入口。用户需要自行返回页头或应用管理列表继续操作。

## 实现

修改：

- `frontend/src/cognara/views/ApplicationDetail.vue`
- `frontend/scripts-check-ui-states.mjs`

空态改动：

- 明确说明首个不可变发布版本会在完成草稿和发布检查后出现；
- 新增“完善草稿并开始发布”操作，直接进入当前应用编辑器；
- 操作名称区别于页头“编辑草稿”，避免同一页面出现含义相同但上下文不清的同名按钮；
- 保持当前应用 ID、路由和发布检查规则不变。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 通过，145 tests，0 failed |
| 前端入口闭包 | 通过，58 files |
| UI 状态契约 | 通过，9 views + App shell，94 anchors |
| Cognara TypeScript | 通过 |
| `vite build` | 通过，3454 modules |
| bundle | 通过；startup/largest 261670 bytes，total JS 796497 bytes |
| 目标文件 `git diff --check` | 通过 |

真实 Chromium，Windows Chrome，应用开发者身份，本机 Go 验证服务：

| 场景 | 结果 |
|---|---|
| 创建空白应用 | 成功进入新应用编辑器 |
| 打开新应用发布历史 | 显示“尚无发布记录”，无发布表格 |
| 空态操作 | 名称为“完善草稿并开始发布” |
| 点击空态操作 | 进入新应用编辑器 `/build/apps/{app_id}/edit` |
| 浏览器控制台 | error 为空 |

截图：

- [发布历史空态](D:/congnara/enterprise_ai/docs/development/artifacts/r18-release-history-empty-1280.png)

## 边界

- 本轮不自动创建发布版本，也不自动执行发布检查；
- 不改变发布、恢复、授权和运行时规则；
- 空态引导只复用现有编辑器路由；
- R18 全页面视觉和最终人工签收仍未完成。

## 结论

发布历史空态已从静态提示变为可执行的首次发布引导。R18 保持开发中。
