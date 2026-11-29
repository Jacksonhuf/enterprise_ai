# Issue #284 齐套日期根因解释（2026-11-30）

## 范围

补齐「齐套为什么是 7 号不是 6 号」题型。复用已发布场景服务
`svc.scenario.rush-insert@1.0.0` 的订单查询、成品库存、BOM 缺口与在途计算链，
不另建齐套引擎。

输出包含：

- 结构化承诺日期；
- 缺口物料、需求量、可用量与缺口量；
- `gaps_basis.earliest_arrival`；
- 场景链的全部执行号与证据。

## 当前合成快照结果

无指定订单时使用当前验证订单 `SO1002`：

```text
缺口物料：COMP_CHIP_X1
最晚非取消到货：2026-04-07
承诺日：2026-04-07
```

回答中的归因是：场景规则把齐套/承诺日取为“存在缺口子件的最晚非取消到货日”，
因此落在 7 号而不是 6 号。若日期或缺口依据缺失，返回 PARTIAL，不自行补日期。

## 边界

- 这是合成上游快照上的场景规则解释；
- 不将“到货日”扩大解释为实际质检完成、排产完成或发货日；
- 不等于真实 APS/C2 生产验收；
- 不关闭 Issue #284 的真实商业模型 64 题验收。

## 验证

定向演示测试覆盖：

- 复用 E 场景服务；
- 返回 `2026-04-07` 与 `COMP_CHIP_X1`；
- `gaps_basis.earliest_arrival` 为 `2026-04-07`；
- 保留至少 2 份证据和 2 个执行号。

完整回归：

```text
test_demo.py: PASS 78 / ALL GREEN
unittest discovery: 419 tests / OK (skipped=3)
isolated scenario acceptance:
  metrics/rules 64/64
  four scenarios 49/49
  console 34/34
  demo 78/78
ruff (excluding pre-existing Body B008): passed
compileall: passed
```
