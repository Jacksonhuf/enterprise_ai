# R03/R18 应用详情 Tab Deep Link 专项报告

日期：2026-11-29（Asia/Shanghai）

## 问题

应用详情“概览 / 发布历史”此前只保存在组件内状态中：

- 切换后 URL 不变化，刷新或分享链接会回到概览。
- 无法通过 `?tab=releases` 直接打开发布历史。

## 实现

- 新增 `applicationDetailTab`，只接受 `overview` / `releases`，非法或数组值回退概览。
- 应用详情 Tab 改为 URL 驱动：
  - 切换 Tab 时更新 `?tab=`，同时保留其他 query。
  - route query 变化会同步回本地 Tab。
- 复用 `routeViewKey`：`tab` 不参与页面的 remount key，因此切换保持同一页面实例和焦点。
- Browser smoke 增加：
  - 切换发布历史后 URL、页面实例与焦点检查；
  - 刷新后发布历史仍保持选中。

## 验证

通过：

- 129 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3461 modules transformed。
- Bundle：startup/largest JS 258341 bytes，total JS 794967 bytes。
- 61 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 50 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证：

- 从概览点击“发布历史”后 URL 为 `?tab=releases`。
- Tab ARIA 实例 ID 未变化，页面没有整页 remount。
- 焦点保持在“发布历史”Tab。
- Tab 面板可访问名称为“发布历史”。
- 新建页面直接打开 `?tab=releases` 时，发布历史仍正确选中并加载。

## 限制

- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境；本轮通过真实运行页面
  验证 URL、焦点、ARIA 和 Deep Link。
- 历史记录仍会在详情页初次加载时读取；是否延迟到发布历史 Tab 再请求属于后续性能优化，
  不影响当前一致性。

## 结论

应用详情 Tab 已支持稳定 URL、刷新保持、分享直达和无整页重建的同页切换；
R03/R18 本轮专项闭环，整体像素与人工签收继续保持开发中。
