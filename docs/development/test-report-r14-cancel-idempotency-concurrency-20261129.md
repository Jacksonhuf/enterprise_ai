# R14 取消幂等并发串行测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮修复本地单进程取消入口在同一幂等键下的并发竞争，修改限
`ontoexec/app/fg_api.py`、`ontoexec/app/fg_cancel.py`、专项测试及开发文档。

依据：

- R14“重复取消幂等、不得盲重放或产生错误副作用”。
- `docs/development/fg-ae-contracts.md`的取消授权、幂等与目标绑定规则。
- 既有取消可信记录和幂等缓存格式。

## 2. 问题

`_cancel_handler`此前先读取replay，再生成取消响应/记录意图，最后写幂等缓存。
同一主体、入口和幂等键的两个并发请求可在缓存写入前都观察到无记录：

- 两个请求可能对不同目标都执行取消路径。
- 后写方可能直接返回先写方目标的缓存响应，形成错误目标串用。
- 即使最终写入单线程原子，整体“检查—副作用—记录”不是原子语义。

## 3. 实现

- 新增按作用域键锁`operation_lock`，使用引用计数管理锁表，并在异常路径释放。
- 在完成执行记录查找和重新授权后，以完整主体/入口/幂等键作用域串行：
  - replay读取；
  - 取消响应生成；
  - 取消意图或协作中止动作；
  - 幂等响应记录。
- 同键不同目标在锁内重新读取缓存，后到请求返回409
  `IDEMPOTENCY_CONFLICT`。
- 无幂等键时按入口与目标串行，避免同一目标并发重复处理。
- 不改变取消响应状态、权限顺序、幂等键哈希、缓存文件格式或下游中止协议。

## 4. 验证

专项：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_cancel_operation_lock tests.test_fg_cancel_idempotent tests.test_fg_cancel_request_contract tests.test_fg_execution_cancel tests.test_fg_execution_cancel_completed tests.test_fg_execution_cancel_inflight
```

结果：7项通过。新增并发测试用慢record扩大竞争窗口：

- 两线程共享同一幂等键并发取消两个已授权目标。
- 恰好一方返回其目标缓存响应，另一方返回409 `IDEMPOTENCY_CONFLICT`。
- 所有线程结束，锁表恢复为空。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批仅覆盖单进程本地取消实现，不等同MySQL跨实例原子受理，也不等同于
  生产多实例取消测试。
- 取消信号已发出但进程崩溃后的恢复、远端强制中止和真实网络取消仍需专项验收。
- pytest风格事故注入未执行；本机无Go工具链，未执行真实双后端矩阵。
- R14整体继续保持开发中。
