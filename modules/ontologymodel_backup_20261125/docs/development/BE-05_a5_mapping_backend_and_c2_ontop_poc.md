# BE-05｜A5 Mapping最小后端开发与C2/Ontop真实PoC——Codex执行说明书

> **项目**：企业认知与认知服务平台（认知底座项目开发）  
> **文件建议归档位置**：`docs/development/BE-05_a5_mapping_backend_and_c2_ontop_poc.md`（如仓库已有同名文件，先检查并报告，不覆盖）  
> **版本**：V1.0｜2026-11-20  
> **设计状态**：`SCOPE_APPROVED`——项目负责人已批准BE05-D15范围及验收口径。本文件为该范围的工程化执行约束；**生成文件不等于授权Codex立即执行、数据库迁移或外部组件操作**。  
> **分工**：ChatGPT负责方案审查/结果评审；项目负责人负责范围及高风险授权；Codex负责真实仓库核验、实现、测试及证据。  
> **核心原则**：A5是唯一Mapping业务配置权威；C2使用A5快照派生OBDA并验证；Ontop承担SPARQL→SQL；不修改B1 TTL 1.1.0、不重做BE-03/04成果。

## 0. 审批范围、启动规则与强制停止点

### 0.1 已批准的设计范围

- **BE05-D01—D08**：A5关系型Mapping优先；Mapping管理和静态检查独立于C2；C2派生Ontop配置；统一管理关系型与属性图Mapping的业务方向，图Mapping首期仅保留基础来源/导入/版本兼容契约；使用两组独立MySQL做真实PoC，Ontop版本为5.5.0。
- **BE05-D09**：由Codex完成11表、B1 TTL及依赖的只读核验；报告结论作为本任务事实输入，PoC实际查询仍`NOT_RUN`。
- **BE05-D10 V2、D11—D12**：已识别的B1语义缺口与可选最小补充原则保留为设计参考；**最新决策覆盖此前的前置实施建议**。
- **BE05-D13/D14（最新调整）**：**暂不修改TTL、不导入B1 1.2.0候选补丁、不把语义补齐作为BE-05前置条件**。后续实跑遭遇明确语义阻塞，单独报批最小B1变更。
- **BE05-D15**：本期交付A5最小关系型Mapping后端、必要普通关联、静态检查、持久化、权限、版本及C2/Ontop真实PoC；A1/A2/A3/A6完整建设、C2生产运行能力、Neo4j图Mapping完整编辑、前端均不属于本期。

### 0.2 授权分级

| 级别 | 允许的动作 | 规则 |
|---|---|---|
| `G0` | 阅读设计/源码/契约、`git status`、只读Schema及TTL检查、提出实施计划 | 收到独立BE-05启动指令后执行；禁止修改 |
| `G1` | 批准目录中的后端/测试/契约/迁移**文件编写**、纯逻辑/模拟测试、安全离线静态验证 | 须有明确BE-05启动授权；在批准范围内连续完成，不逐文件重复请示 |
| `G2-DB` | 连接真实测试数据库、创建/迁移A5专用测试表、写入隔离测试数据、真实C1资源登记 | **逐项独立授权**；提交数据库名、DDL、权限、变更面、恢复/校验计划后等待放行 |
| `G2-ONTOP` | 启动本地Ontop进程/Endpoint（如需要）、使用真实JDBC只读账号、执行OBDA验证与SPARQL查询 | **单独授权**；先提供调用命令、文件位置、目标库及不产生写入的证明 |
| `G3` | 改原TTL/BE-04离线映射、源业务表或Neo4j数据，动生产部署、修改G1实现、安装依赖、变更`requirements.txt`、开启业务REST、Git提交/推送/清理 | 本说明书**不授权**；如确需实施，单独列出并重新审批；不以G2许可替代 |

**最重要：本文件的批准不代表所有G2/G3已经批准。** Codex应先完成`G0`现场核验，集中报告计划；得到用户明确BE-05启动许可后实施`G1`，到G2前停点申请，不因已经看到本说明书自动执行。

## 1. 权威依据与现场事实

### 1.1 必须按顺序读取

