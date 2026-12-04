# 企业认知与认知服务平台------第三阶段技术决策与工程参考

> 文件名：`03_platform_technical_decision_and_engineering_reference_v0.3.md`\
> 版本：V0.3（2026-11-12；跨阶段业务决策链接/状态同步，工程参考沿用）\
> 文档状态：CURRENT_REFERENCE_BASELINE（技术决策按条目状态继承，未确认示例不冻结）；条目级状态以各节为准\
> 定位：第三阶段技术决策、方案演进、开发参考、工程示例、验证计划及OPEN知识库

## 第1章 文档定位及状态体系

### 1.1 职责

本文件保存技术架构为什么形成当前方案、讨论过哪些方案、哪些选择已确认、哪些被替代、Codex有哪些工程参考、哪些问题仍需详细设计或验证。它不代替： -
文档一：当前有效总体技术架构； -
文档二：第一、第二阶段正式基线修订指导； - 文档四：后续工作交接入口。

### 1.2 状态体系

**决策状态**：`CONFIRMED`、`CANDIDATE`、`PROPOSED`、`OPEN`、`REJECTED`、`SUPERSEDED`、`DEFERRED`。

**技术验证状态**：`NOT_STARTED`、`NOT_RUN`、`PLANNED`、`IN_PROGRESS`、`PASSED`、`FAILED`、`PARTIAL`。

**实施阶段**：`MVP`、`FUTURE_ITERATION`、`DETAIL_DESIGN`、`DEVELOPMENT_VALIDATION`、`PRODUCT_CONFIRMATION_REQUIRED`、`TBD`。

信息类型另分： - `DEV-REFERENCE`：Codex参考，不代表字段/代码冻结； -
`IMPLEMENTATION-TASK`：开发任务； - `VERIFICATION`：测试/验收计划； -
`HISTORY`：历史方案和否决原因。

### 1.3 确认判定

只有用户明确确认、整体确认、明确采纳，或明确授权按建议优化并确认的内容才列CONFIRMED。"作为参考""后续再研究""先搁置"不得扩大解释为采纳全部实现细节。

## 第2章 技术决策总索引

### 2.1 原有总体技术决策继承

  -----------------------------------------------------------------------------------------------------------------------
  编号/系列           状态                                主题                                                  验证
  ------------------- ----------------------------------- ----------------------------------------------------- ---------
  T-ARCH-01           CONFIRMED                           Python模块化单体、必要独立专业引擎                    NOT_RUN

  T-ARCH-02           CONFIRMED（策略）                   Semantica局部复用、公开API优先、必要薄封装            NOT_RUN

  T-ARCH-03A---03E    CONFIRMED                           Neo4j选择性图、稳定IRI、来源、离线加载                NOT_RUN

  03-C01---03-C07     CONFIRMED                           MySQL逻辑隔离、来源身份、离线图加载、无实时双写/CDC   NOT_RUN

  03-C08              SUPERSEDED（实现表述）              旧D跨源组合执行定义机制被后续D/F/E分工替代            ---

  T-ARCH-04A---04J    CONFIRMED                           Ontop/C2、A5                                          NOT_RUN
                                                          Mapping、OBDA配置、last-good、版本和查询边界          

  T-ARCH-04K---04N    CANDIDATE/HISTORY；部分SUPERSEDED   曾作为候选讨论基线，含旧D逐业务定义内容不再有效       ---

  ETC-01---06         CONFIRMED                           D统一任务外壳、专业载荷、单能力请求、F动态/E固定      NOT_RUN

  T-ARCH-05A---05D    CONFIRMED                           B2.2/B2.3专业权威、形式化、D执行及跨能力边界          NOT_RUN

  E-ARCH-05A---05D    CONFIRMED                           E1固定封装、E2注册版本依赖、E3渠道开放                NOT_RUN

  T-ARCH-06A---06C    CONFIRMED                           G1基本RBAC、双身份、数据范围和默认拒绝                NOT_RUN

  T-ARCH-07A---07D    CONFIRMED                           资产/服务/应用版本分权、动态有效版本解析和执行追溯    NOT_RUN

  T-ARCH-08A---08E    CONFIRMED（08E为分期原则）          A/D/E并行入口、上下文访问及权限分离                   NOT_RUN

  T-ARCH-09A---09D    CONFIRMED                           D3证据、G2关键事件及关联标识                          NOT_RUN

  T-ARCH-10A---10E    CONFIRMED                           模块化、MVP闭环、A统一访问/B内部内容接口              NOT_RUN

  ARCH-GATE-01---14   继承H03状态                         设计关口；部分架构方向已确认，页面/详细设计仍OPEN     混合
  -----------------------------------------------------------------------------------------------------------------------

**编号边界说明**：早期讨论曾出现一个未独立确认的`T-ARCH-05`标签，用于RAG与F
Runtime边界讨论；后续`T-ARCH-05A—05D`是B2指标/规则与D的确认决策，不得混淆。`T-ARCH-04K—04N`仅为候选基线，不得整体标为CONFIRMED。

**编号冲突特别说明**：第一阶段正式`01_decision_log_v1.2.md`已经占用DEC-019、DEC-020、DEC-021，分别对应"资产直接访问与认知服务并存""E域三项二级能力""认知服务分为基础与场景两类"。但part2中D专题也将三项不同内容标为DEC-019、DEC-020、DEC-021。两组内容不可合并，也不可在本次擅自重编号。D专题三项内容的设计状态仍为CONFIRMED，但其唯一决策编号标记为"编号冲突待用户核定"；后续引用必须用主题描述，不得单独引用DEC-019---021指代D专题。

### 2.2 第一阶段DEC-001---037继承

第一阶段`DEC-001—DEC-037`整体继承，不重新编号、不删除历史。重点： -
DEC-014：应用/Agent规划与D确定性执行分层，继续有效； -
DEC-015：D1/D2/D3三项能力结构继续有效，D1匹配对象按最新通用能力方向细化； -
DEC-016：历史上确认过逐业务执行定义关联机制，当前机制已SUPERSEDED； -
DEC-017/018：D不自由生成底层查询程序，业务推理解释由应用层承担； -
DEC-019---022：资产直接访问与E服务并存，E三项能力和固定服务边界； -
DEC-024---026：模板是配置蓝本；首期重点智能问数/企业知识问答；F与外部Agent边界； -
DEC-033---037：C1外部引用型资源、A5两类Mapping、D执行定义历史机制、E场景服务固定引用基础服务、资产版本默认消费与追溯。DEC-035的当前执行机制被后续D通用架构替代，但历史确认事实保留。

### 2.3 本窗口新增技术决策系列

以下按实际讨论专题归档。所有CONFIRMED均指用户确认的方向或原则，不表示Schema、版本和PoC已经冻结或通过。

