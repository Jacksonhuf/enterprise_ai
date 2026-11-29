# R14 异步任务取消意图测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮修复异步任务取消接口在协作式中止关闭时的状态语义：接口返回
`CANCEL_RECEIVED`，但此前没有保存取消意图。修改限
`ontoexec/app/fg_async_tasks.py`、`ontoexec/app/fg_cancel_intent.py`、异步任务
契约说明、专项测试及开发台账。

依据：

- R14要求停止接收、记录取消意图与确认远端中止三者不得混同。
- 已返回“取消意图已记录”必须可从同一任务及恢复查询中验证。
- 恢复查询不得泄露其他执行，也不得把取消意图当作授权或中止证明。

## 2. 修复问题

异步任务处于RUNNING时，原实现只在`DE_FG_ASYNC_ABORT=1`分支保存取消意图和信号；
关闭协作中止时仍返回`CANCEL_RECEIVED`及“已记录取消意图”文本，但没有写入意图文件。
因此恢复查询无法区分“收到取消请求”与“只是重复普通状态响应”。

同时，按`async_task_id`恢复时没有把任务已有的服务执行ID带入内部取消意图匹配，
即使意图已存在，IN_PROGRESS查询也不会显示`cancel_intent_recorded`。

## 3. 实现

- RUNNING任务收到取消时始终先持久化取消意图，再决定是否发送协作中止信号。
- 协作中止关闭时返回CANCEL_RECEIVED，仅表示意图已记录，不声称执行已中止。
- 协作中止开启且信号保存成功时继续返回CANCEL_ACCEPTED。
- 按async_task_id恢复时返回该任务已有的不透明service_execution_id，用于内部意图
  绑定；该ID本已由任务轮询返回。
- IN_PROGRESS/其他非终态查询可增加cancel_intent_recorded=true及固定说明，但不修改
  执行状态或结果。
- 意图存储失败返回INTERNAL_ERROR，detail.cancel_intent_recorded=false。
- 中止信号存储失败返回INTERNAL_ERROR，detail.cancel_intent_recorded=true、
  downstream_abort_signaled=false；不把已记录意图伪报为已中止。
- 错误只返回固定安全信息，不包含原始异常文本。

## 4. 验证

新增3个unittest，先复现意图未保存、恢复查询未标注及存储故障直接抛原始异常，
修复后执行：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_async_cancel_intent tests.test_fg_async_abort tests.test_fg_cancel_intent_lookup tests.test_fg_cancel_intent_unknown tests.test_fg_async_admission_failure tests.test_fg_async_tasks tests.test_fg_async_execution_contract
```

结果：13项通过。覆盖重复CANCEL_RECEIVED幂等、意图持久化、IN_PROGRESS恢复标注、
无协作信号、意图存储失败和已记录意图后的中止信号失败。

当前完整非pytest回归：

```text
62个测试文件
203/203通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 5. 边界与后续

- 取消意图记录不等于远端已经终止，也不等于执行结果一定失败或可以安全重放。
- 本批只验证单进程JSON队列和进程内协作中止；生产多实例原子取消、MySQL取消状态、
  硬退出后的远端核对仍未验收。
- 本机无pytest，包含pytest风格的完整异步取消/重启矩阵未在本轮执行。
- R14整体继续保持开发中。
