# R21 取消与中断恢复状态快照专项（2026-11-29）

## 依据与范围

- R14要求取消请求、取消意图、协作中止和in-flight恢复日志可在中断后核实。
- R21要求本地关键状态快照能够发现损坏并在恢复后保持执行语义。
- 既有本地JSON快照只覆盖完成缓存、context receipt和event outbox。

## 实现

- 本地关键JSON恢复演练扩展到：
  - `fg_cancel_requests.json`取消幂等响应；
  - `fg_cancel_intents.json`取消意图；
  - `fg_abort_signals.json`协作中止信号；
  - `fg_in_flight.json`直接/服务执行恢复日志。
- 快照恢复后验证原取消请求、意图、中止标志及INTERRUPTED/UNCERTAIN状态均保持，
  不从恢复日志推断远端已经停止。
- 修复`fg_cancel`在模块导入时静态复制`DATA_DIR`的问题，改为与其他取消/中止存储
  一致动态读取`config.DATA_DIR`。运行期切换数据目录时，幂等响应不再写入旧目录。
- 同步更新取消、健康、并发和恢复测试，移除对已不存在的模块级`fg_cancel.DATA_DIR`
  的补丁，统一通过`config.DATA_DIR`隔离临时目录。

## 验证

相关专项：

```powershell
$env:PYTHONUTF8='1'
..\.venv-integration\Scripts\python.exe -W error::ResourceWarning -m unittest `
  tests.test_r21_platform_db_backup_restore `
  tests.test_fg_platform_database_health `
  tests.test_fg_health_outbox_unittest `
  tests.test_fg_cancel_idempotent `
  tests.test_fg_cancel_operation_lock `
  tests.test_fg_execution_cancel `
  tests.test_fg_execution_cancel_completed `
  tests.test_fg_execution_cancel_inflight `
  tests.test_fg_async_abort
```

结果：36项通过。新增测试验证取消存储路径跟随运行期数据目录。

完整discovery：

```text
Ran 388 tests in 42.439s
OK (skipped=3)
```

`compileall`、`pip check`和`git diff --check`通过。

## 边界

- 快照按文件复制，不是跨SQLite/JSON存储的原子备份，崩溃中断仍可能产生版本不一致。
- 未执行MySQL binlog/PITR、对象存储、加密、保留策略或生产RPO/RTO。
- 恢复取消意图不等于远端业务已经停止；真实强制中止、多实例和联合UAT仍未验收。
- R14/R21保持开发中或部分交付。
