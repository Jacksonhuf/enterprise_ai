# R11 F/G 请求体验证错误协议测试报告

日期：2026-11-29（北京时间）

> 后续更正：本切片当时虽已将FastAPI层错误固定为HTTP 400，但`error`仍含
> `stage/detail`，不符合冻结ErrorEnvelope。该差异已由同日
> [test-report-r11-request-validation-envelope-20261129.md](test-report-r11-request-validation-envelope-20261129.md)
> 收口；本文保留历史状态。

## 1. 范围与依据

本轮统一F/G FastAPI请求体验证错误为契约400，修改限`fg_api.py`、专项测试及
开发文档。

依据：

- F/G内部接口ErrorEnvelope与INVALID_REQUEST状态。
- FastAPI默认422及validation detail会回显输入结构。
- R11协议错误必须稳定、可机器处理且不泄露数据。

## 2. 修复问题

缺失JSON body、畸形JSON和顶层数组等错误此前由FastAPI返回422，并带与冻结错误
信封不同的detail结构；某些validation detail可能包含输入值。

## 3. 实现

- `fg_api`注册RequestValidationError handler。
- 当时固定返回HTTP 400及INVALID_REQUEST，但仍包含后续已移除的`stage/detail`。
- 不包含异常文本、Pydantic validation errors或输入回显。
- 只作用于F/G app；原生D/E/E接口既有422语义不变。

## 4. 验证

专项及相邻边界：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_request_validation_errors tests.test_fg_boundary tests.test_fg_json_request_integrity
```

结果：12项通过。覆盖缺失body、未闭合JSON、顶层数组，响应不含注入的private文本。

当前完整非pytest回归：

58个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`192/192` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批不改变业务Schema校验错误和HTTP状态优先级，只覆盖FastAPI层请求体解析。
- 真实代理/网关、Go客户端及生产ErrorEnvelope兼容未在本机联合验收。
- pytest风格矩阵未执行；本机无Go工具链。
- R11整体继续保持开发中。