1. 仓库根`AGENTS.md`和`docs/00_current_project_baseline_index.md`。
2. `docs/01-business-design/`：`01_platform_blueprint_v1.2.md`、`01_capability_catalog_v1.2.md`、`01_decision_log_v1.2.md`。
3. `docs/02-product-design/02_platform_product_design_v1.1.md`，重点**§5.3 A5**、§7.1 C1、**§7.2 C2**。
4. `docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md`，重点§3.2、§4.3—4.5、§7.6及工程边界。
5. `docs/05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md`，重点A5/C2/OBDA、G1及§6.11的Schema冻结边界。
6. `docs/03-architecture/03_baseline_revision_guide_v0.3.md`、`docs/06-handoffs/H03_architecture_handoff_v1.1.md`、`docs/06-handoffs/03_technical_architecture_handoff_v0.3.md`。
7. 真实仓库中的BE-01—BE-04开发说明、合同、报告及当前源码；特别是`contracts/BE-02_abc_module_contracts.md`、`contracts/BE-02_g1_security_contract.md`（若存在）、BE-03 B1契约、BE-04 C1契约与执行报告。
8. `backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl`及BE05-D09只读核验报告、BE-04 Neo4j实例/TTL映射审查报告、`供应链本体模型设计详细说明.md`V1.0（后者仅为业务设计参考，不代替TTL权威）。

历史文件位置仅为定位提示；必须以本机真实基线索引、源码、Git现状为准。未找到的文件报告缺口，不虚构已存在的服务/契约。

### 1.2 事实锚点（开发前重新只读确认）

- **B1权威原件**：TTL `owl:versionInfo=1.1.0`，记录的原始SHA-256：`e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`；RDFLib解析1315三元组。正式A6发布未证实。不得将曾出现的含多余字符的报告摘要当真，实施前现场重新计算64位SHA-256。
- **BE-03**：B1已实现候选模型包、真实原字节/版本/校验、浏览及读取契约；复用`B1Service`的公开读取接口，不复制TTL解析索引或直查B1表。
- **BE-04**：C1后端与隔离持久化、7表85行MySQL离线复制、Neo4j选择性加载验收已通过；**正式平台元数据库选址、真实业务C1资源登记、生产G1接入尚未完成**。`be04-src-*`为离线来源标识，**不是正式`resource_id`**；B1 TTL并非Neo4j图实例。
- **A1/A2/A3/A6/A5/C2**：D09核验时A1/A6等仅有逻辑契约，A5/C2尚无相应正式服务与持久化；Codex核对最新现场状态。
- **历史任务编号冲突**：BE-02交接曾用“BE-05”指向A1/A2/A3；本期经批准的**BE-05专指A5 + C2/Ontop PoC**。保留旧交接历史，勿静默覆盖，报告后续A1/A2/A3任务需另行编号/规划。
- **本地PoC环境**：`C:\ontop\ontop.bat`，Ontop 5.5.0；Temurin Java 17.0.20.1；`C:\ontop\jdbc\mysql-connector-j-26.10.0.jar`。CLI版本与帮助命令已运行成功；JDBC真实握手/OBDA解析/实际查询尚未通过。

## 2. 交付边界和模块权威

### 2.1 本期必须实现（A5主体）

1. **Mapping配置与映射项两层结构**：关系型对象→表/视图、属性→字段/受限类型转换、关系→同源JOIN及条件；含来源键、实例IRI模板、B1确切版本、C1确切资源引用、来源与审查信息。
2. **真实A5内部Application Service/Port/Contract**：配置创建、读取、列表筛选、受控修改、版本/并发冲突；映射项维护和静态诊断。以当前工程契约惯例确定方法名，**不因示例名而冻结API/Schema**。
3. **A5独占MySQL持久化**：独立表/显式迁移，事务、唯一性、乐观并发/不可变版本语义与跨连接读取；不得写入其他模块表。
4. **最小普通资产关联**：可保存必要的来源、引用、依赖类型关系；不伪造A1通用资产身份，不复制C1专业来源关联，也不恢复旧D逐业务执行定义绑定。
5. **静态校验及异常诊断**：B1术语IRI及具体版本、C1资源类型/结构与可见范围、映射项形态/字段类型、JOIN两端及字段、键定义、IRI模板、同源约束、冲突/版本等；可以单独于Ontop完成，不能因此宣称运行验证成功。
6. **G1调用方安全**：使用BE-02现有可信身份、用户＋Application/Agent双身份和资源范围Port；生产身份/授权未接通时默认拒绝，不使用PoC凭据替代业务授权。
7. **属性图后续兼容最小契约**：仅在同一A5管理模型中保留`RELATIONAL`/`PROPERTY_GRAPH`类型区分和可选来源清单、导入指纹、B1锚点、C1图资源引用、审查/版本兼容字段；不要求完整属性图Mapping编辑/转换/自动激活。已TTL对齐的BE-04图不强制重复维护Mapping。

### 2.2 本期必须真实验证（C2/Ontop PoC，不等于C2产品后台）

