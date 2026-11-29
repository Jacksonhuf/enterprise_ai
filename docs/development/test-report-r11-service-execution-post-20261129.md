# R11 FGX-07 服务执行正式响应测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮将同步服务执行POST成功结果统一为冻结
`ServiceExecutionResponse`，修改限共享服务执行门面、FGX-09投影复用、R19夹具状态
断言和开发说明。

依据：

- `contracts/api/fg-ae-v0.3.json`的ServiceExecutionResponse。
- 现行Go服务消费者读取status/result/step_executions，可接受新增正式字段。
- FGX-09已完成同一正式只读投影，应避免POST与GET返回不同结构。

## 2. 实现

- POST服务执行返回service_execution_id、status、service_ref、
  dependency_snapshot_ref、result、正式step_executions及error。
- E步骤id统一投影为step_id，不再返回evidence_refs等非响应字段。
- SUCCESS/EMPTY error=null；FAILED要求受控错误；PARTIAL包含partial_reason。
- 错误只保留code/message/retryable；缺失retryable时按已注册错误码确定。
- 完成缓存保存正式响应；同键重放直接返回同一正式结果，不重新执行E/D。
- 旧缓存缺少service_ref/依赖快照元数据时返回409 REFERENCE_NOT_READY，
  不从当前服务定义猜测历史版本。
- R19无pytest真实SQL订单链改以service_execution_id、service_ref、
  dependency_snapshot_ref和step_id验证正式响应。

## 3. 验证

FGX-09/07专项及服务、异步、真实SQL订单、缺值和R19 HTTP故障关联测试共43项通过；
FGX-07正式响应单模块另有以下断言：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_service_execution_lookup
```

实际execute_service_execution结果通过ServiceExecutionResponse Schema，同键重放
完全等于首次结果，且不包含evidence_refs。

当前完整非pytest回归：

```text
64个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- FGX-07请求Schema已在前序切片校验；正式ExecutionRequest的兼容差异仍OPEN。
- 旧服务完成缓存缺少正式元数据时不自动迁移，需要受控迁移或重新核对。
- 未执行真实Go客户端、MySQL/多实例、生产持久化或联合UAT。
- 本机无pytest；相关pytest完整矩阵未执行。
- R11整体继续保持开发中。
