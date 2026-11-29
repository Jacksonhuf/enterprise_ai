# R11 FGX-06 直接执行错误信封测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮收紧FGX-06 `POST /internal/v1/executions`错误响应，修改限直接执行路由包装、
专项断言和开发说明。

依据：

- 冻结ErrorEnvelope/ErrorDetail只允许request_id及code/message/retryable。
- 原键不可安全重提已由ExecutionLookupResponse的safe_to_resubmit_same_key表达，
  不应依赖非正式error.detail。

## 2. 实现

- 直接执行捕获DeError并返回固定ErrorEnvelope。
- D返回HTTP非成功结果时，将受控error投影为正式code/message/retryable，并保留
  D路由状态码；未知/畸形错误回退INTERNAL_ERROR安全信息。
- X-Request-ID合法时同时写入响应头和body；否则生成安全ID。
- 不返回stage/detail/trace或原始异常。
- UNCERTAIN记录仍保留；同键重试继续409且不重复派发。
- 调用方通过`POST /internal/v1/execution-requests/lookup`读取
  safe_to_resubmit_same_key=false，不再解析error.detail。
- 其他尚未正式化的兼容路由错误格式保持不变。

## 3. 验证

直接执行合同/R19 HTTP/服务合同/服务查询共35项通过：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_direct_execution_contract tests.test_fg_r19_http_matrix tests.test_fg_service_execution_contract tests.test_fg_service_execution_lookup
```

覆盖DeError、D失败结果、非有限JSON、重试UNCERTAIN与lookup安全标志。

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

- 其他兼容路由仍待逐项决定正式错误信封与兼容细节的迁移方案。
- 未执行真实Go客户端、MySQL/多实例或联合UAT；本机无pytest。
- R11整体继续保持开发中。
