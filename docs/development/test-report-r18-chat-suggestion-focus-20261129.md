# R18 聊天建议问题焦点专项（2026-11-29）

## 问题

点击欢迎区建议问题只会把文本写入输入框，键盘焦点仍停留在建议按钮。用户随后按 Enter
不会发送问题，必须再次点击输入区，连续键盘体验中断。

## 实现

- 新增 `chooseSuggestion`：写入问题后等待 DOM 更新，并聚焦真实 `textarea`。
- 输入区增加明确可访问名称“继续提问”，不再只依赖上下文或 placeholder。
- 保留原建议问题数据、点击视觉和 Enter/Shift+Enter 发送逻辑。
- UI 状态门禁增加建议选择和输入框可访问名称锚点。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 通过，140 tests / 0 failed |
| UI 状态 | 通过，9 views + App shell / 57 anchors |
| Cognara `vue-tsc` | 通过 |
| Vite 生产构建 | 通过，3466 modules |
| Bundle | startup/largest JS 260328 bytes；total JS 800669 bytes |

真实 Chromium + 本地 Go 服务：

- 点击建议问题后，活动焦点直接进入“继续提问” textarea。
- 输入框值和建议问题完全一致。
- 不移动鼠标、不再次点击，直接按 Enter 即可发送。
- 真实回答完成，仍返回芯片原始缺口 276.6 与四行结果表。
- 浏览器 error 日志为空。

## 边界

本轮只缩短建议问题到发送的键盘路径，不改变流式回答、停止接收、历史刷新或证据协议。
