# R19 G1 obligations 下推 fail-closed 测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮修复G1 obligations无法下推时被跳过并继续执行的风险，修改限
`adapters_http`策略响应校验、`d1.apply_obligations`及专项测试。

依据：

- `ontoexec/contracts/g1_decision.schema.json`要求obligations可下推到访问层。
- 行级约束不能只在授权门口展示；无法应用时不得扩大数据范围。
- R19/R12要求真实权限语义，而非Mock形状通过。

## 2. 修复问题

原实现遇到未知obligation类型会忽略，遇到实体不存在属性会记录skipped后继续查询，
遇到不支持的已有过滤器operator也可能保持原条件。这可能导致行级约束被放宽。

## 3. 实现

- HttpAuthAdapter成功响应通过g1_decision.schema.json校验。
- decision只能ALLOW/DENY；ALLOW必须带reason，obligations必须为数组。
- D层仅实现ROW_FILTER；未知类型、空/畸形scope、非数组允许值、不可下推属性及
  不支持的已有过滤操作符统一AUTHORIZATION_DENIED。
- 合法ROW_FILTER仍合并为in/eq过滤条件，不放宽原查询。
- 失败在业务查询前结束，不通过skipped降级继续执行。

## 4. 验证

新增4个obligations unittest并扩展真实TCP G1形状测试，obligations/真实TCP/Mock
适配器专项27项通过：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_obligations_fail_closed tests.test_fg_http_adapters_tcp tests.test_fg_http_adapters
```

完整非pytest回归：

```text
68个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 5. 边界与后续

- 当前D层只支持ROW_FILTER；COLUMN_MASK/ROW_LIMIT/TIME_WINDOW明确拒绝，不等同完整实现。
- 本机真实TCP G1夹具不是生产G1，范围规则、数据列和策略版本仍需真实联调。
- 未执行真实MySQL/多实例、TLS/代理或联合UAT；本机无pytest。
- R19/R12继续保持开发中。