-   **D技术专题三项决策**：part2原记录标签为DEC-019---021，用户明确确认；设计状态CONFIRMED，但编号与第一阶段正式DEC-019---021冲突，唯一编号待用户核定。后续只用主题描述引用，不得混用。
-   **D3结果/证据/错误原则**：CONFIRMED；无独立新增编号。
-   **E-05/E-06**：CONFIRMED；服务引用逻辑资产身份，每次调用解析最新正式有效且兼容版本并形成快照。
-   **RAG-01---09**：整体方向CONFIRMED；具体组件及C1/F集成OPEN/DEFERRED；WeKnora集成明确暂缓。
-   **B1-01---06**：CONFIRMED；模型包、TTL导入校验、版本及A5/C2衔接。
-   **AC-01---09**：CONFIRMED；实例IRI、资源身份、选择性图加载及来源。
-   **B2D-01---10**：CONFIRMED；指标/规则结构化表达及D衔接。
-   **D-API-01---10**：CONFIRMED（方向/契约层）；五类Payload示例不是冻结Schema。
-   **E-RUN-01---10**：CONFIRMED（运行契约方向）；固定步骤、依赖快照、Fail-fast。
-   **A-API-01---10**：CONFIRMED（逻辑接口层）；Discover/Get
    Context，路径/Schema OPEN。
-   **G-SEC-01---09**：CONFIRMED；最小身份、授权、实际数据范围和审计。
-   **ENG-01---10**：CONFIRMED；Python模块化单体、四层、模块依赖和数据所有权。
-   **TEAM-01---05**：CONFIRMED；模块负责制、前端独立协作、统一集成。
-   **ENG-DATA-01---08**：CONFIRMED；数据分层、MySQL/Neo4j/Ontop/RAG边界。
-   **ENG-SEC-01---08**：CONFIRMED；三类身份、凭据引用、环境注入、最小权限。
-   **ENG-INT-01---10**：CONFIRMED（接口方向）；专业接口、局部适配器、错误和契约。
-   **ENG-PREP-01---08**：CONFIRMED但按用途分层；01/03/04/06为架构约束，02/05为开发参考，07/08为工程验证要求。
-   **ENG-ENV-01---05**：CONFIRMED；双模式开发、Compose、统一目录和环境契约。
-   **ENG-OPS-01---06**：CONFIRMED +
    FUTURE_ITERATION；用户明确后置，不作为当前MVP重点。
-   **ENG-DEP-01---05**：CONFIRMED；单机Compose、三环境、持久化备份和基本非功能要求。
-   **F2-UI-01---08**：F2总体编辑器方向CONFIRMED；四组配置、PAGE-F2-01/02和原有边界继承第二阶段，用户进一步确认平台自研表单式编辑器及非执行性Reference
    Guidance。
-   **F3
    MVP收敛（无独立新编号）**：用户明确授权综合优化并确认；新应用版本发布后立即用于后续请求，保留基本多轮Session，不建设独立测试Runner、跨Session长期记忆或复杂快照。
-   **POC-PLAN-01---03**：末轮未获用户确认，PROPOSED；不得作为正式研发计划。

### 2.4 F3-01---12历史提案与最新MVP状态

F3-01---12来自早期F3详细Runtime建议，不能整体继承为当前CONFIRMED。后续用户要求F3
MVP简化，并明确授权综合优化确认，最新状态如下：

  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  编号    早期建议主题                                         最新状态                            当前有效处理
  ------- ---------------------------------------------------- ----------------------------------- -------------------------------------------------------------------------------
  F3-01   Application/Release/Session/Turn/Execution五层对象   SUPERSEDED/PARTIAL                  保留应用、版本、Session、Turn和执行关联的必要逻辑对象；不冻结完整五层数据模型

  F3-02   发布版本不可变、发布新版本                           CONFIRMED                           发布生成新版本并保留版本历史

  F3-03   Session创建时绑定应用发布版本                        SUPERSEDED                          发布新版本后，所有后续请求立即使用新版本，包括已有Session下一轮

  F3-04   资产版本按Turn解析                                   CONFIRMED（继承既有资产版本原则）   每次请求按当前有效且兼容版本运行

  F3-05   完整Turn级依赖版本快照                               SUPERSEDED/简化                     仅保留必要的实际应用版本、资产/服务版本及执行引用，不建设复杂快照平台

  F3-06   同一Session不同Turn可使用不同资产版本                CONFIRMED（由动态版本原则支持）     不锁定Session资产版本；保留实际版本引用

  F3-07   跨Turn版本一致性检查                                 DEFERRED                            后续迭代，不属于MVP

  F3-08   F管理Session/Turn，D3管理专业证据                    CONFIRMED                           F保存执行关联及证据引用，不复制D3完整证据

  F3-09   分层上下文/独立Context Builder/记忆管理              SUPERSEDED/简化                     MVP仅保留基本多轮对话和Session历史，不建设独立复杂Memory Manager

  F3-10   WeKnora作为检索服务、F管理会话与最终答案             CANDIDATE/DEFERRED                  F会话与最终答案职责保留；WeKnora实际集成暂缓，RAG组件未选

  F3-11   独立Application Test Runner及测试预览                SUPERSEDED                          MVP不单独建设测试功能；仅保留发布前配置合法性和依赖有效性检查

  F3-12   G1/G2/G4与F3协同                                     CONFIRMED（原则继承）               G1授权、G2关键事件、G4平台级运行治理；详细Schema仍OPEN
  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

早期F3-13页面建议（F3-01/02/03管理页）未获得PAGE编号或用户确认，保持PROPOSED，不纳入第二阶段正式页面。早期应用版本固定Session、复杂测试、长期记忆及复杂快照不得恢复为当前MVP设计。

### 2.5 验证编号索引

  ---------------------------------------------------------------------------------------------
  编号               主题                                         当前状态
  ------------------ -------------------------------------------- -----------------------------
  POC-SEM-01 / 01-A  B1 TTL、Semantica/RDF工具、Neo4j选择性图加载 NOT_STARTED/NOT_RUN

  POC-ONTOP-01       A5/C2/OBDA/Ontop语义查询及last-good          NOT_RUN

  POC-D-01           D统一任务、D1/D2/D3、权限、版本和证据        NOT_RUN

  POC-RAG-01         文档解析、检索、引用及权限过滤               NOT_RUN；组件未选，DEFERRED

  POC-GOV-01         双身份、数据范围和审计                       PROPOSED/NOT_RUN

  TV-03              A统一上下文                                  NOT_RUN

  TV-04              E/F协作                                      NOT_RUN

  TV-05              G1/G2权限、版本和审计                        NOT_RUN

  POC-PLAN-01---03   三级验证、沿用编号、优先关系型语义+D+G闭环   PROPOSED
  ---------------------------------------------------------------------------------------------

补充验证编号状态： -
`POC-SEC-01`：双身份传播与跨组件数据范围保护，`NOT_STARTED`；G-SEC方向虽已确认，验证尚未执行。 -
`POC-F-WK-01`：早期WeKnora文档检索集成验证，原为PLANNED；用户后续明确将WeKnora与C1/F集成暂缓，当前为`DEFERRED + NOT_RUN`。 -
`POC-RAG-01`：文档解析、检索、引用及权限过滤，`NOT_RUN + DEFERRED`，待组件选型和集成时机确定。 -
`POC-SEM-01-A`：Semantica/RDF工具导入与校验，`NOT_STARTED`。

## 第3章 技术决策详细记录

### 3.1 D技术决策一：D与专业执行组件职责分工（part2原标签DEC-019，编号冲突待核定）

