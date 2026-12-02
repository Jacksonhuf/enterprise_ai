# R14 AgentRound Recovery Protocol v1

日期：2026-12-02

## 目标

允许 F/G 在模型已请求一个或多个受控工具、工具结果已经持久化后发生进程中断，
重启后从最后完整模型边界继续受控 ReAct 循环。恢复后的模型仍可使用发布配置中的
受控工具，但不得重放未知业务调用，也不得绕过 D1/G1/D3。

## 权威状态

不新增第二套 Agent Runtime 状态。恢复依据：

- `PendingToolTurn.Continuation`：最后一次完整模型请求 transcript；
- `PendingToolTurn.Calls`：按顺序保存的执行工具回执；
- `ModelContinuation.ExecutionIDs/Resources`：已确认子执行和资源；
- D/E `execution-requests/lookup`：中断后仍缺失结果的权威查询；
- F/G Store：CAS、所有者、Turn、发布、租约和最终消息提交。

## 安全不变量

1. 只有 `RESPONSE_RECEIVED` 回执可进入恢复。
2. `STARTED`、`UNCERTAIN`、lookup UNKNOWN 或结果非 SUCCESS 均 fail-closed。
3. 模型 tool_call_id、工具名、幂等键、请求摘要、资源和顺序必须与回执一致。
4. 恢复前重新校验应用使用、服务和资产授权。
5. 恢复沿用原 Turn、assistant message、release 和回复租约。
6. 总模型轮次和工具调用数按已保存 transcript 累计，恢复不能重置预算。
7. 恢复不重新发送已完成工具请求；缺失结果只通过原幂等键查询。
8. 最终消息、审计和 outbox 仍走原 `completeServiceTurn` CAS 提交。

## 恢复流程

1. 校验租约和 PendingToolTurn 所有者。
2. 校验 Continuation 与现有回执。
3. 对缺失回执逐条执行 lookup。
4. 将权威结果追加为 assistant tool-call + tool-result 消息。
5. 重建并持久化 Continuation。
6. 计算剩余模型轮次和工具预算。
7. 使用同一发布配置重新进入受控 Agent 循环。
8. 新模型检查点在每次模型调用前持久化。
9. 最终结果经现有授权复核、消息事务和 outbox 提交一次。

## 失败语义

- lookup 不可达或 NON_COMPLETED：保留 PendingToolTurn，返回 409；
- 工具结果非 SUCCESS：保留状态，禁止自动换键或换执行；
- transcript、回执、资源或授权漂移：409/403，不调用模型；
- 模型恢复阶段再次中断：新检查点继续按本协议处理；
- 发布或应用撤销：拒绝恢复，要求人工核对。

## 预算

- 模型轮次上限：5；
- 工具调用上限：8；
- 回复恢复尝试上限：3；
- 恢复租约：90 秒。

transcript 中已出现的模型轮次和工具调用计入恢复后的累计预算。

## 验收

- 两轮业务工具之间 SIGKILL/模拟中断后可恢复；
- 第二轮结果已到达、模型检查点未建立时可恢复；
- 恢复后模型请求第三个工具，工具仍受 D1/G1/D3 控制；
- 恢复期间撤权、发布变化、UNCERTAIN、lookup 失败均 fail-closed；
- 业务、usage、audit 和最终消息均不重复；
- JSON、SQLite 和共享存储测试复用同一状态语义；
- 真实生产 MySQL/多实例、真实模型和联合 UAT 单独登记，不由本协议自动关闭。
