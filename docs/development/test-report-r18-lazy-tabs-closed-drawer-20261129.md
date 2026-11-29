# R18 懒加载 Tabs 面板与关闭 Drawer 专项报告

日期：2026-11-29（Asia/Shanghai）

## 问题

真实 Chromium DOM 复核发现两个仅靠静态门禁无法发现的问题：

1. TDesign 1.19.2 默认只挂载当前活动的 `TTabPanel`。应用页选中“最近使用”时，
   活动 Tab 的 `aria-controls` 指向第二个面板，但 `AccessibleTabs` 将唯一已挂载面板
   固定标成第一个面板，导致辅助技术仍读取“全部应用”，Tab/Panel 关联实际断裂。
2. `TDrawer` 设为不可见后仍可能保留 `role=dialog`；“创建认知应用”虽未显示在画面，
   仍出现在真实可访问树中，可能被读屏误认为当前对话框。

## 实现

- `accessibleTabs.ts` 增加 `panelTabIndex`，当 TDesign 只挂载一个懒加载面板时，将面板
  绑定到当前活动 Tab；完整挂载时仍按面板顺序对应。
- `AccessibleTabs.vue` 使用该映射写入 `id` 与 `aria-labelledby`，不再是固定 DOM 序号。
- 应用创建 Drawer 改为仅在 `creation.visible` 时挂载，关闭后从 DOM 和无障碍树移除。
- Browser smoke 增加活动面板可访问名称检查，并要求关闭状态下创建对话框数量为零。

主要文件：

- `frontend/src/cognara/accessibleTabs.ts`
- `frontend/src/cognara/accessibleTabs.test.ts`
- `frontend/src/cognara/components/AccessibleTabs.vue`
- `frontend/src/cognara/views/Applications.vue`
- `frontend/scripts-check-accessibility.mjs`
- `frontend/scripts-smoke.mjs`

## 验证

通过：

- 125 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3457 modules transformed。
- Bundle：startup/largest JS 256684 bytes，total JS 789740 bytes。
- 58 文件入口闭包、23 视觉锚点、20 文件 A11Y、9 页面 + App shell 共 49 状态锚点、
  19 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium DOM 验证：

- 选中“最近使用”后：
  - Tab `aria-selected="true"`；
  - `aria-controls="accessible-tabpanel-94-1"`；
  - 唯一懒加载面板 `id="accessible-tabpanel-94-1"`；
  - `aria-labelledby="accessible-tab-94-1"`；
  - Playwright 可访问树显示 `tabpanel "最近使用"`。
- 应用页关闭状态：
  - `getByRole('dialog',{name:'创建认知应用'}).count() === 0`；
  - 可访问树不再包含创建抽屉。

## 限制

- 本轮修复覆盖通用 `AccessibleTabs` 和 Application 创建 Drawer。其他直接使用
  `TDrawer` 的页面仍需逐项检查关闭后的可访问树残留。
- 官方完整 browser smoke 仍需本地平台二进制及完整依赖环境；本轮通过真实运行页面
  的 DOM、ARIA 属性和可访问树进行专项验证。

## 结论

应用页 Tab/Panel 关系已从“视觉选中但语义指向第一个面板”修正为真实活动面板关联，
关闭的创建 Drawer 也不再进入辅助技术浏览顺序。R18 保持开发中。