- C2方向的**局部PoC实现**从A5授权读取的**候选Mapping版本快照**及B1原始TTL、C1资源元信息派生Ontop `.obda`文件；A5业务Mapping不以OBDA文件本身为唯一权威。
- 使用Ontop 5.5.0分别连接A、B两套MySQL逻辑数据库，完成配置解析、实际JDBC只读连接、SPARQL→SQL行为与查询结果验证；写入型数据库权限不得提供给Ontop。
- 必须记录派生OBDA指纹、源Mapping版本、B1版本、资源引用、工具版本、查询文本/摘要、预期与实际、失败和空结果；敏感连接信息仅走受控配置，不提交Git或日志。
- 这只是独立PoC：**不建设完整C2运行配置持久化、生产激活、last-good自动切换、开放Endpoint、完整权限下推或D执行接口**。任何已存在生产配置不得被PoC覆盖；必要时仅本地临时执行，结束清理临时产物需遵守用户文件保护要求。

### 2.3 明确不做

- 不改B1 TTL 1.1.0，不实施曾提议的1.2.0补丁，不覆盖BE-03已登记模型包。
- 不改业务源表/目标7表、数据、表注释、Neo4j实例、BE-04离线加载脚本与清单；不建设ETL/CDC/同步。
- 不做完整A1/A2/A3/A4/A6、资产Owner/审批工作台、正式生效、生产Mapping REST/前端页面。
- 不做全量属性图Mapping CRUD、图查询运行接口、Neo4j重加载。
- 不做C2独立用户Mapping页面、任意SQL/SPARQL输入接口、任意跨JDBC源JOIN或联邦查询、完整SPARQL查询服务/数据库权限下推。
- 不擅自引入ORM/迁移框架、安装软件、升级依赖、启动/停止容器。

## 3. A5内部领域对象、约束与接口要求

> 下列为**必须覆盖的业务信息/不变量**，不是冻结表名、Python类名或JSON字段名。Codex核验现有代码后确定最小物理Schema并在G1计划中列示。

### 3.1 Mapping配置（管理单元）

至少保有：A5自身稳定配置ID、名称/描述、类型（关系型/图）、B1模型包**确切版本及成员/术语IRI定位**、C1引用的`resource_id`集合、候选状态、配置版本与修订号、创建/修改的可信主体引用、来源/审核/导入指纹（适用时）、诊断摘要。`mapping_id`**不等于**`asset_id`、`resource_id`、业务实例IRI、B1类IRI。

### 3.2 映射项（配置内部）

- `CLASS`：源表/视图及候选键映射B1 Class；一个源表可支持多个有据可依的映射项。
- `DATA_PROPERTY`：来源列（必要时明确受控转换）映射B1数据属性；验证domain、range、SQL类型、NULL政策；子值对象用父键＋角色构造稳定IRI。
- `OBJECT_PROPERTY`：来源键/受限JOIN映射B1对象属性；必须明确方向、连接条件、端点资源及实例IRI规则，不依赖未声明的物理外键。
- 每条映射项具有配置内稳定标识、排序/版本归属、来源引用、诊断；字段重名、来源冲突、歧义关联须可定位，不凭字段名相似度自动接受。
- 只接受可验证的结构化字段引用、受限等值JOIN/筛选和白名单类型转换。**不接受由用户提交任意可执行SQL文本**作为A5通用配置。PoC生成SQL只能由可信受限规则决定，复杂表达式另报批。

### 3.3 版本、生命周期和状态隔离

- A5候选Mapping可独立保存/修订；已形成不可变快照的版本不得原位覆盖。更新必须产生明确修订/版本并执行并发冲突检测；同版本不同内容拒绝或冲突。
- A5候选/静态检查结果 ≠ B1专业审核 ≠ A1统一资产身份 ≠ A6正式有效 ≠ C2运行验证/激活。**不创造与A6同名的伪正式状态或自动发布逻辑**。
- 引用B1具体模型版本及IRI，不擅自升到“最新”；引用C1正式`resource_id`而非裸表名作为资源身份。资源缺失、未授权或版本不兼容时拒绝相应受控操作。
- 数据库失败须事务回滚；并发修改只能出现符合预期的一方成功或明确冲突；历史修订可追溯。

### 3.4 只读依赖接口与G1

- B1：经现有B1公共Application Service/Port读取模型包/索引，不直查B1表、私有Repository。
- C1：经C1公共Application Service/Port读取源/资源类型、定位、授权可见范围、结构元数据与`credential_ref`（不得直接解密），不得直查C1表。
- G1：复用可信身份上下文/授权Port并作用于**列表、详情、创建、修改、校验、关联查询的真实结果集**；缺可信身份或无授权默认拒绝。测试用可信替身只能用在隔离/模拟测试中，不构成生产身份已接入。
- A1/A6尚无正式服务时，A5仅管理专业候选Mapping和可明确引用的非正式关联；不可把A5配置ID冒充A1统一`asset_id`，不伪装正式生命周期。

