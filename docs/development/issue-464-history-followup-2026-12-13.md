# Issue #464 · 正式模型历史追问复用上轮证据

## 变更

- 扩大 `historyFollowUp` 白名单：覆盖「怎么算 / 如何计算 / 口径 / 公式 / 解释」等解释类追问。
- `priorAuthorizedEvidence`：除 `resources` 外，已授权助手轮次只要带 `execution_id` 或 `result` 即视为可复述证据（修复部分模型轮次 `resources` 未落库仍有执行证据的情况）。

## 验收

- 上轮 SO1002 缺口成功后，「你怎么计算出来的」允许无新执行作答（`AllowUnexecutedAnswer`）。
- 无上轮证据或未授权历史仍 fail-closed。
- 单测：`TestHistoryFollowUpAllowsCalculationExplanation`。
