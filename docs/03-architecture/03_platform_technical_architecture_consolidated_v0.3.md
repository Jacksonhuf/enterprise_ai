# 企业认知与认知服务平台------第三阶段总体技术架构整合基线

> 文件名：`03_platform_technical_architecture_consolidated_v0.3.md`\
> 版本：V0.3（2026-11-12；跨阶段引用和历史有效性同步，不重新设计架构）\
> 文档状态：CURRENT_REFERENCE_BASELINE（已确认条目有效；OPEN/CANDIDATE/PROPOSED/DEFERRED不因此升级）；条目级状态以本文标注为准\
> 配套文件：`03_baseline_revision_guide_v0.3.md`、`03_platform_technical_decision_and_engineering_reference_v0.3.md`、`03_technical_architecture_handoff_v0.3.md`

## 第1章 文档定位与权威关系

### 1.1 文档目的

本文件是第三阶段当前有效总体技术架构的统一整合基线，继承`03_platform_technical_architecture_v0.1.md`，并纳入`总体技术架构方案-part2.md`中用户明确确认或明确授权采纳的后续设计。本文不是重新设计A---G，也不代表组件PoC已经通过。

### 1.2 权威关系（已同步至本轮最新版本）

| 层级 | 当前有效文件 | 权威范围 |
|---|---|---|
| 第一阶段业务基线 | `01_platform_blueprint_v1.2.md`、`01_capability_catalog_v1.2.md`、`01_decision_log_v1.2.md` | 平台定位、A—G、24项能力、CAP与原业务决策历史 |
| 第二阶段产品基线及交接 | `02_platform_product_design_v1.1.md`、`H03_architecture_handoff_v1.1.md` | 工作空间、角色、产品功能与交互及产品→技术交接 |
| 第三阶段技术架构 | 本文件V0.3 | 已确认的总体架构、专业组件边界及技术运行机制 |
| 第三阶段决策/修订/工程交接 | `03_platform_technical_decision_and_engineering_reference_v0.3.md`、`03_baseline_revision_guide_v0.3.md`、`03_technical_architecture_handoff_v0.3.md` | 决策及参考、实际修订状态、技术→工程交接 |
| 历史原始输入 | 第一阶段V1.1、第二阶段V1.0、第三阶段V0.1及V0.2、`总体技术架构方案-part2.md` | 追溯确认依据，不高于最新有效设计 |

本技术架构V0.3仅同步前序最新版本引用和已执行的基线修订状态，未重新设计A—G或批准新的组件版本。第0/1/2阶段文档当前权威入口为`00_current_project_baseline_index.md`。

### 1.3 状态体系

设计决策状态：`CONFIRMED`、`CANDIDATE`、`PROPOSED`、`OPEN`、`REJECTED`、`SUPERSEDED`、`DEFERRED`。

技术验证状态：`NOT_STARTED`、`NOT_RUN`、`PLANNED`、`IN_PROGRESS`、`PASSED`、`FAILED`、`PARTIAL`。

实施阶段：`MVP`、`FUTURE_ITERATION`、`DETAIL_DESIGN`、`DEVELOPMENT_VALIDATION`、`PRODUCT_CONFIRMATION_REQUIRED`、`TBD`。

三套状态独立。例如`CONFIRMED + NOT_RUN + FUTURE_ITERATION`表示原则已确认、未验证且明确后置。

### 1.4 输入完整性

  输入                             状态
  -------------------------------- ----------------------------------
  原始输入：第一阶段三份V1.1正式基线         已读取
  原始输入：第二阶段产品设计及H03 V1.0       已读取
  第三阶段技术架构及修订指导V0.1   已读取
  当前窗口part2完整聊天记录        已读取，13,640行、38个Prompt区块
  历史候选架构V0.1                 已读取，仅作历史参考
  `总体技术架构方案-part1.md`      未提供，不作为依据

part2末尾的4.4
PoC方案只有AI建议，没有后续用户确认，因此`POC-PLAN-01—03`保持PROPOSED。

## 第2章 总体技术目标及架构原则

### 2.1 总体目标

采用"成熟开源能力复用 + 必要局部封装 +
少量平台核心能力自研"。平台负责业务权威、资产身份、专业内容、版本、授权、任务契约、服务和应用管理；专业组件负责其擅长的语义查询、图存储、文档检索等执行能力。

### 2.2 CONFIRMED原则

1.  Python优先，A---G采用模块化单体，不拆成七个微服务。
2.  前后端独立工程；专业数据库/引擎按需独立运行。
3.  平台掌握A---G业务对象、生命周期、授权和版本权威。
4.  专业组件按模块局部复用，只做必要薄封装，不建全局Adapter注册中心。
5.  B负责专业定义，A负责统一资产身份/关联，C负责资源和专业访问，D负责确定性执行。
6.  关系事实保留关系型数据源；图只选择性物化；文档/向量索引保留原生处理方式。
7.  D接收结构化任务，不接受任意SQL、SPARQL、Cypher或Python。
8.  F/Agent负责动态场景理解和单次任务组织；E负责稳定固定组合。
9.  G1真实数据安全不可后置；G2与D3分工独立。
10. 资产、服务、应用、运行配置分别拥有版本权威。
11. 未执行的PoC不得标记PASSED。

