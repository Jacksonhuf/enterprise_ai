# 认知资产工作台 V0.14 · 三人协作入口

**供应链 P2 联调入口**　演示包 2.0.0，B1 1.3.0。[发布与复验记录](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/supply-chain-P2-release.md) · [资产索引](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/supply-chain-P2-catalog.json) · [业务用例与期望结果 HTML](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/supply-chain-P2-business-cases.html)。先按业务域 `supply-chain` 和标签 `supply-chain-p2` 核对本版目录，再做编制和应用联调。具备完整本版权限时预期 32 项生效资产，C1 另查 4 个来源和 50 个资源。本机部署结果与团队环境独立核验。

V0.14　｜　工程对照 `23afa12d`　｜　编制协作契约 `0.14.0`　｜　三组并行、按结果验收

[接口核查与联调说明](接口核查与联调说明.md) · [业务决策与验收边界](业务决策与验收边界.md) · [编制编制 OpenAPI](workbench.openapi.json) · [38 组样本](workbench-cases.json)

**从本页直接开工。** 三位负责人各自复制对应的 Codex 提示词，独立安排实现顺序。工作范围以本页、三份开发说明和业务决策为准，按功能结果与验收证据交付。接口现状已集中核对，遇到新提交只检查影响范围。

**先选工作目录，再复制该行提示词。** 三个目录属于同一个 Git 仓库。下表给出主工作区的绝对路径。独立检出时以各自的 `git rev-parse --show-toplevel` 为根，整份文档的相对路径保持不变。

| 负责人及工作目录 | 复制给 Codex | 负责交付 | 本轮明确边界 |
|---|---|---|---|
| ① F/G　`C:\team-project` | [前端与权限](01_FG前端与权限_Codex.md) | Vue 工作台、Go 网关、应用层 F、G 身份策略与审计、共享联调协调 | 独占根目录前端和 Go 调用端。无权改两个 Python 提供方 |
| ② A/B/C　`C:\team-project\modules\ontologymodel` | [资产与资源](02_ABC资产与资源_Codex.md) | 目录、版本、专业资产、资源、映射、上下文、受控取数、初始化复核 | 独占本模块实现。按 G 契约接入本地校验点，不另定授权政策 |
| ③ D/E/F 接入　`C:\team-project\ontoexec` | [执行与 F 接入](03_DE执行与F接入_Codex.md) | D 单能力、E 固定服务、供 F 调用的服务端接口、回调客户端及执行证据 | 独占本目录。F 侧请求样本和适配建议交给①，页面、Go 编排和权限决策由①落地 |

**两个 F 的交接点**　编制时，浏览器 → ①网关 → ②受权编制接口 → 回执与精确版本回读。使用时，①应用取得②的 A4 受权上下文，按已确认来源组织一次结构化请求，③校验后分派给专业能力，按需调用②的受控接口，回传结果和证据供①解释。③按协议回调①核验身份与授权。保存知识无需调用 D/E。三人的目录划分不改变 A–G 的业务职责或部署架构。

## 一份原型、三份说明

原型与说明各维护一份。业务决策确定产品行为，接口核查记录实现和差距。编制 OpenAPI 及 38 组联调样本约定 B3.1 与 B1 引用的交换格式。其他类型依照专业定义及 J01–12 扩展契约，不能把五个操作当作整个工作台范围。

| 资料 | 谁读及如何使用 |
|---|---|
| [V0.14 完整原型](../../../modules/ontologymodel/docs/07-optimization/target-design/asset_workbench_v0_14.html) | 三人走读。内置记录仅验证交互，不能推导数据库字段、权限、状态或真实执行能力 |
| [F/G 开发说明](../../../modules/ontologymodel/docs/07-optimization/target-design/V0.14_FG前端与权限开发说明.md) | ①主读 F01–11、G01–04。②③看对应字段、错误和权限场景 |
| [A–E 开发说明](../../../modules/ontologymodel/docs/07-optimization/target-design/V0.14_ABCDE后端开发与优化说明.md) | ②主读第 2–4、6 节，③主读第 5 节及第 6 节的验收输入。共同维护同一份依赖解释 |
| [接口与联调验收](../../../modules/ontologymodel/docs/07-optimization/target-design/V0.14_前后端接口与联调验收.md) | 三人共读。第 2–6 节查语义、J01–J12 与示例，第 7–8 节查 L01–L12、变更归属和放行证据。评审结果由①汇总 |

## 设计与工程依据

