# R18 前端离线图标与入口闭包专项（2026-11-29）

## 问题

活动前端入口 `frontend/src/main.ts` 引用了不存在的
`frontend/src/utils/tdesign-icon-offline.ts`；`Applications.vue` 引用的
`ResourceCardAvatar.vue` 及其 `ResourceIcon.vue`、7 个导航 SVG 也因上游源码
按需导入规则未进入仓库。

`.gitignore` 同时忽略了这些恢复文件，若不修正，即使本地测试通过，提交后仍会再次
缺失。TDesign 图标默认会在运行时请求 `tdesign.gtimg.com`，离线或隔离网络下会使
应用图标无法渲染。

## 同源恢复

来源：Tencent/WeKnora `main@c3786353b79b0541ebd5c37b40b6fbd905053ef6`。

- 离线保护文件来源提交：`9f6148784a1f88c37b16ed14239041e3ba78da96`
- 本地 SVG sprite 来源提交：`3231ae30a4cf24dd284ae4cc6e3875c692ef23f1`
- sprite Git blob：`e1589361dd8478c14c38e5aae6c914ce54eb453f`
- sprite 大小：976443 bytes；与 TDesign `0.4.1` CDN 内容逐字节一致
- `ResourceCardAvatar.vue` 来源提交：`0d7516ea0a07ef92e245704b87457969c4322cfb`
- `ResourceIcon.vue` 来源提交：`18e22de6b23927bcec3276e08917f901a52aba2a`

恢复内容包括离线保护、本地 sprite、资源卡片头像、资源图标和 7 个导航 SVG。

## 实现

- `index.html` 在 SPA 前预加载 `/tdesign-icons/0.4.1/fonts/index.js`。
- `main.ts` 挂载前安装 TDesign CDN 去重占位保护。
- 占位 `<script>` 使用 `type="text/no-load"`，占位 `<link>` 使用
  `rel="preload-blocked"`，不会发起真实资源请求。
- 新增无依赖入口闭包检查 `scripts-check-local-imports.mjs`，从 `src/main.ts`
  递归跟随静态、副作用和动态 import，任何缺失本地文件都会失败。
- `test:cognara` 先执行入口闭包检查，再运行既有前端测试。
- `.gitignore` 只显式放行本轮产品或固定上游必需文件，不整体打开上游源码目录。

## 验证

| 检查 | 结果 |
|---|---|
| `node frontend/scripts-check-local-imports.mjs` | 通过，50 个入口可达文件，0 缺失 import |
| `node --experimental-strip-types --test frontend/scripts-tdesign-icon-offline.test.mjs` | 3/3 通过 |
| `node --check frontend/public/tdesign-icons/0.4.1/fonts/index.js` | 通过 |
| sprite Git blob 与官方 | 完全一致 |

离线保护测试覆盖：

1. 0.4.0–0.4.4 的脚本与样式 URL 均建立不可加载占位节点。
2. 重复安装不会产生重复节点。
3. body 尚未创建时延迟到 `DOMContentLoaded`。
4. 非浏览器环境调用安全返回。

## 未验证

- 当前没有 `frontend/node_modules`，不能执行真实 Vite build、Vue 类型检查或 Chromium。
- 当前没有 Go 工具链和 `cognara-dev` 二进制，不能完成图片渲染的浏览器端到端验证。
- 本批解决构建入口缺失与离线资源接线，不关闭 R18 的 Figma 像素、键盘和全状态验收。

## 结论

活动前端入口的已知本地 import 缺口已清除，离线图标能力按上游同源实现恢复并有
可重复门禁。R18 继续保持开发中，下一步应安装/使用 CI 依赖执行真实构建与浏览器回归。
