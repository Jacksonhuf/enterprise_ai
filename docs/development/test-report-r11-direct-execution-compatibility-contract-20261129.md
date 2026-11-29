# R11 直接执行兼容 Profile 契约测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮补齐D/E FGX-06直接执行入口的兼容请求边界，修改限
`ontoexec/app/fg_api.py`、`ontoexec/app/fg_support.py`、专项测试及开发文档。

依据：

- `contracts/api/fg-ae-v0.3.json`的`ExecutionRequest`、`AssetRef`、
  `Correlation`与`ExecutionOptions`。
- 现行Go直接规则/指标调用和既有D/E兼容测试。
- R11未知字段、错误类型和输入边界要求。

## 2. 修复问题

直接路由此前直接读取body字段：

- 缺失/错误类型capability可能得到错误状态而非入口400。
- payload/target为数组时可能产生500。
- target与asset_ref同时存在时静默选择target。
- 未知字段、歧义目标和错误options/关联上下文未拒绝。
- 幂等键没有256字符上限。

## 3. 兼容Profile

- capability_type只允许BASIC_METRIC/BASIC_RULE。
- target或asset_ref恰有一个，asset_id为1—128字符。
- payload必须为对象。
- 可选preconditions仅允许1—128字符context_receipt。
- 可选execution_options仅允许max_rows、limit、timeout_ms的合法整数。
- 可选correlation_context仅允许已知request_id/turn/application/assistant/tool字段。
- 顶层未知字段与双目标拒绝；幂等键必须在授权/D派发前满足1—256字符。
- 为兼容现行Go，preconditions/correlation_context可省略，payload.rule_ref和
  asset_ref别名暂时保留；这些差异仍为OPEN，不升级为正式Schema。

## 4. 验证

专项及受影响回归：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_direct_execution_contract tests.test_fg_validation_fixtures tests.test_fg_execution_lookup_contract tests.test_fg_discovery_contract
```

结果：30项通过。新增3个测试方法覆盖18类非法请求、3类合法兼容Profile及
超长幂等键；非法请求不进入资源授权或D派发。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 兼容Profile不是正式`ExecutionRequest`冻结规范；`preconditions`、
  `correlation_context`、`payload.rule_ref`、target/asset_ref别名仍需联合
  版本化契约收口。
- BASIC_METRIC现已强制绑定当前主体、目标、EXECUTION_CONTEXT级别与有效期；
  内存receipt不替代持久化多实例回执。
- 本批不改变D执行控制、幂等摘要、执行日志或证据结构。
- pytest风格直接执行/重启矩阵未执行；本机无Go工具链，未执行Go编译和真实
  双后端矩阵。
- R11整体继续保持开发中。
