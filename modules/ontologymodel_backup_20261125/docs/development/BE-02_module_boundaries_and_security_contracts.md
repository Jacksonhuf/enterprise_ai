# BE-02｜A/B/C模块边界与安全契约——Codex执行说明书

> **项目**：企业认知与认知服务平台（认知底座项目开发）  
> **任务编号**：BE-02  
> **版本**：V1.0（2026-11-19）  
> **状态**：`EXECUTION_BRIEF_PREPARED`——两项工程选择已由项目负责人确认；**尚未交由Codex执行、尚无BE-02代码或测试成果**  
> **建议存放位置**：`docs/development/BE-02_module_boundaries_and_security_contracts.md`  
> **独立启动提示词**：`docs/development/BE-02_codex_start_prompt.md`  
> **前置任务**：BE-00基线检查；BE-01最小后端工程建设（用户已说明工程执行报告级验收通过）  
> **后续承接**：BE-03（B1）、BE-04（C1）、BE-05（A1/A2/A3）  
> **执行环境**：用户本地仓库，历史报告位置为 `C:\enterprise-cognitive-platform`；执行时必须重新核对真实仓库和工作区，不能把历史快照当成现状。

## 0. 已确认的执行选择、权限范围与口径

### 0.1 用户确认的两项BE-02选择

| 事项 | 本次确认的选项 | 具体约束 |
|---|---|---|
| **BE-02-DEC-01：G1实施深度** | **最小可测试安全契约、默认拒绝；不接入真实身份协议或权限下推** | 形成可信身份上下文的内部语义、授权决策Port/调用边界、资源及数据范围约束、拒绝与故障测试；真实身份认证源/Token、持久策略库、实际查询过滤及外部组件授权均非本次交付 |
| **BE-02-DEC-02：A/B/C契约粒度** | **只建实际需要的基础代码；业务Port随真实业务用例渐进建立** | 明确公开调用规则和模块输入/输出语义；不抢先实现A/B/C业务Service、完整强类型业务Schema、业务Repository或七套空架构模板 |

这两项是**BE-02工程执行范围选择**，不是对正式设计OPEN事项的关闭，也不把任何参考字段、函数名、REST路径、认证协议、版本算法或权限下推方式升级为CONFIRMED。

### 0.2 本文件的授权效力

本说明书是**未来一次受控Codex任务的授权边界**，不是当前聊天已实施的操作，也不授权自动启动后续BE-03/04/05。Codex首次接收任务时必须先只读检查、陈述拟变更文件清单与安全测试计划；如实际仓库与本文假设不一致或需要越界，应停止并请求确认。

**必须区分**：`CONFIRMED`（设计方向）、`OPEN`（未冻结细节）、`DEV-REFERENCE`（例子）、`DEFERRED`（后置）、`SUPERSEDED`（历史替代）、`PASSED/FAILED/BLOCKED/NOT_RUN/NOT_VERIFIED`（真实验证状态）。文档完成、Mock测试通过、包安装成功均不构成真实身份、数据库访问或专业组件PoC通过。

## 1. 任务目标与非目标

### 1.1 目标

在继承BE-01最小FastAPI工程基础的前提下，用**少量可执行、可测试的技术代码和清晰的契约文档**为后续三个A/B/C业务任务奠基：

1. 固定已确认的**A/B/C模块职责、数据写入权威及跨模块依赖方向**，不固定未设计的业务字段。
2. 明确模块内API Interface / Application Service / Domain / Infrastructure的轻量职责与调用纪律。
3. 明确跨模块Application Service、Port和Contract的公开规则及实际消费时的契约测试责任。
4. 实现最小**调用安全上下文与G1授权决策基础**：可信用户身份与Application/Agent身份的区分、默认拒绝、资源授权及数据范围的安全语义和可测试拒绝行为。
5. 实现最低限度的**内部错误类型及分层传播原则**，防止静默授权放行/静默降级及敏感信息泄漏；不发布未确认的HTTP错误Schema。
6. 用单元测试、真实内部契约测试和BE-01健康回归验证所交付代码；保留实际数据访问安全验证为后续任务的硬性准入条件。

### 1.2 明确不做

- 不实现A1—A6、B1—B3、C1/C2的任何持久化业务功能或对外业务API；不实现A4 Discover/Get Context、A5 Mapping、B1 TTL导入、C1资源登记、C2 Ontop运行等具体用例。
- 不新增生产认证入口、中间件、企业IdP适配、OAuth/OIDC/JWT协议、Token解析、Agent后台授权协议、角色权限矩阵、数据表级/行级/列级下推算法或策略存储库。
- 不把内存假身份、测试用授权策略或单元测试构造的上下文当成生产可信认证；不开放任何会读取受保护业务数据的新接口。
- 不引入SQLAlchemy、Alembic、ORM、数据库迁移、SQL脚本执行、数据库表、连接池、大型认证授权框架、复杂DDD框架、DI容器、全局Adapter注册中心或七个微服务。
- 不建设G2事件存储、D3证据、完整资产/服务/应用版本算法、复杂ABAC/G3、完整E/F/D、WeKnora或任何真实专业引擎接入。
- 不因目录规整而批量建A—G包初始化文件、空Application/Domain/Infrastructure/Repository或毫无实际消费者的业务Port。
- 不更改现有健康路由、既有公开行为、Python/FastAPI版本或依赖。

