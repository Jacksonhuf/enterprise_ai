# R21 D/E 烟测健康门禁测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮将关键本地状态健康结果接入现有`fg_de_smoke.py`，修改限烟测脚本、专项测试
及开发文档。不改变健康接口、业务路由、取消协议、Go调用或部署配置。

依据：

- R21健康/就绪、配置与可观测性要求。
- R13/R14关键本地状态失败关闭语义。
- `docs/development/fg-ae-contracts.md`的D/E健康快照定义。

## 2. 修复问题

原烟测只检查event outbox是否CLEAR。若D/E返回的关键状态字段缺失或
`UNAVAILABLE`，仍可能把服务启动及SO1002全链判为成功，联调证据不能覆盖新增的
本地存储健康检查。

## 3. 实现

`_assert_outbox_drained`现同时要求：

- 服务`status=UP`。
- outbox为`CLEAR`，五项计数均为真正整数零。
- `async_task_store_status`为`DISABLED`或`AVAILABLE`。
- `completion_cache_status`、`sync_journal_store_status`、
  `cancel_request_store_status`、`cancel_intent_store_status`、
  `abort_signal_store_status`、`platform_database_status`均为`AVAILABLE`。
- 集成模式要求`scenario_database_status=AVAILABLE`；规则模式接受
  `NOT_REQUIRED`或`AVAILABLE`。

任一字段缺失、类型错误或不可用均以固定非敏感错误阻止烟测。脚本在启动阶段和
SO1002全链结束均执行该门禁。

## 4. 验证

专项：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_de_smoke_health_gate tests.test_fg_health_outbox_unittest
```

结果：12项通过。新增2个unittest方法覆盖：

- 合法DISABLED/AVAILABLE异步状态。
- 9个健康字段分别缺失、UNAVAILABLE、错误类型，共27种失败状态。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本机无Go工具链，未执行实际双进程D/E烟测；本批验证门禁逻辑，CI仍须按同一
  head运行真实烟测。
- pytest风格新增参数化用例已同步，但当前环境未安装pytest，未执行。
- outbox CLEAR及本地状态AVAILABLE不证明远端消费者完成、MySQL多实例可用或
  生产SLO达标。
- R21整体继续保持部分交付。
