# R13 直接执行SUCCESS完成事件两阶段保护专项（2026-11-29）

## 依据与范围

- 冻结`AuditEvent`样例定义`execution.completed`，producer=`D`、资源
  `EXECUTION/{execution_id}`和evidence引用。
- 冻结`UsageEvent`支持producer=`D`和`CALL`单位。
- 现有审计/用量链路要求同组事件在首次网络回调前持久入队，完成结果与待入队组
  使用两阶段恢复。
- 本批只关闭直接执行SUCCESS。失败、EMPTY、PARTIAL及其他业务事件不在缺少明确
  审计语义时扩大实现。

## 实现

- `fg_events.direct_completion_events`生成稳定`audit-{execution_id}`与
  `usage-{execution_id}`，审计资源为`EXECUTION/{execution_id}`，用量能力绑定
  实际资产，并关联可信主体和Turn。
- FGX-06在正式ExecutionResponse投影后、保存完成缓存前生成事件；事件组与完成
  结果写入同一本地原子文档。
- 完成缓存写失败时不调用投递；写入成功后沿用既有outbox批次、回执、退避和恢复，
  入队后清除`pending_completion_events`。
- 同键重放直接返回缓存，不重新执行D、不重新生成或投递事件。
- EMPTY继续返回正式ExecutionResponse，但不生成`success`完成事件。

## 验证

新增6项unittest：

- 审计/用量事件通过冻结Schema。
- SUCCESS首次调用只投递一组两事件，同键重放不重复投递。
- 完成缓存保存失败时投递函数零调用、outbox和待恢复标记均为空。
- EMPTY不生成成功完成事件。
- 本机真实TCP接收方实际收到审计/用量事件并返回ACCEPTED后，两条outbox记录均被
  清除；事件只携带当前ServiceAuth、稳定事件Idempotency-Key和独立`event_`请求ID，
  不带用户委托。
- 可信principal缺少Turn时，直接执行和服务执行审计事件均省略可选
  `correlation.turn_id`，不写空字符串；四份生成事件均通过冻结Schema。

事件契约/直接执行/R13恢复/健康关联回归：

```text
Ran 59 tests in 4.151s
OK
```

完整非pytest基线：

```text
87个测试模块
341/341通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

最终源码三轮墙钟分别为36.161秒、37.817秒、36.128秒；`unittest`报告测试耗时
分别为34.045秒、35.526秒、34.070秒。

五项契约/元数据门禁、`compileall`、`pip check`（
`No broken requirements found.`）、`git diff --check`和改动/未跟踪文件秘密模式
扫描（233个文件，0命中）通过。

## 边界

- 使用本机TestClient与127.0.0.1真实HTTP接收方；未调用真实G2/G4，也不证明其
  鉴权、数据库事务和去重存储实现。
- 完成缓存与待入队组属于本地原子文档，不是完成缓存、outbox和MySQL业务库的
  单事务。
- 未执行真实MySQL、多实例竞争、断电、生产SLO或联合UAT。
- FAILED/EMPTY/PARTIAL审计和用量语义仍OPEN，不能由本批SUCCESS实现推断。
