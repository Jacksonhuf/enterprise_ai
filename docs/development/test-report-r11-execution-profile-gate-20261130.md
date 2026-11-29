# R11 正式 ExecutionRequest 差异漂移门禁（2026-11-30）

## 目的

正式 `ExecutionRequest` 与 D/E 当前兼容 Profile 已知存在差异，但此前只有文字登记，
合同或校验器变化可能静默扩大兼容范围。本轮增加机器门禁，固定双方样例、允许差异和
归一化结果，不改变运行时 API。

## 已冻结差异

- 正式请求要求 `target`；现行 Go 兼容调用使用 `asset_ref` 别名；
- 正式 RulePayload 只声明 `inputs`；现行兼容 Profile 强制 `rule_ref + inputs`；
- 正式请求要求 `preconditions`；现行兼容 Profile 允许省略；
- 正式请求要求完整 `correlation_context`；现行兼容 Profile 允许省略。

门禁同时验证：

- 正式 V0.3 样例通过正式 Schema；
- Go 兼容样例通过 D/E 兼容 Schema；
- 正式 RulePayload 在当前兼容 Profile 中因缺少 `rule_ref` 被明确拒绝，避免误报已兼容；
- 对 `asset_ref`/`rule_ref`/上下文做固定归一化后，结果重新满足正式 Schema。

实现为 `scripts/validate-fg-execution-profile.py`，使用 `referencing.Registry`
解析合同内部 `$ref`。`make check-de` 在运行 D/E 测试前强制执行该门禁；新增一项
subprocess 回归防止脚本被移除或输出漂移。

## 验证

```text
scripts/validate-fg-execution-profile.py   PASS
test_fg_execution_profile_contract.py      PASS
ontoexec full pytest                       727 collected, PASS
```

## 边界

该门禁只冻结当前已知差异，不把兼容 Profile 宣称为正式 V0.3，也不擅自改变 Go 载荷。
正式 `preconditions/profile/rule_ref` 仍需联合冻结后再决定迁移或双版本方案；R11
继续保持开发中。
