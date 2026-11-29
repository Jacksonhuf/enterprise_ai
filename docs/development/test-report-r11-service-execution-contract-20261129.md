# R11 服务执行请求契约测试报告

日期：2026-11-29（北京时间）

> 后续更新：FGX-07的X-Request-ID门禁已由同日
> [test-report-r11-execution-request-id-20261129.md](test-report-r11-execution-request-id-20261129.md)
> 收口；本文保留请求Schema切片当时的状态。

## 1. 范围与依据

本轮补齐D/E同步服务执行内部入口的请求契约校验，改动限
`ontoexec/app/fg_api.py`、`ontoexec/app/fg_support.py`、相关测试夹具与开发文档。

依据：

- `contracts/api/fg-ae-v0.3.json` 的 `ServiceExecutionRequest`、`ServiceRef`、
  `Correlation` 与冻结响应Schema。
- `docs/development/fg-ae-contracts.md` 的FGX-07。
- 开发台账R11：逐操作核对错误码与输入边界，拒绝契约外输入。

## 2. 修复问题

修复前 `/internal/v1/service-executions` 只校验幂等键和部分 `service_ref`：

- `channel` 缺失或非 `INTERNAL_APPLICATION` 时可能进入下游。
- `arguments` 缺失、为数组或非对象时未在入口拒绝。
- 完整 `correlation_context` 及四个关联ID未按冻结Schema校验。
- `service_ref` 的额外字段、超长ID和请求顶层未知字段会被静默接受。
- 错误请求可能进入服务查询或资源授权，而不是在契约边界返回
  `INVALID_REQUEST`。

## 3. 实现

- 在 `fg_support` 建立与v0.3一致的 `SERVICE_EXECUTION_REQUEST` 校验器，不修改
  正式OpenAPI文件。
- 路由在服务认证及Idempotency-Key检查之后、资源授权和服务查询之前校验：
  `service_ref`、`channel`、`arguments`、`correlation_context`四项必填；
  渠道固定为 `INTERNAL_APPLICATION`；`correlation_context`必须恰有
  `turn_id/application_release_id/assistant_message_id/tool_call_id`；
  引用和关联ID为1—128字符字符串；禁止额外字段。
- 合法请求原样传入既有 `execute_service_execution`，不修改幂等摘要、服务
  输入Schema、执行控制、证据和事件身份。
- R19 HTTP矩阵及同步恢复测试夹具补全正式请求字段；既有合法调用保持等价。

## 4. 验证

专项及受影响回归：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_service_execution_contract tests.test_fg_r19_http_matrix tests.test_fg_validation_fixtures tests.test_fg_completion_event_identity tests.test_fg_discovery_contract
```

结果：40项通过。新增
`test_fg_service_execution_contract.py` 的2个测试方法覆盖13类非法请求及1个
合法透传；非法请求均返回HTTP 400 `INVALID_REQUEST`，且不调用服务执行门面。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。以下门禁全部通过：

- R18 41个抽页清单同步。
- R02/R18 3个共享壳豁免。
- R02 17个设计条目与41个R18 slug映射。
- R02 D/E 3项联动矩阵。
- Python `compileall`、`pip check`、`git diff --check`。

## 5. 边界与后续

- 本机无Go工具链，未执行Go编译、竞态和真实F/G双进程；已核对Go资产、聊天及
  Runtime调用点均携带四个必填区块，但源码核对不等于Go门禁通过。
- pytest风格事故注入未执行，当前环境未安装pytest。
- 本轮只覆盖同步 `/internal/v1/service-executions`；异步任务已复用相同服务
  请求Schema，直接 `/internal/v1/executions`已有兼容Profile校验。
- 直接 `/internal/v1/executions` 的冻结 `ExecutionRequest` 要求
  `preconditions`，但现行Go直接规则调用省略该字段；同时Go发送的
  `payload.rule_ref` 不在冻结 `RulePayload` 的允许字段内。该差异会改变现有
  Go链路或正式契约，需联合确认，不能在D/E单边拒绝或改义。
- 本批不改变服务目录、执行权威、版本、幂等、事件和响应结构，R11整体保持
  “开发中”。
