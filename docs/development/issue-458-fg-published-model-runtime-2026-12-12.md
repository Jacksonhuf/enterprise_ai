# Issue #458 · F/G 验收应用默认正式 LLM Runtime

## 变更

- 种子应用 `channel-replenishment` 默认 `model_id` 从 `validation-only` 改为 `deepseek-chat`（`applications.DefaultPublishedModelID`）。
- `validation-only` 保留为常量 `ValidationOnlyModelID`，仅由测试夹具 `UseValidationOnlyFixture` / `forceValidationOnlyModel` 显式启用。
- 修复 `newGovernedRegistry` 未绑定工具 `Parameters()`，导致正式模型拿不到 JSON Schema、工具组织失败。
- 正式 Runtime 首轮 `tool_choice=required`；Runtime prompt 注入发布资产/服务 ID，并忽略无计划的 `plan_step_key`。
- 写/读工具在派发前的参数/授权/上下文校验改为软失败（返回 tool error，不置 `OutcomeUnknown`），允许模型纠正后重试；派发后未知结果仍硬失败。
- 指标执行写入 `execution_ids`；不完整 continuation boundary 跳过保存，避免成功受控执行后活轮次被中断。
- `cognitive_execute` 资产上下文就绪态与 validation 路径对齐，接受 `READY` 与 `PROFESSIONAL_ONLY`。
- 新增单测：发布模型路径必须进入模型 Runtime（`Engine.Run`），并产生执行证据；软失败可重试。
- 预生产已热修验证：SO1002 经 `Engine.Run` 返回 `execution_id`（非 validation-only）。

## 预生产

已有 JSON state 不会自动改写种子；切流后需把当前发布的 `model_prompt.model_id` 更新为 `deepseek-chat`（或重新发布），并确认 `COGNARA_MODEL_CONFIG` / `COGNARA_DEEPSEEK_API_KEY` 可用。

## 验收

1. 应用发布 `model_id=deepseek-chat`。
2. 提问 SO1002 缺口问题时走模型工具组织，而不是仅正则 validation 分支。
3. 回答仍带 `execution_id` / 来源限制说明。
