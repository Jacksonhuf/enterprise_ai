# R14 AgentRound 完整恢复报告（2026-12-02）

## 结论

按 [AgentRound Recovery Protocol v1](r14-agent-round-recovery-protocol.md) 完成工具保持恢复：

1. 从完整 transcript 和持久化执行回执恢复；
2. 缺失工具结果只通过原幂等键 lookup；
3. 恢复控制点持久化后重新进入受控 ReAct 循环；
4. 模型可继续请求新工具；
5. 新工具仍经过 D1、G1、D3 和生产执行门面；
6. 已保存模型轮次和工具调用计入累计预算；
7. 最终消息、审计和 outbox 仍由原 CAS 提交。

## 关键实现

- 上游增加 `AgentEngine.Continue`，直接使用已持久化 messages，不重复追加用户 query；
- Adapter 增加 `Engine.ContinueRun`，恢复：
  - 已确认执行 ID 与 resources；
  - tool/receipt 计数；
  - transcript 中的模型轮次和工具调用预算；
- 恢复后模型调用使用 `application_turn` 委托用途，lookup 使用 `execution_recovery`；
- 新工具 STARTED 时保留恢复租约和上一完整模型边界；
- 恢复结束前重新执行应用、资源和 Turn/租约检查；
- 恢复状态被撤权或改写时返回 403/409，而不是继续提交旧答案。

## 验证

云端 isolated detached worktree 中执行：

```text
go test -tags=nomsgpack ./internal/platform/adapters/runtime \
  -run 'TestContinuation|TestServiceJournal'

ok

go test -tags=nomsgpack ./internal/platform/api \
  -run 'TestModelContinuation|TestContinuationRecoversExecutionRequestedBeforeInterruption'

ok
```

新增/更新覆盖：

- 恢复后模型请求第三个业务工具；
- Mock/真实 D/E × JSON/SQLite 四组组合；
- 新工具再次写 STARTED/RESPONSE_RECEIVED 回执；
- 恢复后最终消息恰好提交一次；
- 恢复期间撤权返回 403；
- 恢复检查点被改写返回 409；
- 未确认工具结果继续 fail-closed；
- 模型轮次不超过累计 5 次、工具不超过累计 8 次。

## 边界

本报告使用 F/G 真实 Go Runtime、真实 D/E 代码路径和 loopback 模型夹具。
不是生产商业模型、生产 G1、多机、TLS 或联合 UAT 验收。R14 整项仍保持开发中。
