# R12真实F/G多工具证据投影（2026-11-29）

## 问题

生产F/G Agent Runtime允许一个轮次内多次调用受控工具，但最终消息只投影最后一个
`execution_id`。例如同一服务分别计算SO1001、SO1002后，页面只能追溯最后一次结果，
不满足Issue #284“每条结论可追到多份凭据”的要求。

## 实现

### Runtime

- `serviceTool`按调用顺序累计全部非空 `step_executions[].execution_id`并去重；
- `executionID`保留兼容的单值语义，`ExecutionIDs`保存完整受控执行列表；
- 模型工具调用前检查点同步保存完整列表，进程重启后不丢失前序执行号。

### F/G消息与证据

- 消息新增可选 `execution_ids`；
- 旧消息、旧续跑检查点和无列表响应继续使用单 `execution_id`回退；
- 证据接口接受消息主执行号或任一关联执行号，并向上游请求同一个被选中的执行；
- 未关联执行仍返回404，撤权仍由资源授权拒绝；
- 历史消息脱敏时同时删除 `execution_id`、`execution_ids`、结果和资源列表。

### 前端

- 单凭据消息保持“查看依据与来源”；
- 多凭据消息显示“查看全部依据（N）”；
- Drawer增加可键盘操作、带 `aria-pressed` 的凭据切换；
- 切换请求继续使用`RequestGeneration`，关闭/离开/新选择会取消旧请求；
- 兼容单执行号旧消息，并过滤空值、重复值和末端回退值。

## 验证

### Go

使用官方Go 1.27.4便携包（Windows/Linux包均校验SHA-256），WSL现有GCC、`CGO_ENABLED=1`
执行，不修改系统Go安装。

```text
runtime full + save/replay multi tool: passed
runtime -race: passed
applications -race: passed
metric evidence via second execution id: passed
```

多工具测试一次模型轮次发起两次受控服务调用，每次返回2个子执行，最终结果保留4个唯一
执行号；续跑检查点断言完整列表持久化。

### 前端

```text
Cognara tests: 155/155
UI state anchors: 121
entry import closure: 62 files
multi-evidence helper: 3/3
R18 manifest: 41 spots
```

## 本地基线说明

本机完整API包仍有既有
`TestFGChatProjectsEmptyAndPartialServiceResults`测试夹具问题：其伪D/E只返回EMPTY/
PARTIAL响应，却断言产生usage callback。此失败与多执行号变更无关，未通过修改生产逻辑
迁就测试。本轮以精确的多凭据、续跑和证据接口测试作为功能证据，完整API套件仍需在CI
或修正该夹具后复跑。

## 边界

- 使用本机协议夹具模型，不是有效商业模型；
- 未执行真实A/B/C、MySQL、多实例SLO、证据留存和生产撤权；
- UI未完成最终Figma人工签收；
- Issue #284、R12、R18、R20–R22均保持开放。