-   **状态**：CONFIRMED；**验证**：NOT_RUN；**实施**：MVP/DEVELOPMENT_VALIDATION。
-   **确认内容**：D是统一通用确定性执行层，负责任务校验、能力分派、执行控制、调用协调和结果证据；专业查询语言编译、转换和引擎适配由专业执行组件承担；关系型语义查询由D接收受控IR，C2解释IR、生成SPARQL并调用Ontop，Ontop负责SPARQL到SQL转换及关系型访问；D不直接编译SPARQL/SQL/Cypher。
-   **选择理由**：D保持通用执行控制，专业模块封装技术复杂性，避免D扩张为万能执行层。
-   **OPEN**：IR语法、C2查询编译算法、权限下推、错误字段和性能。
-   **来源**：part2 L2539---2558及相邻用户确认Prompt。

### 3.2 D技术决策二：指标定义解析与执行模式判定（part2原标签DEC-020，编号冲突待核定）

-   **状态**：CONFIRMED；**验证**：NOT_RUN。
-   两种逻辑模式：`REGISTERED_METRIC`引用B2.2正式指标；`AD_HOC_AGGREGATION`在无匹配正式指标且符合基础聚合范围时使用受限聚合IR。
-   正式指标存在但未就绪、无权限或有歧义时，不得自动退化为临时聚合。
-   Metric Resolution是逻辑机制，不是新业务域或复杂指标引擎。
-   **OPEN**：匹配机制、表达Schema、就绪字段和精确请求结构。
-   **来源**：part2 L2559---2581及相邻用户确认Prompt。

### 3.3 D技术决策三：临时聚合的能力限制与结果性质（part2原标签DEC-021，编号冲突待核定）

-   **状态**：CONFIRMED；**验证**：NOT_RUN。
-   允许实体/属性选择、基础聚合、分组、过滤、时间范围、排序/分页；不允许LLM定义正式指标公式、任意SQL/代码或推断企业未定义口径。
-   临时结果是探索性数据，不自动登记为B2.2资产，不冒用正式指标身份。
-   **OPEN**：操作符白名单、复杂度/资源限制、临时结果呈现标识。
-   **来源**：part2 L2582---2616及相邻用户确认Prompt。

### 3.4 D3结果、证据和错误机制（无独立编号）

-   **状态**：CONFIRMED；**验证**：NOT_RUN。
-   专业结果、D3统一结果外壳和独立执行证据三层逻辑分离；
-   结果与证据通过execution_id关联；
-   D3负责单次执行状态、结果、实际版本、来源和证据引用；
-   G2负责横向关键事件审计，不复制完整D3证据；
-   状态区分`SUCCESS`、`EMPTY`、`PARTIAL`、`FAILED`；
-   MVP不强制建设复杂异步任务系统。
-   错误类别：`INVALID_REQUEST`、`AUTHORIZATION_DENIED`、`ASSET_UNAVAILABLE`、`VERSION_INCOMPATIBLE`、`CAPABILITY_UNAVAILABLE`、`EXECUTION_ERROR`、`RESOURCE_LIMIT_EXCEEDED`、`INTERNAL_ERROR`。
-   **OPEN**：字段Schema、证据存储、错误映射、留存和失败事件可靠性。
-   **来源**：part2 L3036---3076。

### 3.5 E-05/E-06：D/E动态版本机制

-   **状态**：CONFIRMED；**验证**：NOT_RUN。
-   E服务定义引用资产逻辑身份，不固定资产版本；每次E调用开始解析最新正式有效且兼容的依赖版本；服务定义版本与执行依赖版本快照分离。
-   D直接执行也在任务开始解析当前有效版本。
-   E内部多个D任务共享同一服务级依赖快照。
-   执行期间不切换版本；D3/E记录实际版本。
-   新版本必须先经过专业模块发布/验证；不兼容或撤销版本不得静默切换。
-   **已知代价**：同一E服务版本不同时间可能产生不同结果；历史执行必须记录实际依赖版本。
-   **OPEN**：跨多个独立D请求的外部Agent是否共享快照；完整历史重放。
-   **来源**：part2 L4023---4258。

### 3.6 RAG-01---09：方向确认、集成后置

-   **状态**：架构方向CONFIRMED；组件采用CANDIDATE/OPEN；集成DEFERRED；验证NOT_RUN。
-   C1拥有平台Document身份、元数据、归属、生命周期和外部ID映射；
-   WeKnora为文档RAG候选；避免重复建设Chunk、向量和索引；
-   F管理自己的会话、上下文和最终答案；
-   G1是平台授权权威，检索阶段执行资源范围过滤；
-   WeKnora完整Agent平台不替代F；
-   RAGFlow仅为对照候选；Semantica不作为平台宿主。
-   **明确后置**：WeKnora与C1/F具体集成，等待实际开发或PoC；版本、存储、知识库映射、凭据和权限接口未冻结。
-   **来源**：part2 L6818---7312及用户确认Prompt。

### 3.7 B1-01---06

-   **状态**：CONFIRMED；**验证**：NOT_RUN。
-   一个逻辑语义模型对应一个模型包，内部多个TTL模块；模型包统一版本发布，原始TTL权威。
-   RDFLib基础解析；Semantica优先验证公开Ontology能力；PySHACL按需使用。
-   B1专业审核与A6版本管理协作。
-   模型更新进行必要A5/C2兼容检查；运行时使用兼容B1/A5/C2版本组合，不兼容明确拒绝。
-   **DEV-REFERENCE**：四级校验（包/文件、RDF语法、语义结构、显式SHACL约束）；禁止不可信TTL自动访问任意网络/本地路径；导入失败不替换当前有效版本。
-   **OPEN**：Semantica版本/API、SHACL约束、IRI、兼容矩阵和导入Schema。
-   **来源**：part2 L7473---8000及用户确认B1-04---06 Prompt。

### 3.8 AC-01---09

-   **状态**：CONFIRMED；**验证**：NOT_RUN。
-   区分asset_id、语义IRI、resource_id、业务实例IRI和源记录标识；
-   实例IRI依据可靠业务键/来源规则生成，不由LLM任意生成；
-   C1区分资源管理与实例存储，不逐条登记全部实例为A1资产；
-   Neo4j选择性存储核心实体/关系，订单事实保留MySQL；
-   同一模拟业务源两条路径共享可对应稳定身份；
-   图加载采用外部轻量离线脚本，不建设通用ETL/CDC；
-   图加载稳定IRI、幂等、来源/批次追溯；不依据单批缺失自动删除；
-   图查询受控并落实G1，不接受LLM任意Cypher。
-   **OPEN**：IRI格式、图Schema、增量/删除策略、批次元数据和性能。
-   **来源**：part2 L8034---8265及用户确认Prompt。

### 3.9 B2D-01---10

-   **状态**：CONFIRMED；**验证**：NOT_RUN。
-   B2.2同一指标资产内区分业务定义和受限可执行表达；
-   MVP基础聚合、算术、比率、过滤、分组、时间和有限指标引用；
-   B2.3采用基础条件表达与确定性判断，不建复杂规则引擎；
-   指标/规则可执行就绪与A6资产有效状态分离；
-   D1解析正式指标/规则，D2复用C2及受控计算能力；
-   预计算与实时计算遵守同一正式口径；
-   多步依赖由F/E组织，D不建设通用编排；
-   正式指标优先，临时聚合受限且不绕过正式口径；
-   不建设公式IDE、规则测试平台或独立专业计算引擎。
-   **OPEN**：表达Schema、操作符、数值精度、空值处理、预计算结果绑定。
-   **来源**：part2 L8300---8658及用户确认Prompt。