### 2.3 不在当前MVP建设范围

通用ETL/CDC、实时MySQL---Neo4j双写、跨独立数据库通用联邦查询、复杂Workflow/通用Agent
Studio、完整指标IDE/复杂规则引擎、复杂ABAC、完整G3自动影响分析、SIEM/大型APM、Kubernetes、多节点高可用、消息总线和分布式任务平台。

## 第3章 总体技术架构

### 3.1 总体逻辑结构

``` text
用户 / 企业业务应用 / 外部Agent
                |
         Frontend / External API
                |
       Python Backend（模块化单体）
                |
   +------------+------------+
   |            |            |
   A            D            E
资产统一访问   通用确定性执行   固定认知服务
   |            |            |
   B            C            F
专业认知定义   数据与专业访问   应用构建与Runtime
   \            |            /
    +-----------G-----------+
       身份、授权、审计、版本、
          平台运行与运营治理

专业运行组件（按需）：
MySQL / Ontop / Neo4j / 文档RAG候选服务
Python局部库：Semantica / RDFLib / PySHACL等
```

该图表达逻辑责任，不表示所有模块均独立进程。G提供横向治理能力，不接管专业业务权威。

### 3.2 模块依赖

  调用方   被调用方        用途
  -------- --------------- --------------------------------------
  A        B               获取正式专业内容
  A5       C2              触发Mapping派生配置、验证及结果查询
  C2       C1              获取资源元信息及凭据引用
  D1       A/B/G           资产、专业定义、授权和版本解析
  D2       C2/C1专业访问   关系查询、图查询、文档检索、受控计算
  E        A/D/G           服务依赖解析、固定执行和授权
  F        A/D/E/G         上下文、任务、服务和授权
  A---F    G               授权决策及关键事件审计

禁止循环依赖；禁止B反向依赖A；C2不得直接访问A5数据库；D不得依赖E；E不得依赖F；A不执行D查询；任意模块不得直接访问其他模块Repository、ORM或数据库表。

### 3.3 控制面与运行面

控制面：A5
Mapping、C1资源登记、C2运行配置准备/校验/激活、E服务定义与发布、F应用配置/发布、G权限配置。

运行面：D任务执行、C2/Ontop语义查询、Neo4j图查询、文档检索、E固定服务运行、F
Application Runtime。

## 第4章 数据、Ontology和知识资源架构

### 4.1 四类数据

  ----------------------------------------------------------------------------------------------------------------------------------------------
  数据类别         内容                                                权威/建议存储                              边界
  ---------------- --------------------------------------------------- ------------------------------------------ ------------------------------
  平台业务元数据   资产、Mapping、资源、服务、应用、授权、执行和审计   MySQL平台逻辑库，各模块拥有写入权威        不按A---G拆七个物理数据库

  关系型业务事实   客户、组织、订单、交易历史                          现有MySQL/业务库/数仓                      A5+C2/Ontop语义虚拟访问

  持久化实例图     有关系分析价值的核心实体/关系                       Neo4j选择性物化                            不替代B1，不复制全部交易事实

  文档及派生索引   Document、Chunk、Embedding、Vector、Index           C1管理平台身份/来源；RAG组件处理派生数据   避免重复建设Chunk/索引
  ----------------------------------------------------------------------------------------------------------------------------------------------

MVP允许一个MySQL实例、两个逻辑数据库：平台元数据与模拟业务事实。名称、版本、表结构和生产实例划分仍需详细设计。

### 4.2 B1语义模型及TTL

CONFIRMED： - B1正式业务语义模型为企业业务语义三元组模型； -
原始TTL为语义模型权威； -
一个逻辑语义模型对应一个模型包，内部按业务领域组织多个TTL模块； -
模型包统一版本、整包发布； -
TTL不混入MySQL交易事实、Neo4j实例或A5技术Mapping； -
`owl:imports`及外部引用必须受控，不允许不可信内容自动访问任意网络/本地路径； -
四级校验：模型包/文件、RDF语法、语义结构、显式SHACL约束； -
SHACL只验证明确声明的约束，不自动推断企业业务规则； -
RDFLib用于基础RDF解析；Semantica优先验证公开Ontology
API并按需薄封装；PySHACL按需使用。

B1专业审核不等于技术解析成功。Semantica具体仓库身份、发布版本和API仍需核实。

### 4.3 B1/A5/C2版本衔接

B1提供正式TTL和模型版本；A6管理正式有效资产版本；A5拥有Mapping权威；C2生成并管理派生Ontop运行配置。B1新版本需进行必要A5/C2兼容检查；兼容更新进入后续运行路径，不兼容更新不得静默切换。候选C2配置必须验证；失败不得破坏仍有效且未撤销的last-good配置。资产被撤销时不得借last-good绕过撤销。