### 3.5 静态校验分层

| 层级 | A5承担 | 不能假称 |
|---|---|---|
| 结构 | Mapping配置/项完整性、受限字段表达式、版本一致性、重复定义/非法类型 | 已通过真实数据库查询 |
| 语义 | B1确切IRI、Class/Property种类及domain/range、端点方向 | 业务关系事实必然存在 |
| 资源 | C1资源存在、类型匹配、字段/注释快照、可见范围与连接归属 | C1快照等于当前物理Schema或资源已生产启用 |
| 身份/键 | 键声明、IRI模板可用性、NULL/空键冲突策略、同源JOIN条件 | 在未读取真实数据时已证明全表唯一、无孤立引用 |
| 运行 | **A5只接收并保存C2 PoC的只读诊断引用（可选）** | A5自己执行SPARQL、SQL、物理数据读取或宣布生产激活 |

**A组无物理主键**：候选`order_id`、`wo_id`、`op_id`、`id`仅在D09快照中非空唯一。静态校验只能确认声明和结构；真实键重复、空键、孤立引用应在获授权的**C2/PoC只读数据准入检查**中实测。未通过者阻断相关映射的运行验证，不静默合并或编造业务身份；是否扩大影响按可复现结果报告。

## 4. 11张表：固定检查范围与映射验收边界

### 4.1 A组：`ontology_demo_database`（4表，D09基线28行）

| 表 | D09行数 | 首批B1语义与查询范围 | PoC验收 |
|---|---:|---|---|
| `customer_orders` | 4 | `sc:CustomerOrder`；ID、日期、状态、数量等已有属性 | 对象数4；与工单关系明确 |
| `production_orders` | 4 | `sc:ProductionOrder`；ID、计划数量/时间；订单引用 | 对象数4；订单→工单4条 |
| `operations` | 12 | `sc:Operation`、`sc:TimeModel`；工序、状态/时间、工单归属 | 对象数12；工单→工序12条 |
| `operation_dependencies` | 8 | `sc:OperationDependency`及`sc:precedes`，方向为**前序→后序** | 依赖8条；无反转/错误联接 |

上述各表当前**没有物理主键、唯一约束或索引**。先只读检查候选键、NULL、JOIN端点和重复，再执行PoC。`overlap_percentage=1.00`口径OPEN，不用于计算和推断；不通过DDL给源表补主键。`DATETIME`业务时区未确认时只进行明确保真的字段及数据类型测试，不伪造时区语义。

### 4.2 B组：`cognitive_platform_data`（7表，D09基线85行）

| 表 | D09行数 | 本期处理及明确限制 |
|---|---:|---|
| `inventory` | 9 | 必须完成`sc:Inventory`、`sc:QuantityModel`及四维数量的已有TTL Mapping；验证9个库存对象及`available_qty`非空 |
| `atp_commitments` | 2 | 必须映射`sc:ATPCommitment`现有标量语义；`order_id`指向A组订单，**不要求跨库Ontop对象关联**；JSON快照暂不虚构 |
| `inventory_inbound` | 2 | 使用已有`sc:InTransitItem`：`source_type='PO'`时`source_id→sc:po_id`、预计到货日、数量。SQL来源核对2条采购引用可独立执行，但**TTL无PurchaseOrder类与在途采购单对象属性**，不生成虚构对象边；库存归属不确定时不生成`in_transit_details`实例边 |
| `purchase_orders` | 2 | 保留C1资源与普通来源依赖，作为在途来源校验表；因当前TTL无采购单类，**不强制专业对象映射、不虚构Class** |
| `work_center_calendar` | 70 | 保留C1资源及结构、工时字段与语义缺口；当前TTL无逐日日历类/同粒度属性，**不强行映射到CapacityModel标准产能** |
| `work_center_shifts` | 0 | 保留既有`sc:ShiftDef`的候选结构/Mapping设计；在缺少非空数据和可核验工作中心/产能模型端点时不强制运行查询有值；必要时仅验证空结果及结构 |
| `work_center_maintenance_schedule` | 0 | 保留既有`sc:MaintenancePlan`类型和`sc:maintenance_schedule`关联的候选结构；TTL尚缺维护详细字面量属性，不虚构IRI；空结果符合预期 |

