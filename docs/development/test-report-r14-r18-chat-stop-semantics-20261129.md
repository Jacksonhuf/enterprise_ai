# R14/R18 聊天停止接收语义专项（2026-11-29）

## 问题

用户主动点击“停止接收”后，聊天页把中断写入通用红色错误状态。视觉上容易被理解为请求失败，
并且缺少“本轮已停止接收、远端状态仍未知”的结构化提示。

## 实现

修改：

- `frontend/src/cognara/views/Chat.vue`
- `frontend/src/cognara/chatStop.ts`
- `frontend/src/cognara/chatStop.test.ts`
- `frontend/scripts-check-ui-states.mjs`

改动：

- 停止操作增加 `stopping` 防重复状态，按钮在操作期间显示“正在停止”；
- 新增独立警告卡，不再复用发送失败错误；
- 明确“远端执行状态未知，可能仍在运行”；
- 提示用户在重复提问前刷新记录并核对结果；
- 新提问开始时清除上一次停止提示；
- polite live region 播报停止接收不等于远端取消；
- 错误、历史加载失败和停止接收三种状态保持独立。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 通过，146 tests，0 failed |
| 前端入口闭包 | 通过，59 files |
| UI 状态契约 | 通过，9 views + App shell，101 anchors |
| 新增停止文案单测 | 通过 |
| Cognara TypeScript | 通过 |
| `vite build` | 通过，3455 modules |
| bundle | 通过；startup/largest 261670 bytes，total JS 797596 bytes |
| `git diff --check` | 通过 |

## 边界

- 本页面仍只停止浏览器接收，不声称已经强制终止远端执行；
- 不调用新的后端取消接口，也不把 ACK 当作业务终止证明；
- 本地验证服务的回答完成过快，本轮未制造真实进行中流来截图停止卡；
- 真实模型流、网络断连、远端取消与生产多实例仍由 R14 后续验收。

## 结论

停止接收已从“失败错误”调整为明确的本地停止警告，并保留远端状态未知边界。
R14/R18 保持开发中。
