# R11 直接执行载荷分支测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮为直接执行Profile增加BASIC_METRIC/BASIC_RULE载荷分支，修改限
`fg_support.py`、直接执行测试夹具及开发文档。

依据：

- `ExecutionRequest`的MetricPayload/RulePayload。
- 现行Go Metric parameters与Rule rule_ref/inputs调用形态。
- R11拒绝未知字段和错误类型的要求。

## 2. 修复问题

此前payload只要求对象，空对象或任意未知结构可进入授权/D1，正式Metric/Rule
必填字段无法在兼容Profile入口失败关闭。

## 3. 实现

- BASIC_METRIC：
  - parameters必须为对象，最多64个属性，值只允许标量。
  - dimensions可选数组，单项1—128字符。
  - filters可选对象数组；每项必须有property、operator、value，operator仅
    eq/in，eq值为标量、in值为标量数组，禁止未知字段。
  - payload未知字段拒绝。
- BASIC_RULE：
  - rule_ref必须为1—128字符且以`rule.`开头。
  - inputs必须为对象，最多64个属性，值只允许标量。
  - payload未知字段拒绝。
- 为现行Go保留RulePayload中的rule_ref兼容；正式规则仍只声明inputs，差异OPEN。
- 所有错误返回INVALID_REQUEST，不进入资源授权/D派发。

## 4. 验证

专项：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_direct_execution_contract tests.test_fg_context_receipt_preconditions tests.test_fg_integrated_orders_core
```

结果：10项通过。直接执行非法矩阵累计覆盖Metric缺parameters、嵌套参数、错误
dimensions、错误filters、eq/in值不匹配、未知字段，以及Rule必填/前缀/未知字段
、inputs嵌套对象和65项超量输入等18类载荷子场景。

当前完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`185/185` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- RulePayload.rule_ref兼容扩展尚未写入正式OpenAPI，需联合版本化。
- 真实Go/C2双进程与商业Metric执行未在本机验收。
- pytest风格矩阵未执行；本机无Go工具链。
- R11整体继续保持开发中。