B组采购单/日历/维护语义缺口记入验收的`OPEN/DEFERRED`列表而非错误实现。`inventory_inbound`无工厂/库位，不用物料编号恰好匹配来推导特定Inventory归属。班次和维护表**零行合法，不要求插入测试数据**。B组2条ATP与A组订单取值在内存曾匹配，但不等于跨库联邦查询已实现。

### 4.3 统一语义IRI与实例IRI

- `sc:` = `urn:enterprise-cognitive-platform:supply-chain#`，必须针对实际TTL的Class/Property完整IRI校验，不因Markdown示例就补出声明。
- 实例IRI候选采用“稳定来源范围＋业务类型＋原始业务键”；值对象加固定角色。规范应复核BE-04现有主数据身份与转义，**不得改BE-04图加载器的IRI策略**。
- 原始业务键大小写、Unicode、空值及转义必须有一致性测试；当无法保证与BE-04现有图身份一致时保留兼容诊断，不伪称跨Neo4j/Ontop实体已融合。

## 5. C2/Ontop PoC技术执行要求

### 5.1 配置派生与独立性

1. 从授权读取的A5不可变候选Mapping版本和B1 1.1.0原始TTL构建C2 PoC输入。C1资源必须是真实可追溯的来源身份；见§6集成关口。
2. 分别生成`A`和`B`两套派生映射/连接配置；**禁止把两个JDBC连接强行写成同一支持任意JOIN的配置**。
3. OBDA遵循Ontop 5.5.0官方语言要求：`[PrefixDeclaration]`、`[MappingDeclaration] @collection [[...]]`；每条断言包含唯一`mappingId`、`source`、`target`；`source`为经受限声明派生的投影/同库JOIN，`target`使用经校验的IRI模板和类型化字面量。
4. 先验证源列投影和JOIN正确性，再验证OBDA/TTL解析，再跑SPARQL，出现兼容性缺口时记录具体组件错误，不用人工手写完全脱离A5来源的“第二份权威Mapping”替代。
5. Java 17、Ontop 5.5.0、MySQL JDBC 26.10.0的安装存在性已核验；实际使用前检查真实版本、连接配置与驱动加载，不泄露JDBC用户名密码。MySQL `.properties`等真实凭据文件只能位于用户批准的非Git安全位置，报告不包含内容。
6. 优先使用CLI `validate`及`query`完成隔离PoC，**不要求长期启动Endpoint**；若需启动Endpoint，须列入`G2-ONTOP`具体审批。
7. 日期/时间、`decimal`、NULL、布尔和实例IRI编码必须有正常与失败样例；复杂JSON只做审查过的有限子集，不为实现PoC强制添加函数库或改B1。

### 5.2 核心查询基准（D09的预期值，实测后才可判定PASSED）

**A组：** 订单→工单→工序，期望12个不同工序。

```sparql
PREFIX sc: <urn:enterprise-cognitive-platform:supply-chain#>
SELECT (COUNT(DISTINCT ?op) AS ?n)
WHERE {
  ?order a sc:CustomerOrder ; sc:triggers ?wo .
  ?wo sc:contains ?op .
}
```

**B组：** 库存→数量模型→可用数量，期望9个不同库存对象。

```sparql
PREFIX sc: <urn:enterprise-cognitive-platform:supply-chain#>
SELECT (COUNT(DISTINCT ?inv) AS ?n)
WHERE {
  ?inv a sc:Inventory ; sc:quantity_model ?model .
  ?model sc:available_qty ?qty .
}
```

另需验证：A组订单工单关联4、工单工序关联12、前序依赖8及端点方向；B组`ATPCommitment`2、`InTransitItem`2、在途对应采购来源SQL核对2；班次/维护结构校验和0结果；`purchase_orders`与`work_center_calendar`不计入专业语义查询通过数量。以上计数是**2026-11-20现场快照**，PoC前复核行数/来源指纹，如已变化需注明差异及新预期，不删除或修改真实业务数据。

### 5.3 负面验证及停止条件

- 缺少/无权读取B1版本、C1正式资源引用或授权范围：拒绝对应操作，明确是`BLOCKED`还是`FAILED`。
- 无效的Class/Property IRI、类型不合、列不存在、JOIN端点缺失、空/重复键、IRI编码碰撞：生成针对映射项的诊断，不能把错误映射作为可运行结果。
- Ontop读取失败、JDBC驱动失败、数据库掉线、SPARQL空结果和语义兼容问题分别记录；**空表返回0属于预期结果，不能替代非空查询通过**。
- 未授权用户或缺省G1身份不可通过A5候选调用取得真实数据。PoC独立连接只证明组件读库，不代表生产数据范围/策略下推已经实现。
- PoC不得激活/覆盖任何正式C2配置。若将来存在last-good，本期仅核验“不触碰”，不声称实现自动回滚。

