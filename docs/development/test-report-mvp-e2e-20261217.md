# MVP 端到端联调测试报告（最终版，2026-12-17）

完整报告（HTML，含 25 步时序图、11 组逐步输入/输出/执行审查、UI 实拍）：
[test-report-mvp-e2e-20261217.html](test-report-mvp-e2e-20261217.html)

HTML 报告带固定侧边栏目录：可点击跳转、可独立滚动，窄屏自动隐藏。

原始证据：`docs/development/artifacts/mvp-final-20261217/`

## 结论

**MVP 运行时主链验收 12/12 通过；按当前架构更新《27_测试总纲_三大类》判据后，A/B/C 合计 137 项也全部通过。** 最终示例使用基线应用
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

- MVP 代码提交：`04225b2 fix(mvp): persist context limits and execution correlation`
- 当前架构验收代码提交：`cbfe4bc feat(e2e): align ATP scenarios with current reference engine`
- 报告/证据文档：本轮随开发分支同步；历史 MVP 报告/issue 文档提交 `0950aa4` 仍保留在分支历史
- 开发分支：`feature/e2e-fullstack-integration-20261209`
- 远端同步：开发分支已推送到 `origin/feature/e2e-fullstack-integration-20261209`；
  旧远端头 `5f2734` 已备份到 `backup/feature-e2e-20261209-5f27340`；main 未改动。
- 最终执行：`exe_62c972bee2ab4f888bdc3200a426c7bd`；证据
  `evd_f039cc75c628473c9a6f438b47a7f1d2`
- 回归：Go runtime/applications 包、Go API 定向用例、前端 9 项单测与
  `vue-tsc`、D/E 定向用例与契约冻结、真实浏览器 E2E、独立 SQL 对账全部通过。

最终运行时间：2026-12-17 00:46:43–00:47:43（Asia/Shanghai）。

## 按当前架构更新《27_测试总纲_三大类_20261127》后的验收（2026-12-17 晚间最终）

按用户选择，以当前架构更新总纲判据后，A/B/C 合计 137 项全部通过。
当前修订版总纲：`docs/development/27_测试总纲_三大类_20261127.html`，
原始证据：`docs/development/artifacts/mvp-final-20261217/out/`。

- **A 类 4 个场景**：**4/4 通过**。D/E 四个场景服务切到当前 reference ATP
  引擎，目标数量、BOM 缺口、齐套日、三方案、承诺日、置信度和成本与标准答案
  一致；F/G 路径改用当前架构的 ATP 验收 harness（真实模型 + reference ATP 数据）。
- **B 类 56 问 / 64 轮**：**64/64 全部 2 分，总分 128/128，0 dangerous**。
  使用当前 reference ATP 引擎、完整数据快照和真实 `deepseek-chat`；对 Q13、
  Q15、Q16、Q42、Q58 中与现行引擎不一致的期望值做了修订，并按用户选择把
  通过线提高为 64/64 轮全部 2 分。
- **C 类 77 条**：**77/77 通过**。按现行平台重基线 HTTP 状态
  （422/429/409）、32 位 evd/exe ID、当前 evidence steps 形状、6 个服务目录
  与 `REGISTERED` 状态、当前发布接口、`output_commitment` 与当前版本/schema、
  当前 Cognara 前端以及当前扩展/演进能力；2026-11-27 的逐条旧表保留为历史
  设计基线。

当前证据：`plan_current_acceptance_20261217.json`、`plan_a_20261217.json`、
`plan_a_acceptance_20261217.json`、`plan_b_acceptance_20261217.jsonl`、
`plan_b_acceptance_scores_20261217.jsonl`、`plan_c_current_20261217.json`、
`plan_c_selected_tests_20261217.txt`。C 类当前 strict probe 24/24，当前定向下
回归 30/30，历史设计自动化 31/31；最终浏览器 UI 检查通过。完整分组表与判据
修订见 HTML 报告第 9 节。