## 2. 正式设计依据与工程输入（按以下顺序阅读）

| 顺序 | 仓库路径 / 文件 | 本任务权威用途 |
|---|---|---|
| 1 | `AGENTS.md` | 项目长期纪律、跨模块、数据、安全、Git和环境禁令 |
| 2 | `docs/00_current_project_baseline_index.md` | 当前有效文件与状态优先级 |
| 3 | `docs/01-business-design/01_platform_blueprint_v1.2.md` | A/B/C业务边界、A5/C2、G1基础 |
| 4 | `docs/01-business-design/01_capability_catalog_v1.2.md` | CAP-001—035、A/B/C与CAP-032 G1 |
| 5 | `docs/01-business-design/01_decision_log_v1.2.md` | DEC-004、006、010—012、014—018及历史SUPERSEDED规则 |
| 6 | `docs/02-product-design/02_platform_product_design_v1.1.md` | §2角色、§5—7资产/资源、§11/13/17权限与运行约束 |
| 7 | `docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md` | §3模块依赖、§4数据权威、§7逻辑接口、§8.2—8.5工程纪律 |
| 8 | `docs/05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md` | ENG-01—10、ENG-SEC/ENG-INT、G-SEC-01—09、错误类别与OPEN |
| 9 | `docs/03-architecture/03_baseline_revision_guide_v0.3.md` | **先读第0章和第8章**；23 APPLIED、3 PARTIALLY_APPLIED；历史PENDING不是现状 |
| 10 | `docs/06-handoffs/03_technical_architecture_handoff_v0.3.md` | 工程交接、OPEN处理、PoC状态 |
| 11 | `docs/development/reports/BE-00_backend_baseline_report_20261119.md` | BE-00仓库、缺口与测试历史证据 |
| 12 | **BE-01 V1.0.1执行说明书** | 用户附件名：`BE-01_backend_engineering_foundation.md`；执行时从真实仓库定位，不擅自更名；BE-01诊断记录曾定位为 `docs/development/01_backend_engineering_foundation.md`，路径冲突只作核对，不将其当作内容冲突 |
| 13 | `docs/development/reports/BE-01_backend_engineering_report_20261119.md` | BE-01实际完成与验证证据 |
| 14 | `docs/development/BE-01_backend_engineering_conventions.md` | 已生成的入口、分层、公开调用、安全及验证约定 |

辅助只读输入：`docs/development/reports/BE-01_diagnostic_report_20261119.md`、`README.md`、`requirements.txt`、`.gitignore`；`.env.example`只允许检查变量**名称**，严禁读取真实`.env`或环境秘密值。若上述关键依据在真实仓库中缺失、版本冲突或正式设计与本文件不一致，记录路径和证据，不自行补造或覆盖；触及实施选择时暂停。

**特殊状态提醒**：D专题曾复用DEC-019—021标签，和第一阶段正式DEC-019—021冲突；不得用这些裸编号指代D专题。CAP-023显示名、C2诊断页面、G1协议/范围下推、具体API与Schema、版本兼容算法、PoC排期仍OPEN或PROPOSED。

## 3. 当前工程前提与差距（历史快照，Codex必须复核）

BE-00曾观察到FastAPI最小工程、`config.py`、`db.py`、`logging_config.py`、两个测试，以及A—G、`api/`、`shared/`、`contracts/`等预留目录；当时无业务Port/Contract、统一错误或安全上下文。`backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl`和模拟数据准备SQL为已有实物，不代表B1/C1实现。

BE-01工程报告（2026-11-19）记载：

- `backend/src/cognitive_platform/main.py`以`include_router`显式装配；`backend/src/cognitive_platform/api/health.py`保留`GET /health`行为。
- `cognitive_platform.main:app`保持有效；健康测试实际完成`1 passed`、退出码0，响应HTTP 200及`{"status":"ok"}`；路由装配核对为恰好一个健康路由。
- 已生成`docs/development/BE-01_backend_engineering_conventions.md`；未新增A/B/C业务代码、业务Port或G1实现。
- 原受限环境测试挂起已通过获批的正常本地PowerShell对照克服；受限环境具体原因仍`NOT_VERIFIED`。MySQL、全量、契约及专业组件PoC为`NOT_RUN`。
- 原工作区已有未提交/未跟踪文件，报告中的分支`master`和HEAD `3d27ff3`仅是历史观察，不是当前工作区可写保证。

| BE-02缺口 | 允许的最小处理 | 禁止误判 |
|---|---|---|
| A/B/C公开协作规则无独立成果 | 生成逻辑契约文档（职责、依赖、数据权威、失败约束），真实业务Port后续随用例实现 | 文档不等于A/B/C接口已实现 |
| G1可信双身份与授权基础缺失 | 用实际Python代码实现可单测的**内部安全上下文及默认拒绝授权契约** | 不等于生产认证、RBAC管理或实际数据过滤已部署 |
| 通用错误基类/边界缺失 | 实现必要的内部错误类别、无秘密的错误传播 | 不冻结HTTP响应Schema/全局处理器 |
| 合同/权限测试缺失 | 对已写的G1代码运行真实契约与拒绝测试；描述将来业务接口测试义务 | 不以扫描空目录或Mock模拟数据库证明实际安全 |