## 6. C1真实资源登记与隔离测试策略

1. **C1拥有资源登记写入权威；A5只能引用**。对A/B两个MySQL数据库及11张表，需要正式可追溯的C1`source_id/resource_id`才能宣称A5↔C1真实集成。
2. 既有BE-04隔离库里的3个合成源、7个合成资源不等于上述11张真实资源；`be04-src-*`不能替代C1正式`resource_id`。
3. 在**G1/L1纯离线及A5自有隔离数据库单元/集成测试**中，可以使用清楚标记的合成B1/C1服务替身或隔离测试资源，证明A5逻辑与持久化；报告必须标记`TEST_FIXTURE`，不宣称真实C1登记完成。
4. 要对真实11表建立持久A5引用链时，Codex先提出**C1登记子计划**：实际目标元数据库、现有C1迁移状态、受控身份、11表非敏感定位/注释快照、唯一`resource_id`产生方式、权限、可回滚范围、`credential_ref`来源、操作是否会影响既有隔离记录。经`G2-DB`**独立批准**后，通过C1**公开服务**登记；禁止SQL直写C1表。
5. 如正式元数据库、生产身份或C1登记前提未就绪：A5候选/隔离功能仍可继续验收；真实C1集成标记`BLOCKED/NOT_RUN`。独立Ontop PoC如使用经过批准的临时非生产来源清单，必须明确标注**仅是组件PoC、并未形成正式C1引用闭环**，不得冒充端到端通过。
6. 不要求将本任务扩大为正式平台整体部署，不擅自指定新的平台元数据库名；不能为了完成验证临时生成假正式`resource_id`。

## 7. 目录白名单、代码规范及禁止项

### 7.1 G1阶段可新增/修改的范围（按真实仓库定位）

- `backend/src/cognitive_platform/domains/a_assets/`下A5专业模块及必要公开内部Application Service/Port/Repository（实际目录核查后确定）；禁止顺手实现A1/A2/A3/A6。
- `backend/tests/unit/`、`backend/tests/contract/`、`backend/tests/integration/`中的A5专属测试及必要的经批准契约回归。
- `contracts/`中的BE-05 A5内部契约/必要B1/C1服务衔接定义；若涉及改变已有跨模块契约的语义，先报告并等待确认。
- `scripts/migrations/a5/`中的**新增、显式执行**的A5自有DDL（只编写/静态检查，不在G1阶段执行）。
- `scripts/poc/be05/`下独立C2/Ontop PoC命令、映射派生器、**无秘密的**示例配置、固定查询与验证脚本及README；不得把用户凭据写入文件或Git。
- `docs/development/reports/`下BE-05诊断、实施、测试和验收报告（按工程约定记录；不覆盖BE-04历史资料）。

如上述目录尚不存在，允许在正式BE-05启动的G1阶段按既有组织新增必要目录；不得假设已存在完整A5模块。`frontend/`、`deployment/`、`backend/resources/ontology/`、`scripts/data_prep/be04/`、`domains/b_cognition/`和`domains/c_resources/`既有专业实现默认只读。如发现必须修改这些位置，暂停受影响部分并申请白名单变更。

### 7.2 工程约束

- Python模块化单体，A5与B1/C1/G1通过公开Application Service、Port/Contract；**禁止跨域Repository、ORM、数据库表直接访问**，禁止循环依赖。
- 优先复用既有`mysql-connector-python`、RDFLib、显式SQL/迁移和共享错误模型；不自行引入SQLAlchemy/Alembic、不升级基础依赖。
- MySQL语句参数化，数据库标识符来自严格校验和允许列表；事务失败回滚；不允许应用启动自动建表或迁移。
- 内部服务为默认交付，不自动装配生产REST路由；不得靠公网开放Ontop Endpoint证明PoC。
- 生产默认拒绝，真实G1未就绪不绕过；PoC连接独立最小只读MySQL账号，不在日志/证据输出密码或业务敏感数据。
- 保存用户原有Git修改，不执行Commit/Push/Reset/Rebase/Clean；不提交`.env`/临时`.properties`或凭据文件。

## 8. 分阶段工程步骤、交付和停点