兼容矩阵、IRI、版本字段、原子切换算法和运行时切换细节OPEN。

### 4.4 A5 Mapping与C2/Ontop

-   A5是唯一Mapping用户操作入口；用户在A5配置、触发虚拟访问验证、查看必要结果。
-   C2保留专业配置和运行能力，不要求用户进入C2重复维护Mapping业务页面。
-   C2确定性生成Ontop
    OBDA配置，负责候选验证、版本绑定、激活/回退和受控查询。
-   D通过C2受控接口访问关系型语义查询；D不自行生成SPARQL。
-   Ontop负责SPARQL到SQL专业转换。
-   同一B1模型和兼容连接下多个Mapping可组合；不承诺跨独立JDBC源任意JOIN。
-   Mapping编译与查询IR编译是两个不同过程。

Mapping支持矩阵、复杂聚合、权限下推、OBDA编译、性能和原子切换均OPEN。

### 4.5 业务实例身份与Neo4j

需区分`asset_id`、语义IRI、`resource_id`、业务实例IRI和源记录标识。

CONFIRMED： - 实例IRI按可靠业务键/来源规则生成，不由LLM任意生成； -
不按名称相同自动合并； - Neo4j选择性持久化核心实体和关系； -
订单明细和交易事实保留MySQL； -
同一模拟业务源的关系事实路径和图实例路径共享可对应稳定身份； -
图加载采用外部轻量离线脚本，不发展为通用ETL/CDC； -
加载应幂等、可重复、可追踪；来源完整性不明时不自动删除； -
图查询和图加载分离。

DEV-REFERENCE：来源资源ID、来源业务键、模型/Mapping版本、加载批次和时间。IRI格式、图Schema、增量/删除策略OPEN。

### 4.6 文档RAG

CONFIRMED方向： -
C1拥有Document资源身份、元数据、归属、生命周期及外部ID映射； -
Chunk/Embedding/Vector/Index是派生资源； -
F管理会话、上下文和最终答案； -
G1是授权权威，实际检索阶段必须过滤资源范围； -
WeKnora是候选专业组件，不替代F； -
RAGFlow仅对照候选，Semantica不作为平台宿主。

WeKnora与C1/F具体集成明确DEFERRED；存储、映射、凭据、权限接口和版本未冻结。

## 第5章 技术组件及复用责任

  ------------------------------------------------------------------------------------------------
  组件                  定位                   状态                               验证
  --------------------- ---------------------- ---------------------------------- ----------------
  Python                平台主体               CONFIRMED                          未完成整体验证

  MySQL                 平台元数据及关系事实   使用方向CONFIRMED；版本/结构OPEN   NOT_RUN

  Neo4j                 选择性实例图           使用方向CONFIRMED；版本/Schema     NOT_RUN
                                               OPEN                               

  Ontop                 C2关系型语义虚拟查询   架构定位CONFIRMED；版本/配置OPEN   NOT_RUN

  Semantica             B1/C1局部复用          策略CONFIRMED；API/版本CANDIDATE   NOT_RUN

  RDFLib                基础RDF解析            复用方向CONFIRMED                  NOT_RUN

  PySHACL               显式SHACL验证          按需，细节OPEN                     NOT_RUN

  WeKnora               文档RAG候选            CANDIDATE/DEFERRED                 NOT_RUN

  RAGFlow               对照候选               CANDIDATE                          NOT_RUN

  FastAPI               REST框架候选           CANDIDATE                          NOT_RUN

  Docker Compose        MVP组件运行/部署       方向CONFIRMED                      配置未验证

  向量数据库/对象存储   RAG底层                OPEN                               NOT_RUN
  ------------------------------------------------------------------------------------------------

### 5.1 能力---技术组件---复用/封装---自研责任矩阵（继承CAP编号）