## 4. 模块职责、输入/输出与数据写入权威

| 模块/能力 | 输入（逻辑，不是已冻结Schema） | 输出（逻辑，不是已冻结Schema） | 数据写入权威及边界 |
|---|---|---|---|
| **A1/A2/A3/A4/A6** | 统一资产登记/分类/责任、正式专业内容引用、授权请求与生命周期变更 | 稳定资产标识、分类责任、授权资产目录/上下文、正式有效版本引用 | **A**写统一资产身份、通用元数据、关系、责任、通用状态/版本；**不复制B专业正文、不查询C物理数据** |
| **A5** | B1正式语义/专业定义引用、C1资源引用、关系型/图Mapping配置与验证意图 | A5 Mapping定义/关系引用；向C2发起派生/验证调用并汇集结果 | **A5**是关系型/属性图Mapping**唯一业务配置与写入权威**；不写C2派生运行配置，不执行查询 |
| **B1/B2/B3** | 语义模型与专业业务定义、规则、指标、知识维护意图 | 原始TTL正式模型包、专业内容及验证/可执行就绪信息供A使用 | **B**写专业定义、模型包及专业状态；**原始TTL为B1语义权威**；B不反向依赖A，不复制A统一目录 |
| **C1** | 数据源/数据资源登记与变更、引用型资源来源、专业元数据；凭据引用 | 资源元信息、授权范围内可调用的专业资源访问能力/凭据引用 | **C1**写专业资源登记、Document/派生资源身份与适用的物理资源管理；外部源仍由源系统持有；仅`credential_ref`，不把明文凭据存入业务契约 |
| **C2** | 来自A5公开调用传入的关系型Mapping有效信息、B1模型引用、由C1公开能力返回的资源信息；受控查询意图 | Ontop候选配置/验证状态、激活信息、受控语义查询结果（以后实现） | **C2**写自己派生的OBDA/Ontop运行配置及激活状态；**不得写A5 Mapping或直接查A5表**，不得成为图/文档通用引擎 |
| **G1（BE-02部分）** | 已经过可信入口认证/核验的身份上下文、目标资源/操作、获授权的数据范围语义 | 明确允许/拒绝以及最小可传递约束；授权不完整、故障或无法落实范围时拒绝 | **G1**是授权策略/决策权威；本次**不持久化策略**、不写身份数据库；实际数据层仍须执行权限约束 |

**必守分层**：统一资产身份（A1）、B1语义IRI、C1资源身份、业务实例源标识不可混同。B1语义模型不等于C1物化实例图。平台元数据与模拟业务事实逻辑隔离；共享MySQL物理实例不等于共享模块Repository或数据写入权限。

## 5. 模块依赖方向及公开调用契约

### 5.1 确认的调用依赖

```text
API Interface → 所属模块 Application Service → 所属 Domain / 所需公开Port

A（A4上下文） → B（正式专业内容的公开接口）
A5（唯一Mapping业务配置入口） → C2（派生/验证/状态能力）
C2（仅持有Mapping输入快照/引用，不回查A5私有存储） → C1（公开资源元信息/凭据引用能力）
A—F 受保护用例 → G1（授权决策）；数据实际访问点必须再次落实范围
后续D1/D2 → A/B/G1及C2/C1专业接口（依当前正式架构）
```

“B1+C1→A5→C2”的业务资料流不表示B或C1应通过Python反向导入A；业务依赖与代码调用依赖必须区分。A5传入C2的受控Mapping信息与引用不能使C2获得A5写权。C1不直接更新A1统一身份；跨域协调走拥有用例的公开服务，不准互相回调成环。

**禁止**：B→A直接Python依赖；C2→A5 Repository/ORM/表；C1→A5以回调取私表；A→D物理查询；D→E；E→F；任意反向循环；任何模块直接使用其他模块的持久化对象、私有SQL、ORM或数据库表；同进程HTTP回环代替公开服务调用。

### 5.2 四层职责与允许简化

- **API Interface**：HTTP解析、输入格式检查、身份认证边界接入（生产适配由后续任务确认）、请求到用例的映射、响应转换；不得直接访问其他业务模块存储或将外部头字段当已认证身份。
- **Application Service**：组织本模块用例、事务/工作流边界（仅必要的简短业务用例）、通过公开Port访问他模块、请求G1授权并协调基础设施；不在API层复制用例。
- **Domain**：本模块业务不变量和专业规则；不依赖FastAPI、HTTP、数据库SDK、其他模块的私有实现。
- **Infrastructure**：所属模块Repository、凭据引用解析及第三方Adapter实现；只能执行本模块获授权操作，不替代G1；专业Adapter归实际使用模块。

简单真实用例允许合并层次；目录和抽象只在有代码消费者时建立。`shared/`只放**通用技术型值/错误/工具**，不得放A/B/C业务实体、统一业务Service、具体权限策略或可复用的全局数据访问仓库。

