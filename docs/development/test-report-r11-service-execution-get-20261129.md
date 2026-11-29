# R11 FGX-09 服务执行查询测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮实现冻结契约中的FGX-09
`GET /internal/v1/service-executions/{id}`，修改限完成缓存元数据、E步骤日志、
FGX-09只读投影与路由、专项测试和开发说明。

依据：

- `contracts/api/fg-ae-v0.3.json`的`ServiceExecutionResponse`。
- R11逐操作契约覆盖与R14当前授权恢复要求。
- 既有完成缓存、主体隔离、服务权限和证据链。

## 2. 实现

- 服务执行完成时，在缓存行内部额外保存不可变service_ref和依赖快照引用；
  原POST响应保持不变。
- 依赖快照引用由E返回的dep_snapshot规范化摘要生成，不冻结动态业务数据。
- 新增FGX-09 GET路由，要求ServiceAuth、用户委托、`X-Request-ID`及当前
  `service.invoke`。
- 只按服务执行ID查询SERVICE_EXECUTION记录；跨主体、错误入口及未知ID统一404。
- 旧记录缺少service_ref/依赖快照引用时返回409 REFERENCE_NOT_READY，不从当前
  服务定义或调用方输入猜测历史版本。
- 路由返回正式ServiceExecutionResponse字段；子步骤`id`投影为`step_id`，不再暴露
  evidence_refs等非本响应字段。
- FAILED错误只保留code/message/retryable；上下文、detail、trace等不进入正式响应。
- E的FAILED及on_empty=FAIL步骤日志同时记录实际execution_id，避免正式步骤引用缺失。

## 3. 验证

新增7个unittest：

- 完成记录通过冻结ServiceExecutionResponse Schema；
- owner/租户/应用不匹配返回404；
- 当前service.invoke撤权返回403且不返回值；
- 缺少请求ID返回400；
- 旧记录缺元数据返回409且不推断；
- FAILED错误字段裁剪；
- 实际execute_service_execution路径保存元数据并可被GET读取。
- PARTIAL响应包含正式要求的partial_reason。

专项命令：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_service_execution_lookup tests.test_fg_service_execution_contract tests.test_fg_execution_lookup tests.test_fg_execution_lookup_contract tests.test_fg_async_admission_failure tests.test_fg_async_cancel_intent tests.test_fg_integrated_orders_core tests.test_fg_cancel_intent_lookup
```

结果：21项通过。

当前完整非pytest回归：

```text
64个测试文件
214/214通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- 完成缓存仍为单进程JSON验证实现，不证明真实MySQL、多实例原子查询或生产持久化。
- service_ref/依赖快照引用只覆盖新写入记录；旧记录需受控迁移或重新核对，不能伪造。
- 未执行真实Go客户端capture、双进程、真实MySQL或联合UAT。
- 本机无pytest；相关pytest矩阵未执行。
- R11整体继续保持开发中。
