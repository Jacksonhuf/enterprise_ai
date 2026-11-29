# R18 聊天会话加载失败与重试专项（2026-11-29）

## 问题

聊天页进入会话时复用通用 `error` 状态。会话归属或应用绑定校验失败后，错误会显示，
但还可能露出空历史、欢迎区和输入框，且没有就地重试入口。用户只能刷新整页或返回应用。

## 实现

修改：

- `frontend/src/cognara/views/Chat.vue`
- `frontend/scripts-check-ui-states.mjs`
- `frontend/scripts-smoke.mjs`

改动：

- 抽取可重复调用的 `loadSession`；
- 新增独立的 `loadError`，与发送失败、历史加载失败分离；
- 会话加载失败时显示“重试进入会话”；
- 加载失败时隐藏页头业务状态、历史操作、消息区和输入框，避免在未就绪会话上操作；
- 重试继续校验会话、应用绑定和历史读取；
- 发送错误与非预期请求错误仍保留原错误路径。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 通过，145 tests，0 failed |
| 前端入口闭包 | 通过，58 files |
| UI 状态契约 | 通过，9 views + App shell，96 anchors |
| Cognara TypeScript | 通过 |
| `vite build` | 通过，3454 modules |
| bundle | 通过；startup/largest 261670 bytes，total JS 796986 bytes |
| `scripts-smoke.mjs` 语法及新增回归 | 通过 |
| 目标文件 `git diff --check` | 通过 |

真实 Chromium，Windows Chrome，普通业务用户身份，本机 Go 验证服务：

| 场景 | 结果 |
|---|---|
| 正常应用会话 | 进入有效会话并显示“继续提问”输入框 |
| 故意使用错误应用 ID | 显示“会话与应用不匹配”和“重试进入会话” |
| 失败态交互 | 历史操作、消息区、输入框均为隐藏状态 |
| 返回正确会话 | 重新显示“继续提问”输入框 |
| 浏览器控制台 | error 为空 |

截图：

- [会话加载失败与重试](D:/congnara/enterprise_ai/docs/development/artifacts/r18-chat-session-load-retry-1280.png)

## 边界

- 重试不会绕过应用 ID、会话归属或历史权限校验；
- 加载失败时不自动发送问题，也不自动创建替代会话；
- 远端执行与停止接收语义不变；
- R18/R03 全页面视觉和最终人工签收仍未完成。

## 结论

聊天页已具备明确的会话加载失败状态和无副作用重试入口。R18/R03 保持开发中。