### 5.3 Application Service / Port / Contract的公开规则

1. 提供方拥有业务行为与数据写入权威；公开Application Service或其Port只暴露**用例语义**，不暴露Repository句柄、ORM模型、SQL或表结构。
2. 消费方只依赖受控公开接口（同一进程内直接调用），不可跨模块深层导入`infrastructure/`、`repository/`、私有模块。
3. 对外跨模块请求/响应不得泄漏令牌、数据库连接、`credential_ref`解密值或未授权的业务数据；拒绝应保留清晰类别，不返回底层异常详情。
4. 跨模块**实质接口**建立或改变时，先更新`contracts/`下有对应权威的契约并加契约测试；接口版本、字段和兼容判据需经对应任务审批，不由BE-02预造。
5. Port的方向按使用方需求定义、由提供方公共行为实现；具体类名、目录及Schema属于后续任务的详细设计。不能为了“完成契约测试”建无消费者的A/B/C空Port。
6. 接口中的正式资产有效性/版本必须按A6权威处理；不兼容更新不能静默切换，撤销不得被last-good绕过。本次只记录规则，不设计具体版本算法。
7. 错误分层转换：专业失败→模块应用层的可辨认失败→未来API映射；**不静默放行、不失败后绕过G1、不任意重试或降级到不受控查询**。

## 6. G1最小安全上下文与拒绝契约（本次真实代码边界）

### 6.1 三种身份与不同调用方式

- **User Principal**：实际用户，由可信认证入口验证的真实身份，不信任LLM、请求体、随意HTTP头或客户端自报`user_id`。
- **Application/Agent Principal**：应用或Agent自身可授权、可追溯的运行身份；**代表用户调用**时必须同时保留用户和应用/Agent身份。应用创建者账号不替代运行主体。
- **Service Identity**：Ontop、Neo4j等专业组件连接身份，只负责底层连接；**绝不可替代用户和应用/Agent对资产与数据的授权**。

本任务对**直接用户调用**与**代表用户的应用/Agent调用**建立可测试语义；**后台无人值守Agent**的正式身份协议/策略仍OPEN，未确认时默认拒绝，不自定后台特权。

### 6.2 可信输入与验证边界

- 建立**内部、与HTTP/Token/JSON无绑定**的轻量调用上下文表达，至少能区分真实用户、可选应用/Agent身份、调用方式与可信来源语义；具体Python局部字段仅是本次工程实现选择，不得发布为前后端/外部协议。
- 上下文仅可由未来经过验证的可信认证适配或**显式受控测试替身**产生；没有认证适配时**不能**因为构造了数据对象或设置布尔值`authenticated=True`就认为受信任。禁止对请求内容自动调用允许决策。
- 对生产入口的当前交付结果须保持**无认证提供方即拒绝**；测试替身和模拟Policy仅限单元/契约测试，不得默认装配到真实业务路由。
- 需要用户+Application/Agent两身份的场景，只要任何一方缺失、不可信、未授权或范围不匹配即拒绝；直接用户访问按其独立授权检查，不能凭应用访问许可隐式获得底层资产直访权。

### 6.3 最小授权决策Port语义

- G1作为唯一授权决策权威（不在`shared/`里写具体业务策略）。Port/接口职责至少表述：可信调用上下文、访问**动作类别**（如发现/读取/执行等逻辑操作，非冻结API常量）、**目标资源引用**与所请求的访问范围 → **拒绝或受到明确范围约束的允许决定**。
- 默认拒绝：没有可用可信上下文、没有明确策略/资源授权、策略信息不全、所请求数据范围不确定、策略提供方抛异常或超时，都不能返回允许。
- **用户授权、Application/Agent授权、资源授权及用户数据访问范围必须共同满足**；有效范围不允许通过取并集、忽略空范围或仅检查菜单权限扩大。
- 授权结果若只确认“可使用某应用/服务”，不得冒充“可读取底层任何数据”；发现、读取、执行、调用是不同逻辑授权动作。
- 授权决定不等于实际查询过滤：必须由未来C2/图/文档真实访问点把允许范围变成**不可绕过的技术过滤或拒绝**；无法证实下推有效时**不得执行受保护查询**。本次不生成SQL/SPARQL/Cypher过滤规则、不连接数据库。
- 不输出认证秘密、Token、私有凭据或完整敏感业务数据到错误消息、日志、Contract或测试快照。
- 代码层不实现“所有权限都能通过”的开发快捷开关；任何成功路径必须有受控可信上下文和明确授权决策提供方。若无法安全建立正向路径，以拒绝路径为已交付，正向测试仅以明确标注的**测试替身**核查接口契约。

### 6.4 与G2/D3、版本的边界

BE-02只定义将来安全拒绝与关键事件**应可关联且不可泄密**的原则；不构建G2审计存储或D3执行证据。拒绝不可被异常转换为成功。未来D/E执行所用真实版本须追溯，版本冲突/撤销不可静默降级，本次不实现版本解析或兼容算法。

## 7. 统一错误的最小原则（不冻结HTTP Schema）

