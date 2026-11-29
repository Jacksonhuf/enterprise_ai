# R18 Tabs 真实内容面板专项报告

日期：2026-11-29（Asia/Shanghai）

## 问题

已修复懒加载面板编号后，应用页 Tab 的 `aria-controls` 虽然指向了正确编号，但对应
`tabpanel` 仍是 TDesign 内部的空容器，真实应用卡片位于 Tabs 之外。读屏用户聚焦 Tab 后，
面板与其实际内容没有关联。

## 实现

- `AccessibleTabs` 新增可选 `panelId`：
  - Tab 的 `aria-controls` 指向外部真实内容容器；
  - 外部容器获得 `role=tabpanel`、活动 Tab 的 `aria-labelledby` 和 `tabindex=0`；
  - TDesign 内部空面板退化为 `presentation` 且从可访问树隐藏；
  - 未提供 panelId 的旧页面继续使用兼容行为。
- 应用页增加 `application-view-panel`，包裹加载、卡片、空态、说明和分页内容。
- Browser A11Y 检查调整为：
  - 所有 Tab 必须控制有效 tabpanel；
  - 只有选中的 Tab 必须作为共享真实面板的标签来源。
- Smoke 新增“最近使用 tabpanel 必须直接包含应用卡片”断言。

## 验证

通过：

- 134 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3464 modules transformed。
- Bundle：startup/largest JS 258902 bytes，total JS 798283 bytes。
- 64 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 50 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证：

- 选中“最近使用”后，Tab ARIA ID 保持当前实例。
- 可访问树中出现 `tabpanel "最近使用"`，其 ID 为 `application-view-panel`。
- 应用卡片直接包含在该 `tabpanel` 内。
- Browser 计数 `tabpanel.card count = 1`。

## 限制

- 本轮先完成应用列表真实面板。应用详情、编辑器、治理和契约 Tabs 仍保留兼容空面板，
  后续可复用 `panel-id` 逐页接入。
- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境。

## 结论

应用列表 Tab 已从视觉/编号正确提升为实际内容关联正确，解决了“选中 Tab 后面板为空”的
读屏语义缺口。R18 整体逐页签收继续保持开发中。