> 下面覆盖 **24 项二级能力**，保留正式 CAP
> 编号。表内"平台代码责任"为对**已确认业务功能**的工程解释；框架/文件名是
> **CANDIDATE/PROPOSED**，不是用户已确认代码路径。`待验`表示未取得 PoC
> 证据。

  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  CAP/能力    平台代码责任（自主管理）                    可复用技术组件/能力（候选）         必要适配或二次封装                   自研重点 / 不重复建设                          方案状态；验证
  ----------- ------------------------------------------- ----------------------------------- ------------------------------------ ---------------------------------------------- ---------------------------
  **CAP-001   统一资产身份和登记                          Python/MySQL ORM                    ID与专业记录关联                     生命周期前置身份规则；不为每行数据建 A1        业务 CONFIRMED；实现
  A1**                                                                                                                                                                            CANDIDATE／待验

  **CAP-002   分类与通用元数据                            关系存储、校验库                    专业元数据引用                       A 分类规则与 B 专业字段隔离                    同上
  A2**                                                                                                                                                                            

  **CAP-003   责任与归属                                  关系存储                            与 G1 身份引用                       Owner 不等于访问授权                           同上；复杂责任流后置
  A3**                                                                                                                                                                            

  **CAP-004   统一资产目录发现及对外上下文获取入口        搜索/关系查询基础设施               聚合 B 内部专业内容、A5 关系、A6     统一访问接口；不复制 B 内容                    T-ARCH-10E
  A4**                                                                                        版本                                                                                CONFIRMED；Schema 待验

  **CAP-005   资产静态关联；关系型/属性图 Mapping 权威    MySQL、RDF/OBDA 技术辅助            触发 C2                              配置/版本/检查和 A5 单一管理入口；不是 ETL     T-ARCH-04
  A5**                                                                                        映射编译，图映射结果供专业组件消费                                                  CONFIRMED；编译待验

  **CAP-006   资产正式状态与版本                          元数据存储/校验                     对接 B 专业审核和 D/E/F 版本解析     版本权威、兼容保护；不复制 E2/F3               业务 CONFIRMED；算法待验
  A6**                                                                                                                                                                            

  **CAP-007   领域语义模型/TTL 导入登记与注解             Semantica Ontology、RDFLib/PySHACL  TTL/IRI 读取校验薄封装               原 TTL 权威、重导入策略、专业状态；不建编辑器  业务 CONFIRMED；Semantica
  B1**                                                                                                                                                                            策略已确认、API 待验

  **CAP-009   术语/指标/规则/流程规范/制度专业管理        关系型内容、C1 Document 引用        形式化指标规则输入与验证             B2.2/B2.3 权威口径，可执行就绪；不建复杂引擎   T-ARCH-05A---C
  B2**                                                                                                                                                                            CONFIRMED；表达结构待验

  **CAP-015   经验/分析路径/判断/决策/行动知识            专业存储与文档引用                  显式关联 B2 可执行部分               专业内容维护；F 推理，D 非自由判断引擎         CONFIRMED；实现待验
  B3**                                                                                                                                                                            

  **CAP-021   资源来源/持有与引用登记，文档与图派生关系   MySQL、Neo4j、文件/向量存储、可选   资源 ID、实体                        管理数据资源/文档；不建通用同步中心            业务 CONFIRMED；组件待验
  C1**                                                    Semantica/WeKnora                   IRI、检索索引、来源适配                                                             

  **CAP-022   语义虚拟配置准备、运行查询及结果规范化      Ontop SPARQL→SQL                    从 A5 生成 OBDA、Runtime             C2 专业控制面和查询面；不维护 B1/A5 第二份     T-ARCH-04A---J
  C2**                                                                                        校验/发布/回退                                                                      CONFIRMED；PoC 待验

  **CAP-023   统一结构化任务、语义/能力/授权/限制校验     Python 校验基础                     身份传递、引用解析、能力校验         通用任务边界，拒绝错误；不匹配逐业务执行定义   ETC CONFIRMED；Schema 待验
  D1**                                                                                                                                                                            

  **CAP-024   五类通用能力分派、轻量确定性执行            Ontop、Neo4j、RAG、基础受控函数     专业调用边界和错误映射               不重复建设引擎或 Workflow                      ETC、T-ARCH-05
  D2**                                                                                                                                                                            CONFIRMED；调用待验

  **CAP-025   结构化结果、真实版本和执行证据              Python 记录/日志基础                C2/图/文档执行元数据归一             单次任务证据；G2 才是跨域审计                  T-ARCH-09 CONFIRMED；Schema
  D3**                                                                                                                                                                            待验

  **CAP-026   基础与场景服务契约及有限固定组合            FastAPI/参数校验（候选）            D 任务模板/资产引用/固定步骤         稳定业务服务定义；不复制 B 公式、无通用流程    E-ARCH-05
  E1**                                                                                                                                                                            CONFIRMED；固定组合待验

  **CAP-027   服务注册/身份/版本/状态/依赖                关系存储                            基础服务依赖及 D 通用能力引用        注册不可覆盖，保留三状态；不复制 C1/2          CONFIRMED；字段待定
  E2**                                                                                                                                                                            

  **CAP-028   服务版本×渠道开放/下线                      Python HTTP 网关基础（候选）        渠道接入/可信身份上下文              发布≠授权；不建 API 网关管理平台               CONFIRMED；协议待定
  E3**                                                                                                                                                                            

  **CAP-029   两个首期标准应用与模板                      前端/LLM SDK（候选）                A 资产、E 服务、D 调用               标准问数/知识问答；不依附 WeKnora 业务对象     产品 CONFIRMED；技术待验
  F1**                                                                                                                                                                            

  **CAP-030   四组轻量配置、具体资产/服务/工具引用        关系存储、模型 SDK（候选）          A 统一访问、E3 授权服务引用          一个主要 LLM、轻配置；非 Agent Studio          CONFIRMED；Runtime 待选
  F2**                                                                                                                                                                            

  **CAP-031   应用测试/发布/版本/运行                     应用与日志基础                      G1/G2 和服务 D/E 调用                平台专业应用运行，详细状态/PAGE 属 P2          业务边界 CONFIRMED；实现
  F3**                                                                                                                                                                            OPEN

  **CAP-032   基本 RBAC、双身份/数据范围/默认拒绝         身份 SDK、数据库受限账户等（候选）  可信主体贯穿 A/D/E/C                 必要安全不可后置；复杂治理页面后置             T-ARCH-06
  G1**                                                                                                                                                                            CONFIRMED；技术待验

  **CAP-033   关键审计事件、关联检索                      数据库/日志基础                     D3 证据引用、E/F 调用关联            轻量审计，不存全部对话/业务结果                T-ARCH-09 CONFIRMED；Schema
  G2**                                                                                                                                                                            待验

  **CAP-034   跨域依赖变化/提醒/处理                      已有依赖/版本引用                   将来对接 A6/E2/F3                    完整建设后置，不提前实现自动影响中心           产品
  G3**                                                                                                                                                                            CONFIRMED（后置）；无实施
                                                                                                                                                                                  PoC

  **CAP-035   基础配置、运行健康、异常、用量              基本日志/监控基础                   组件状态汇总                         不建全量 APM/商业计费系统                      业务 CONFIRMED；实现待验
  G4**                                                                                                                                                                            
  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