本次可实现**内部**通用异常基类和“授权拒绝/安全上下文不可信/不可用”的最少语义类别，支持单元测试识别；不强制所有业务错误继承一个复杂框架。对外交互层不新增错误处理器，不固定HTTP状态码、JSON字段、错误编号、trace结构或全局FastAPI异常映射。

正式技术参考D3包含`INVALID_REQUEST`、`AUTHORIZATION_DENIED`、`ASSET_UNAVAILABLE`、`VERSION_INCOMPATIBLE`、`CAPABILITY_UNAVAILABLE`、`EXECUTION_ERROR`、`RESOURCE_LIMIT_EXCEEDED`、`INTERNAL_ERROR`等**类别**；BE-02仅借鉴类别区分原则，不创建或宣布D3结果Schema已实现。底层秘密、连接详情及完整异常栈不得透传给客户端；日志最小化，保留必要问题定位关联信息而不包含敏感主体凭据。授权缺失、授权服务故障、可信上下文校验失败一律fail-closed。业务异常不得被泛化捕获后以空结果冒充成功。

## 8. 文件级允许修改清单（明确上限，不要求全部修改）

> 下表是**建议且经本BE-02任务限定的未来Codex文件级授权清单**。Codex须先核对是否已存在、导入需求、代码风格和重复实现。不存在实际需求可不新增；已存在并含用户改动不得覆盖。如需新路径、移动或修改非清单文件，**停止申请确认**。

| 文件（仓库根目录相对路径） | 权限 | 唯一允许职责 |
|---|---|---|
| `backend/src/cognitive_platform/shared/security_context.py` | 可新增/最小维护 | HTTP无关的通用身份上下文**技术表达**；不得包含G1策略决策或外部认证协议 |
| `backend/src/cognitive_platform/shared/errors.py` | 可新增/最小维护 | 最小内部安全/调用错误类型；不构建完整对外错误Schema |
| `backend/src/cognitive_platform/domains/g_governance/access_control.py` | 可新增/最小维护 | G1最小**默认拒绝**的授权决策接口/逻辑；无数据库和生产IdP集成，不新建G全模块框架 |
| `backend/tests/unit/test_security_context.py` | 可新增 | 可信边界语义、双身份、拒绝及数据对象安全检查 |
| `backend/tests/unit/test_access_control.py` | 可新增 | 授权决策、缺省拒绝、资源与范围约束、故障拒绝等单测 |
| `backend/tests/contract/test_security_contract.py` | 可新增 | **实际G1公开内部接口**的契约测试；用明确声明的测试替身覆盖允许及拒绝，但不能声称真实数据授权 |
| `contracts/BE-02_abc_module_contracts.md` | 可新增 | A/B/C公开调用方向、输入输出语义、数据权威、契约所有者与后续接口冻结规则 |
| `contracts/BE-02_g1_security_contract.md` | 可新增 | G1可信上下文与授权决策内部语义、安全失败契约、实际数据访问准入要求与OPEN清单 |
| `docs/development/reports/BE-02_module_boundaries_and_security_contracts_report_YYYYMMDD.md` | 可新增一份 | 本次实际执行报告，`YYYYMMDD`用实际日期；已有同名须停下确认，不覆写 |

**默认不新增`__init__.py`**：已有项目包与Python命名空间机制如可正常导入，不要为目录整齐写空文件。只有证实必须增加包文件才能完成上表实际实现时，先说明额外文件并暂停请求授权。`contracts/`为**逻辑契约记录**，其内容不能自动视为已冻结REST API/Schema。

### 8.1 禁止修改与仅可只读检查

- **BE-01工程基础不可修改**：`backend/src/cognitive_platform/main.py`、`api/__init__.py`、`api/health.py`、`config.py`、`db.py`、`logging_config.py`、`backend/tests/unit/test_health.py`和`backend/tests/integration/test_mysql_connection.py`。
- **A/B/C专业业务模块仅只读**：`backend/src/cognitive_platform/domains/a_assets/`、`b_cognition/`、`c_resources/`；D/E/F其他模块均只读；G仅允许表内明确的单一安全文件，不新增业务目录或业务实现。
- **设计与基线只读**：`AGENTS.md`、`README.md`、`requirements.txt`、`.gitignore`、`.env.example`、`docs/00_current_project_baseline_index.md`、各阶段全部正式设计/交接文件、BE-00/BE-01既有任务书、报告与工程约定、本BE-02任务书和启动提示词。
- **资产、脚本与外部环境只读/禁止操作**：`backend/resources/ontology/`、`scripts/`、`deployment/`、`frontend/`；任何TTL、SQL、图加载、Docker文件；实际`.env`内容、私钥、Token、密码；Git内部文件与分支/索引写操作。
- 不改变现有API路径、请求/响应、日志配置、业务数据库/模拟事实、专业组件配置、依赖或Python/FastAPI版本。

## 9. 分阶段实施步骤与强制关口

### 阶段0：只读证据核对和方案确认