### 3.10 D-API-01---10

-   **状态**：CONFIRMED（方向和逻辑契约层）；**验证**：NOT_RUN。
-   统一请求外壳+五类差异化Payload；
-   固定五类能力类型，不建设复杂插件中心；
-   关系查询使用受控IR；图查询限制实体、关系、路径和结果；
-   文档检索用平台通用载荷，不绑定RAG产品；
-   指标/规则引用正式B2资产；
-   D1统一校验，D2专业执行并落实真实数据权限；
-   单次执行解析一致有效版本；
-   D3统一状态、八类错误及独立证据关联；
-   MVP模块化Python实现，不建设独立通用调度系统。
-   **DEV-REFERENCE**：统一请求JSON、五类载荷、D1/D2/D3固定过程。
-   **OPEN**：JSON
    Schema、REST路径、IR语法、字段命名、操作符白名单、超时和批量调用。
-   **来源**：part2 L8658---9014及用户确认Prompt。

### 3.11 E-RUN-01---10

-   **状态**：CONFIRMED（运行机制方向）；**验证**：NOT_RUN。
-   E采用轻量固定步骤执行器；
-   E1保存结构化固定步骤、能力引用、参数/结果映射；
-   支持单步及有限顺序执行，不支持任意循环、动态规划和复杂分支；
-   参数映射只支持受控字段引用和必要类型转换；
-   一次服务调用形成一致依赖版本上下文；
-   默认Fail-fast；
-   E服务权限与D/底层数据权限分别检查；
-   service_execution_id关联D执行和证据；
-   在Python模块化后端实现，不建设独立调度微服务。
-   **DEV-REFERENCE**：客户经营风险评估固定服务示例。
-   **OPEN**：Schema、映射语法、步骤上限、错误映射和记录结构。
-   **来源**：part2 L9050---9365及用户确认Prompt。

### 3.12 A-API-01---10

-   **状态**：CONFIRMED（逻辑接口方向）；**验证**：NOT_RUN。
-   A提供Discover和Get Context两个核心逻辑能力；
-   Discover基于A4目录并按权限、领域、类别过滤；
-   Get Context支持SUMMARY、STANDARD、EXECUTION_CONTEXT；
-   B保持专业内容权威，A通过内部接口聚合；
-   上下文包括身份、专业内容、语义/关联、版本和使用提示；
-   默认直接关联、限制数量和内容大小；
-   发现、读取和执行权限分离；
-   D执行时重新验证权限和版本；
-   MVP优先REST，未来MCP/工具封装复用底层业务服务；
-   在Python模块化后端内部实现，不建独立上下文微服务。
-   **OPEN**：REST路径、响应Schema、缓存、关联深度和最大上下文长度。
-   **来源**：part2 L9400---9665及用户确认Prompt。

### 3.13 G-SEC-01---09

-   **状态**：CONFIRMED；**验证**：NOT_RUN。
-   标准化可信双身份上下文；
-   G1在Python模块化后端实现基本RBAC、默认拒绝；
-   发现、内容读取、D执行、E调用分别授权；
-   查询层强制约束实际落实到C2、图和文档检索；
-   内部组件传递可信身份上下文；
-   G2只记录关键安全、资产、配置、服务和执行事件；
-   G2通过关联ID及证据引用连接D3；
-   轻量结构化审计存储和条件查询；
-   复杂ABAC、动态行级权限矩阵、复杂审批、SIEM和G3完整治理后置。
-   **OPEN**：认证协议/Token、角色矩阵、后台Agent身份、动态行级规则、审计留存及失败保护。
-   **来源**：part2 L9773---10125及用户确认Prompt。

### 3.14 ENG-01---10与TEAM-01---05

-   **状态**：CONFIRMED；**验证**：NOT_RUN。
-   Python模块化单体，A---G逻辑模块；
-   轻量Domain/Application/Infrastructure/API分层，简单模块可合并；
-   每模块拥有业务数据写入权威；
-   单向依赖，禁止循环；
-   跨模块通过公开Application Service/Port；
-   物理数据库可共享但逻辑数据所有权独立；
-   第三方适配器归使用模块，不建设全局Adapter中心；
-   同进程内部调用，不用HTTP回环；
-   依赖检查、单测、契约测试、集成测试；
-   MVP不引入复杂DDD框架、微服务注册中心、消息总线和通用Workflow。
-   TEAM-01---05：业务模块责任制、契约先行、共享代码受控、分支/集成管理、测试验收；人类负责人统一监督和集成，前端独立协作。
-   **来源**：part2 L10433---10929、L11365---11710及用户确认Prompt。

### 3.15 ENG-DATA-01---08与ENG-SEC-01---08

-   **状态**：CONFIRMED；**验证**：NOT_RUN。
-   ENG-DATA：四类数据分层；MVP允许一个MySQL实例、两个逻辑数据库；模块数据所有权；Neo4j选择性图实例、无通用ETL/CDC；Ontop独立运行、C2控制面/运行面分离；Semantica局部复用；RAG独立专业边界；一个Python平台部署单元，不引入微服务集群/消息总线/Kubernetes。
-   ENG-SEC：区分用户、Application/Agent、专业组件Service
    Identity；C1保存连接元数据和凭据引用，不保存明文；MVP环境注入凭据；专业组件独立最小权限账户；G1上下文贯穿实际数据访问；凭据不进入A上下文、Agent请求、执行证据和普通日志；复杂轮换/刷新机制后置。
-   **来源**：part2 L10929---11710及用户确认Prompt。

### 3.16 ENG-INT-01---10

-   **状态**：CONFIRMED（接口边界方向）；**验证**：NOT_RUN。
-   专业模块公开接口+局部技术适配器；
-   D不直接依赖第三方Driver/SDK；
-   C2区分配置控制、状态、受控查询接口；
-   图查询与图加载分离；
-   文档RAG先定义平台逻辑接口，具体引擎集成暂缓；
-   专业调用共享可信身份、授权范围、版本和限制上下文；
-   专业结果统一提供状态、数据、来源和运行引用；
-   错误分层转换，禁止静默降级；
-   必要超时及受控失败，不建设复杂重试框架；
-   `contracts/`统一管理跨模块契约。
-   **DEV-REFERENCE**：`prepare_runtime_config`、`validate_runtime_config`、`activate_runtime_config`、`get_runtime_status`、`execute_semantic_query`；图查询/图加载分离；文档检索逻辑接口；Execution
    Context。
-   **来源**：part2 L11745---12055及用户确认Prompt。

### 3.17 ENG-PREP-01---08

-   **状态**：CONFIRMED；按用途分类。
-   架构约束：ENG-PREP-01、03、04、06；
-   DEV-REFERENCE：ENG-PREP-02、05；
-   工程实施/验证要求：ENG-PREP-07、08。
-   同一MySQL模拟业务源两条路径；固定客户/组织/订单样例；图加载独立离线脚本；稳定IRI、关系身份、幂等、来源追溯；来源完整性不明时不自动删除；测试覆盖身份/语义/数据/安全/重复加载；形成可复现脚本、说明、预期结果和验证记录。
-   **来源**：part2 L12098---12390及用户确认Prompt。

