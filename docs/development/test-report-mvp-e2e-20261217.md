# MVP 端到端联调测试报告（最终版，2026-12-17）

完整报告（HTML，含 25 步时序图、11 组逐步输入/输出/执行审查、UI 实拍）：
[test-report-mvp-e2e-20261217.html](test-report-mvp-e2e-20261217.html)

原始证据：`docs/development/artifacts/mvp-final-20261217/`

## 结论

**MVP 运行时主链验收 12/12 通过。** 最终示例使用基线应用
`补货缺口验收 449`、发布 `release_4816824ac99c5f96f1a0f3b8`、真实模型
`deepseek-chat`，问题为 SO1002 目标数量 350 的物料原始缺口。最终四行结果
`276.6 / 13.3 / 70 / 110` 与 MySQL 独立 SQL 对账一致；D3 证据
`mapping_revision=2`、11 条 C2 回执、`verify matches=true`。

## 本轮修复与补齐

- **F2**：基线应用已发布 `cognitive_get_asset_context + cognitive_call_service`
  版本，最终单例使用基线应用。
- **F4**：F/G 将 `context_summaries` 持久化到消息与 continuation；D/E 任务和
  D3 证据保留 `request_id / application_id / execution_namespace /
  application_release_id / turn_id / assistant_message_id / tool_call_id`；
  C2 trace 与 D3 回执 `call_id` 对齐。
- **F5**：UI 用结构化上下文摘要生成确定性业务化上下文范围，展示在主答案
  “口径与限制”、复制回答和证据抽屉顶部，不再依赖模型原文是否复述。
- **F1/F6 补充验证**：A4 Bundle 仍如实返回 `LIMITED / LOCAL_STRUCTURE /
  truncated`，缺失 B2/B3/C1 已被显式呈现；B2/B3 上下文授权读取通过；
  B2 指标在 D/E integrated 模式下直连执行 HTTP 200 / SUCCESS（gap=330）。
  C1 按 `a4.context-bundle.consumer.v1` 契约不是 consumer context root。
- **平台/环境边界**：A1/B1 实时编制依赖 PREPROD 宿主写授权、责任目录和
  本地身份桥；完整 B2/B3/C1 多内容族装配、生产 OIDC/JWKS 身份和 F/G 的 B2
  指标工具路径不在本轮 MVP 单例运行时验收范围。详见 HTML 报告第 7 节。

## 代码与证据

- 代码提交：`04225b2 fix(mvp): persist context limits and execution correlation`
- 报告/证据/issue 文档提交：`0950aa4 docs(e2e): 记录最终MVP端到端全通过报告与issue最终回归`
- 开发分支：`feature/e2e-fullstack-integration-20261209`
- 远端同步：开发分支已推送到 `origin/feature/e2e-fullstack-integration-20261209`；
  旧远端头 `5f2734` 已备份到 `backup/feature-e2e-20261209-5f27340`；main 未改动。
- 最终执行：`exe_62c972bee2ab4f888bdc3200a426c7bd`；证据
  `evd_f039cc75c628473c9a6f438b47a7f1d2`
- 回归：Go runtime/applications 包、Go API 定向用例、前端 9 项单测与
  `vue-tsc`、D/E 定向用例与契约冻结、真实浏览器 E2E、独立 SQL 对账全部通过。

最终运行时间：2026-12-17 00:46:43–00:47:43（Asia/Shanghai）。