1. 阅读第2章全部资料；先查看`AGENTS.md`与当前正式索引，核对修订指导第0/8章。
2. 以只读Git命令记录仓库、分支、HEAD、初始已跟踪/未跟踪/暂存差异；标注用户历史工作，不覆盖。
3. 阅读真实`main.py`、`api/health.py`、配置、日志、已有测试；确认A/B/C/G代码是否仍为空；对照BE-01真实实现而不是报告快照。
4. 在Codex会话输出**预计新增/修改的逐文件列表、实现与不实现内容、风险和最小测试计划**。在本说明书授权内且无冲突可继续；任何不符须停。

### 阶段1：先形成逻辑模块契约

1. 在获授权的`contracts/BE-02_abc_module_contracts.md`明确A/B/C/G业务权威与调用方向，B公开专业内容经A供消费者使用；A5→C2→C1链路不得产生反向库调用。
2. 记录接入时必须履行的输入/输出、错误、可信上下文、版本、资源与数据范围限制，**不定义最终REST路径、业务Schema、表/类名**。
3. 将A/B/C实际业务Port的实现及契约测试明确交给BE-03/04/05相关真实任务；不创建无消费者的对象。

### 阶段2：构建最小安全和错误基础

1. 仅在第8章列出的技术文件内，采用当前Python 3.13.8与标准库及已有依赖实现**只与内部调用相关**的轻量安全上下文及错误类型。
2. 在`g_governance/access_control.py`实现G1可测试Port/决策边界：未知/未验证身份、缺任意必要授权、资源不匹配、无法确定数据范围、决策提供方故障等必须拒绝。
3. 可利用明确注入的只供测试使用的策略/身份替身实现可验证的允许路径；不得默认接入任何开放式测试身份生产入口或可绕过授权的后门。
4. 不绑定FastAPI路由，不引入认证中间件/数据库/第三方组件，也不修改`main.py`和`config.py`。

### 阶段3：针对真实代码写单元与契约/拒绝测试

按第10章矩阵实现并运行只读环境隔离的测试。**禁止仅验证目录存在、读取字符串或反射空类来冒充模块契约测试**；A/B/C业务用例未实现时，对其调用链的集成测试应标`NOT_RUN/NOT_APPLICABLE`，不编造Mock成功链。

### 阶段4：回归、差异审查与报告

1. 用与BE-01一致的受控方式执行新增单测、G1契约测试和原健康测试；真实HTTP只验证既有`GET /health`。
2. AST解析实际新增/修改的Python文件；必要时运行只读`pip check`，结果仅表示依赖元数据正常。
3. 对照初始Git和文件快照，逐项核实只修改第8章允许文件；不执行Git暂存、提交或清理。
4. 生成第8章报告文件，完整填入第11章逐项验收证据及BE-03/04/05交接；由项目负责人**人工审查后**决定BE-02验收。

## 10. 最小测试矩阵、命令纪律和验证口径

| 测试类别 | 必须验证的行为 | 实际证据要求 |
|---|---|---|
| 单元：身份上下文 | 直接用户与用户+Application/Agent区别；用户身份不得被客户端自报替代；组件Service Identity不能代替用户/Client | 断言实际实现的对象/异常或拒绝结果；含无效身份输入 |
| 单元：默认拒绝 | 无认证来源、无授权策略、目标资源不匹配、未指定权限动作、拒绝/异常/超时的策略提供方均不能允许 | 逐场景运行；明示哪些测试是模拟策略 |
| 单元：双身份 | 代表用户时用户允许而Client拒绝、Client允许而用户拒绝、任一身份缺失均拒绝；只有两方及资源/范围条件同时满足才能在**测试环境**得到允许 | 不能只比对两个id字符串；正向测试注明为测试替身 |
| 单元：数据范围 | 请求范围超出授权范围、空/未知范围、仅有应用使用权无底层资源授权时拒绝；受控允许范围不扩大 | 不得将“得到约束对象”误称已实现数据库过滤 |
| 单元：后台Agent | 无实际用户的后台Agent在未确认生产策略前不得被默认放行 | 保持OPEN，不创造默认后台超级权限 |
| 单元：错误 | 授权失败与一般系统失败可内部区分；异常不泄漏Token/密码或敏感数据；拒绝不静默返回成功 | 断言可辨错误语义和脱敏边界，不固定HTTP JSON字段 |
| 契约：G1公开接口 | 使用方仅通过公开的G1调用边界请求权限；授权缺失/提供方失败时fail-closed，显式测试替身下的正向路径遵守资源/范围限制 | **实际导入并调用**第8章实现的接口；不得用未来虚构的A/B/C业务Port替代 |
| 回归：健康接口 | `cognitive_platform.main:app`可导入、原健康单测返回HTTP 200及`{"status":"ok"}`且无新增业务路由影响 | 实际pytest汇总、退出码0；环境受限应记录BLOCKED |
| 真实数据访问/安全PoC | C2、图、文档检索的真实数据权限过滤、企业IdP/Agent认证、MySQL和外部组件 | **本次NOT_RUN、不得列为验收PASSED；后续受保护接口上线前必须专项验证** |

### 10.1 受控测试运行前置条件