**B 内部专业类别补足（不新增二级能力）**：B1.1=`CAP-008`
业务对象定义，由 B1/TTL
工具支撑；B2.1---B2.5=`CAP-010—014`，分别为术语、指标、规则、流程规范、制度与业务知识；B3.1---B3.5=`CAP-016—020`，分别经验、分析方法与路径、推理判断、决策逻辑与方法、行动知识。所有专业类型内容在
B；A4 只聚合可读视图，A5 只管理关联，C1
只管理资源。指标/规则在专业层的形式化表达与验证是新增**已确认方向**，具体公式语法、决策表技术与验证
UI 仍 OPEN。

## 第6章 A---G模块技术架构

### 6.1 A

A1---A6业务范围不变。A4提供目录发现和统一认知资产访问；A5是Mapping唯一权威；A6管理通用资产版本。A通过内部接口获取B专业内容，不复制B正文/公式。Discover/Get
Context为两个逻辑接口，具体REST路径、字段、缓存和裁剪算法OPEN。目录发现、专业内容读取、D执行、E调用权限分别判断。A不执行查询。

### 6.2 B

B1管理业务语义模型；B2.1---B2.5管理术语、指标、规则、流程规范和制度知识；B3.1---B3.5管理经验、分析方法、推理判断、决策逻辑和行动知识。B2.2/B2.3在确定性执行时负责正式定义、结构化表达和必要验证。B3主要供F/Agent认知上下文，确定性部分引用B2正式定义或受控函数。

### 6.3 C

C1负责平台资源登记、持有/引用型资源、Document身份和来源、必要图实例来源关联；不建设通用ETL/CDC。C2负责关系型数据语义虚拟化、Ontop运行配置准备/验证/激活/回退和受控查询。C2不拥有B1或A5业务定义权威。图和文档走各自专业访问路径。

### 6.4 D

D1统一任务及专业载荷校验；D2按五类逻辑能力分派；D3统一状态、结果、错误、实际依赖版本、来源和执行证据。一次D请求原则上一种主能力。D不管理逐业务执行定义、不自由规划、不直接编译SPARQL/SQL/Cypher。五类Payload
Schema为参考，不是冻结规范。

### 6.5 E

E1管理稳定服务契约、固定步骤和参数/结果映射；E2管理服务身份/版本/依赖；E3按版本×渠道发布。E使用轻量固定步骤执行器，不建Workflow；支持有限顺序D调用和受控字段映射，不支持任意循环、动态步骤和复杂分支。每次服务调用解析最新正式有效兼容依赖版本快照，内部多个D任务共享。默认Fail-fast。G1独立授权。

### 6.6 F

F1首期重点为智能问数、企业知识问答；模板是配置蓝本。F2平台自研轻量表单式编辑器，保留四组配置：应用基本信息、模型与应用级提示词、可用认知能力、对话交互。不引入Workflow画布或代码编辑器。Reference
Guidance是非执行性说明；真正运行由应用级提示词和受控能力配置决定。

F3
MVP：发布新版本后后续请求立即使用，包括已有Session下一轮；保留版本历史、基本多轮对话、Session历史和应用间隔离；不建设Session版本锁定、跨Session长期记忆、复杂摘要、独立Application
Test
Runner；保留发布前配置/依赖检查；Turn关联应用版本、D/E执行引用及必要RAG来源，不复制D3完整证据。

### 6.7 G