| 阶段 | 工作 | 需要的证据 | 停点 |
|---|---|---|---|
| `S0｜现场复核` | 只读检查AGENTS、基线、Git、BE-01—04、接口/Schema及既有TTL摘要，检查历史BE-05编号冲突和实际目录 | 现状表、风险与单次文件/数据库计划 | 若与确认范围冲突立即停受影响项 |
| `S1｜A5最小开发` | A5内部模型、服务、Repository、迁移文件、必要普通关联、静态校验、G1拒绝、单元/契约/模拟测试 | 源码差异、测试退出码、契约和无真实写入证明 | 不执行DDL，不写真实库 |
| `S2｜MySQL隔离持久化` | 审批隔离库/权限/DDL；显式执行A5专用迁移，真实写入测试、回滚/并发/重连；必要时独立审查C1真实资源登记 | 数据库命名、最小权限、DDL前后、真实SQL测试、回滚证据 | **G2-DB必须单独批准** |
| `S3｜C2/Ontop真实PoC` | 从A5候选版本派生A/B OBDA；分别连接MySQL、validate/query、结果与故障/零行验证 | 版本/指纹、命令、两套查询结果、异常和清理/保留说明 | **G2-ONTOP必须单独批准** |
| `S4｜回归及交付` | 复跑BE-01/02/03/04相关安全测试，核对B1原件、11表、BE-04图未被改，审查Git差异及状态 | 分项PASSED/FAILED/BLOCKED/NOT_RUN、修改清单、待审查项 | 提交项目负责人最终验收，不擅自发布/提交 |

**执行节奏**：Codex在S0后给出**一次合并计划**，包含实际文件路径和预估G2操作清单；经启动许可后连续做S1。只有真实数据库/外部组件授权点单独停等；不要为每个低风险新增测试文件逐项请示。出现局部阻塞，继续完成不受影响的纯代码和契约工作，并明确分离状态。

## 9. 测试矩阵与最终验收门槛

| 编号 | 验收点 | 至少验证 |
|---|---|---|
| `AC-01` | A5业务结构 | 关系型Mapping配置/项真实CRUD（修改采用版本化或修订）、列表/详情、按B1/C1/类型过滤、普通关联最小读写 |
| `AC-02` | A5持久化 | 已批准隔离MySQL中跨连接重读、版本/乐观并发、重复/冲突、失败回滚、非本域表无修改 |
| `AC-03` | B1/C1引用 | B1版本和Class/Property/方向可验证；C1资源类型、真实引用、缺失与无权处理；真实C1未就绪需显式BLOCKED |
| `AC-04` | 静态校验 | 表字段类型、值对象、JOIN条件、非空键声明及IRI规范；静态与运行准入分层；负例有定位诊断 |
| `AC-05` | G1权限 | 未授权默认拒绝、可信双身份、按资源范围过滤列表及详情、越权创建/修改被拒；生产未接通不得报PASSED |
| `AC-06` | Ontop A组 | OBDA实际解析、真实JDBC、SPARQL→SQL；订单→工单4、工单→工序12、依赖8、查询`COUNT(DISTINCT ?op)=12` |
| `AC-07` | Ontop B组 | 9库存数量模型、2ATP基本属性、2在途明细；采购来源只读核对2；空班次/维护结构与零行行为 |
| `AC-08` | 语义缺口诚实披露 | 不伪造PurchaseOrder/每日历类、不错误推导库存归属或跨库ATP关系；未覆盖映射不计为通过 |
| `AC-09` | 图兼容预留 | 不必实现属性图编辑；A5保留清单来源与版本扩展机制；原BE-04图不用重载 |
| `AC-10` | 既有成果保护 | TTL原字节/hash不变；BE-03/04测试及必要只读数据/Neo4j证据保持；无未经批准数据库写入/组件启停/Git操作 |
| `AC-11` | 可复现安全 | 独立环境、版本、命令、预期/实际、失败诊断、凭据脱敏；真实PoC与Mock区分，禁止将NOT_RUN冒充PASSED |

### 9.1 验收状态分离

1. `A5_CORE`：内部服务/授权/模型/静态检查及真实隔离持久化均通过才可标`PASSED`；只通过纯逻辑测试应标`PARTIAL`。
2. `C1_REAL_REFERENCE_INTEGRATION`：11表经C1合法登记、真实`resource_id`与受控A5引用链成功，才可标`PASSED`；否则`BLOCKED`/`NOT_RUN`，不得靠测试fixture替代。
3. `ONTOP_POC_A`与`ONTOP_POC_B`：分别有真实CLI/JDBC/OBDA/SPARQL结果才可标`PASSED`；不能由Ontop安装存在性代替。
4. `C2_PRODUCTION_RUNTIME`、`A6_ACTIVATION`、`PROPERTY_GRAPH_FULL_EDIT`：均属**本期范围外**，不能作为BE-05“全部已上线”的表述。
5. 总体验收报告须明确分项达成与阻塞。若G2未获批准，可接受代码阶段验收，但**不能声称整个BE-05真实PoC已验收完成**。