- 仓库根目录运行，使用项目`.venv\Scripts\python.exe`（历史为Python 3.13.8）而非默认全局Python；先检查是否存在经用户批准的安全运行环境。
- 先静态审查新增测试的导入链与副作用，确认不打开数据库、网络服务、不修改文件；否则停止。
- **测试子进程**禁用真实dotenv加载（先按已安装库验证`PYTHON_DOTENV_DISABLED=1`有效）、`PYTHONDONTWRITEBYTECODE=1`、`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`，清除继承的`PYTEST_*`和`MYSQL_*`环境变量，设置`PYTHONPATH`指向`backend/src`；不打印环境值。
- pytest使用`-B`、`-p no:cacheprovider`、`--noconftest`、`--confcutdir=.`、`--rootdir=.`、`-c NUL`、`-o addopts=`、`-o log_file=`；Windows PowerShell中使用`subprocess.run(..., capture_output=True, timeout=30)`或等价**明确超时**包装器，记录最终退出码、collected/passed/failed/skipped与耗时。若该环境下`NUL`行为不成立，停止报告，不改写测试配置。
- 仅执行**本任务新增单测/契约测试及已有健康单测**；不得默认运行整个`backend/tests`（包含真实MySQL连接集成测试）。不得运行MySQL集成、端到端、外部PoC或任何写数据脚本。
- 语法可用`ast.parse`直接检查源文件字节，避免生成`__pycache__`；`pip check`如执行只证明依赖完整性。

**测试失败口径**：达到时间上限、因OS/权限挂起或无pytest完整汇总，标为`BLOCKED`，不推断失败/通过原因。失败场景按已确认范围定位，若需改BE-01路由、依赖、系统环境或权限，按第12章停止。不得跳过失败断言、Mock核心安全路径或把旧报告“1 passed”复制成本次结果。

## 11. Git、环境与Codex交付纪律

### 11.1 只读Git检查与变更保护

执行前后可使用如下**只读**命令（Windows PowerShell）：

```powershell
git --no-optional-locks rev-parse --show-toplevel
git --no-optional-locks branch --show-current
git --no-optional-locks rev-parse --short HEAD
git --no-optional-locks status --short --branch --untracked-files=all
git --no-optional-locks diff --stat
git --no-optional-locks diff --cached --stat
```

必须单独记录任务开始前的未提交/未跟踪文件及已有改动，不能将全工作区差异都归因于BE-02；新建前检查文件不存在。严禁`git add/commit/push/reset/clean/checkout/switch/rebase/stash`、改`.git`、删除用户文件、覆盖原未提交工作或清理缓存。不得读取真实`.env`、打印秘密、安装/升级/卸载依赖、启停Docker、执行SQL/迁移/初始化或访问生产/模拟数据库。

### 11.2 Codex交付物

**完成分支**应交付：

1. 第8章内有真实用途的**最小安全/错误Python实现**，以及对应单元与契约测试；如某可选文件无实际需求，可不创建并说明原因。
2. `contracts/BE-02_abc_module_contracts.md`与`contracts/BE-02_g1_security_contract.md`，说明已确认原则、当前尚未实现能力和OPEN交接。
3. `docs/development/reports/BE-02_module_boundaries_and_security_contracts_report_YYYYMMDD.md`；不得覆写此前报告或任务书。
4. Codex会话的逐项文件差异、实际执行命令、退出码、测试汇总、风险与待确认项；不自行给BE-02作最终人工验收。

**报告必须包括**：执行摘要和真实性状态；正式依据与工程事实差异；Git起止分支/HEAD/已存在工作；修改/新增文件逐项说明；模块数据权威/依赖审查；实际G1安全边界和未实现部分；单测/契约/回归结果表及日志脱敏记录；未进行的真实权限/组件PoC；违禁范围检查；第13章验收矩阵；BE-03/04/05明确移交清单。所有结论标记`COMPLETED`、`BLOCKED`、`PENDING_APPROVAL`等执行状态以及`PASSED/FAILED/NOT_RUN`等验证状态，不能混用。

## 12. 强制停止并请求用户确认的情形

遇到任一情况立即停止**受影响阶段**，在Codex会话写出问题、证据、最小候选方案、涉及文件、影响、风险和需批准事项；不自行完成或扩大授权：

1. 实际BE-01版本、目录、已有公开实现、代码状态与本说明书有冲突，且影响实现/变更文件。
2. 需要新增或修改第8章**未列出的任意源码、测试、配置、正式设计、契约或文档**；要补`__init__.py`也先确认。
3. 要新增业务REST API、正式字段/Schema、HTTP错误结构、具体Token协议/认证中间件、实际角色权限矩阵、认证可信源或后台Agent放行规则。
4. 拟改变A/B/C数据写入权威、A→B/A5→C2/C2→C1方向，产生循环依赖或共享其他模块Repository/ORM/表。
5. 要实现实际查询的行列权限下推、数据Scope技术过滤、业务版本兼容算法或新的授权放行例外；尤其无法保证查询执行点落实范围时禁止继续受保护执行。
6. 必须安装依赖、切换Python/FastAPI、添加ORM/迁移、操作数据库/SQL、Docker/Ontop/Neo4j等服务或读取真实`.env`。
7. 单测实际`BLOCKED`或出现需要改BE-01基础代码/测试断言语义才能修复的问题；不得伪造PASSED。
8. 已有工作区改动与新文件冲突或变更无法追溯，存在覆盖用户工作风险。
9. 业务/技术参考存在仍OPEN且**本任务实现无法避开**的设计选择；例如具体身份信任来源、允许范围授予算法、对外错误映射，不得由Codex拍板。

