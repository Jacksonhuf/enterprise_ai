# R14 异步任务启动失败测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮修复异步任务已经持久化为PENDING后，worker租约获取或线程启动失败所留下的
永久挂起记录。修改限`ontoexec/app/fg_async_tasks.py`、异步任务契约说明、专项测试
及开发台账。

依据：

- R14对中断、恢复和禁止盲目重放的要求。
- PENDING应表示等待worker认领，不能表示启动链路已经失效。
- FAILED不证明外部业务失败；原键和恢复核对凭据必须保留。

## 2. 修复问题

任务记录先写入PENDING，随后获取worker租约、服务运行租约并启动线程。任一步骤
抛错时，原实现只关闭已取得租约并向上抛出未包装异常，任务仍为PENDING。调用方以同键
重放只会得到该挂起任务，当前进程内没有worker会再次认领，形成永久假运行状态。

## 3. 实现

- 将租约获取和worker启动纳入同一失败处理边界。
- 关闭已取得的worker/服务租约副本。
- 使用现有原子JSON替换将该任务写为FAILED，result=null。
- 固定错误为INTERNAL_ERROR、retryable=false，不回显原始异常文本。
- detail固定admission_failed=true、recovery_required=true、
  safe_to_resubmit_same_key=false。
- 同键同载荷重放返回现有FAILED记录，不启动替代业务或自动重试。

## 4. 验证

先新增2个unittest复现原缺陷，两项均因原始RuntimeError逃逸而失败；修复后执行：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_async_admission_failure tests.test_fg_async_execution_contract tests.test_fg_async_tasks tests.test_fg_async_tasks_idempotent
```

结果：7项通过。覆盖服务租约获取失败、worker线程启动失败、失败状态持久化、
敏感异常文本不回显及同键重放返回FAILED。

当前完整非pytest回归：

```text
61个测试文件
200/200通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 5. 边界与后续

- 本批验证本地单进程JSON队列，不证明生产多实例原子受理、进程硬退出补偿或MySQL队列。
- 启动失败路径保守保留原任务并禁止原键自动重提；人工/恢复流程仍需核实提供方状态。
- 本机无pytest，包含pytest风格的异步重启矩阵未在本轮执行。
- R14整体继续保持开发中。
