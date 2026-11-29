# R21 同步日志与完成缓存健康失败关闭测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮将D/E同步执行日志与可信完成缓存纳入`/healthz`只读判断，修改限
`ontoexec/app/fg_api.py`、`ontoexec/app/fg_in_flight.py`、
`ontoexec/app/fg_idempotency.py`、健康测试及开发文档。

依据：

- R21健康/就绪、配置与可观测性要求。
- R14同步执行中断日志及可信完成缓存边界。
- `docs/development/fg-ae-contracts.md`的失败关闭与输出保护原则。

## 2. 修复问题

同步日志和完成缓存此前只在业务路径读取。进程运行期间文件损坏后，
`/healthz`仍可能返回UP；完成缓存`_load`也只校验根节点，非对象记录可能延后到
恢复或完成查询时产生未受控异常。

## 3. 实现

- 新增只读同步日志状态与完成缓存状态探测：
  - 文件不存在或内容形状有效：`AVAILABLE`。
  - 损坏、不可读、根节点非对象或记录非对象：`UNAVAILABLE`。
- `/healthz`新增`sync_journal_store_status`与`completion_cache_status`。
  任一关键存储不可用时返回HTTP 503、`status=DEGRADED`。
- 完成缓存`_load`同步校验所有记录必须为对象。
- 健康探针不修复、重写或迁移文件，不返回路径、记录主体、凭据或原始异常。
- 原outbox和异步任务健康失败关闭行为保持。

## 4. 验证

专项及受影响组合：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_health_outbox_unittest tests.test_fg_idempotency_store_lock tests.test_fg_runtime_lock
```

结果：15项通过。新增2个测试方法，分别覆盖同步日志和完成缓存的：

- 截断JSON。
- 数组根节点。
- 数组记录。

损坏文件原始字节保持不变，响应不包含注入的私有标记。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批是本地JSON单进程验证存储健康检查，不替代真实MySQL、多实例、
  备份恢复、生产告警或SLO验收。
- 健康接口只证明当前读取时可解析，不推断执行已成功、可安全重试或远端已消费。
- 两次读取之间文件变化仍可能出现既有竞争，不宣称硬件断电一致性。
- pytest风格事故注入未执行；本机无Go工具链，未执行Go编译和真实双后端矩阵。
- R21整体继续保持部分交付。
