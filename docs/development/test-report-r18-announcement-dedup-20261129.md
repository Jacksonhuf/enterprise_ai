# R18 错误与成功播报去重专项（2026-11-29）

## 审计结论

手动 assertive 播报集中在登录、聊天和应用进入。上述页面的错误 TAlert 仍保留视觉
展示和普通浏览阅读，但设置 `aria-live="off"`，由全局 assertive live region 作为唯一
动态播报源。

其他页面没有接入手动错误播报，继续由 TAlert 自身承担错误语义，不额外增加隐藏播报。

## 调整

- 登录错误 Alert：`aria-live="off"`。
- 聊天主错误、历史错误、证据错误 Alert：`aria-live="off"`。
- 应用列表组合错误 Alert：`aria-live="off"`。
- 应用列表错误改为统一 watch 后 assertive 播报，移除进入流程中的重复播报调用。
- 成功提示继续遵守单通道：
  - 聊天完成使用 polite；
  - 设置/编辑/治理业务成功继续使用 MessagePlugin；
  - 未同时叠加相同 live-region 消息。

## 门禁

新增 `frontend/scripts-check-announcement-policy.mjs` 并接入 `test:cognara`：

- 手动播报页面的同一错误 Alert 必须 `aria-live="off"`；
- 这些页面不得同时使用 `MessagePlugin.error` 造成第三路重复错误提示。

## 验证

| 检查 | 结果 |
|---|---|
| 播报去重策略 | 通过 |
| 动作反馈契约 | 通过，21 锚点 |
| UI 状态契约 | 通过，9 页面 / 43 锚点 |
| 可访问性契约 | 通过，18 文件 |
| 键盘契约 | 通过，17 Vue 文件 |
| 前端入口闭包 | 通过，53 文件 |
| R18 manifest 身份门禁 | 通过，41 抽页 |

## 未验证

- 当前无真实屏幕阅读器，不能验证 Alert 与 live region 在 DOM 中的最终角色组合。
- TDesign 未来版本若改变 Alert ARIA 默认值，需要重新评估 `aria-live=off`。
- 重复点击、失败重试和 SSE 错误的真实播报节奏仍需浏览器/读屏验收。

## 结论

已知的 Alert + assertive 双播报路径已收敛，并加入静态契约；R18 完整读屏验收仍开放。
