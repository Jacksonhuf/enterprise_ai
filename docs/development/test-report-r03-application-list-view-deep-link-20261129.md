# R03/R18 应用列表视图 Deep Link 专项报告

日期：2026-11-29（Asia/Shanghai）

## 问题

应用页“全部应用 / 最近使用”此前只保存在组件内：

- 切换最近使用后 URL 不变化。
- 刷新或分享会回到全部应用。
- 无法直接打开 `/apps?view=recent`。

## 实现

- 新增 `applicationListView`，仅接受 `all` / `recent`，非法或数组值回退全部。
- 应用列表视图改为 URL 驱动：
  - 最近使用写入 `/apps?view=recent`；
  - 全部应用移除 `view`；
  - 保留其他 query。
- `routeViewKey` 对 `/apps` 忽略 `view`，因此视图切换不重建整页。
- route query watcher 同步本地视图；`/build/apps` 管理页始终使用全部应用，不接受
  `view` 切面。
- Browser smoke 增加 URL、页面实例、焦点和刷新后选中状态检查。

## 验证

通过：

- 131 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3462 modules transformed。
- Bundle：startup/largest JS 258462 bytes，total JS 795885 bytes。
- 62 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 50 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证：

- 进入应用后返回应用页，再点击“最近使用”：
  - URL 为 `/apps?view=recent`；
  - Tab ARIA 实例 ID 保持一致，无整页 remount；
  - 焦点保持在“最近使用”Tab；
  - 可访问面板名称为“最近使用”。
- 直接打开 `/apps?view=recent` 时，最近使用正确选中并恢复本机快捷入口。

## 限制

- 最近使用仍是本机快捷入口，不缓存授权；每次进入应用都重新创建会话并由后端判权。
- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境。

## 结论

应用列表视图已支持刷新保持、分享直达和无整页重建的同页切换；R03/R18 本轮专项闭环。
