# R13 服务完成事件两阶段恢复测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮关闭单机独占D/E目录下“服务业务完成写入完成缓存”与“完成事件首次入队outbox”
之间的本地事件缝隙。不改变AuditEvent/UsageEvent请求Schema、event_id、
Idempotency-Key、outbox回执、8次上限或G接收权威。

依据：

- R13要求成功业务的关键事件不丢失，且不能先向F/G发送未确认业务事件。
- 本地完成缓存和outbox是两个原子文档，不能假装拥有跨文件数据库事务。
- event_id必须稳定，重放必须由本地去重和G接收DUPLICATE共同防护。

## 2. 实现

- 服务成功时只生成一次AuditEvent/UsageEvent。
- 将两条事件与完成结果一起写入完成缓存原子文档的
  `pending_completion_events`。
- 完成缓存写失败时直接返回，不调用outbox、不发送任何事件。
- 完成缓存写成功后原子入队outbox；入队成功后立即清除待入队标记。
- 启动和事件worker检查待入队标记：
  - 入队前崩溃：从标记恢复入队。
  - 入队后、清标记前崩溃：按`(kind,event_id)`跳过已有记录后清标记。
- 启动恢复只持久入队，不同步执行网络投递；worker继续负责重试。
- 恢复只处理持久化事件，不重新执行E业务。
- outbox继续按原有8次上限、退避和严格EventReceipt投递。
- 完成缓存健康检查校验待入队批的kind/event/event_id结构；损坏标记使健康降级。
- `(kind,event_id)`已存在但事件内容不同时不静默跳过，也不覆盖原记录；恢复保持
  pending并返回本地冲突失败。
- `/healthz`增加`completion_event_recovery_pending`聚合计数；完成缓存不可读时
  返回null，避免用零掩盖未知状态。
- D/E烟测要求该字段为明确整数零，不能在恢复仍悬挂时通过全链检查。
- AuditEvent/UsageEvent的occurred_at固定UTC RFC3339（+00:00），不依赖服务器本地时区。

## 3. 验证

新增7项专项：

- 完成缓存保存后模拟outbox不可用，业务完成结果保留且两条事件可由恢复路径入队。
- 同一事件批再次恢复不会产生重复outbox记录。
- 完成缓存写入失败时，入队/投递函数均未调用，outbox为空。
- 入队成功后待入队标记立即清除，不依赖重启恢复。
- 待入队事件批结构损坏时完成缓存健康为UNAVAILABLE，且不泄露事件内容。
- 同event_id不同内容的恢复冲突不改变原outbox，并保留待入队标记。
- 健康快照显示待恢复数量；损坏时该数量为null。

完成事件恢复/身份/服务执行/健康关联23项通过：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_completion_event_recovery tests.test_fg_completion_event_identity tests.test_fg_service_execution_contract
```

完整非pytest回归：

```text
79个测试文件
309/309通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时33.843秒、31.899秒、31.074秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 分报告时两阶段恢复只覆盖服务执行完成事件；后续同日切片已补直接执行SUCCESS，
  见`test-report-r13-direct-completion-events-20261129.md`。
- 完成缓存、outbox与D/E业务数据并非单一数据库事务；真实MySQL同事务仍待验收。
- 直接执行非成功事件、其他业务事件、多实例竞争、断电/CAS和跨系统exactly-once
  仍OPEN；直接执行SUCCESS已由后续同日切片补齐。
- 恢复不是事件投递成功证明；最终送达仍依赖outbox重试和G接收回执。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行Go双进程、真实MySQL、SLO或联合UAT。
