# R03/R18 SPA 路由主内容焦点专项报告

日期：2026-11-29（Asia/Shanghai）

## 问题

共享页面壳层已有 `skip-link` 和 `#main-content[tabindex=-1]`，但 SPA 路由变化后
没有主动聚焦主内容。键盘和读屏用户在侧栏点击链接后，焦点可能仍停留在原触发元素，
无法明确判断页面主体已经更新。

## 实现

- App 主内容增加 `mainContent` ref。
- 页面身份 key 变化时，在 DOM 更新后聚焦 `#main-content`，并设置
  `preventScroll: true`，避免页面无意义跳动。
- 使用上一轮的 `routeViewKey`：`?tab=` 同页切换不触发主内容聚焦，因此不会抢走当前
  Tab 焦点。
- A11Y 静态门禁要求 `mainContent` ref 和路由聚焦调用同时存在。
- Browser smoke 增加跨页面导航后 activeElement 必须为 `#main-content`。

## 验证

通过：

- 129 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3461 modules transformed。
- Bundle：startup/largest JS 258434 bytes，total JS 795060 bytes。
- 61 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 50 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证：

- 登录进入 `/apps` 后，焦点落在 `main-content`。
- 点击侧栏“认知资产目录”跨页导航到 `/assets` 后，焦点再次落在 `main-content`。
- 在应用详情切换“发布历史” `?tab=releases` 时，焦点保持在当前 Tab，而不是被主内容
  抢走。

## 限制

- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境；本轮通过真实运行页面
  验证 activeElement 与同页 Tab 焦点。
- 路由动画、读屏器实际朗读策略仍需全量 R18 人工签收。

## 结论

跨页面 SPA 导航现在会明确移动到主内容，同页 Tab 更新保留局部焦点。R03/R18 本轮
专项闭环，整体逐页像素和人工签收继续保持开发中。
