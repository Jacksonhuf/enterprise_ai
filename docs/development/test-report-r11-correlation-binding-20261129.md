# R11 关联上下文委托绑定测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮为直接执行、同步和异步服务执行增加correlation_context与可信委托绑定校验，
修改限`fg_support.py`、`fg_api.py`、`fg_service_invoke.py`、专项测试及开发文档。

依据：

- `Correlation`的turn_id/application_release_id字段。
- PrincipalContext中的可信application_release_id与turn_id。
- G1默认拒绝和请求体不得提升授权的原则。

## 2. 修复问题

此前只校验关联字段类型/长度，未比较可信委托。持有有效服务身份和委托的调用方可
在跟踪字段中伪造其他turn/release；关联字段虽然不用于授权，但可能污染审计追踪。

## 3. 实现

- 新增`validate_correlation_binding`：
  - 仅当principal_context已含turn_id/application_release_id时进行绑定比较。
  - 请求同名值必须完全匹配，否则AUTHORIZATION_DENIED。
  - 委托未提供这些字段时保持兼容，不推断或补造。
- 在直接执行首次资源授权后、服务执行service.invoke授权后调用；错误发生在
  D状态写入、服务查询和业务派发前。
- assistant_message_id/tool_call_id仍只校验格式和长度，不冒充可信授权字段。
- 关联字段继续只用于追踪，不作为独立权限依据。

## 4. 验证

专项及受影响回归：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_correlation_binding tests.test_fg_service_execution_contract tests.test_fg_direct_execution_contract tests.test_fg_context_receipt_preconditions tests.test_fg_integrated_orders_core
```

结果：15项通过。新增2个绑定单元测试及直接/服务HTTP各1项，覆盖匹配、委托无字段、
伪造turn和伪造release；错误路径不调用D或E业务执行。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批防止请求体与已签发委托的关联值冲突，不替代真实G1身份、JWT、撤销或轮换。
- 委托未包含的可选关联字段只能做格式校验，不能提升为可信字段。
- 真实Go/D/E双进程与A–E全链未在本机运行，CI仍需按同一head验证。
- pytest风格事故矩阵未执行；本机无Go工具链。
- R11整体继续保持开发中。
