# R11 恢复 Lookup 请求契约测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮补齐D/E FGX-14恢复lookup入口请求校验，修改限
`ontoexec/app/fg_api.py`、`ontoexec/app/fg_support.py`、R19口径、专项测试及开发文档。

依据：

- `contracts/api/fg-ae-v0.3.json`的`ExecutionLookupRequest`。
- `docs/development/fg-ae-contracts.md`的普通恢复与async_task_id分支补充。
- R11/R14输入边界、未知字段拒绝和禁止盲重放要求。

## 2. 修复问题

入口此前只手工判断operation、幂等键与digest，存在以下偏差：

- 顶层未知字段被静默接受。
- `async_task_id`错误类型会进入异步任务查询并返回404，而不是入口400。
- execution_id/service_execution_id提示的ID长度和类型未校验。
- 正式Schema与文档兼容字段缺少统一、可审计的请求边界。

## 3. 实现

- 建立`ExecutionLookupRequest`校验器：
  - operation只允许DIRECT_EXECUTION、SERVICE_EXECUTION。
  - idempotency_key为1—256字符字符串。
  - request_digest匹配`sha256:`加64位小写hex。
  - async_task_id匹配`atask_`加24位小写hex。
  - 兼容的execution_id/service_execution_id为1—128字符。
  - 其他未知字段拒绝。
- 认证后立即校验，在普通恢复和异步任务授权查询前返回400
  `INVALID_REQUEST`。
- 合法执行ID提示仍只被验证，不被普通lookup用于授权、记录选择或结果返回。
- R19原非法async_task_id的404口径修正为入口400。

## 4. 验证

专项及受影响回归：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_execution_lookup_contract tests.test_fg_r19_http_matrix tests.test_fg_execution_lookup tests.test_fg_async_task_lookup
```

结果：16项通过。新增2个测试方法覆盖：

- 17类缺失、枚举、类型、长度、digest、async_task_id和未知字段错误。
- 合法核心请求及带执行ID提示请求仍返回UNKNOWN且不可安全重提。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- async_task_id和执行ID提示是文档化兼容扩展，正式OpenAPI请求Schema仍只声明
  三个核心字段；版本化契约收口仍需联合确认。
- 直接`/executions`已有兼容Profile入口校验，但`preconditions`/`rule_ref`
  正式契约差异仍未处理，不能据此修改Go链路或宣称R11关闭。
- pytest风格恢复安全矩阵未执行；本机无Go工具链，未执行真实双后端矩阵。
- R11整体继续保持开发中。
