# ① F/G 前端、应用与权限 · V0.14 开发提示词

当前本机演示使用供应链 2.0.0 和 B1 1.3.0。[本机发布记录](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/supply-chain-P2-release.md) · [F/G 业务用例与期望结果 HTML](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/supply-chain-P2-business-cases.html)。F 应用接入后按用例联调，页面中的期望留给验收方。

在 `C:\team-project` 打开 Codex，复制下方整个文本块。各组并行，按结果验收，负责人自行决定实现顺序。

```text
你负责认知资产工作台 V0.14 的 F/G 前端、应用与权限工作（第①组）。请完成本职责内的开发和验证。工作目录为 C:\team-project。先执行 git rev-parse --show-toplevel、git status -sb、git rev-parse HEAD。下文 R 是实际仓库根，主工作区为 C:\team-project。若为独立检出，所有路径按该根换算，不跳回他人的工作区。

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
供应链 P2 交接目录为 R/modules/ontologymodel/docs/07-optimization/workbench-v0.14。先读 supply-chain-P2-release.md，核对本机资产索引 supply-chain-P2-catalog.json。业务验收使用 supply-chain-P2-business-cases.html，期望结果仅供独立判定。先验 A4 业务域 supply-chain 和标签 supply-chain-p2，再验 C1 来源及资源。业务资产编辑发布先保存、待生效详情直接发布，分别验权和留证。前端按用户及应用实际范围查询，不能用样本替代接口。
工作台 0.14.0 为开发协作规格，五个操作只覆盖业务经验和 B1 精确引用，其余需求按专业定义实现。不得把样本测试成功表述为真实上线。

一、修改范围
本任务明确授权修改 R/frontend/ 内工作台相关 Vue 页面、组件、路由、请求与测试，以及 R/backend/platform/ 内配套 Go API、客户端、应用运行与权限审计测试。保留既有应用、服务、模型深链和其他调用方。只在三方确认后按约定同步根 contracts/api/ 中涉及的契约与联调说明的对应记录。你是共享资料的协调人，不能单方冻结。
不改 modules/ontologymodel/ 或 ontoexec/ 实现。②负责 ABC 的资产读写与本地鉴权，③负责 D/E 的服务端接入、执行及回调调用。①独占 F 的页面、应用任务组织、Go 消费端、G 身份和策略决策。浏览器仅访问 Go 网关。

二、应交付的结果
简要说明修改范围、依赖和成功标准后，完成本组全部已确认的目标。以下条目不规定开发先后。与其他组并行，遇到单项依赖未就绪仍完成其他独立目标。不得以提交计划、完成一个示例或做完接口检查代替开发交付。
对照 frontend/src/cognara 下 router.ts、api.ts、views/References.vue、views/OntologyWorkbench.vue、views/Governance.vue 和 backend/platform/internal/platform/api 中的网关、目录与治理入口。实现工作台请求和错误回显，保留 B1 旧接口。W01–38 形成消费方测试，特别验证 W28→W02、W03–09、W22、W27、W29–38。工作稿编辑不能依赖 can_create 或角色。受限目标显示占位且可原位保留，清理缓存中的旧名称。服务发现应用调用场景核对当前发布、已选服务及 service.invoke。

交付 F01–03、F08 的 B3.1 和 G01–02 及写前复核。把治理目录与应用消费选择器分开。按受权版本筛选、分页、统计和回读。统一显示已生效、待生效、已失效。v1 生效和 v2 待生效可并存，读取失败不能默认为待生效。登录人由服务端确定为新建 owner，编辑不换 owner。查看严格只读，授权修订生成工作版。B1 包导入、已导入内容浏览、树图详情联动、版本切换、标注与结构分离。@ 先对象再属性，保存精确引用。以预算经验验证空白起步、正文含引用、保存重开、修改、旧修订冲突和拒绝，只有写回执及重新读取可证明成功。未接通时明确不可用，隔离样本不得进入正式数据路径。

补齐 F04–10、G03–04，保持 F11 两页“待进一步优化”。按 F/G 说明第 4 节逐项核对。
- B2.2 直读和明细分开。直读展示表、字段、度量专属维度。明细列出授权属性候选与统计日期，保留缺值设置。避免重复填写口径或增加专业程序入口。
- B2.3 共用适用与判断表达式，关系选择可追踪，按位置限制引用，保留条件组合。不适用不直接判为满足。规则和步骤的 @ 均不得恢复“使用者提供”按钮。
- B3.2 单个分段视角、步骤性质、如何分析、结果命名、前序具体结果及歧义确认。无独立条件、筛选和参数按钮。另四类共用正文并按类别校验 27 个位置。引用变更、撤权、重排触发复核，缺项可暂存，不能自动生效或写业务数据。
- C1 资源和 A5 映射可按权新建、修订、深链带入上下文和返回。不能复制映射权威。G 校验列表、详情、引用、写入和取数，含用户与应用、用途、范围、撤权和审计。禁止内置账号、演示横幅与供应链专用分支。

复核 connectors/abc/client.go 的 GetContextBundle 和 adapters/runtime/assets.go、task_tool.go。只将已授权上下文、明确输入与可验证前序结果组织为单能力请求。专业文本作不可信数据，LLM 不决定身份、权限、口径或执行绑定。经内部接口调用③，按需接 E。分开展示拒绝、未就绪、未知、业务否定和证据。

三、契约与协作
依据接口核查报告和联调说明第 8 节交付相关 J 项。记录方法与路径、字段、身份和范围、精确版本、并发幂等、错误、回退与双方验证。共同使用编制契约和脱敏样本。其他专业接口由对应提供方和消费方联合对齐，不能单方面破坏已有接口。已确认的 Q1 和 Q2 不需重复征询。超出范围的语义、权限、架构或迁移变更按项目规则处理。
遵守各模块写入权威，不跨模块访问私库、Repository 或 ORM。不得覆盖他人改动，不改原型、历史基线和他组实现，不安装依赖、不启停外部组件、不操作真实数据库或初始化、不暴露凭据，不做 Git 暂存、提交、推送、切换分支或清理。并行开发中仅汇报本组差异。

四、验证与交接
在 frontend 目录核实并运行 npm run type-check、npm run test:cognara、npm run build。浏览器验证 12 个列表、新建/查看/编辑、键盘、空白和失败恢复。backend/platform 下按改动运行 go test ./internal/platform/api ./internal/platform/connectors/abc ./internal/platform/connectors/cognitive ./internal/platform/adapters/runtime 及受影响治理测试，先核对本机依赖，禁止自动安装。验证无正式修订权时直调正式写接口、跨租户、撤权、重复提交、超时和 409。结合 L01–12 验收，供应链业务数据纠错由②负责，不能阻塞通用界面开发。
最终按成果列出完成的任务号与 J/L、涉及文件和关键函数、契约差异、可复测请求或样本位置、测试命令与实际结果、未验证事项、回滚办法和交给另外两组的下一步。按原型、单测、提供/消费契约、真实 HTTP、持久化、真实组件和端到端分别标记 PASSED、FAILED 或 NOT_RUN。缺授权、绑定、依赖或环境时如实标记。最后核对 git diff --check、git status 和新增文件。
```
