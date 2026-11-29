# R13 非成功完成事件状态映射专项（2026-11-29）

## 依据与范围

- R13要求关键事件稳定持久、可恢复重试，并区分业务结果。
- 冻结`AuditEvent.outcome`已定义`success`、`partial`、`failed`等枚举。
- 正式`ExecutionResponse`和`ServiceExecutionResponse`已定义SUCCESS、EMPTY、
  PARTIAL、FAILED。
- 本批只映射已有正式状态，不新增事件类型、错误字段或业务事件。

## 实现

- 完成事件统一通过`completion_outcome`映射：
  - SUCCESS、EMPTY → `success`；
  - PARTIAL → `partial`；
  - FAILED → `failed`；
  - 未知状态在写盘或投递前拒绝。
- EMPTY仍计一次实际能力调用，但保持`result=null`和无匹配数据语义，不转成数值0。
- 直接执行的四种正式结果都与完成缓存一起保存待入队事件，再原子入队outbox；
  完成缓存写失败仍为零事件、零网络回调。
- 服务执行使用同一状态映射；已有稳定子执行ID时生成审计/用量事件。无法取得稳定
  子执行ID时不伪造ID，也不把服务结果误报为事件已关联。
- 事件ID继续为`audit-{execution_id}`、`usage-{execution_id}`；
  服务事件继续使用稳定`service_execution_id`，重放不重新生成事件。

## 验证

专项命令：

```powershell
$env:PYTHONUTF8='1'
..\.venv-integration\Scripts\python.exe -W error::ResourceWarning -m unittest -v `
  tests.test_fg_direct_completion_events `
  tests.test_fg_direct_execution_contract `
  tests.test_fg_completion_event_identity `
  tests.test_fg_completion_event_recovery `
  tests.test_fg_service_execution_contract
```

结果：

```text
Ran 37 tests
OK
```

覆盖：

- 四种结果映射均通过冻结AuditEvent/UsageEvent Schema；
- 未知结果状态在事件生成前失败关闭；
- EMPTY、PARTIAL、FAILED直接执行均在完成后投递一组两事件；
- PARTIAL服务执行保存稳定服务执行身份并投影`outcome=partial`；
- EMPTY响应保持`result=null`并产生success结果事件，不虚构数据或数值0；
- 完成缓存失败、事件恢复、同ID异内容冲突和正式服务错误信封回归通过；
- `compileall`、`pip check`和`git diff --check`通过。

## 边界

- 仅使用本地临时目录、TestClient和模拟事件投递；未调用真实G2/G4、MySQL或生产多实例。
- 完成缓存、事件待入队标记和outbox仍不是跨MySQL单事务。
- 服务失败若没有稳定子执行ID，只保留正式服务结果，不生成缺失关联的事件。
- R13整体保持开发中，生产同事务、多实例、生产回执与SLO仍未验收。
- 全量`unittest discover`会执行依赖特定场景库的其他模块装载逻辑，本机因场景库未初始化
  出现3个装载错误；本次修改相关37项均以隔离临时目录通过，未把这些错误计作通过。
