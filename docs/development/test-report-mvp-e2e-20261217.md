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

## 对《27_测试总纲_三大类_20261127》的覆盖核查（2026-12-17 晚间追加）

**结论：该总纲没有全部测试、也没有全部通过。** 本节原始数据见
`docs/development/artifacts/mvp-final-20261217/out/plan_coverage_20261217.json`。

- **A 类 4 个场景**：4 个 D/E 场景服务和 4 条 F/G 真实提问均已执行；完整通过
  **0/4**。B 场景四项缺口/承诺日/置信度部分符合；A 场景仍按 180 计算，C 场景
  风险/供应商口径不符，D 场景承诺日为“待定”。
- **B 类 56 问 / 64 轮**：64/64 轮均真实执行（当前 D/E test-mode + 真实
  `deepseek-chat`）；API 状态为 **40 SUCCESS / 15 FAILED / 6 REFUSED / 3 EMPTY**。
  抽查发现 Q02 芯片属性未映射、Q07 安全库存口径错误、Q42 加班成本为空、Q49
  未按只读边界拒答、Q55/Q61 多轮拒答、Q64 上下文串台等，不能按 API SUCCESS
  写成 B 类通过。
- **C 类 77 条**：本轮执行 **51 条**（严格口径 40 通过 / 10 不符 / 1 部分），
  **26 条未执行**；旧设计脚本 31/31 通过，但严格探针发现 HTTP 状态、evidence
  格式、服务目录/发布状态和 service-definition schema 等差异。未执行项包括
  C3 E-06/E-08、C6 ES-03/ES-06、C7 CT-04、C8 AR-02/AR-07、C9 七项前端、
  C10 全部扩展性和 C11 全部演进项。

完整分组表、严格差异与测试前提见 HTML 报告第 9 节。第 1–8 节的“MVP 运行时
主链全部通过”仍然成立，但不能等同于该总纲 137 项全部通过。
