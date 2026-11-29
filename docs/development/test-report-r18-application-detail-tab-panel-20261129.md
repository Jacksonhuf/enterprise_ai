# R18 应用详情真实 Tab 面板专项报告

日期：2026-11-29（Asia/Shanghai）

## 目标

应用详情概览/发布历史已支持 URL 与无 remount 切换，但内容仍位于 Tabs 外部，导致选中
Tab 的 `tabpanel` 是空容器。本轮把详情内容接入真实共享面板。

## 实现

- 应用详情传入 `panel-id="application-detail-panel"`。
- 概览区和发布历史模板统一包裹在该真实容器内。
- `AccessibleTabs` 继续负责：
  - 活动 Tab 的 `aria-controls` 指向真实容器；
  - 容器 `aria-labelledby` 指向活动 Tab；
  - 容器 `role=tabpanel`、`tabindex=0`；
  - TDesign 内部空面板从可访问树隐藏。
- Browser smoke 增加概览区和发布历史表必须存在于对应 tabpanel 的断言。

## 验证

通过：

- 134 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3464 modules transformed。
- Bundle：startup/largest JS 258902 bytes，total JS 798398 bytes。
- 64 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 50 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证：

- 概览 Tab：`tabpanel "概览"` 内 `.overview-panel` 数量为 1。
- 发布历史 Tab：`tabpanel "发布历史"` 内 `table` 数量为 1。
- URL、选中 Tab、焦点和无 remount 行为保持正常。

## 限制

- 编辑器、治理和契约 Tabs 仍使用兼容空面板，后续可复用 `panel-id` 继续逐页接入。
- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境。

## 结论

应用详情 Tab 已完成真实内容关联，辅助技术不再只看到空面板。R18 整体逐页签收继续保持
开发中。
