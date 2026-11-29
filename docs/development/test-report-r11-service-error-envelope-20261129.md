# R11 FGX-07/09 服务执行错误信封测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮仅收紧已正式化的FGX-07 `POST /internal/v1/service-executions`与FGX-09
`GET /internal/v1/service-executions/{id}`错误响应，其他兼容路由的既有错误细节
不改动。

依据：

- 冻结的ErrorEnvelope/ErrorDetail只允许request_id及code/message/retryable。
- 服务执行成功与查询已返回正式ServiceExecutionResponse，错误侧不能继续暴露
  stage/detail/trace等内部字段。

## 2. 实现

- 两个服务执行路由捕获DeError并返回固定ErrorEnvelope。
- HTTP状态映射沿用现有受控表。
- 合法X-Request-ID同时写入响应头和body；非法/缺失时使用安全生成ID。
- error只含code、message（最多512字符）和retryable。
- 不返回stage、detail、trace_id、原始异常或凭据。
- 其他内部兼容路由继续使用原错误处理语义，避免全局接口突变。

## 3. 验证

新增1个协议错误信封unittest，并强化FGX-09缺请求ID测试；服务执行合同、
FGX-09查询和R19 HTTP矩阵共22项通过：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_service_execution_contract tests.test_fg_service_execution_lookup tests.test_fg_r19_http_matrix
```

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

- 本批只证明FGX-07/09协议错误；直接执行及其他兼容路由的错误信封仍待逐路由收口。
- 未执行真实Go客户端、MySQL/多实例或联合UAT；本机无pytest。
- R11整体继续保持开发中。
