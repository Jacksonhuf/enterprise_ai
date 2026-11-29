# R18 AccessibleDialog 应用层包装专项（2026-11-29）

## 背景

TDesign 1.19.2 Dialog 打开时只 blur 当前焦点，DialogCard 没有 dialog ARIA，也没有
初始焦点、Tab 循环或关闭后焦点恢复。应用层直接传 attrs 会落到 Teleport 外层，不能
给真正对话框内容补语义。

## 实现

- 新增 `AccessibleDialog.vue`，封装原 TDesign Dialog。
- 固定 `attach` 到包装器内部唯一 ID 容器，避免 Teleport 离开包装器。
- 对 `.t-dialog` 补：
  - `role="dialog"`；
  - `aria-modal="true"`；
  - 标题元素唯一 ID；
  - `aria-labelledby`；无标题时使用 label fallback。
- 打开后聚焦首个可操作控件，没有可操作控件时聚焦 Dialog。
- Tab/Shift+Tab 在 Dialog 内循环。
- 关闭后恢复打开前焦点。
- App 重命名、恢复草稿、撤销授权、异常状态四处 Dialog 已替换。
- 浏览器 smoke 在真实撤销授权流程要求 `role=dialog` 且名称为“撤销授权”。

## 验证

| 检查 | 结果 |
|---|---|
| Tab 前后循环纯逻辑 | 通过 |
| AccessibleDialog 与 3 个使用页面脚本语法 | 通过 |
| A11Y 契约（含 Dialog 语义） | 通过，20 文件 |
| 键盘契约（含焦点循环/恢复） | 通过，19 Vue 文件 |
| UI 状态契约 | 通过，9 页面 / 43 锚点 |
| 动作反馈契约 | 通过，21 锚点 |
| 前端入口闭包 | 通过，57 文件 |
| R18 manifest 身份门禁 | 通过，41 抽页 |

## 未验证

- 当前无 `node_modules`、Go 和运行二进制，Chromium Dialog 焦点回归未执行。
- TDesign Teleport、transition 和动态 body 在真实 DOM 中的时序仍需浏览器验证。
- 当前只转发默认 slot；若后续使用 TDesign Dialog 的命名 slot，需要扩展包装器。

后续 `test-report-r18-accessible-dialog-lifecycle-20261129.md` 已完成真实 Chromium
关闭控件、Enter/Space、`closed` 过渡时序和焦点恢复验证，并修正了本文记录时尚未发现
的 TDesign 关闭 span 语义问题。

## 结论

应用 Dialog 的角色、标题、初始焦点、焦点循环和恢复路径已补齐；R18 仍待真实浏览器
验收。