G1采用可信双身份（User Principal、Application/Agent Client
Principal）、基本RBAC、默认拒绝；Service
Identity仅用于底层组件连接。分别判断发现、内容读取、D执行和E调用。数据范围在C2、图和文档检索实际访问阶段执行。G2记录关键事件并关联D3证据，不复制完整结果。G3复杂跨域影响分析后置；G4提供基础运行状态、异常和用量。

## 第7章 核心接口及运行机制

### 7.1 A统一访问

`discover_assets`发现有权发现的资产；`get_asset_context`按需返回正式专业内容、语义/关联、版本和使用提示。上下文层级为`SUMMARY`、`STANDARD`、`EXECUTION_CONTEXT`方向。上下文提示不是可执行程序，也不授予D执行权限。

### 7.2 D统一任务契约

统一外壳逻辑包括`capability_type`、`target`、`payload`、`execution_options`、`correlation_context`和可信`principal_context`。

五类能力： 1. `RELATIONAL_SEMANTIC_QUERY`：受控IR，C2解释并生成SPARQL；
2. `GRAPH_QUERY`：受控实体、关系、方向、跳数和结果限制； 3.
`DOCUMENT_RETRIEVAL`：平台通用检索载荷； 4.
`BASIC_METRIC`：引用正式B2.2指标； 5. `BASIC_RULE`：引用正式B2.3规则。

D不接受任意SQL/SPARQL/Cypher/Python。字段/Schema未冻结。

### 7.3 指标与临时聚合

`REGISTERED_METRIC`引用正式指标；`AD_HOC_AGGREGATION`仅在无匹配正式指标且符合受限范围时使用。正式指标存在但未就绪、无权或有歧义时不得退化。临时结果不登记为正式指标。

### 7.4 D3结果和错误

结果状态：`SUCCESS`、`EMPTY`、`PARTIAL`、`FAILED`。错误类别：`INVALID_REQUEST`、`AUTHORIZATION_DENIED`、`ASSET_UNAVAILABLE`、`VERSION_INCOMPATIBLE`、`CAPABILITY_UNAVAILABLE`、`EXECUTION_ERROR`、`RESOURCE_LIMIT_EXCEEDED`、`INTERNAL_ERROR`。D3证据独立保存并以execution_id关联；G2只记录关键事件。

### 7.5 E固定步骤

E在调用开始解析服务依赖版本快照，执行预先声明的固定步骤，参数映射只允许字段引用和必要类型转换，默认Fail-fast。service_execution_id关联D执行，不复制D3证据。

### 7.6 专业接口参考

C2逻辑接口：`prepare_runtime_config`、`validate_runtime_config`、`activate_runtime_config`、`get_runtime_status`、`execute_semantic_query`。

图访问：`execute_graph_query`只读；`load_graph_instances`独立加载。

RAG逻辑接口：`retrieve_documents`、`get_document_reference`。具体RAG集成DEFERRED。

### 7.7 版本和身份

A6资产版本、A5
Mapping版本、C2运行配置、E2服务版本、E3渠道发布、F3应用版本分权管理。D单次执行和E单次服务调用解析一致版本快照。F应用新版本发布后对后续请求即时生效。G1可信身份贯穿实际数据访问。

## 第8章 工程架构及Codex开发约束

### 8.1 协作方式

CONFIRMED：业务模块负责制 + 前端独立协作 +
统一架构集成。人类负责人负责架构、接口、任务分配、审查和验收；后端按A---G负责；前端独立维护；共享契约统一管理。

### 8.2 统一工程目录

``` text
project/
├── backend/
│   ├── src/cognitive_platform/
│   │   ├── api/
│   │   ├── domains/
│   │   │   ├── a_assets/
│   │   │   ├── b_cognition/
│   │   │   ├── c_resources/
│   │   │   ├── d_execution/
│   │   │   ├── e_services/
│   │   │   ├── f_apps/
│   │   │   └── g_governance/
│   │   └── shared/
│   └── tests/{fixtures,unit,contract,integration,e2e}/
├── frontend/{src,tests}/
├── contracts/{api,schemas,examples}/
├── scripts/{data_setup,poc,development}/
├── docs/{architecture,development,poc}/
└── deployment/
```

该结构是后续修正后的当前参考。早期根目录`src/`和根目录`tests/`示例不再作为当前结构。`shared/`只放通用技术类型、错误和工具，不放业务模型。

### 8.3 分层和调用纪律

轻量四层：API Interface、Application
Services、Domain、Infrastructure。模块拥有数据写入权威；跨模块只通过公开Application
Service/Port/Contract；禁止跨模块直接访问Repository、ORM和数据库表；同进程直接调用，不用HTTP回环；第三方适配器归实际使用模块；禁止循环依赖。

### 8.4 凭据

区分User Identity、Application/Agent Identity、Service
Identity。C1保存连接元数据和credential_ref，不保存明文秘密。MVP环境注入凭据；专业组件使用独立最小权限账户。凭据不得进入Git、A上下文、Agent请求、执行证据或普通日志。

