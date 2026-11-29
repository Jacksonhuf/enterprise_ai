# R18 Chromium 基础无障碍 Smoke 专项（2026-11-29）

## 实现

在现有 `frontend/scripts-smoke.mjs` 增加 `assertBasicA11y`，对登录页、应用入口和 13 条
主要路由执行浏览器 DOM 检查：

- 可见 button / role=button 必须有可访问名称；
- 可见 input / textarea / select 必须有 label、aria-label、labelledby 或 placeholder；
- 图片必须有 alt；
- 可见链接必须有可访问名称；
- 必须有且仅有一个可见 h1；
- 不允许重复 DOM id。

同时补充：

- 登录身份下拉显式 `aria-label="选择验证身份"`；
- 服务契约 Drawer 打开后按 Escape，断言 Drawer 隐藏；
- A11Y 与键盘静态门禁检查 Chromium smoke 确实包含这些调用，防止代码被移除后误绿。

## 验证边界

| 检查 | 结果 |
|---|---|
| `scripts-smoke.mjs` 语法 | 通过 |
| A11Y 静态门禁 | 通过，18 文件并检查 smoke 接线 |
| 键盘静态门禁 | 通过，17 Vue 文件并检查 browser Escape |
| 前端入口闭包 | 通过，53 文件 |
| R18 manifest 身份门禁 | 通过，41 抽页 |

## 未执行

- 当前无 `frontend/node_modules`、Go 工具链和运行二进制，未实际启动 Chromium smoke。
- 该 smoke 是基础高置信 DOM 检查，不是完整 axe/WCAG 审计。
- 焦点陷阱、可访问名称计算细节、颜色对比和读屏播报仍需后续真实运行。

## 结论

真实浏览器基础 A11Y 门禁已编码并接入现有 CI smoke 路径；尚未取得本轮本地执行证据，
R18 保持开发中。
