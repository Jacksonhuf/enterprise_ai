# R18 导航搜索空态与键盘恢复专项（2026-11-29）

## 问题

共享侧栏“搜索导航”在没有匹配项时只显示提示，没有恢复完整导航的显式操作。
用户只能手动重新编辑搜索框，键盘路径也没有就近的清除与焦点恢复行为。

## 实现

修改：

- `frontend/src/cognara/App.vue`
- `frontend/src/cognara/theme.css`
- `frontend/scripts-check-ui-states.mjs`
- `frontend/scripts-check-keyboard-contract.mjs`
- `frontend/scripts-smoke.mjs`

改动：

- 无匹配结果时显示带 `role="status"` 的空态和“清除导航搜索”按钮；
- 清除后恢复当前角色可见的完整导航分组；
- 清除后通过 polite live region 播报“导航搜索已清除”；
- 清除后焦点回到导航搜索输入框，可立即输入下一项；
- Escape 在原生搜索容器上清除搜索，避免依赖 TDesign 组件对 `.esc`
  修饰事件的转发；
- 保留 `/` 快捷键聚焦搜索框及 Enter/可清空输入体验；
- 搜索输入容器与主导航分别增加可访问名称和 `primary-navigation` 关联。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 通过，145 tests，0 failed |
| 前端入口闭包 | 通过，58 files |
| UI 状态契约 | 通过，9 views + App shell，77 anchors |
| 键盘契约 | 通过，17 Vue files |
| Cognara TypeScript | 通过 |
| `vite build` | 通过，3454 modules |
| bundle | 通过；startup/largest 261038 bytes，total JS 793594 bytes |
| 目标文件 `git diff --check` | 通过 |

真实 Chromium，Windows Chrome，本机 Go 验证服务：

| 路径 | 结果 |
|---|---|
| 输入无匹配导航 | 显示“没有匹配的导航功能”和“清除导航搜索”，主导航链接数为 0 |
| 点击“清除导航搜索” | 输入值为空、主导航恢复、输入框获得焦点、live region 为“导航搜索已清除” |
| 在输入框按 Escape | 输入值为空、主导航恢复、输入框获得焦点、live region 为“导航搜索已清除” |
| `/` 快捷键 | 从主内容区可聚焦导航搜索框 |

干净浏览器会话中两条恢复路径均无控制台 error。

截图：

- [空态](D:/congnara/enterprise_ai/docs/development/artifacts/r18-navigation-search-empty-1280.png)
- [恢复后](D:/congnara/enterprise_ai/docs/development/artifacts/r18-navigation-search-recovered-1280.png)

## 边界

- 不改变导航权限规则，清除后只恢复当前角色本来可见的导航；
- 不新增后端接口，也不把搜索视为授权判断；
- 本轮是 R18 共享壳层专项闭环，不替代全页面视觉、窄屏和读屏人工签收。

## 结论

导航搜索已具备按钮与 Escape 两条可恢复路径，焦点和播报行为完成专项验证。
R18 保持开发中。
