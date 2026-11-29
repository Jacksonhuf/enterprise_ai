# R14 跨平台运行锁与资源生命周期测试报告

日期：2026-11-28（北京时间）

## 1. 任务范围

本轮处理 D/E 本地 JSON 执行日志的跨平台运行时缺陷，涉及 R14 的进程中断识别、单运行时保护、异步任务生命周期和资源清理。

依据：

- `docs/development/fg-ae-contracts.md` 的恢复、取消和异步任务边界。
- `docs/development/remaining-delivery-execution-plan-20261124.md` 的 R14 恢复与租约要求。
- `ontoexec/pyproject.toml` 声明的 `Operating System :: OS Independent`。
- `ontoexec/README.md` 的单数据目录、禁止盲重放和 worker 租约说明。

数据写入权威仍为 D/E 本地 Journal；不访问 A/B/C 数据库，不改变 F/G API 契约，不新增依赖、外部服务或生产故障开关。

## 2. 已修复问题

### 2.1 `fcntl` 使 Windows 功能路径不可用

同步服务和异步任务运行时无条件导入 Unix 专用 `fcntl`。Windows 上虽然可以导入 `app.fg_api`，但涉及 in-flight、异步提交和恢复时直接以 `ModuleNotFoundError` 失败，与项目声明的 OS Independent 不符。

新增 `app/fg_file_lock.py`：

- Linux：保留 `fcntl.flock(... LOCK_EX | LOCK_NB)`。
- Windows：使用 `msvcrt.locking(... LK_NBLCK, 1)`。
- 锁冲突统一转为 `BlockingIOError` 子类，由既有运行时转换为“只允许单运行时”错误。
- 关闭全部重复描述符后才释放锁，异步 worker 退出前不会被新实例提前接管。

### 2.2 异步 worker 缺少可等待生命周期

异步任务原先启动 daemon 线程后没有跟踪入口。API 返回后，调用方或测试可能已经结束数据目录生命周期，而 worker 仍在写任务临时文件。

新增：

- 已受理 worker 集合与完成通知。
- `wait_for_async_tasks(timeout)` 关闭等待接口。
- `async_runtime` 退出时最多等待 6 秒；超时 worker 继续持有重复租约，阻止新运行时接管。
- 测试使用正式 FastAPI lifespan 退出，验证关闭等待。

### 2.3 异步任务原子替换与读取竞争

Windows 全量回归中曾出现读者打开 `fg_async_tasks.json` 时，worker 的
`os.replace` 偶发返回 `WinError 5`。原任务文件使用普通 `Lock`，只保护写入，
`get_task` 等读取路径可以并发打开目标文件。

任务锁改为可重入锁，所有 `_load()` 读取在同一锁内完成；`_save()` 仍使用
临时文件、`fsync` 和原子替换。并发读写专项连续 10 轮通过。

### 2.4 完成缓存与取消状态文件

同一审计发现 `fg_idempotency.json` 也存在读取不受写锁保护的问题；完成缓存
改为可重入锁内读取。取消请求、中止信号和取消意图原先直接覆盖写 JSON，读者可能
看到半截文档。三类状态统一使用新增的 `write_json()`：父目录创建、临时文件、
`fsync`、原子替换，并在模块锁内完成读改写。并发读写专项各连续 10 轮通过。

### 2.5 SQLite 连接未关闭

`app/store.py`、`app/scenario.py` 和 `app/upstream.py` 原使用 `with sqlite3.connect()` 或等价写法。该写法只管理提交/回滚，不关闭连接。在 Windows 下会留下数据库文件句柄并产生 `ResourceWarning`。

三个模块均改为 `transaction()` 上下文：进入时打开连接，退出时先提交或回滚，再无条件关闭。保留公开 `connect()` 兼容接口，业务事务语义不变；`adapters.py`、`api.py`、`capabilities_ext.py` 的应用内调用改用 `scenario.transaction()`。

## 3. 新增测试

- `tests/test_fg_runtime_lock.py`
  - 同步运行时拒绝第二个所有者。
  - 独立 Python 子进程持锁时，第二个进程无法接管同一数据目录。
  - 第一个运行时退出后锁可重新获取。
  - 异步运行时拒绝第二个所有者并正确释放。
  - worker 重复租约在关闭前持续阻止新实例。
  - 已接收同步请求的重复租约在关闭前持续阻止新实例。
- `tests/test_fg_store_lifecycle.py`
  - 平台库执行迁移、写入和读取后，连接已关闭且文件可删除。
  - 事务内异常会先回滚再关闭连接，不产生部分写入。
  - 场景库和上游库的事务退出后，连接已关闭且文件可删除。
- `tests/test_fg_async_store_lock.py`
  - 100 次原子写入与 100 次并发读取稳定完成，无 Windows 替换错误。
- `tests/test_fg_idempotency_store_lock.py`
  - 完成缓存 100 次原子写入与并发读取稳定完成。
- `tests/test_fg_small_json_store_lock.py`
  - 取消请求、中止信号、取消意图的并发读写与原子替换稳定完成。
- `tests/test_fg_async_tasks_idempotent.py`
  - 使用正式 lifespan，验证同幂等键重复提交及 worker 正常退出。

## 4. 实际测试结果

环境：Windows、Python 3.13.12、项目既有 `.venv-integration`。

执行所有不依赖 pytest 的 D/E `unittest` 模块：

```powershell
$env:PYTHONUTF8='1'
python -m unittest -v <23个测试模块>
```

结果：本功能切片完成时为 54/54；继续合入 R19 输入、缺值/缺行、HTTP 门禁与
R13 outbox 存储锁后，完整非 pytest 回归为
**130 tests passed，0 failures，0 errors**。使用
`-W error::ResourceWarning` 连续执行 3 轮，3/3 均通过，确认连接和临时文件
生命周期在完整测试序列中保持稳定。

覆盖范围包括：

- 同步/异步运行时排他锁及锁释放。
- worker 重复租约保留。
- 异步任务 JSON 并发读取与原子替换。
- 完成缓存、取消请求、中止信号和取消意图的并发读写与原子替换。
- 异步提交、幂等、轮询、取消、完成和失败 lookup。
- 同步执行 in-flight、取消意图和恢复关联。
- 事件 outbox 基础投递及失败保留。
- 内部路由、引用校验、证据投影、SO1002 规则和 R19 fixture。
- 平台库、场景库和上游库的连接关闭与数据库文件释放。

最终警告仅有测试依赖 Starlette 的 `anyio.abc.BlockingPortal` 弃用提示；本轮代码未再产生 SQLite 未关闭警告。

## 5. 未覆盖门禁

- 未在 Linux 上运行 `fcntl` 分支；Linux 行为保持原实现，但需由 Ubuntu CI 确认。
- 未安装 pytest，因此 pytest 风格的事故注入、真实进程重启和部分安全矩阵未在本机执行。
- 未运行 Go/F/G 全平台竞态、真实 MySQL/PostgreSQL、多实例和浏览器门禁。
- GitHub Actions 当前仍因未分配 runner 在启动前失败。

因此本轮可登记为跨平台运行时与单元/HTTP 集成切片完成，不关闭 R13/R14/R20/R21 整项。
