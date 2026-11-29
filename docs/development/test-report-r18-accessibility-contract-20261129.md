# R18 可访问性静态契约专项（2026-11-29）

## 目标

在缺少 `node_modules` 和真实浏览器的环境下，为可高置信静态检查的键盘/语义问题增加
门禁，防止后续页面优化引入明显回归。此门禁不替代完整 WCAG、axe 或人工键盘签收。

## 检查范围

- 所有 Vue 图片必须有 `alt`。
- TDesign Drawer/Dialog 必须有 `header` 或 `:header`。
- 原始 `<button>` 若只有图标/符号，必须有 `aria-label`、`:aria-label` 或 `title`。
- `target="_blank"` 链接必须有 `rel=noopener`。
- 9 个应用内页面必须存在 `h1`。
- App 必须提供 skip link 和可聚焦 `#main-content`。
- 主题 CSS 不允许全局 `outline:none/0`。
- 所有 Vue/CSS 不允许正数 `tabindex`。

## 验证

| 检查 | 结果 |
|---|---|
| `node frontend/scripts-check-accessibility.mjs` | 通过，18 个前端文件 |
| 视觉基础门禁 | 通过，23 项 |
| 前端入口 import closure | 通过，51 个文件 |
| R18 manifest 身份门禁 | 通过，41 个抽页 |
| `test:cognara` 接线 | 已加入可访问性检查 |

## 仍无法静态证明

- TDesign 组件实际生成 DOM 后的可访问名称、角色和焦点顺序。
- Drawer/Dialog 焦点陷阱、Esc 返回、关闭后焦点恢复。
- 颜色对比、缩放、屏幕阅读器朗读和触摸目标大小。
- 表单错误的 ARIA 关联与动态加载后的 live-region 播报。

这些仍需 axe、真实 Chromium 和人工键盘/读屏回归。

## 结论

高置信静态可访问性门禁已落地并通过；R18 和完整 A11Y 验收继续保持开放。
