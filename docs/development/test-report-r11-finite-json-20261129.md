# R11 请求 JSON 有限数值测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮强化统一D/E请求校验器的JSON数值边界，修改限`fg_support.py`、直接执行与
JSON完整性测试及开发文档。

依据：

- 标准JSON数字语法不接受NaN/Infinity。
- Python `json.loads`默认行为与Web JSON契约的差异。
- R11拒绝契约外输入及D不接收任意程序/数值的要求。

## 2. 修复问题

Starlette/Python可解析`NaN`、`Infinity`扩展。无最小值约束的number或开放对象
字段可能让非有限float进入服务参数、证据或D envelope。

## 3. 实现

- `validate_request_body`在任何Schema校验前递归遍历dict/list。
- 任一float非`math.isfinite`时返回400 INVALID_REQUEST。
- 错误detail.path仅记录数据字段路径，例如`payload/inputs/quantity`，不回显值。
- 检查位于认证后、资源授权及服务/D派发前；合法整数、有限浮点、布尔和null不变。

## 4. 验证

专项：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_json_request_integrity tests.test_fg_direct_execution_contract tests.test_fg_discovery_contract tests.test_fg_reference_validation_contract
```

结果：18项通过。覆盖发现limit=NaN、引用条目Infinity及直接Rule inputs NaN；
HTTP错误不调用D。

当前完整非pytest回归：

57个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`189/189` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批只拒绝非有限JSON数值，不改变合法浮点精度、业务范围或D1数值校验。
- 旧原生D/E写入口已另批接入同一有限值检查；非HTTP进程内调用仍需按各自入口复核。
- 真实HTTP代理/网关和Go客户端未在本机联调。
- pytest风格矩阵未执行；本机无Go工具链。
- R11整体继续保持开发中。
