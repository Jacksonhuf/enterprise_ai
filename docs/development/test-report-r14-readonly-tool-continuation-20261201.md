# R14 读只读工具后的续答检查点报告（2026-12-01）

## 结论

修复了模型先调用资产发现/上下文读取、再执行业务服务时，续答检查点因
`all tool calls` 与 `persisted execution receipts` 数量不一致而丢失的问题。

现在：

- 工具预算仍按所有实际工具调用计数；
- `ModelContinuation.CallCount` 只统计已持久化执行凭据；
- 读只读工具不会要求伪造工具执行回执；
- 模型规范化后的 tool_call_id 直接作为执行幂等键，持久化回执与 transcript
  不再使用两套无法关联的ID；
- 新业务工具 STARTED 时保留上一完整模型边界，不再直接清空；
- 若进程在第二个工具结果回写模型前退出，恢复时通过原幂等键查询结果，
  安全重建 assistant tool-call + tool-result transcript；
- 重建阶段不派发任何业务，只允许后续无工具最终说明；
- 续答 transcript 中执行型调用数量必须等于回执数量；
- 每条回执ID必须与transcript执行调用顺序一致，状态为 `RESPONSE_RECEIVED`，
  请求摘要非空且资源已在 continuation
  Resources 中绑定；
- 服务执行必须绑定 `service.invoke`，直接资产执行必须同时绑定
  `execution.invoke` 与 `asset.context.read`。

不匹配、UNCERTAIN、资源未绑定或 transcript 不完整时，检查点失败关闭，不进入模型
续答。

## 验证

在云端服务器的 isolated detached worktree 中执行：

```text
go test -tags=nomsgpack -count=1 \
  ./internal/platform/adapters/runtime -run TestContinuation

ok github.com/Tencent/WeKnora/internal/platform/adapters/runtime

go test -tags=nomsgpack -count=1 \
  ./internal/platform/api -run TestModelContinuation -timeout=5m

ok github.com/Tencent/WeKnora/internal/platform/api
```

新增测试覆盖：

- discovery + execution 的 transcript 只产生一个执行凭据；
- 模型 tool_call_id 写入 STARTED/RESPONSE_RECEIVED 两阶段回执；
- 第一轮执行完成、第二轮执行已请求并返回后中断，恢复可沿第二轮原键
  查询并完成一次消息，不重复调用业务；
- 缓存工具调用不重复增加执行凭据；
- 执行凭据缺失、ID/顺序漂移、UNCERTAIN、资源未绑定及调用数漂移均拒绝。

测试环境是隔离临时 worktree、JSON/SQLite 测试路径和 loopback 模型夹具；
不是生产 MySQL、多机或真实商业模型验收。

## 仍开放

任意中间阶段继续请求新工具、特殊模型协议、真实模型硬退出、生产 MySQL/多实例、
跨机时钟、TLS 与联合 UAT 仍未完成。R14继续保持开发中。