### 8.5 Codex纪律

任务明确模块、目录、契约、数据权威、权限、版本和验收；跨模块先更新contracts；不得擅自修改业务定义；测试替身不能冒充真实PoC；不得绕过D/G1；DEV-REFERENCE不得当作正式Schema；每次跨模块改动必须有契约测试。

## 第9章 部署与运行架构

### 9.1 MVP形态

CONFIRMED方向：单机部署 + Docker Compose +
Python模块化单体。前端、一个Python后端、MySQL为基础组件；Ontop/Neo4j按验证场景启用；RAG组件待选。MVP不建设Kubernetes、多节点集群、消息队列、分布式任务平台或高可用自动切换。

### 9.2 环境

Development、Integration/PoC、MVP
Deployment三环境共用工程结构，配置、凭据和数据隔离。支持轻量开发模式和完整集成模式。

### 9.3 网络/存储/备份

仅暴露必要前端和API入口；数据库和专业引擎通过内部网络访问。MySQL平台元数据必须持久化并具备基本备份恢复；Neo4j启用后纳入必要备份；TTL、Mapping等正式资产及必要配置可恢复；RAG文档/索引备份待选型后明确。

### 9.4 非功能要求

聚焦安全、正确性、可追溯性、可恢复性、基本性能和可维护性。服务器规格、并发、响应时间、SLA、备份周期、RTO/RPO均OPEN。历史4---8核、16GB仅为初始评估参考，不是确认规格。

### 9.5 后续运行管理

ENG-OPS-01---06虽被接受，但明确为FUTURE_ITERATION，不作为当前MVP重点。保留配置分层、迁移与启动分离、Liveness/Readiness、结构化日志、有限重试和恢复等参考。

## 第10章 核心技术运行链路

1.  资产准备：B定义 → A统一登记/关联/版本 → C提供必要资源 →
    A提供授权引用。
2.  B1---A5---C2---Ontop：TTL+Mapping+资源 → OBDA生成/验证 → Ontop运行 →
    D2查询 → D3证据。
3.  关系事实与图实例：同一模拟MySQL数据分别用于关系查询和选择性图加载，使用稳定IRI关联。
4.  A统一上下文：G1授权 → A4发现/A5关联/B专业内容/A6版本 → 裁剪上下文。
5.  F/Agent---D：结构化单能力请求 → D1校验 → D2专业执行 → D3结果/证据 →
    F解释。
6.  E固定服务：E1定义 → E2注册 → E3发布 → G1授权 → E解析依赖快照 →
    顺序D调用。
7.  F应用运行：F2配置 → F3发布新版本即时生效 → Session/Turn运行 →
    A/D/E/RAG按需调用 → 保存引用。
8.  权限版本证据：双身份 → G1授权 → 实际访问层约束 → 版本快照 →
    D3证据/G2事件关联。

## 第11章 MVP边界与后续扩展

  ---------------------------------------------------------------------------------------------------------------
  分类       当前处理
  ---------- ----------------------------------------------------------------------------------------------------
  MVP核心    Python模块化单体、A---G职责、MySQL逻辑隔离、A5/C2、D单能力、E固定服务、F轻量Runtime、G1/G2最小治理

  详细设计   API/Schema、IRI、Mapping矩阵、指标/规则表达、E映射、权限矩阵、审计字段、部署参数

  开发验证   Semantica、Ontop、Neo4j、D、A上下文、E/F、G1/G2真实数据验证

  后续迭代   ENG-OPS、复杂G3/ABAC、长期记忆、独立应用测试、复杂运维

  暂不建设   通用ETL/CDC、复杂Workflow/Agent Studio、完整指标规则引擎、微服务集群、Kubernetes、消息队列
  ---------------------------------------------------------------------------------------------------------------

本文不构成全平台研发排期或工作量承诺。

## 第12章 当前OPEN索引

  OPEN              内容                                       关联模块
  ----------------- ------------------------------------------ -------------
  OPEN-ARCH-01      C1资源/E2服务稳定引用及专业对象模型        A/C/E
  OPEN-ARCH-02      TTL注解、跨领域引用、重导入/回滚           B1/A6
  OPEN-ARCH-03      Mapping/IRI/OBDA/权限下推/聚合/跨DB限制    A5/C1/C2/D
  OPEN-ARCH-04      D统一外壳、五类Payload、错误/限制          D/F/E/G1
  OPEN-ARCH-05      B2指标规则形式化和可执行就绪               B2/D
  OPEN-ARCH-06      E固定步骤映射、错误、依赖快照              E/D
  OPEN-ARCH-07      A上下文API、裁剪、关联深度、协议           A/B/F
  OPEN-ARCH-08      双身份、后台Agent、数据范围下推            G1/D/C/F/E
  OPEN-ARCH-09      兼容标准、C2 last-good、E依赖快照          A6/B/C2/D/E
  OPEN-ARCH-10      D3/G2 Schema、脱敏留存、失败保护           D3/G2
  OPEN-ARCH-11      组件版本、许可、性能、部署和全局MVP        全域
  OPEN-ARCH-12      F3页面/状态、Owner审核、G页面              F/G
  OPEN-TECH-SEM     Semantica API、保真、图Driver/Provenance   B1/C1
  OPEN-TECH-RAG     RAG选型、WeKnora集成、F Runtime            C1/F
  OPEN-TECH-C2-UX   C2技术诊断入口如何呈现                     A5/C2
  OPEN-4.4          三级PoC及验证顺序未获用户确认              全域

