# R18 编辑器未保存确认对话框专项（2026-11-29）

## 问题

应用编辑器离开路由和重新加载草稿仍使用浏览器原生 `window.confirm`，与设置页的统一
可访问确认流程不一致。原生确认框无法复用品牌样式，也难以在自动化中稳定验证焦点、
Esc、取消和关闭后的状态。

## 实现

修改：

- `frontend/src/cognara/views/Editor.vue`
- `frontend/scripts-check-ui-states.mjs`
- `frontend/scripts-smoke.mjs`

复用：

- `UnsavedChangesPrompt`：同一个未保存决策只能结算一次；
- `AccessibleDialog`：焦点进入、Tab 循环、Esc 关闭和触发焦点恢复。

行为：

- 路由离开时显示“离开未保存草稿？”；
- 点击重新加载时显示“重新加载未保存草稿？”；
- 继续编辑不会丢失输入；确认离开后才允许路由跳转；
- 确认重新加载后才替换草稿；
- 关闭、Esc 和对话框取消都作为“继续编辑”处理；
- 保留浏览器级 `beforeunload` 提示，用于硬刷新或关闭页面；
- 删除编辑器中两条原生 `window.confirm` 交互。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 通过，145 tests，0 failed |
| 前端入口闭包 | 通过，58 files |
| UI 状态契约 | 通过，9 views + App shell，92 anchors |
| Cognara TypeScript | 通过 |
| `vite build` | 通过，3454 modules |
| bundle | 通过；startup/largest 261670 bytes，total JS 796241 bytes |
| `scripts-smoke.mjs` 语法及新增回归 | 通过 |
| 目标文件 `git diff --check` | 通过 |

真实 Chromium，Windows Chrome，应用开发者身份，本机 Go 验证服务：

| 场景 | 结果 |
|---|---|
| 修改应用名称 | 出现“有未保存修改”，保存按钮启用 |
| 重新加载 | 打开“重新加载未保存草稿？”，初始焦点在关闭按钮 |
| 继续编辑 | 对话框卸载，输入值和脏状态保留 |
| 点击离开 | 打开“离开未保存草稿？”，初始焦点在关闭按钮 |
| Escape | 对话框卸载，仍停留在编辑器，焦点返回“认知应用管理”链接 |
| 确认离开 | 仅此时进入 `/build/apps`，对话框卸载 |
| 浏览器控制台 | error 为空 |

截图：

- [重新加载未保存草稿](D:/congnara/enterprise_ai/docs/development/artifacts/r18-editor-unsaved-reload-1280.png)
- [离开未保存草稿](D:/congnara/enterprise_ai/docs/development/artifacts/r18-editor-unsaved-leave-1280.png)

## 边界

- 不改变草稿保存、版本冲突、发布检查或路由目标；
- 不在取消确认后执行任何保存或重新加载；
- 生产硬件关闭提示仍由浏览器决定展示方式；
- R18 全页面视觉和最终人工签收仍未完成。

## 结论

应用编辑器已与设置页统一未保存确认体验，离开和重新加载均具备可访问焦点、Esc、
取消和确认路径。R18/R03 保持开发中。
