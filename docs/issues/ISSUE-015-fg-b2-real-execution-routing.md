# ISSUE-015 · F/G 对话未触发真实 B2 资产执行

| 项 | 内容 |
|---|---|
| 收件人 | **F/G 责任人** |
| 提出方 | D/E 联调测试组 |
| 日期 | 2026-12-12 |
| GitHub | [#449](https://github.com/Jacksonhuf/enterprise_ai/issues/449) |
| 类型 | 能力缺口 |
| 严重度 | 高 |

## 现象

真实 B2 资产与 D/E C1 处理器已可用时，F/G 确定性对话仍走 `replenishment-gap` 演示服务，请求不带 `target.asset_id` / `BASIC_METRIC`。

## 修复方向（本仓）

1. `validation-only` 仅作显式测试/演示开关；正式验收应用默认使用已配置主要 LLM（如 `deepseek-chat`）组织意图。validation-only 分支仍优先 `cognitive_execute` → `POST /internal/v1/executions`（`capability_type=BASIC_METRIC`）。
2. 资产选择顺序：`COGNARA_B2_METRIC_ASSET_ID` → 发布 `AssetRefs`（A4 hex 优先）→ A4 Discover `B2_METRIC` → 遗留 `chip-gap-metric`。
3. 指标上下文非 READY / 不可用时软回退演示服务，避免打断既有联调夹具。
4. `cognitive_execute` 接受 A4 32 位 hex 资产 ID，不再写死 `chip-gap-metric`。

## 预生产注意

应用发布需包含 `cognitive_execute`，并对真实 B2 `asset_id`（如 `6e06968946e1884650d4a753851ec88d`）授予 `asset.context.read` 与 `execution.invoke`。可选设置环境变量 `COGNARA_B2_METRIC_ASSET_ID`。

## 验收

- 请求含真实 `target.asset_id` 与 `BASIC_METRIC`
- 证据/消息结果含 `target_asset_id`
- 真实 C1 快照下缺口与 D/E 一致（当前样板 `gap=180`）

## 最终 MVP 补充验证（2026-12-17）

- 最终报告：[`docs/development/test-report-mvp-e2e-20261217.html`](../development/test-report-mvp-e2e-20261217.html)；
  原始证据：`docs/development/artifacts/mvp-final-20261217/out/b2_metric_probe.json`、
  `professional_context_final.json`。
- B2/B3 上下文在授权测试应用下读取 200；D/E `DE_FG_DOWNSTREAM=integrated` 下
  B2 指标 `metric-shortage-qty` 直连执行 HTTP 200 / SUCCESS（SO1002 target 350，
  gap=330）；C1 按 consumer contract 不是上下文根（404）。
- 本轮最终 MVP 应用发布仍使用 `cognitive_get_asset_context +
  cognitive_call_service`，未启用 `cognitive_execute` / B2 资产引用；因此
  F/G 的 B2 指标工具路径不在本轮运行时单例内，作为平台边界记录在最终报告第 7 节。
- 状态：本 issue 保持历史关闭；后续若把 F/G B2 指标工具路径纳入验收，应单独跟踪
  应用发布、授权与 F/G 工具路由。