### 3.18 ENG-ENV-01---05、ENG-OPS-01---06、ENG-DEP-01---05

**ENG-ENV-01---05：CONFIRMED** - 轻量开发模式与完整集成模式； -
前后端本地运行，专业组件优先Docker Compose； - 沿用统一目录； -
多人/Codex共享依赖、配置、迁移、测试数据和API契约； -
区分服务存活与专业能力就绪，安全失效拒绝受保护操作。 -
Python版本、镜像、前端框架和生产部署方式OPEN。

**ENG-OPS-01---06：CONFIRMED + FUTURE_ITERATION** -
配置分层、数据库迁移与启动分离、Liveness/Readiness/专业能力状态、日志/D3/G2分层、有限超时/重试/恢复、基本日志和运行检查。 -
用户明确表示目前不是MVP重点，保留用于后续迭代，不列当前MVP强制项。

**ENG-DEP-01---05：CONFIRMED** - MVP单机部署、Docker Compose； -
Development/Integration-PoC/MVP Deployment三环境； -
核心数据库及必要认知资产持久化、基本备份恢复； -
不建设Kubernetes/多节点高可用/异地容灾； -
非功能要求聚焦安全、正确性、可追溯性、可恢复性和基本性能。 -
服务器规格、备份周期、RTO/RPO和硬性性能指标OPEN。

------------------------------------------------------------------------

## 第4章 技术方案演进与历史记录

### 4.1 D逐业务执行定义 → D通用确定性执行

早期第一阶段DEC-016/DEC-035及第二阶段产品设计曾确认D逐业务执行定义对象及A5可选关联。后续有效方案： -
B2.2/B2.3负责正式指标/规则专业定义及可执行表达； -
A5管理业务语义与数据资源Mapping； - A统一提供认知上下文； -
F/Agent形成动态结构化单能力任务； - D1校验、D2分派、D3结果与证据； -
多能力动态组织归F/Agent，稳定固定组合归E。

旧D逐业务执行定义机制及D独立管理页面的一期建设安排为SUPERSEDED，但原DEC/PAGE历史确认事实保留。对应正式修订见ARCH-CR-005/012/017/018。

### 4.2 D与专业查询引擎分工

曾比较由D2生成SPARQL与由C2生成SPARQL。最终确认D通用分派、C2专业解释关系型语义IR并生成SPARQL，Ontop执行SPARQL到SQL转换。

### 4.3 正式指标与临时聚合双路径

确认允许受控临时聚合，但正式指标存在且未就绪/无权/歧义时不允许退化。临时结果不成为正式指标。

### 4.4 固定版本依赖 → 动态有效版本解析

早期E服务依赖固定资产版本。后续确认E/D依赖逻辑资产身份、每次执行解析最新正式有效且兼容版本，并形成单次执行快照。兼容性失败或资产撤销时不得静默回退。

### 4.5 WeKnora与F Runtime边界

WeKnora只是文档RAG候选，不能替代F Application Runtime；RAG与F
Runtime分开评估。WeKnora与C1/F具体集成明确暂缓。

### 4.6 F2配置编辑器

比较表单式、画布式、JSON/YAML和对话生成器。用户确认平台自研轻量表单式编辑器，保留四组配置，不引入Workflow画布或代码编辑器；推荐逻辑说明只作非执行参考。

### 4.7 F3复杂Runtime → MVP轻量Runtime

经用户授权综合优化后，收敛为应用版本发布后即时生效、基本多轮会话、不建设长期记忆和独立测试工作台、Turn保留必要执行引用。

### 4.8 数据源测试拓扑

早期用两个独立模拟业务系统说明来源键冲突，后续明确为同一模拟业务源的关系事实和图实例两条处理路径。旧双源示例SUPERSEDED。

### 4.9 工程目录演进

早期示例使用根目录`src/`和根目录`tests/`，后续修正为前后端分离结构。当前沿用`backend/`、`frontend/`、`contracts/`、`scripts/`、`docs/`、`deployment/`；测试目录分别归属backend和frontend。

------------------------------------------------------------------------

## 第5章 技术候选及AI建议

  ---------------------------------------------------------------------------------------------------------------------
  候选/建议                          当前状态                处理原则
  ---------------------------------- ----------------------- ----------------------------------------------------------
  Semantica具体Ontology API          CANDIDATE               优先PoC公开API；不适用时用RDFLib/PySHACL或官方Driver补充

  Ontop版本及OBDA细节                OPEN                    架构方向确认，版本/运行切换待验证

  Neo4j版本、标签/关系Schema         OPEN                    选择性图方向确认，物理模型待详细设计

  WeKnora                            CANDIDATE/DEFERRED      RAG方向确认，C1/F具体集成暂缓

  RAGFlow                            CANDIDATE               对照评估，不是生产选型

  FastAPI                            CANDIDATE               未冻结平台REST框架

  向量数据库/对象存储                OPEN                    结合最终RAG组件依赖决定

  MCP/Agent工具协议                  OPEN/FUTURE             MVP优先REST，未来复用同一业务服务

  Secret Manager/Vault               FUTURE_ITERATION        MVP部署环境注入凭据

  Prometheus/Grafana/分布式Tracing   FUTURE_ITERATION        MVP不部署复杂监控平台

  完整Workflow/Agent Studio          REJECTED/OUT-OF-SCOPE   不属于当前平台F/D/E范围

  完整G3、复杂ABAC、长期记忆         DEFERRED                后续迭代评估，不属于当前MVP
  ---------------------------------------------------------------------------------------------------------------------

早期`T-ARCH-05`讨论标签与后续`T-ARCH-05A—05D`不得混淆。`T-ARCH-04K—04N`曾为候选讨论基线，不得整体标为CONFIRMED。未获用户确认的RDF-star等进度表述不属于正式技术选择。

------------------------------------------------------------------------

## 第6章 工程实现参考及具体实例

本章内容为DEV-REFERENCE，不等于已冻结Schema或可运行代码。

### 6.1 统一D执行请求示例

``` json
{
  "capability_type": "RELATIONAL_SEMANTIC_QUERY",
  "target": {"semantic_model_id": "MODEL-001"},
  "payload": {
    "entity": "Order",
    "properties": ["orderAmount"],
    "filters": [
      {"property": "customerId", "operator": "EQ", "value": "C001"}
    ],
    "aggregation": {"function": "SUM", "property": "orderAmount"}
  },
  "execution_options": {"max_results": 100},
  "correlation_context": {"turn_id": "TURN-001"}
}
```

该示例表示受控关系型语义查询，不自动等同正式指标。实际字段应使用经B1/A5解析的正式语义标识；可信身份由平台认证上下文提供，不信任LLM自报。

### 6.2 五类能力载荷参考

-   **关系型语义查询**：对象、正式属性、受控过滤/聚合/分组/排序/分页；不接受自由SQL/SPARQL。
-   **图查询**：起始实体、关系类型、方向、最大跳数、目标类型、过滤和结果限制；图模块生成参数化Cypher。
-   **文档检索**：检索文本、已授权资源范围、Top-K和受支持选项；返回片段及来源。
-   **正式指标**：引用B2.2指标ID及维度/过滤/时间参数。
-   **正式规则**：引用B2.3 rule_id、适用范围、必要输入和上游结果引用。

### 6.3 D3结果结构参考

