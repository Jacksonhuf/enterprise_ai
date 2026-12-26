# ② A/B/C 资产、资源与后端优化 · V0.14 开发提示词

在 `C:\team-project\modules\ontologymodel` 打开 Codex，复制下方整个文本块。各组并行，按结果验收，负责人自行决定实现顺序。

```text
你负责认知资产工作台 V0.14 的 A/B/C 资产、资源与后端优化（第②组）。请完成本职责内的开发和验证。工作目录为 C:\team-project\modules\ontologymodel。先执行 git rev-parse --show-toplevel、git status -sb、git rev-parse HEAD。下文 R 是实际仓库根，主工作区为 C:\team-project。若为独立检出，所有路径按该根换算，不跳回他人的工作区。

先读 R/AGENTS.md、本目录适用的 AGENTS.md、R/docs/00_current_project_baseline_index.md 及其指定的业务、产品、技术、工程和交接基线，再读 R/docs/07-optimization/asset-workbench/README.md 中本组专项依据。
设计目录 T = R/modules/ontologymodel/docs/07-optimization/target-design。逐项读取以下四个输入并对照源码、Schema、真实调用链和测试。
- T/asset_workbench_v0_14.html
- T/V0.14_FG前端与权限开发说明.md
- T/V0.14_ABCDE后端开发与优化说明.md
- T/V0.14_前后端接口与联调验收.md
若分支缺资料，列出具体缺项并继续可独立核实的工作。以正式设计、已批准契约和对应版本代码分别说明目标、兼容边界、实际能力。不要把原型示例和建议 JSON 视作上线事实。

统一核查已完成。以当前检出的代码对照 23afa12d 的证据，仅复核有变化的相关项。另读 R/docs/07-optimization/asset-workbench/ 中以下四份文件。
- 接口核查与联调说明.md
- 业务决策与验收边界.md
- workbench.openapi.json
- workbench-cases.json
业务决策已更新，按以下结果开发。
Q1　所有同租户的有效登录用户都能查看和编辑本租户全部业务资产工作稿，创建者、岗位、业务域和有无新建权限均不限制该操作。查看界面保持只读，点击编辑后允许保存。编辑不能更改责任人，保留实际修改人与并发审计。未登录、会话失效、跨租户仍拒绝。创建、正式版修订、审核、启停、引用目标及数据与执行权限独立。不可因单个目标受限而阻止其他正文的读写。
Q2　一般资产可凭名称、业务域与类型建稿。B2.1 保存前须先选对象，再从该对象、其数据属性或关联生效指标中选名，禁止手填。定义可空。工作稿跨会话回读，正式校验不放宽，工作稿不进入普通消费或执行。
Q3　按《业务决策与验收边界》P6-3 的已确认组合口径处理，保留 NOT_APPLICABLE 明细，不能直接判为满足。
供应链 P2 交接目录为 R/modules/ontologymodel/docs/07-optimization/workbench-v0.14。先读 supply-chain-P2-release.md，核对本机资产索引 supply-chain-P2-catalog.json。业务验收使用 supply-chain-P2-business-cases.html，期望结果仅供独立判定。使用 package_v2 和 B1 1.3.0，旧包只作生成与历史回归。其他环境重新核对真实身份、审核、资源和部署。
工作台 0.14.0 为开发协作规格，五个操作只覆盖业务经验和 B1 精确引用，其余需求按专业定义实现。不得把样本测试成功表述为真实上线。

一、修改范围
M = R/modules/ontologymodel。仅修改 M/backend/src/cognitive_platform、M/backend/tests 相关代码与测试。经协议评审后只改 M/contracts 内本组拥有的契约。M/scripts/initialization/supply_chain 先做只读核对与不落库测试，样例修订按核准内容另行实施。根目录 Vue、Go 网关、G 决策和 ontoexec 均只读。本模块的 G 适配仅落实①确认的政策，不能自设放行。
主读后端说明第 2–4、6 节、M/docs/00_current_project_baseline_index.md 的 T04 交付、接口变更台账，M/contracts 中 INT-02、BE-02、BE-08/09/10、a4.context-bundle.consumer.v1 和各专业契约。A 负责统一身份、目录、关联、Mapping 和生命周期，B 写专业定义，C 写资源与受控运行配置。跨域走公开应用服务或 Port。

二、应交付的结果
简要说明修改范围、依赖和成功标准后，完成本组全部已确认的目标。以下条目不规定开发先后。与其他组并行，遇到单项依赖未就绪仍完成其他独立目标。不得以提交计划、完成一个示例或做完接口检查代替开发交付。
从 composition.py、authoring_rest.py、a123_service、a4_rest、a6_service、b3_model、b32_model、b32_service 复用已有能力。按 0.14.0 验 W01–38。B 持久化工作稿及引用，A 聚合管理视图。W29 空白工作稿不得直接传给 Registration 或 Experience。W30–34 验证同事补写、责任不变、旧窗口冲突和跨租户拒绝。W22、W37–38 仅返回 ref_id、position、redacted 占位，按原稿原修订原位置恢复既有引用，拒绝伪造或跨稿复用。提供可复测回执和持久化证据。

A01、A02、B01、B05 交付一条受权读写链。按新建主体确定 owner，编辑不易主。按授权和精确版本查询后分页、统计。分离消费与管理目录，A6 有效、停用和 A4 无事件登记分别对待，独立工作版与正式版可共存，缺证或故障不映射三态。不要强改 A6 旧枚举。支持 B1 版本包导入、受权浏览、关系和引用，保持原 TTL 权威，不在线编辑结构。以 B3.1 预算经验打通创建、带位置的引用与正文保存、回读、编辑冲突、重复请求和部分失败恢复。草稿与正式校验分开，不用虚构审核或正式必填值。正式数据模型或迁移尚未批准时，先交可测试的内部读写与兼容方案，明确真实持久化缺口。

以下各项分别留证。
a. C01–04、A03 与 J07–08、J10。连接、资源、结构快照、字段用途、A5 业务映射与 C2 激活各自维护。只保存 credential_ref。关系、图、文档按各自结构处理。按度量区分结果、维度、粒度、时间和贡献。保证旧结构不能发布、未激活不能取数。A5 唯一维护 Mapping，Ontop 故障不可回退任意 SQL。
b. B02–04 与 J05–06。术语冲突、指标直读与明细、适用与判断条件、组间逻辑和引用类型均可校验重读。用已有定义提取可证明的输入用途与结果键，缺失或多解才提示。比率、平均与去重无证明不得二次汇总。B2.2 不增加专业函数入口。检查 b2_rules.py 的 supports_hard_condition 和 test_t04_cr03_contract.py，区分组合放行和业务满足。NOT_APPLICABLE 不能默认为满足，组合政策未确认时报告差异并保留兼容行为。
c. B05 与 J09。四类分段正文和 B3.2 分别保留正式结构。引用按位置、用途、版本、适用范围和必要性保存。视角与步骤稳定 ID、输出标识、前序关系分开。系统只能根据唯一且语义兼容的候选给出依据，歧义由人确认，重排删除和换版要复核。旧多视角内容回读不丢失。B2.4/5 仅保留待优化范围。

A4 提供授权上下文与 Exact，供①组织任务，按 BE-08/10 等提供③所需的正式依赖和受控读取，绝不直接执行整篇 B3。对照原始 TTL、专业定义、实际资源、A5/C2 快照与已核实数据，独立复核 BOM 叶子需求量、预计可用、BOM 版本有效、库存满足和齐套六步。列清定义错误、数据缺项、能力未接入与设计缺口。不得按行业名特判、改预期迎合输出或把伪造样本当真值。

三、契约与协作
依据接口核查报告和联调说明第 8 节交付相关 J 项。记录方法与路径、字段、身份和范围、精确版本、并发幂等、错误、回退与双方验证。共同使用编制契约和脱敏样本。其他专业接口由对应提供方和消费方联合对齐，不能单方面破坏已有接口。已确认的 Q1 和 Q2 不需重复征询。超出范围的语义、权限、架构或迁移变更按项目规则处理。
遵守各模块写入权威，不跨模块访问私库、Repository 或 ORM。不得覆盖他人改动，不改原型、历史基线和他组实现，不安装依赖、不启停外部组件、不操作真实数据库或初始化、不暴露凭据，不做 Git 暂存、提交、推送、切换分支或清理。并行开发中仅汇报本组差异。

四、验证与交接
在 M 使用现有 Python 环境，让 PYTHONPATH 包含 M 和 M/backend/src。先核验测试依赖，再运行 python -m pytest -q backend/tests/unit/test_access_control.py backend/tests/contract/test_abc_composition.py backend/tests/contract/test_authoring_rest.py backend/tests/contract/test_a4_consumer_bundle.py backend/tests/contract/test_be07_a6_contract.py backend/tests/contract/test_be131_b3_contract.py。补测同目录 test_t04_c1_a5_structure.py、test_t04_c2_result_evidence.py、test_t04_b2_metric_source.py、test_t04_b2_rule_readiness.py、test_t04_cr03_contract.py、test_t04_b3_local_context.py 和新增端点。跳过会写真实库的测试并注明。和①③验 L01–12 相关项，覆盖非供应链两步方法、同租户协作、越权、故障及版本漂移。
最终按成果列出完成的任务号与 J/L、涉及文件和关键函数、契约差异、可复测请求或样本位置、测试命令与实际结果、未验证事项、回滚办法和交给另外两组的下一步。按原型、单测、提供/消费契约、真实 HTTP、持久化、真实组件和端到端分别标记 PASSED、FAILED 或 NOT_RUN。缺授权、绑定、依赖或环境时如实标记。最后核对 git diff --check、git status 和新增文件。
```