1. 先读[根开发约束](../../../AGENTS.md)和[正式基线索引](../../00_current_project_baseline_index.md)，按索引读[蓝图](../../01-business-design/01_platform_blueprint_v1.2.md)、[能力目录](../../01-business-design/01_capability_catalog_v1.2.md)、[决策](../../01-business-design/01_decision_log_v1.2.md)、[产品](../../02-product-design/02_platform_product_design_v1.1.md)、[架构及第 15 章](../../03-architecture/03_platform_technical_architecture_consolidated_v0.3.md)、[技术参考](../../05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md)和[工程交接](../../06-handoffs/03_technical_architecture_handoff_v0.3.md)。涉及正式设计变更按[修订登记](../../03-architecture/03_baseline_revision_guide_v0.3.md)评审。
2. ①对照[F/G 接入任务](../../development/fg-abc-de-integration-plan.md)、[API 协作草案](../../development/fg-ae-contracts.md)及[运行联调路线](../../development/fg-de-integration-roadmap.md)。旧清单的 A4 只读范围仍适用于已有消费链，工作台编制增量须单独评审。
3. ②再读[模块约束](../../../modules/ontologymodel/AGENTS.md)、[模块索引](../../../modules/ontologymodel/docs/00_current_project_baseline_index.md)、[T04 导航](../../../modules/ontologymodel/docs/07-optimization/target-design/../T04_ABC优化成果总览与交付导航.md)、[目标设计目录](../../../modules/ontologymodel/docs/07-optimization/target-design/target-design-index.md)、[接口变更台账](../../../modules/ontologymodel/docs/07-optimization/target-design/../02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)与[A4 消费契约](../../../modules/ontologymodel/contracts/a4.context-bundle.consumer.v1.md)。T04 已归档原文保持原样。
4. ③再读[可信接入说明](../../../ontoexec/FG_INTEGRATION.md)、[运行兼容契约](../../../contracts/api/fg-ae-runtime-compat-v1.json)、[既有 API](../../../contracts/api/fg-ae-v0.3.json)与[异步增量](../../../ontoexec/contracts/fg_async_tasks.md)。对照实际服务入口、调用端、契约测试和已部署版本，区分内部、公开和演示接口。

确认的界面行为约束本轮产品交付。V0.14 不提升历史 OPEN、候选 API 或离线示例的权威。发现冲突时记录涉及的 CAP/DEC 或章节、J 编号、代码证据、影响和兼容方案。先继续无冲突的部分，涉及架构、正式语义、权限扩大、迁移或破坏兼容的部分待确认后再做。

## 已确认的协作方式

- **Q1 已更新**　同一租户内，每个有效登录用户都可以查看和编辑该租户的全部业务资产工作稿，不按作者、岗位或业务域另设工作稿授权。页面查看模式保持只读。新建、从正式版发起修订、受保护的引用、技术配置、审核、生效和执行继续独立鉴权。
- **Q2 已确认**　一般资产可凭名称、业务域与类型建稿。[术语 F04](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/interfaces.md#p3-术语与别名交接)保存即要求选择相关对象及名称来源。已开放的业务资产“保存”和“发布”分开验权。
- **Q3 已确认**　新组合采用[保守处理](业务决策与验收边界.md#L27)，保留不适用明细及旧契约。
- **验证边界**　[ABC 接口](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/interfaces.md)与 [D 接入](../../../ontoexec/docs/workbench-v0.14/interfaces.md)按实际装配核对。原型的版本切换仅保留在当前标签页。真实联调须持久化回读，并按 J12 分别验证配置和运行用途。

## 交付物和验收

| 主责 | 结果 | 共同验证 |
|---|---|---|
| ① F/G | F01–11、G01–04 对应的界面、Go 网关、身份治理、工作稿协作与运行解释 | 全部适用 L 项，特别是跨用户协作、受限引用、租户隔离、撤销与并发 |
| ② A/B/C | A01–03、B01–05、C01–04、I01 的身份、版本、专业内容、配置、受控数据与种子差异 | J01–11，L01–12 中的资产、数据、状态、上下文及依赖证据 |
| ③ D/E 与 F 接入 | D01、按需 E01 的可信接入、正式能力绑定、单次执行、服务和证据 | J01、J11–12，DE-V1 至 DE-V4 及 L07–08、L11 的执行结果、拒绝和回放 |

同一 Git 仓库的子目录共用工作树和索引，建议各自使用同版本完整检出，互不切换对方分支。以仓库根解析所有路径。每组交付改动范围、契约差异、实际命令、结果、脱敏证据、未验证项与回退方法。允许先拿同版样本独立开发，真实联调只按实际返回验收。涉及公共接口变更，由提供方与消费方按联调说明第 8 节协作。