``` json
{
  "execution_id": "EXEC-001",
  "status": "SUCCESS",
  "capability_type": "RELATIONAL_SEMANTIC_QUERY",
  "result": {},
  "evidence_ref": "EVIDENCE-001",
  "resolved_versions": {
    "ontology": "MODEL-001@v2",
    "mapping": "MAPPING-001@v1",
    "runtime": "C2-RUNTIME-001"
  },
  "error": null
}
```

仅为逻辑参考。执行证据独立存储，通过execution_id关联，不复制全部敏感业务结果。

### 6.4 E固定服务示例

``` json
{
  "service_id": "customer-risk-evaluation",
  "input": {"customer_id": "string", "period": "string"},
  "steps": [
    {
      "id": "step_1",
      "type": "D",
      "capability": "BASIC_METRIC",
      "target": "metric-overdue-amount",
      "parameters": {
        "customer_id": "$input.customer_id",
        "period": "$input.period"
      }
    },
    {
      "id": "step_2",
      "type": "D",
      "capability": "BASIC_RULE",
      "target": "rule-customer-risk",
      "parameters": {
        "overdue_amount": "$steps.step_1.result.value"
      }
    }
  ],
  "output": {"risk_result": "$steps.step_2.result"}
}
```

只表示固定步骤和字段引用思路，不是冻结E1 Schema或真实业务规则。

### 6.5 A统一上下文示例

``` json
{
  "assets": [
    {
      "asset_id": "METRIC-001",
      "asset_type": "B2.2",
      "version": "1.2",
      "name": "有效订单金额",
      "definition": {"description": "正式业务定义摘要"},
      "semantic_refs": [
        {"role": "statistical_object", "iri": "https://example.org/ontology/Order"}
      ],
      "relations": [
        {"relation": "USES_SEMANTIC_MODEL", "target_id": "MODEL-001"}
      ],
      "execution_hint": {
        "capability_type": "BASIC_METRIC",
        "readiness": "EXECUTABLE_READY"
      }
    }
  ],
  "context_metadata": {
    "context_level": "EXECUTION_CONTEXT",
    "truncated": false
  }
}
```

ID/IRI/字段仅为示意。正式内容由B提供、A聚合；execution_hint不是可执行程序，也不授予执行权限。

### 6.6 C1资源连接信息示例

``` yaml
resource_id: MYSQL-BUSINESS-001
type: MYSQL
database: demo_business
host: mysql
port: 3306
credential_ref: BUSINESS_DB_READONLY
```

C1只保存非敏感连接元数据及凭据引用。明文秘密由部署环境提供，不进入A上下文、Agent请求、日志或证据。

### 6.7 图实例来源示例

``` json
{
  "entity_iri": "https://example.org/instance/customer/C001",
  "entity_type": "Customer",
  "source_resource_ref": "MYSQL-BUSINESS-001",
  "source_business_key": "C001",
  "model_version_ref": "MODEL-001@v2",
  "mapping_version_ref": "MAPPING-001@v1",
  "load_batch_id": "LOAD-001"
}
```

来源字段可分布在图属性或加载清单，不要求全部写入图节点。

### 6.8 结构化日志示例

``` json
{
  "timestamp": "2026-11-12T10:00:00Z",
  "level": "ERROR",
  "module": "C2",
  "correlation_id": "CORR-001",
  "execution_id": "EXEC-001",
  "operation": "semantic_query",
  "resource_ref": "MYSQL-BUSINESS-001",
  "error_code": "CAPABILITY_UNAVAILABLE"
}
```

不包含密码、Token、敏感授权上下文或大量业务数据；不是冻结日志Schema。

### 6.9 开发环境配置示例

``` ini
APP_ENV=development
BACKEND_PORT=8000
MYSQL_HOST=localhost
MYSQL_PORT=3306
ONTOP_ENDPOINT=http://localhost:8080/sparql
NEO4J_URI=bolt://localhost:7687
RAG_ENABLED=false
```

端口和字段是参考值，正式配置需统一确定。凭据不得写入示例文件或Git。

------------------------------------------------------------------------

### 6.10 B1 TTL模型包目录示例

part2确认的模型包组织参考：

``` text
ontology-model/
├── ontology.ttl
└── modules/
    ├── core.ttl
    ├── customer.ttl
    ├── organization.ttl
    ├── product.ttl
    └── order.ttl
```

-   `ontology.ttl`：模型入口文件，声明模型基本信息及模块导入关系；
-   `core.ttl`：仅在确有跨领域公共概念时使用；
-   领域TTL：按业务语义领域组织类、属性、关系及必要注解；
-   领域间通过稳定IRI引用，不重复定义同一业务概念。

上述文件名和领域仅为示例，不预设企业必须采用这些领域。一个逻辑模型包统一版本、整包发布；不按单个TTL文件独立发布。

### 6.11 A5 Mapping示例的冻结边界

本窗口确认了A5为Mapping唯一业务配置权威、C2生成派生OBDA运行配置、C2负责验证及受控执行；但没有冻结一份完整Mapping
JSON/YAML
Schema，也没有确认字段命名、基数表达、Join表达或属性图Mapping的序列化结构。

因此： - Codex可以先按A5公开契约设计内部对象； -
不得把某个临时JSON结构写成正式Mapping标准； -
Mapping支持矩阵、IRI规则、OBDA生成细节和运行配置版本仍OPEN； -
不得让C2重新建立一套独立业务Mapping编辑入口。

### 6.12 五类D专业载荷参考

以下字段是根据已确认载荷责任整理的概念性参考，**不是冻结的JSON
Schema**。

  ---------------------------------------------------------------------------------------------------------------------------------------------
  能力类型                      概念性载荷内容                                                                    专业执行方
  ----------------------------- --------------------------------------------------------------------------------- -----------------------------
  `RELATIONAL_SEMANTIC_QUERY`   业务对象、正式属性、受控过滤、聚合、分组、排序、分页                              C2解释IR并调用Ontop

  `GRAPH_QUERY`                 起始实体/已授权实体集合、正式关系类型、方向、最大跳数、目标类型、过滤和结果限制   C1图查询模块生成受控Cypher

  `DOCUMENT_RETRIEVAL`          检索文本、已授权Document/知识资源范围、Top-K、受支持检索选项                      文档检索Adapter/候选RAG组件

  `BASIC_METRIC`                正式metric_id、维度、过滤、时间范围及受控参数                                     D解析B2.2定义并执行

  `BASIC_RULE`                  正式rule_id、业务对象/适用范围、必要输入值、上游执行结果引用                      D按B2.3正式条件表达判断
  ---------------------------------------------------------------------------------------------------------------------------------------------

示意性载荷片段：

``` json
{
  "capability_type": "GRAPH_QUERY",
  "payload": {
    "start_entity": "Customer:C001",
    "relationship_type": "BELONGS_TO",
    "direction": "OUTGOING",
    "max_hops": 2,
    "target_entity_type": "Organization",
    "result_limit": 50
  }
}
```

``` json
{
  "capability_type": "DOCUMENT_RETRIEVAL",
  "payload": {
    "retrieval_text": "客户授信管理制度",
    "authorized_resource_scope": ["RES-DOC-001"],
    "top_k": 5,
    "retrieval_options": "平台允许的检索选项"
  }
}
```