## 13. 可验证的BE-02验收标准（人工审查用）

- [ ] 设计与BE-00、BE-01 V1.0.1、工程约定及执行报告均已读取；实际路径差异已说明，不把历史快照当当前状态。
- [ ] 实际Git前后基线有证据，用户已有未提交工作全部保留；未发生Git写操作或越权变更。
- [ ] 只修改第8章允许文件；每个新增Python文件有真实使用/测试，不存在七套空模板、业务假Port或无用途占位文件。
- [ ] A/B/C业务职责、写入权威、输入/输出语义与A→B、A5→C2、C2→C1依赖方向在契约中清楚且无环。
- [ ] 跨模块只通过公开Application Service/Port/Contract；不引用他模块Repository、ORM、数据库表，不通过同进程HTTP回环协作。
- [ ] G1代码区分真实User、Application/Agent和底层Service Identity；未将外部自报身份视为可信。
- [ ] 可信来源未知、身份缺失、无资源授权、无数据范围或策略失败时明确拒绝，不存在默认允许后门。
- [ ] 用户+Client双身份的各自授权与资源/范围共同约束在**模拟策略环境的真实单元/契约测试**中得到正反例验证；不得过度主张生产授权已完成。
- [ ] 内部错误语义可区分安全拒绝和一般失败，未冻结HTTP Schema，错误与日志无凭据/秘密泄漏。
- [ ] 至少新增并实际运行G1单测及契约测试，记录收集/完成/通过/失败/跳过与退出码；不得只验空目录或Mock数据访问。
- [ ] 原健康回归实际通过（HTTP 200、`{"status":"ok"}`），`cognitive_platform.main:app`有效；若被环境阻塞必须如实报告，不能称COMPLETED。
- [ ] Python语法检查有实际结果，依赖/环境/前端/脚本/正式设计/数据库/服务均未被修改或操作。
- [ ] 文档将OPEN、DEFERRED、NOT_RUN与已确认项分开；没有将版本、字段、认证协议、API路径、真实权限下推或组件PoC擅自冻结/标PASSED。
- [ ] 执行报告完整、有逐文件/测试/差异证据；BE-03/04/05交接可直接执行，并明确哪些业务接口和数据安全尚未实现。

**完成定义**：本任务所授权的最小技术代码、契约文档、测试及报告均符合上述验收项，才可提交“BE-02工程执行完成、待负责人审核”。即使内部安全测试全部通过，也**不得**宣布“G1生产安全已完成”或“真实业务数据访问控制通过”。最终通过与否由项目负责人审查决定。

## 14. BE-03 / BE-04 / BE-05交接与后续安全关口

| 后续任务 | 必须复用BE-02 | 后续必须补做，不得假定BE-02已经实现 |
|---|---|---|
| **BE-03：B1专业语义** | B1专业内容写权、原始TTL模型包权威；经A公开协作的契约原则；错误/安全技术类型的使用规则 | 真正的TTL导入解析、模型包校验/发布、专业内容读取Port与有消费者的契约测试；安全访问入口在实际开放前接入可信身份及G1，TTL外部引用受控；Semantica等真实验证仍需授权 |
| **BE-04：C1资源管理** | C1资源登记/credential_ref与外部引用型资源边界；C2→C1公开调用；G1资源及数据范围原则 | Data Source/Data Resource实际Schema、Repository/表和真实权限、凭据引用、专业数据访问限制；真实数据库的可重现权限拒绝/数据范围测试需独立授权；不把现有`db.py`当C1实现 |
| **BE-05：A1/A2/A3统一资产管理** | A统一身份/元数据/责任写权、B专业内容仅通过公开接口取得、A3责任不等于G1授权；统一错误/安全上下文规则 | A1/A2/A3真实Service、表及最小API的详细设计/审批、G1认证与授权接入、A与B真实契约测试、角色/资产粒度按需要确认；不得顺手扩为A4/A5/A6 |

**跨任务共同硬门槛**：任何真实受保护业务端点、C2/Ontop查询、图查询或文档检索在允许实际数据访问前，必须有可信生产身份来源、G1按真实用户与应用/Agent授权、资源级授权和数据范围在**实际访问点**生效及可验证越权拒绝。BE-02的纯内存安全契约测试不替代该门槛。若后续模块尚不具备这些条件，接口只能保持不对外开放或明确拒绝，不得绕过G1。

---

**最终声明**：本文件是依据已确认设计和BE-00/BE-01工程事实编制的**BE-02实施说明书**，其建议文件名及内部Python表达只授权本次最小工作，不构成跨阶段正式API/Schema冻结。本窗口仅编制文档，**未执行Codex、未修改项目代码、未安装依赖、未操作数据库/专业组件、未更改Git状态**。
