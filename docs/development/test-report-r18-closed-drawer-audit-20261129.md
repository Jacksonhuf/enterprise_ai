# R18 关闭态 Drawer / Dialog 跨页专项报告

日期：2026-11-29（Asia/Shanghai）

## 范围

在修复应用创建 Drawer 后，继续排查所有直接使用 `TDrawer` 的页面以及统一
`AccessibleDialog`。目标是确认关闭状态的浮层不会以 `role=dialog` 残留在可访问树中。

## 实现

- 聊天证据、应用发布差异、资产/服务详情、编辑器资产/服务选择、发布检查、治理对象详情
  和新增授权 Drawer 均增加打开条件，关闭后卸载。
- `AccessibleDialog` 内部 TDesign Dialog 也改为仅在 `visible=true` 时挂载，修复统一
  重命名/恢复/撤销/异常确认包装器关闭后的 DOM 残留。
- A11Y 静态门禁要求每个 `t-drawer` 必须声明 `v-if`，并要求 AccessibleDialog 在
  `visible` 时才挂载。
- Browser smoke 在账户菜单关闭后断言页面不再存在任何 `role=dialog`。

主要文件：

- `frontend/src/cognara/components/AccessibleDialog.vue`
- `frontend/src/cognara/views/Chat.vue`
- `frontend/src/cognara/views/ApplicationDetail.vue`
- `frontend/src/cognara/views/References.vue`
- `frontend/src/cognara/views/Editor.vue`
- `frontend/src/cognara/views/Governance.vue`
- `frontend/scripts-check-accessibility.mjs`
- `frontend/scripts-smoke.mjs`

## 验证

通过：

- 125 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3457 modules transformed。
- Bundle：startup/largest JS 256701 bytes，total JS 789968 bytes。
- 58 文件入口闭包、23 视觉锚点、20 文件 A11Y、9 页面 + App shell 共 49 状态锚点、
  19 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 关闭态审计：

- `/assets`：0 个 dialog。
- `/services`：0 个 dialog。
- `/build/apps`：0 个 dialog。
- `/build/apps/channel-replenishment`：0 个 dialog。
- `/build/apps/channel-replenishment/edit`：0 个 dialog。
- `/apps/.../chat/...`：0 个 dialog。
- `/governance/access`：0 个 dialog。
- `/governance/audit`：0 个 dialog。
- `/governance/operations`：0 个 dialog。

打开/关闭回归：

- “引用详情” Drawer 打开后按 Esc，关闭后 dialog 数量为 0。
- “创建认知应用” Drawer 打开后按 Esc，关闭后 dialog 数量为 0。

## 限制

- 本报告只解决关闭态可访问树残留；打开态初始焦点、Tab 循环和关闭焦点恢复已由后续
  `test-report-r18-accessible-drawer-20261129.md` 统一包装器专项完成。
- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境；本轮使用真实运行页面
  完成跨路由 DOM 审计。

## 结论

当前 F/G 页面中的直接 Drawer 与 AccessibleDialog 已统一为关闭即卸载，上述 9 个路由
不再暴露已关闭的对话框。R18 保持开发中，下一步是 Drawer 打开态焦点生命周期。