``` json
{
  "capability_type": "BASIC_RULE",
  "target": {"rule_id": "RULE-001"},
  "payload": {
    "business_scope_ref": "CUSTOMER-C001",
    "inputs": {
      "overdue_days": 35,
      "unpaid_amount": 150000
    },
    "upstream_result_refs": []
  }
}
```

示例中的能力代码、标识和字段名用于说明职责，不是已确认的最终字段。规则内容和阈值只是演示，不代表企业真实规则。

### 6.13 F Application Definition示例

F2确认四组配置：应用基本信息、模型与应用级提示词、可用认知能力、对话交互。用户另外确认应用定义可以保存非执行性的推荐逻辑说明（Reference
Guidance），它不是第五组运行配置，也不直接触发执行。

概念性示例：

``` json
{
  "application": {
    "name": "客户经营分析助手",
    "description": "面向业务人员提供客户经营分析支持"
  },
  "model_and_prompt": {
    "primary_llm": "平台已配置模型引用",
    "application_prompt": "定义应用角色、业务理解方式和回答要求"
  },
  "capabilities": {
    "assets": ["客户", "订单", "销售额"],
    "services": ["已发布的客户经营分析服务"],
    "tools": ["平台已有工具或Skill"]
  },
  "conversation": {
    "welcome_message": "请输入需要分析的客户或经营问题",
    "suggested_questions": ["查询客户销售额", "比较客户经营变化"]
  },
  "reference_guidance": {
    "scenario_goal": "帮助业务人员分析客户经营状况",
    "recommended_analysis_approach": "先识别客户和时间范围，再获取指标并解释变化",
    "applicable_boundary": "数据缺失时说明限制"
  }
}
```

这只是四组配置及Reference Guidance的概念表达，不是冻结Schema。Reference
Guidance只供应用建设者理解和维护；真正运行指令由应用级提示词和受控能力配置决定。

### 6.14 F Application Runtime及Session/Turn示例

最新F3
MVP确认：应用新版本发布后，后续请求立即使用新版本，包括已有Session的下一轮；不建设Session版本锁定/迁移。资产版本在每个Turn按当前有效兼容版本解析。

  ------------------------------------------------------------------------------
  时点               Session             Turn     应用发布版本   资产版本
  ------------------ ------------------- -------- -------------- ---------------
  首次交互           S-001               T-001    APP V1.0       Ontology
                                                                 V1.2、Mapping
                                                                 V2.1、Metric
                                                                 V1.5

  应用发布新版本后   S-001（同一会话）   T-002    APP V1.1       Ontology
                                                                 V1.3、Mapping
                                                                 V2.2、Metric
                                                                 V1.6
  ------------------------------------------------------------------------------

这说明应用版本与资产版本是两条独立版本线。每个Turn记录实际应用版本及资产依赖引用；不锁定整个Session的应用版本，也不把资产版本冻结在Session创建时。

### 6.15 RAG与C1/F逻辑集成示例（仅架构参考，实际集成DEFERRED）

``` text
F Application Runtime
    |
    v
G1授权判断
    |
    v
C1解析平台资源身份及授权范围
    |
    v
Document Retrieval Adapter
    |
    v
候选RAG专业服务（如WeKnora）
    |
    v
返回检索片段及来源引用
    |
    v
F组织上下文、调用LLM并生成最终答案
```

逻辑调用至少要表达检索文本、平台授权资源范围、Top-K和允许的检索选项。平台资源ID与第三方知识库/文档ID映射由C1管理。WeKnora具体上传/更新/删除接口、凭据、物理存储和权限传递未冻结；用户已明确将C1/F集成暂缓，等待验证。

### 6.16 身份与权限传播参考

  --------------------------------------------------------------------------
  身份            作用                              建立/验证责任
  --------------- --------------------------------- ------------------------
  User Principal  实际发起请求的用户                可信认证入口

  Client          代表用户执行请求的应用/Agent      可信应用身份及授权机制
  Principal                                         

  Service         Ontop、Neo4j、RAG等底层连接账户   部署配置/组件凭据
  Identity                                          
  --------------------------------------------------------------------------

示例：`user_001`通过`agent_001`发起客户查询。G1同时检查用户和Client权限；底层Service
Identity只用于专业组件连接，不能替代User/Client授权。LLM或外部调用方填写`user_id`不构成可信身份。

可信上下文的具体字段、Token形式和签发机制OPEN，不冻结JSON结构。

### 6.17 动态资产版本及服务依赖快照示例

E服务定义引用逻辑资产身份，不固定具体版本：

``` text
Customer Risk Service V1.0
  ├── Ontology: logical MODEL-001
  ├── Mapping: logical MAPPING-001
  └── Metric: logical METRIC-001

Call #1:
  Ontology V1.2 / Mapping V2.1 / Metric V1.5

Call #2 (after compatible releases):
  Ontology V1.3 / Mapping V2.2 / Metric V1.6
```

每次调用开始解析当前正式有效且兼容的版本并形成快照；同一次E调用中的多个D任务共享快照。新版本验证失败、不兼容或已撤销时不得静默切换或绕过撤销。

### 6.18 错误与证据处理参考

D3统一执行状态：`SUCCESS`、`EMPTY`、`PARTIAL`、`FAILED`。公共错误类别： -
`INVALID_REQUEST` - `AUTHORIZATION_DENIED` - `ASSET_UNAVAILABLE` -
`VERSION_INCOMPATIBLE` - `CAPABILITY_UNAVAILABLE` - `EXECUTION_ERROR` -
`RESOURCE_LIMIT_EXCEEDED` - `INTERNAL_ERROR`

业务规则`UNDETERMINED`是业务判断结果，不等于D执行失败。E默认Fail-fast；专业组件不可用时明确返回能力不可用，不允许静默切换到未经授权或未经验证的替代路径。D3保存单次执行证据，G2只保存关键事件及引用。

## 第7章 Codex工程开发参考

### 7.1 模块责任制

每个Codex任务明确所属模块、允许修改目录、输入/输出契约、数据写入权威、依赖模块、权限和错误边界、测试和验收要求。

### 7.2 前后端协作

后端按A---G业务模块纵向负责；前端独立维护公共页面框架、组件和交互；`contracts/`由指定负责人维护。跨模块开发先有契约，再并行实现。

### 7.3 数据库纪律

-   模块拥有自身表的写入权威；
-   可共享MySQL物理实例，不共享ORM模型和Repository；
-   平台元数据与模拟业务事实逻辑隔离；
-   Ontop使用独立只读账户；
-   Neo4j查询账户和加载账户分离；
-   数据库迁移显式执行，不随普通应用启动自动运行（工程参考）。

### 7.4 第三方组件适配

B1局部使用RDFLib/Semantica/PySHACL；C2封装Ontop；C1图访问封装Neo4j；文档检索通过平台逻辑接口隔离RAG；D不直接依赖第三方Driver/SDK；不建设全局Adapter中心。

### 7.5 Codex硬性纪律

1.  不跨模块直接读写数据库；
2.  不在shared放业务模型；
3.  不修改未经确认的业务定义以迁就实现；
4.  不用测试替身冒充真实组件PoC；
5.  不用任意SQL/Python/Cypher绕过D；
6.  不静默降级或绕过G1；
7.  不引入未确认组件版本或部署依赖；
8.  每个示例先核对当前目录、模块依赖和数据权威；
9.  DEV-REFERENCE与正式Schema分开；
10. 跨模块接口必须有契约测试。

