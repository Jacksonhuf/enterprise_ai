# R21 异步任务存储健康失败关闭测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮将D/E本地异步服务任务存储纳入`/healthz`只读健康判断，修改限
`ontoexec/app/fg_api.py`、`ontoexec/app/fg_async_tasks.py`、健康测试及开发文档。

依据：

- R21健康/就绪、配置与可观测性要求。
- R14异步任务存储及启动恢复边界。
- `docs/development/fg-ae-contracts.md`的失败关闭与输出保护原则。

## 2. 修复问题

启用异步队列后，任务文档在运行期间损坏或不可读时，`/healthz`此前只检查
event outbox，仍可能返回UP；客户端无法从健康接口发现提交与轮询存储不可用。
同时`_load`未校验JSON根节点和任务记录形状，非对象内容可能延后到业务访问时
才产生异常。

## 3. 实现

- 新增只读`async_task_store_status()`：
  - 异步功能关闭：`DISABLED`，不读取任务文件。
  - 启用且文件不存在或形状有效：`AVAILABLE`。
  - 损坏、不可读、根节点非对象或任务记录非对象：`UNAVAILABLE`。
- `/healthz`在功能启用且状态不可用时返回HTTP 503、
  `status=DEGRADED`、`async_task_store_status=UNAVAILABLE`。
- `_load`同步严格校验根节点必须为对象、所有任务记录必须为对象。
- 健康探针不修复、不重写、不迁移任务；不返回路径、任务主体、凭据或原始异常。
- 原event outbox失败关闭行为和原有健康字段保持。

## 4. 验证

专项及受影响组合：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -q tests.test_fg_health_outbox_unittest tests.test_fg_async_tasks tests.test_fg_async_execution_contract tests.test_fg_async_store_lock tests.test_fg_runtime_lock
```

结果：17项通过。新增3个测试方法覆盖：

- 4种损坏内容：截断JSON、数组根、null根、数组任务记录。
- 任务文件权限错误。
- 功能关闭时不读取损坏文件。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批是本地JSON单进程验证队列健康检查，不替代真实MySQL、多实例、备份恢复、
  生产告警或SLO验收。
- 健康接口只证明当前读取时任务文档可解析，不推断任务业务状态或远端已消费。
- 文件在两次读取之间变化仍可能出现既有竞争，不能据此宣称硬件断电一致性。
- pytest风格事故注入未执行；本机无Go工具链，未执行Go编译和真实双后端矩阵。
- R21整体继续保持部分交付。
