# R11 JSON 深度与内部服务门面测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮补齐有限JSON检查的嵌套深度和同步服务门面直接调用边界，修改限
`fg_support.py`、`fg_service_invoke.py`、JSON/缺值测试及开发文档。

依据：

- 标准JSON允许嵌套，但无限递归校验会触发RecursionError。
- 不信任的深层结构必须受控失败。
- 服务门面可能被HTTP之外的内部代码直接调用。

## 2. 实现

- `validate_finite_json_numbers`增加depth参数。
- 深度超过64层返回400 INVALID_REQUEST，不继续递归。
- 错误路径截断到256字符，避免超长路径放大响应。
- `execute_service_execution`在请求body对象检查后立即执行有限值校验，
  早于principal、服务授权和查询。
- NaN/Infinity及深度错误都不会进入D/E业务执行。

## 3. 验证

专项及受影响组合：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_json_request_integrity tests.test_native_json_integrity tests.test_fg_validation_fixtures tests.test_fg_service_execution_contract
```

结果：27项通过。新增65层嵌套测试及同步服务门面NaN arguments子场景；均返回
INVALID_REQUEST且不产生业务调用。

当前完整非pytest回归：

57个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`190/190` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 4. 边界与后续

- 64层是输入防护预算，不代表业务数据允许任意64层嵌套。
- 超大但层数浅的JSON仍由序列化/进程资源约束，当前未新增全局请求大小限制。
- 进程内其他模块函数仍需各自入口复核；本批仅补同步服务门面。
- 真实代理/网关和Go客户端未在本机联调。
- R11/R21整体继续保持部分交付。