------------------------------------------------------------------------

## 第8章 技术验证及后置事项

### 8.1 验证状态总声明

输入资料未提供可验证的真实运行日志、代码提交、自动化测试报告或性能结果。所有PoC均未通过验证，保留NOT_RUN或NOT_STARTED。

### 8.2 主要PoC方向

  -----------------------------------------------------------------------------------------------------------------------
  编号               验证内容                  最小成功判据                                       当前状态
  ------------------ ------------------------- -------------------------------------------------- -----------------------
  POC-SEM-01-A       TTL模型包导入/解析/校验   中文标签、IRI、跨模块引用、错误处理正确            NOT_STARTED

  POC-SEM-01-B       MySQL到Neo4j选择性加载    稳定IRI、关系/来源正确、重复加载幂等               NOT_RUN

  POC-SEM-01-C       图来源追溯                节点/关系可定位源资源和记录                        NOT_RUN

  POC-ONTOP-01       A5→C2→OBDA→Ontop          查询结果与MySQL预期一致、候选失败不破坏last-good   NOT_RUN

  POC-D-01           D统一任务                 D1拒绝非法任务、D2正确分派、D3记录实际版本和证据   NOT_RUN

  POC-RAG-01         文档RAG                   解析、检索、引用和权限范围正确                     NOT_RUN；组件DEFERRED

  TV-03              A统一上下文               发现、读取、版本和裁剪符合授权                     NOT_RUN

  TV-04              E/F协作                   应用、固定服务、A/D调用正确衔接                    NOT_RUN

  TV-05/POC-GOV-01   G1/G2治理                 双身份、真实数据范围、审计证据关联                 NOT_RUN
  -----------------------------------------------------------------------------------------------------------------------

### 8.3 4.4端到端验证提案

part2最后一轮建议三级验证（组件PoC、模块集成、端到端）并优先关系型语义查询+D+G1/G2闭环，沿用POC-ONTOP-01等编号。因聊天记录末尾没有用户确认： -
`POC-PLAN-01—03`保持PROPOSED； - 不视为正式研发计划； -
不将建议顺序写成已批准排期。

### 8.4 验证报告最小要求

每个PoC至少保存：可复现环境及真实组件版本；测试代码、固定数据和预期结果；正常/拒绝/失败/异常场景实际结果；PASSED/FAILED结论及遗留风险。

------------------------------------------------------------------------

## 第9章 OPEN、CANDIDATE及DEFERRED清单

### 9.1 技术决策/详细设计待处理

D五类Payload最终Schema和IR操作符；A Discover/Get
Context路径、字段、缓存和最大上下文；C2
Mapping矩阵、OBDA转换和安全切换；B2指标/规则表达、数值精度、空值和预计算绑定；E固定步骤映射、步骤上限、错误和运行记录；G1角色矩阵、后台Agent身份、动态数据范围；D3/G2证据/审计Schema、留存和失败保护；具体组件版本、许可、性能和部署容量。

### 9.2 技术候选

Semantica具体Ontology
API；WeKnora；RAGFlow；FastAPI及ORM；向量数据库/对象存储；MCP/Agent工具协议。

### 9.3 技术验证待实施

POC-SEM-01、POC-ONTOP-01、POC-D-01、POC-RAG-01、TV-03/04/05、POC-GOV-01均无通过证据。

### 9.4 模块详细设计待完成

A上下文；B1导入/校验/版本；A5/C2
Mapping编译；C1资源/IRI/图加载；D五类任务；E固定步骤；F应用/会话/Turn；G1授权和G2事件模型。

### 9.5 后续迭代

ENG-OPS-01---06运行管理增强；复杂G3/ABAC；长期记忆；独立应用测试工作台；Session版本固定/迁移；复杂Workflow/Agent平台；大型审计/监控和高可用运维。

------------------------------------------------------------------------

## 第10章 技术知识追溯索引

-   **总体架构/模块化单体**：T-ARCH-01、ENG-01---10、TEAM-01---05；架构基线文档一§2/3/8；修订ARCH-CR-020/022。
-   **Semantica/RDF**：T-ARCH-02、B1-01---06；文档一§4/5/6；修订ARCH-CR-022/024。
-   **Ontop/A5/C2**：T-ARCH-04A---J、ENG-DATA、ENG-INT；文档一§4/5/7；修订ARCH-CR-011/021/023。
-   **MySQL/Neo4j/IRI**：T-ARCH-03A---E、03-C01---08、AC-01---09；文档一§4/6/10；修订ARCH-CR-023。
-   **D/指标/规则**：D技术专题三项决策（part2原标签DEC-019---021，编号冲突待核定）、ETC、T-ARCH-05A---05D、B2D、D-API；文档一§6/7/10；修订ARCH-CR-005/012/017/018。
-   **D3/G2**：T-ARCH-09A---D、G-SEC；文档一§6/7；修订ARCH-CR-008/016。
-   **E服务/版本**：E-ARCH-05A---05D、E-05/E-06、E-RUN；文档一§6/7；修订ARCH-CR-006/013/014。
-   **A统一上下文**：T-ARCH-10E、A-API；文档一§6/7；修订ARCH-CR-001/002/007/009。
-   **F Runtime/F2/F3**：第一阶段DEC-024---026、F2-UI、F3
    MVP、RAG；文档一§6/7/11；修订ARCH-CR-007/015/025/026。
-   **G1/G2**：T-ARCH-06A---06C、G-SEC-01---09；文档一§6/7；修订ARCH-CR-008/016。
-   **工程/部署**：ENG、TEAM、ENG-DATA/SEC/INT/PREP/ENV/OPS/DEP；文档一§8/9；修订ARCH-CR-020/022/024。
-   **PoC与OPEN**：POC-SEM、POC-ONTOP、POC-D、POC-RAG、POC-F-WK、POC-SEC、TV-03---05、POC-PLAN；文档一§12；修订ARCH-CR-024。

原始讨论来源统一为`总体技术架构方案-part2.md`。无法精确定位的确认依据以对应用户Prompt及相邻讨论为准，不虚构时间戳。


## 第11章 V0.3跨阶段基线发布同步

本版不更改原已确认技术方案、API DEV-REFERENCE、PoC验证状态或未冻结的组件版本。第一阶段业务决策日志`01_decision_log_v1.2.md`已保留DEC-001—037、并将DEC-016/035旧逐业务D执行定义机制标记SUPERSEDED。第三阶段part2与第一阶段重复使用DEC-019—021标签的问题继续OPEN，**不擅自重编**；D技术专题用名称索引，第一阶段DEC-019—021仍指资产直访与E域业务决策。

正式产品基线已更新为`02_platform_product_design_v1.1.md`，技术交接分别采用`H03_architecture_handoff_v1.1.md`和`03_technical_architecture_handoff_v0.3.md`。ARCH-CR-001—026最新回写状态以`03_baseline_revision_guide_v0.3.md`为准。本版所有原`NOT_RUN/NOT_STARTED`均不因文档修订变为PASSED；F3早期建议的SUPERSEDED/DEFERRED状态、RAG集成后置、POC-PLAN提案等维持原意。
