# Issue #284 成本方案比较的数据缺口（2026-11-30）

## 范围

补齐「标准、加班、替代哪个划算」的确定性处理，但不伪造本地合成数据中不存在的
成本。编排依次执行现有能力：

1. `metric.wc.overtime_cost`：检查 `WC_SMT_01` 的加班时长和费率；
2. `rule.bom.alternative_allowed`：检查 A100 芯片替代是否批准；
3. `Inventory` 查询：读取 `COMP_CHIP_X1_ALT` 在 `PLANT1` 的可用量。

每步保留 D2 执行号和 D3 证据。最终状态为 `PARTIAL`，并显式标记
`comparison_available=false`。

## 当前合成快照结果

```text
加班：hours=4，rate=null
      缺失 work_centers.overtime_cost_rate
替代：COMP_CHIP_X1_ALT，Approved，PLANT1 可用 180
      缺失替代料采购/使用成本字段
标准：缺失标准方案额外成本口径
```

因此回答会说明三项不能可靠排序。不得将缺失费率或单价填成 0，也不得仅凭
替代料有库存就宣称替代方案更便宜。

同一成本证据链还覆盖另外两种问法：

- 「为什么推荐加班，不推荐替代」：拒绝确认推荐，因为加班费率与替代料成本均缺失；
- 「这两种差多少钱」：拒绝计算差额，并明确库存数量不能代替金额。

结构化结果中的 `comparison_available=false`、三项 `options`、`missing` 和
原始 `question` 对所有变体保持一致。

## 边界

- 这是数据契约缺口的受控反馈，不是成本比较功能已能在真实数据上验收；
- 生产计算需要财务/采购提供替代料成本，以及完整标准方案成本口径；
- 薪资、采购单价等敏感成本字段不得直接暴露给无权限用户；
- 本次不连接真实 C2/G1 或财务系统。

## 验证

定向演示测试覆盖：

- 路径标记为 `PLAN`；
- 返回三个方案且 `comparison_available=false`；
- 明确指出加班费率、替代料成本和标准成本口径缺失；
- 保留 3 份证据和 3 个执行号。
- 推荐题拒绝生成加班推荐，差额题拒绝生成金额差额。

完整回归：

```text
test_demo.py: PASS 96 / ALL GREEN
unittest discovery: 419 tests / OK (skipped=3)
isolated scenario acceptance:
  metrics/rules 64/64
  four scenarios 49/49
  console 34/34
  demo 96/96
ruff (excluding pre-existing Body B008): passed
compileall: passed
```
