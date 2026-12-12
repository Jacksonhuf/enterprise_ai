# B2 指标与 E 服务路径约定

## 适用范围

`channel-replenishment` 可同时配置：

- B2 缺口指标（`chip-gap-metric` / `metric.shortage-qty.real`）与
  `cognitive_execute`；
- E 固定服务 `replenishment-gap@v1.1` 与 `cognitive_call_service`。

## 运行优先级

1. 指标已配置、A4 执行上下文可用且资源授权完整时，优先执行 B2
   `BASIC_METRIC`。
2. 指标上下文、资产、授权或执行发生 soft-fail 时，回退到 E
   `replenishment-gap` 服务。
3. 指标硬失败、服务越权或服务执行失败必须返回明确错误，不得用空答案或
   伪造结果替代。

## 缺口指标参数

`metric.shortage-qty.real` 的正式公式为：

```text
max(0, COALESCE(target_quantity, customer_orders.quantity) - inventory.available_qty)
```

- 传入 `target_quantity`：作为本轮的假设需求，必须为 1 至 100000 的整数。
- 未传 `target_quantity`：回退订单事实表 `customer_orders.quantity`。
- 证据必须保留 `order_quantity`、`target_quantity`、`demand`、
  `demand_source`、`available`、`gap` 和实际公式。

## 验收路径

- `TestValidationChatB2ShortageConsumesTargetQuantity`：验证指标消费目标量并保留
  需求来源。
- `TestValidationChatExplicitServicePathUsesReplenishmentGap`：关闭指标直执条件，
  验证 `cognitive_call_service`、G1 `service.invoke`、服务执行证据，以及撤权后的
  403。
- `TestValidationChatFallsBackWhenMetricContextNotReady`：验证指标 soft-fail 后回退
  E 服务。

来源区分：

- 指标结果证据包含 `target_asset_id`。
- E 服务结果证据包含 `service_ref.service_id=replenishment-gap` 和
  `step_executions`。
