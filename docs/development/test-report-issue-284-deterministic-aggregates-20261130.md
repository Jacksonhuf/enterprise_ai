# Issue #284无LLM确定性多步降级（2026-11-30）

## 背景

有界PLAN已经支持模型生成2–3个子步骤，但本地联调和演示经常没有商业模型密钥。
此前确定性演示只做单次调用，无法回答订单比较，也不能把目标数量与BOM缺口串起来。

## 实现

### 订单紧迫度比较

对最多3个显式订单号分别发起`RELATIONAL_SEMANTIC_QUERY`：

- 每单必须经过D1校验和D3证据；
- 按`requestedDate`排序，同日再按`orderPriority`；
- 返回所有查询执行号和证据引用；
- 少于两单可比较时返回受控EMPTY。

示例：

```text
SO1001 和 SO1002 哪个更急？
→ 按要求交期和优先级，SO1001 更急
→ 2 个执行号 / 2 份证据
```

### 目标数量物料缺口

“SO1002 需求增加到350，缺哪些料？”执行：

1. 受控查询当前订单数量；
2. 计算增量，调用已发布加急插单场景服务；
3. 读取场景输出的BOM gaps，只展示缺口大于0的物料；
4. 合并订单查询和场景全部执行证据。

无缺口或订单不存在时不生成虚构物料，明确返回EMPTY。

## 验证

```text
test_demo.py: PASS 36 / ALL GREEN
unittest discovery: 419 tests / OK (skipped=3)
scenario acceptance:
  metrics/rules 64/64
  four scenarios 49/49
  console 34/34
  demo 36/36
ruff and compileall: passed
```

测试使用临时数据目录、受版本控制的CSV及本地上游SQL建库脚本，不依赖源码`data/`残留。

## 边界

- 这是无LLM时的确定性演示降级，不是模型质量验收；
- 尚不覆盖本周风险计数、成本方案比选和根因解释等其余题型；
- 未验证真实商业模型64题“至少8/10”、真实A/B/C、MySQL、多实例或联合UAT；
- Issue #284、R12、R19、R22继续保持开放。
