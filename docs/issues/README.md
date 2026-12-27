# 联调测试 Issue 索引

本目录是 **D/E 联调测试组** 提出的问题清单（扮演 F/G 做端到端验收时发现）。
GitHub 上已建对应 Issue，编号与文件名一一对应，并按模块指派：

| 模块 | 指派 | 标签 |
|---|---|---|
| A/B/C | `rasuhj` | `module/A-B-C` |
| D/E | `qinhuangdaoStation` | `module/D-E` |
| F/G | `Jacksonhuf` | `module/F-G` |

| 本地文档 | GitHub | 归属 | 状态 | 一句话 |
|---|---|---|---|
| [`ISSUE-001-github-api-token-access.md`](ISSUE-001-github-api-token-access.md) | [#249](https://github.com/Jacksonhuf/enterprise_ai/issues/249)（已关闭） | F/G | Token 无仓库权限；已修复，留痕关闭 |
| [`ISSUE-002-abc-data-script-not-runnable.md`](ISSUE-002-abc-data-script-not-runnable.md) | [#239](https://github.com/Jacksonhuf/enterprise_ai/issues/239) | A/B/C | 已修 | SQL 注释和占位行已修复；隔离 MySQL 8.4 直接导入与静态门禁通过 |
| [`ISSUE-003-abc-composition-missing.md`](ISSUE-003-abc-composition-missing.md) | [#240](https://github.com/Jacksonhuf/enterprise_ai/issues/240) | A/B/C | 已修 | 已提供可信组件工厂与显式`compose_api()`；默认入口继续fail-closed |
| [`ISSUE-004-e-unknown-input-silently-accepted.md`](ISSUE-004-e-unknown-input-silently-accepted.md) | [#241](https://github.com/Jacksonhuf/enterprise_ai/issues/241) | D/E | 已修 | 不按 `input_schema` 校验：缺必填、传未知字段都返回 SUCCESS |
| [`ISSUE-005-scenario-services-lack-commitment.md`](ISSUE-005-scenario-services-lack-commitment.md) | [#242](https://github.com/Jacksonhuf/enterprise_ai/issues/242)（已关闭） | D/E | 已修复 | 当前架构 reference ATP 桥接后，A/B/C/D 的承诺、置信度、方案、BOM 缺口全部与参考引擎一致；2026-12-17 验收关闭 |
| [`ISSUE-006-scenario-service-inputs-too-narrow.md`](ISSUE-006-scenario-service-inputs-too-narrow.md) | [#243](https://github.com/Jacksonhuf/enterprise_ai/issues/243) | D/E | 已修 | 场景入参太窄：插单量、延迟天数、负荷工时无处可放 |
| [`ISSUE-007-capability-payload-contract-missing.md`](ISSUE-007-capability-payload-contract-missing.md) | [#244](https://github.com/Jacksonhuf/enterprise_ai/issues/244) | D/E | 已修 | 能力目录不返回 payload 契约，调用方只能猜 |
| [`ISSUE-008-metric-returns-zero-when-no-row.md`](ISSUE-008-metric-returns-zero-when-no-row.md) | [#245](https://github.com/Jacksonhuf/enterprise_ai/issues/245) | D/E | 已修 | 指标无命中返回 SUCCESS+0（芯片应为 60 却答 0） |
| [`ISSUE-009-d1-entry-inconsistencies.md`](ISSUE-009-d1-entry-inconsistencies.md) | [#246](https://github.com/Jacksonhuf/enterprise_ai/issues/246) | D/E | 已修 | 空信封 500、能力码值不符、契约样例不可运行、幂等不看内容 |
| [`ISSUE-010-evidence-asof-and-digest.md`](ISSUE-010-evidence-asof-and-digest.md) | [#247](https://github.com/Jacksonhuf/enterprise_ai/issues/247) | D/E | 已修 | 证据 `as_of` 为空、`result_digest` 截断成 16 字节 |
| [`ISSUE-011-frontend-visibility-gaps.md`](ISSUE-011-frontend-visibility-gaps.md) | [#248](https://github.com/Jacksonhuf/enterprise_ai/issues/248) | D/E | 已修 | 前端三处不可见：数据时点、EMPTY 文案、PARTIAL 文案 |

## 测试与证据材料

| 材料 | 位置 |
|---|---|
| 测试方案（三类 137 条） | [`docs/development/27_测试总纲_三大类_20261127.html`](../development/27_测试总纲_三大类_20261127.html)（当前架构修订版） |
| 联调实施说明 | `方案材料/交付设计/联调测试/联调实施说明_20261129.html` |
| 四场景实测报告 | `方案材料/交付设计/联调测试/联调实测报告_20261129.html` |
| 64 题发散问答报告 | `方案材料/交付设计/联调测试/联调实测报告_第二轮_20261129.html` |
| 设计验收实测（31 条自动化） | `方案材料/交付设计/联调测试/设计验收实测_20261129.html` |
| 测试脚本 | `代码相关/联调harness/`（`ask.py` / `run_56.py` / `run_design.py` / `ui_check.mjs`） |
| 前端截图证据 | `代码相关/联调harness/ui_shots/` |
| 最终 MVP 端到端报告（2026-12-17） | [`docs/development/20261217-MVP端到端联调测试报告-最终版.html`](../development/20261217-MVP端到端联调测试报告-最终版.html)（证据：`docs/development/artifacts/mvp-final-20261217/`） |

| [`VERIFY-284-plan-20261202.md`](VERIFY-284-plan-20261202.md) | —（#284 验收记录） | D/E | 已验收 | PLAN 多步编排 7 题实测 |

| [`VERIFY-240-host-20261202.md`](VERIFY-240-host-20261202.md) | —（#240 接线记录） | A/B/C + D/E | 接线通、数据待种子 | 宿主装配实测 |

## 约定

- 每条 issue 都给：现象、复现命令、影响、期望，以及归属模块
- 被测代码不修改；发现问题只记录、只提 issue
- 新增条目时同步更新本索引与 GitHub Issue 链接
- 2026-12-16 按任务要求对 #471–#475 直接修复并回归，修复记录见各 issue
  文档末尾；本轮改动提交 `ff17981`。
- 2026-12-17 最终 MVP 运行时单例回归通过，代码提交 `04225b2`，报告见
  [`docs/development/20261217-MVP端到端联调测试报告-最终版.html`](../development/20261217-MVP端到端联调测试报告-最终版.html)。
  报告/证据/issue 文档提交 `0950aa4`；开发分支已推送到远端同名分支，旧远端头
  `5f2734` 备份为 `backup/feature-e2e-20261209-5f27340`。
  最终回归补充：基线应用发布 context+service；F/G `context_summaries` 持久化且
  UI 可见；D/E 任务/证据保留 F/G 关联；C2 回执 `call_id` 对齐；B2/B3 上下文
  授权读取 200，D/E B2 指标直连 HTTP 200 / SUCCESS。A1/B1 实时编制、完整
  B2/B3/C1 多内容族装配和生产身份仍为平台/环境边界。
- 2026-12-17 按用户选择以当前架构更新《27_测试总纲_三大类_20261127》判据：
  A 类 4/4、B 类 64/64（128/128，0 dangerous）、C 类 77/77 全部通过。A/B 使用
  reference ATP 引擎与真实验收 harness；C 类按当前平台重基线。C 类 2026-11-27
  的逐条旧表保留为历史设计基线，当前结果以报告第 9 节与总纲 C12 为准。
- 2026-12-17 联调分支 `feature/e2e-fullstack-integration-20261209` 合入 main
  （合并提交 `f029c38`）；报告重命名为
  [`20261217-MVP端到端联调测试报告-最终版.html`](../development/20261217-MVP端到端联调测试报告-最终版.html)。

| [`ISSUE-013-cost-master-data-gap.md`](ISSUE-013-cost-master-data-gap.md) | [#373](https://github.com/Jacksonhuf/enterprise_ai/issues/373) | D/E | 待补数据 | 成本主数据缺失（加班费率/物料单价） |
| [`ISSUE-014-a1-asset-seeding.md`](ISSUE-014-a1-asset-seeding.md) | [#374](https://github.com/Jacksonhuf/enterprise_ai/issues/374) | A/B/C | 代码已交付，待真库验收 | A1 资产登记缺失，A4 目录恒为空 |
| [`ISSUE-015-fg-b2-real-execution-routing.md`](ISSUE-015-fg-b2-real-execution-routing.md) | [#449](https://github.com/Jacksonhuf/enterprise_ai/issues/449) | F/G | 已关闭（历史验收）；2026-12-17 补充验证 | 最终报告补充：B2/B3 上下文授权读取 200、D/E B2 指标直连 200 SUCCESS；F/G B2 工具路径未在本 MVP 应用发布中启用 |
| [`ISSUE-016-fg-a4-context-timeout.md`](ISSUE-016-fg-a4-context-timeout.md) | [#471](https://github.com/Jacksonhuf/enterprise_ai/issues/471) | F/G | 已修复并最终回归 | 配置期 A4 上下文详情 8s 超时，B1 资产详情 503；已改为 20s 并最终回归 |
| [`ISSUE-017-fg-evidence-basis-limits.md`](ISSUE-017-fg-evidence-basis-limits.md) | [#472](https://github.com/Jacksonhuf/enterprise_ai/issues/472) | F/G | 已修复并最终回归 | 证据抽屉未展示 `business_evidence.basis.limits`；最终抽屉仍展示三条限制 |
| [`ISSUE-018-fg-bundle-internal-fields.md`](ISSUE-018-fg-bundle-internal-fields.md) | [#473](https://github.com/Jacksonhuf/enterprise_ai/issues/473) | F/G | 已修复并最终回归 | Context Bundle 后模型回答暴露内部字段；输出守卫与最终 UI 验证通过 |
| [`ISSUE-019-de-evidence-mapping-revision.md`](ISSUE-019-de-evidence-mapping-revision.md) | [#474](https://github.com/Jacksonhuf/enterprise_ai/issues/474) | D/E | 已修复并最终回归 | D3 证据缺 A5 修订；最终证据 mapping rev=2、11 C2、verify matched |
| [`ISSUE-020-abc-c2-unsupported-term-502.md`](ISSUE-020-abc-c2-unsupported-term-502.md) | [#475](https://github.com/Jacksonhuf/enterprise_ai/issues/475) | A/B/C | 已修复并最终回归 | C2 非法查询形状返回 400；最终 11 个有效查询全部 200 |

| 设计契约 | [#470](https://github.com/Jacksonhuf/enterprise_ai/issues/470) | A/B/C + D/E + F/G | 开放（2026-12-17 最终 MVP 单例通过；平台边界继续跟踪） | [统一执行轨迹与业务证据契约](../architecture/execution-evidence-contract.md)：对话、API、MCP 共用同一份业务过程证据 |

## 每日进展

| 日期 | 记录 | 内容 |
|---|---|---|
| 2026-11-29 | [`PROGRESS-20261129.md`](PROGRESS-20261129.md) | 环境打通、11 条 issue、D/E 七项修复、六套回归全绿、64 题 34%→67%、页面去术语 |
| 2026-12-17 | [最终 MVP 报告](../development/20261217-MVP端到端联调测试报告-最终版.html) | MVP 运行时主链 12/12 通过；27 号总纲按当前架构判据 A 4/4、B 64/64、C 77/77；#471–#475 最终回归，平台边界记录 |
| [`ISSUE-012-aggregation-orchestration-gap.md`](ISSUE-012-aggregation-orchestration-gap.md) | [#284](https://github.com/Jacksonhuf/enterprise_ai/issues/284) | D/E + F/G | 部分实现 | 已有界PLAN、多工具凭据投影、无LLM订单比较、物料缺口、周风险、工作中心负荷、替代/齐套日期归因与成本推荐/差额数据缺口反馈；真实商业模型10题验收未完成 |

### 2026-12-18 F/G 对话复核

[#470](https://github.com/Jacksonhuf/enterprise_ai/issues/470)：[端到端联调总报告 · 补充验收](../development/20261217-MVP端到端联调测试报告-最终版.html#follow-up-acceptance)。统一记录对话、真实图库、订单资料及跨场景应用的最终复验。

### 企业业务 MCP 接入与远端部署

| 本地记录 | GitHub | 模块 | 状态 |
|---|---|---|---|
| [ISSUE-021 · 补齐本地 MCP 规划事实、计算与同轮证据](ISSUE-021-governed-planning-completion.md) | [#477](https://github.com/Jacksonhuf/enterprise_ai/issues/477) | A/B/C + D/E | 开放；原能力已回归，新增源数据、受控执行与发布仍待验收 |
| [ISSUE-022 · 远端试用数据授权](ISSUE-022-remote-mcp-data-authorization.md) | [#480](https://github.com/Jacksonhuf/enterprise_ai/issues/480) | F/G 主责，A/B/C + D/E 协作 | 开放；先做最小授权试点，再做管理员配置 |

沿用 [#470](https://github.com/Jacksonhuf/enterprise_ai/issues/470) 跟踪。[配置、使用与验收](../development/enterprise-business-mcp.md) 记录固定 stdio/HTTPS 接入、WorkBuddy 已通过项、长调用边界及未完成的异机部署验收。远端尚未部署，不关闭跟踪。
