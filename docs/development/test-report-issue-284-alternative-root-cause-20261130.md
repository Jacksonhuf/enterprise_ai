# Issue #284 替代路线根因解释（2026-11-30）

## 范围

补齐确定性演示中的「为什么 A100 还能走替代路线」题型。使用现有受控能力，
不新增业务契约：

1. 查询 `BOMI_A100_1`，确认 A100 芯片 BOM 行及原物料；
2. 执行已注册规则 `rule.bom.alternative_allowed`，检查是否存在批准替代；
3. 按规则返回的替代料查询 `PLANT1` 库存。

三步分别保留执行号与 D3 证据；回答至少由 BOM、规则、库存三份证据支撑。

## 当前合成快照结果

```text
BOMI_A100_1 → COMP_CHIP_X1
已批准替代 → COMP_CHIP_X1_ALT，替代比例 1
PLANT1 可用 → 180
```

因此回答可以说明两条根因：替代关系已批准，替代料也有可用库存。回答同时明确
边界：具体订单能否全部覆盖仍需订单需求数量和替代配比，不能仅凭有库存就宣称
整单可替代。

规则未批准、BOM 缺失或库存缺失时分别返回可解释的否定、EMPTY 或 PARTIAL，
不伪造替代资格和数量。

## 边界

- 当前结果来自受版本控制的合成上游 SQL；
- 复用已有规则与库存能力，不建设平行替代引擎；
- 不代表真实 C2/G1 提供方或生产 UAT 已通过；
- 不关闭 Issue #284 的真实商业模型 64 题验收。

## 验证

定向演示测试覆盖：

- 路径标记为 `PLAN`；
- 返回 `COMP_CHIP_X1_ALT`、批准状态和可用量 180；
- 保留 3 份证据和 3 个执行号。

完整回归：

```text
test_demo.py: PASS 60 / ALL GREEN
unittest discovery: 419 tests / OK (skipped=3)
isolated scenario acceptance:
  metrics/rules 64/64
  four scenarios 49/49
  console 34/34
  demo 60/60
ruff (excluding pre-existing Body B008): passed
compileall: passed
```