## 第13章 技术架构继承说明

后续窗口/Codex必须继承第一阶段V1.2、第二阶段V1.1和本文CONFIRMED架构；按文档二处理正式基线差异；使用文档三区分决策、参考和OPEN；使用文档四作为交接入口。不得恢复SUPERSEDED方案、扩大MVP、把DEFERRED升级为强制任务、将未验证标记PASSED或擅自改变业务能力/产品交互。新决策编号连续维护，修改必须说明替代关系、理由、影响文件和验证计划。


## 第14章 V0.3跨阶段同步说明（仅引用和状态更新）

2026-11-12第一阶段正式业务文件更新至V1.2、第二阶段产品文件和H03更新至V1.1。**本文件原V0.2已确认A—G、B1/A5/C2、D/E/F、G1/G2、模块化单体及组件复用边界保持NO_CHANGE**，没有重新选择技术架构、增加CAP或冻结未确认Schema。当前有效引用参照文档首页§1.2。

- 第一阶段24项二级能力及CAP-001—035保持不变；CAP-023原显示名称作为历史名称保留，通用任务匹配为有效技术机制；原D逐业务定义方案SUPERSEDED。
- PAGE-D-01/02/03与PAGE-C2-01/02/03保留历史编号，当前MVP独立用户操作路径已按ARCH-CR-012/021在产品V1.1中修订；F2/F3按ARCH-CR-025/026同步。
- DEC-019—021编号冲突不能自行重编号：第一阶段同号DEC保留正式业务原义，part2 D专题同号标签仅供历史追溯，技术主题用名称引用并标记编号待核定。
- ARCH-CR已回写状态见`03_baseline_revision_guide_v0.3.md`，技术验证仍NOT_RUN/NOT_STARTED；WeKnora集成DEFERRED、ENG-OPS-01—06仍FUTURE_ITERATION，POC-PLAN-01—03仍PROPOSED。

## 第15章 T04 ABC 专业接口与职责补充

2026-12-13 受控增量，技术架构 V0.3。对应[修订登记](./03_baseline_revision_guide_v0.3.md) ARCH-CR-027～032。既有章节及历史验证状态保留。设计适用范围和本机技术验证分别记录，未签跨模块协议仍为 OPEN。

### 15.1 A4 发现与按需上下文（ARCH-CR-027）

Discover 发现候选，Get Context 按需读取，Context Bundle 可显式组织一个或多个精确根。单项与联合读取复用同一 Reader，按局部、授权及预算裁剪，分别表达授权投影、依赖覆盖与执行就绪。历史层级仅作兼容，不能保真时拒绝。

### 15.2 B1、A5 与 C2 门禁（ARCH-CR-028）

B1 以精确 TTL 模型包为语义权威。A5 是 Mapping 唯一业务配置权威，正式发布核验精确版本、专业审核、A6 生效与权限。C1 供原生结构，C2 按正式发布派生并独立验证和激活。

### 15.3 B2 正式取得与规则定义（ARCH-CR-029）

B2 对指标声明口径与合法取得方式。RESULT 核完整贡献后直读，FACTS 按独立集合核范围、单位、共同观察、覆盖与终页，禁止静默回退。规则区分硬软、适用与判断、缺证与技术失败。默认 Strong Kleene，可显式要求 REQUIRE_COMPLETE。定点量、单位、尺度和有限数量运算属于专业定义，执行归 D。

### 15.4 B3 知识组织与依赖（ARCH-CR-030）

B3 五类独立管理，复用公共组织、稳定局部引用和资产级约束。专业版本声明 REQUIRED、CONDITIONAL、OPTIONAL，条件未获可信判定时保持未决。U-KG 统一逻辑引用，保留专业存储。B3 不引用 E。

### 15.5 C1、C2 事实与证据（ARCH-CR-031）

C1 管理通用数据与知识资源、来源和受控图事实。关系语义访问由 C2 经 Ontop 完成。实际供给须校验精确范围和双主体授权，保留可复核的读取证据。共同批次不保证跨系统原子性。

### 15.6 职责与后置专题（ARCH-CR-032）

F 管理任务和会话，D 校验并执行结构化单能力，E 按需参与，G 负责双身份授权与审计。十角色及原职责不变。联调模板仅为候选。B2.4/B2.5 保留正式定义，流程规范、制度与文档知识联合消费本轮延期。
