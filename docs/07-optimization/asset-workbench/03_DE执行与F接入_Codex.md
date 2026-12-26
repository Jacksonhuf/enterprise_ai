# ③ D/E 执行与 F 服务端接入 · V0.14 开发提示词

在 `C:\team-project\ontoexec` 打开 Codex，复制下方整个文本块。各组并行，按结果验收，负责人自行决定实现顺序。

```text
你负责认知资产工作台 V0.14 的 D/E 执行与 F 服务端接入（第③组）。请完成本职责内的开发和验证。工作目录为 C:\team-project\ontoexec。先执行 git rev-parse --show-toplevel、git status -sb、git rev-parse HEAD。下文 R 是实际仓库根，主工作区为 C:\team-project。若为独立检出，所有路径按该根换算，不跳回他人的工作区。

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
供应链 P2 交接目录为 R/modules/ontologymodel/docs/07-optimization/workbench-v0.14。先读 supply-chain-P2-release.md，核对本机资产索引 supply-chain-P2-catalog.json。业务验收使用 supply-chain-P2-business-cases.html，期望结果仅供独立判定。通过 A4 获取精确版本和声明输入，核实 D 单项调用与执行证据。复杂算法留给后续 E，禁止按题号或物料编码分派。
工作台 0.14.0 为开发协作规格，五个操作只覆盖业务经验和 B1 精确引用，其余需求按专业定义实现。不得把样本测试成功表述为真实上线。

一、修改范围
X = R/ontoexec。只修改 X/app、X/tests 中相关代码和测试，以及评审通过后 X/contracts 中属于 D/E 的契约。本组承担面向 F 的可信提供方、回调调用端和接入验证。根目录 F 的 Vue、Go、LLM 组织和 G 授权决策归①，A4/A5、B 定义、C 资源和种子归②。根 contracts/api 的变更建议交①落笔。不得在 X 重建一套 F、G、ABC 服务。
主读后端说明第 5 节、联调说明 J01、J11–12、X/FG_INTEGRATION.md、R/contracts/api/fg-ae-v0.3.json、fg-ae-runtime-compat-v1.json、X/contracts 下 task_envelope、task_result、g1_decision、service_definition 及按需使用的 fg_async_tasks 契约。核对 M = R/modules/ontologymodel 的 contracts 下 A4 消费契约、BE-08、BE-10，尤其是受权知识与实际可执行依赖的区别。

二、应交付的结果
简要说明修改范围、依赖和成功标准后，完成本组全部已确认的目标。以下条目不规定开发先后。与其他组并行，遇到单项依赖未就绪仍完成其他独立目标。不得以提交计划、完成一个示例或做完接口检查代替开发交付。
负责 DE-V1 至 DE-V4 和 D01、按需 E01 全部交付。五个编制操作由①②实现，工作稿共享不得产生消费、执行或证据权限。核对 fg_support.invocation_purpose 的 application_turn 与 application_configuration，用当前发布、旧发布、未选服务、无调用权验证服务发现。现有 rules 和 integrated 模式分别验收。回归前核对 tests/conftest.py 默认 bootstrap，纯隔离测试进程设置 DE_SKIP_TEST_BOOTSTRAP=1，真实数据面仅在获准环境验证。向①给出服务端样本与回调证据，向②列出未绑定版本、输入、依赖和原因。

验证现有 POST /internal/v1/executions 和证据读取路径。先补充契约与负向测试，再修复职责内有证据的兼容缺口。核查受信服务、委托、用途、真实用户与应用、租户、范围、请求 ID、幂等键，不能信任请求体自报主体。覆盖鉴权回调不可用、撤权、同键不同载荷、版本漂移和证据读取越权。缺授权拒绝，拒绝不得伪装为业务否定。编制保存不调用 D 或 E。

D01 验证审核指标与审核规则。与②明确精确引用、输入用途与来源、时间范围、单位、结果键、粒度、可用切片及贡献依据。验证直读不可误汇总、缺证不返回零值、UNKNOWN 和 NOT_APPLICABLE 不变成满足。D 只接受结构化单能力任务，由专业执行方按受控接口处理。缺能力或语义不匹配时返回可解释的未就绪原因，不用名称映射替代正式绑定。不接收整篇 B3、任意 SQL、SPARQL、Cypher 或程序，禁止直接读取 ABC 私库。

以跨行业单能力测试和②核准的四项资产和数据验证物料齐套六步。由①拆分，③逐次检查正式输入与结果证据。尤其验证 S03 的需求/可用结果对齐、S04 行贡献与缺口、S05 准入和 S06 可选分支。前序来源不得仅按序号、同名或单位推断。缺依赖、版本冲突、不可安全合并时停止相关请求，禁止对样例硬编码。缺真实绑定就提供阻塞证据和最小改造建议，不宣称六步已通过。
仅有明确服务复用需求才做 E01 增量。核对 /internal/v1/services/discover、/internal/v1/service-executions、fg_service_invoke.py 的 execute_service_execution 与回执。服务用固定步骤、固定版本与授权渠道，B3 不依赖 E，不把失败切换到其他服务。

三、契约与协作
依据接口核查报告和联调说明第 8 节交付相关 J 项。记录方法与路径、字段、身份和范围、精确版本、并发幂等、错误、回退与双方验证。共同使用编制契约和脱敏样本。其他专业接口由对应提供方和消费方联合对齐，不能单方面破坏已有接口。已确认的 Q1 和 Q2 不需重复征询。超出范围的语义、权限、架构或迁移变更按项目规则处理。
遵守各模块写入权威，不跨模块访问私库、Repository 或 ORM。不得覆盖他人改动，不改原型、历史基线和他组实现，不安装依赖、不启停外部组件、不操作真实数据库或初始化、不暴露凭据，不做 Git 暂存、提交、推送、切换分支或清理。并行开发中仅汇报本组差异。

四、验证与交接
只在确认隔离且具备依赖的既有环境中，从 R 核对并执行 python scripts/validate-fg-contract-freeze.py 和 python scripts/validate-fg-execution-profile.py。核实隔离条件后运行 python -m pytest -q ontoexec/tests/test_compat_api.py ontoexec/tests/test_fg_contract_freeze.py ontoexec/tests/test_fg_boundary.py ontoexec/tests/test_fg_internal_routes.py ontoexec/tests/test_fg_a4_asset_resolver.py ontoexec/tests/test_fg_direct_execution_contract.py ontoexec/tests/test_fg_evidence_contract.py，并补充受影响测试。核查基点的 Makefile 中 check-de 会安装依赖且列有当前未找到的 test_fg_asset_context_contract.py。禁止直接执行带安装的目标，定向测试不能冒充完整检查，不自行删减门禁。交付 DE-V1 至 DE-V4、L07–08、L11 的实测结果，涉及 E 与异步时补验重放、证据权限和故障。
最终按成果列出完成的任务号与 J/L、涉及文件和关键函数、契约差异、可复测请求或样本位置、测试命令与实际结果、未验证事项、回滚办法和交给另外两组的下一步。按原型、单测、提供/消费契约、真实 HTTP、持久化、真实组件和端到端分别标记 PASSED、FAILED 或 NOT_RUN。缺授权、绑定、依赖或环境时如实标记。最后核对 git diff --check、git status 和新增文件。
```
