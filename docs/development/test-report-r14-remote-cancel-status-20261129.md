# R14 停止接收与远端取消状态专项（2026-11-29）

## 目标

停止用户界面接收后，必须主动通知后端处理当前 Turn，并区分：

- 本地停止接收；
- 远端已受理取消；
- 远端执行已结束；
- 当前执行不支持远端取消；
- 远端不可达或状态未知。

“接收成功”不能冒充“远端已经取消”。

## 实现

### F/G stop 接口

`POST /api/v1/sessions/{id}/stop` 的 `message_id` 改为可选：

- 有已完成 assistant 消息时，保持原执行取消路径；
- 执行中且存在 PendingServiceTurn 时，使用 Turn、Release 和待处理消息；
- 无稳定 execution_id 时返回 `remote_cancel_status=NOT_SUPPORTED`；
- 返回 `turn_id` 和按条件设置的 `recovery_required`；
- 远端正式 CancelResponse 仅接受
  `ACCEPTED/CANCELED/ALREADY_TERMINAL/NOT_SUPPORTED`，旧或畸形状态映射为 `UNKNOWN`。

### 前端停止操作

点击“停止接收”时：

1. 先发起独立的 stop API 请求；
2. 再中止本地 SSE 接收；
3. 使用后端返回的取消状态生成提示；
4. 迟到的 AbortError 不得覆盖已经到达的服务端权威状态；
5. ACCEPTED 仍提示“受理不等于已经停止”；
6. NOT_SUPPORTED、UNREACHABLE 和 recovery_required 明确说明远端状态未知。

## 验证

| 检查 | 结果 |
|---|---|
| Go remote CancelResponse 投影纯函数测试 | 通过 |
| F/G 无 message_id、执行中 stop 测试 | 已新增：NOT_SUPPORTED + recovery_required |
| F/G 远端取消响应矩阵 | 已新增：ACCEPTED/CANCELED/ALREADY_TERMINAL/NOT_SUPPORTED/UNKNOWN/UNREACHABLE，待 Linux CI 执行 |
| 前端远端取消状态文案测试 | 通过 |
| `npm run test:cognara` | 152 tests，0 failed |
| Cognara TypeScript | 通过 |
| Vite production build | 通过，3457 modules |
| Chromium 慢执行 + 停止接收 | 通过：stop API 200，页面显示 NOT_SUPPORTED，不生成 assistant 消息 |
| `git diff --check` | 通过 |

截图：

[停止接收 · 远端不支持取消](artifacts/r14-stop-not-supported-1280.png)

## 状态

R14 的停止接收/远端状态区分和前端竞态已补齐。R14 整项仍保持开发中：
Go Turn 硬退出恢复、真实提供方强制中止、生产多实例原子恢复和联合 UAT 仍待。