### 9.2 必须覆盖的负例

- 未授权、缺身份、权限范围不包含该C1资源；无效模型版本/对象IRI/属性IRI；未登记资源；资源类型不符。
- 静态缺表字段、错类型、错误JOIN端点、非法IRI模板、重复Mapping配置项和并发写冲突。
- A组真实源键重复、空键和孤立引用诊断；SQL NULL映射不生成断言；布尔/decimal/date/dateTime测试。
- Ontop启动或JDBC失败、查询无结果、查询字段与预期值不符、零行表；无写入权限执行失败须可识别。

## 10. Codex最终交付内容

1. **S0现场计划与范围对照**：已存在/新增/修改文件、模块依赖、历史BE-05冲突、具体G2请求清单。
2. **A5代码/契约/显式迁移/测试**：提供文件路径、真正实现内容、非正式Schema决策依据；完整源文件可供仓库查看，不提交只有说明而无实现的占位桩。
3. **C2/Ontop独立PoC源码与无秘密配置模板**：映射派生、A/B查询文件、可重复验证脚本和README，不把OBDA当作A5业务权威。
4. **测试/验收报告**：实际命令、返回码、数据库与组件版本、预期/实际、错误场景、数据保护证据、G2审批记录、未测项目原因。
5. **Git差异与后续OPEN**：仅列经批准修改；保留用户既有未提交工作；报告C1正式登记、A1/A6依赖、TTL缺口及C2完整研发后续建议。

## 11. 项目负责人审查要点及阻塞上报

若Codex遇到以下情形，**不自行扩大范围**，先报告具体证据与最小替代方案：

- 实际B1/C1/G1接口与本文件假设不一致，需要改动其专业实现或跨模块契约。
- 必须决定真实平台元数据库名称、登记用户身份/凭据权限或真实C1资源的发布/可见性。
- A1/A6未就绪导致正式生效/资产身份缺口；不得通过自建假A1/A6状态解决。
- 现有TTL缺少语义类/属性，影响某条真实查询；先标OPEN并用已覆盖语义继续验证。**只有用户另行批准，才可进行B1 1.2.0等候选补丁**。
- 要求跨库JOIN、复杂JSON解释、时区推断、在途库存归属、Ontop专属SQL黑盒表达式或运行权限下推，超出已确认PoC边界。
- 需要额外依赖、前端、生产REST、Docker、Neo4j写入、Git提交或对历史文件进行重构。

## 12. 执行状态签收

**2026-11-21 阶段签收**：`A5_CORE`、`ONTOP_POC_A`、`ONTOP_POC_B`、`BE05_S4` 为 `PASSED`；`C1_A5_C2_INTEGRATION` 为 `BLOCKED / NOT_RUN`。A/B 只通过独立组件 PoC，不等于正式 C1 引用闭环或生产上线。真实证据、遗留项及未来部署建议见 [S4 最终执行与验收报告](reports/BE-05_s4_final_acceptance_20261121.md)。本签收只更新执行状态，不改变已批准范围与设计。

### 启动前历史记录

- **设计范围**：BE05-D15，`APPROVED`。
- **本说明书**：已生成，等待项目负责人单独向Codex发出BE-05启动指令；不含G2/G3操作的默示许可。
- **B1**：原TTL 1.1.0继续为权威锚点，补丁`DEFERRED`。
- **A5**：`NOT_STARTED`（以Codex下一次现场核查为准）。
- **C2/Ontop PoC**：`NOT_RUN`。
- **C1真实11表登记、A6正式生效、生产G1**：截至D09/BE-04报告为`OPEN/NOT_RUN`，由Codex下一次现场核验确定现状。
- **后续操作**：项目负责人批准启动→Codex S0→一次计划→授权G1开发→分别申请G2-DB及G2-ONTOP→S4验收。

---

**参考（Ontop官方）**：CLI命令及参数 https://ontop-vkg.org/guide/cli.html ；OBDA映射语言 https://ontop-vkg.org/guide/advanced/mapping-language.html ；MySQL JDBC与JSON限制 https://ontop-vkg.org/guide/databases/mysql 。实际执行时以本机`ontop help <command>`与5.5.0实测为准，不以网页示例替代现场验证。

**备注：** 本文件所列逻辑对象字段、接口动词及路径如与正式基线的`OPEN/DEV-REFERENCE`部分相交，均为本任务最小设计目标，不构成永久冻结的全平台统一Schema。任何超出已审批边界的架构调整须回到项目负责人确认。
