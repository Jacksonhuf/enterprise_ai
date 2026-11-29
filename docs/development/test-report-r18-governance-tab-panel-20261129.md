# R18 治理页真实 Tab 面板专项报告

日期：2026-11-29（Asia/Shanghai）

## 目标

治理页身份权限和运营分区此前由空 TDesign 面板承载语义，实际筛选、状态卡片和表格位于
Tabs 外部。本轮将共享内容区接入活动 Tab。

## 实现

- 身份与权限 Tabs 传入 `panel-id="governance-content-panel"`。
- 平台运营 Tabs 使用同一共享真实面板。
- 搜索、筛选、错误提示、状态卡片、治理表格、空态、分页和授权说明统一进入该容器。
- 活动 Tab 的 `aria-controls`/`aria-labelledby` 指向真实治理内容。
- Browser smoke 增加基础用量 tabpanel 必须包含真实表格的检查。

## 验证

通过：

- 134 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3464 modules transformed。
- Bundle：startup/largest JS 258902 bytes，total JS 798612 bytes。
- 64 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 50 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证：

- `tabpanel "基础用量"` 内治理表格数量为 1。
- `tabpanel "企业用户"` 内身份表格数量为 1。
- 两类 Tabs 的共享真实面板 ID 均为 `governance-content-panel`。

## 限制

- 契约 Drawer 内输入/输出 Tabs 仍待接入真实 `panel-id`。
- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境。

## 结论

治理页 Tab、筛选与数据表已建立真实内容关联。R18 整体逐页签收继续保持开发中。
