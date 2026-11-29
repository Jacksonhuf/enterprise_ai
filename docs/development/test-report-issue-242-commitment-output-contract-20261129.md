# Issue #242 场景承诺输出契约（2026-11-29）

## 背景

四个ATP场景服务已经计算并提供承诺、BOM缺口、候选方案和参考引擎计算依据，但这些
字段未进入服务定义的 `output_mapping` / `output_schema`，调用方无法从契约判断它们
是否必须存在。

## 实现

每个场景服务输出现在显式要求：

| 字段 | 必需内容 |
|---|---|
| `commitment` | `date`、`type`、`confidence`、`risk` |
| `gaps` | 每项 `item`、`required`、`available`、`gap` |
| `options` | 每项 `name`、`date`，`cost` 可为null |
| `gaps_basis` | `base_qty`、`fg_available`、`produce_qty`、`total_gap`、`earliest_arrival` |

原有业务字段继续保留。`_upgrade_scenario_defs` 对旧定义幂等补充映射和Schema，并在保存后
恢复原 `PUBLISHED` / `DEPRECATED` / `RETIRED` 状态。

`commitment` 的置信度限制为0–100整数；`earliest_arrival` 明确允许字符串或null。
输出缺少必需字段时由 `validate_service_output` 返回 `EXECUTION_ERROR`，不静默成功。

## 验证

新增2个unittest：

- 四个旧场景定义均补全字段、保存并保留发布状态；
- 完整输出通过Schema，缺少 `gaps_basis` 被拒绝。

隔离场景验收新增12项断言：

```text
metrics/rules: 64/64
four scenarios: 49/49
console: 34/34
demo: 25/25
unittest discovery: 419 tests / OK (skipped=3)
ruff, compileall, git diff --check: passed
```

真实场景A仍返回缺口160，B超量280/延期代价14.4，C在途日期04-07/提前期8.96，D产能
14.4h且加班费率缺失，原有数值未回退。

## 边界

- 数据仍为版本控制的合成CSV；
- G1/C2为本地Mock/受控能力；
- 实际参考引擎、真实A/B/C、MySQL、多实例和联合UAT未执行；
- 承诺日、置信度与风险算法的产品确认仍开放；
- Issue #242不关闭，R12/R19/R22状态不变。
