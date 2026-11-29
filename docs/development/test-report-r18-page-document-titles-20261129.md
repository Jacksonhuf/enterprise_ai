# R18 路由页面标题专项报告

日期：2026-11-29（Asia/Shanghai）

## 问题

所有路由的浏览器标签标题都固定为“Cognara · 企业认知平台”。用户打开多个应用、治理或
设置页面时无法从标签栏区分页面，辅助技术也缺少页面级标题更新。

## 实现

- 新增 `pageDocumentTitle`：
  - 覆盖登录、应用、应用详情、应用配置、聊天、资产、服务；
  - 覆盖身份权限、审计、运营和主要设置分区；
  - 未知路径保留平台标题。
- App 在页面身份 key 变化并完成 DOM 更新后写入 `document.title`。
- 同页 `?tab=` 更新不会重复触发标题更新，继续保持局部 Tab 焦点。
- A11Y 静态门禁要求 App 保留页面标题更新调用。
- Browser smoke 增加资产路由标题断言。

## 验证

通过：

- 136 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3465 modules transformed。
- Bundle：startup/largest JS 260088 bytes，total JS 799912 bytes。
- 65 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 50 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证：

- `/login`：`登录 · Cognara`
- `/apps`：`应用 · Cognara`
- `/settings/general`：`通用偏好 · Cognara`
- `/assets`：`认知资产目录 · Cognara`

纯逻辑覆盖：

- 应用详情、应用配置、聊天；
- 模型配置、未知设置分区；
- 未知路由保留平台标题。

## 限制

- 标题当前使用路由级名称，未动态拼接具体应用或服务名称；后续如需可追加页面加载后的
  二级标题更新。
- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境。

## 结论

多标签页和 SPA 路由现在具有稳定、可区分的页面标题，并与主内容焦点更新协同工作。
R18 整体逐页像素和人工签收继续保持开发中。
