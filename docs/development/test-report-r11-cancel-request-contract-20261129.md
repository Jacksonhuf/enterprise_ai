# R11 取消请求原因契约测试报告

日期：2026-11-29（北京时间）

> 后续更新：FGX-15/16正式CancelResponse成功枚举与X-Request-ID已由同日
> [test-report-r11-cancel-response-formal-20261129.md](test-report-r11-cancel-response-formal-20261129.md)
> 收口；`CancelRequest`的session_id/message_id兼容扩展仍OPEN。本文保留当时状态。

## 1. 范围与依据

本轮补齐D/E FGX-15/16取消入口的请求体校验，修改限
`ontoexec/app/fg_api.py`、`ontoexec/app/fg_support.py`、取消测试夹具及开发文档。

依据：

- `contracts/api/fg-ae-v0.3.json` 的 `CancelRequest`。
- `docs/development/fg-ae-contracts.md` 的执行取消可信授权补充。
- 开发台账R11/R14：取消原因、错误码与取消副作用顺序。

## 2. 修复问题

修复前两个取消路由不声明请求体参数，服务端完全忽略JSON：

- 正式必填的 `reason` 缺失或非法时仍可进入执行记录查找。
- 超长原因、错误类型和未知字段没有被拒绝。
- 当前Go stop实际发送的trace字段没有明确兼容边界。

## 3. 实现

- 新增取消请求校验器，`reason`必填且为1—256字符。
- 兼容当前Go stop发送的可选`session_id`、`message_id`，两者存在时均须为
  1—128字符；其他未知字段拒绝。
- 认证后、执行记录查找、重新判权、取消意图写入和幂等响应生成前完成校验。
- 本批不改变取消响应状态、授权目标、幂等键命名空间、意图记录或下游信号语义；
  后续切片已单独收口正式响应枚举。

## 4. 验证

专项及受影响回归：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_cancel_request_contract tests.test_fg_cancel_idempotent tests.test_fg_cancel_intent_lookup tests.test_fg_cancel_intent_unknown tests.test_fg_execution_cancel_completed tests.test_fg_execution_cancel_inflight tests.test_fg_execution_cancel tests.test_fg_r19_http_matrix
```

结果：19项通过。新增2个测试方法，对两个取消入口覆盖缺失/空/错误/超长原因、
错误追踪字段和未知字段共16个非法HTTP场景，并验证正式reason载荷及当前Go三步
trace载荷均可通过校验。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 正式v0.3 `CancelRequest`只允许reason，当前Go还发送session_id/message_id。
  D/E采用受控兼容而非修改OpenAPI，该差异需联合版本化契约后收口。
- 本报告所示切片尚未改变正式`CancelResponse`枚举差异；后续切片已收口。
- pytest风格事故注入未执行；本机无Go工具链，未执行Go编译和真实双后端矩阵。
- 本批不改变取消副作用、幂等、恢复或下游中止能力，R11/R14整体保持“开发中”。
