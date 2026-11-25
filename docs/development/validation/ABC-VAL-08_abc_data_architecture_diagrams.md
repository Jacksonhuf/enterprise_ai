# ABC-VAL-08｜企业认知平台 A/B/C 数据架构图

核验基准为 ABC-VAL 已保存的隔离环境回执、源码与迁移。四张图分别回答数据由谁管理、首次与日常如何配置、一次查询如何产生证据、配置何时可以继续消费。示例中的 ID 只对应标明的 ABC-VAL 运行。 [平台设计基线](../../00_current_project_baseline_index.md) · [ABC-VAL-07 数据溯源](ABC-VAL-07_abc_storage_and_data_lineage_guide.md) · [脱敏样例](abc_val_samples/README.md)

**读图约定**。蓝色为真实持久数据，橙色为派生工件，绿色为即时输出，灰色为 ABC-VAL 专用测试适配或未验证的设计能力。实线表示调用、处理或写入方向，每条图内的边按标签解释。各表由所属模块管理，跨模块通过公开 Service 或 Port 协作。

**证据级别**。**已验证**表示存在该路径的真实隔离执行回执。**部分验证**表示当前只有局部真实回执，或用专项适配验证过能力边界。**尚未验证**表示对应实现、原始记录或正式平台路径缺少现场证据。ABC-VAL 使用的 F/D 受控调用、G1 测试双身份/范围和 G2 测试回执均属于专项装配。

## 图 1｜A/B/C 模块与数据存储总览

```mermaid
flowchart TB
    accTitle: A B C 模块与数据存储总览

    subgraph meta["真实元数据｜ecp_abcval_meta"]
        asset["A1 资产身份、A2 分类元数据<br/>A3 责任与历史"]
        lifecycle["A6 生命周期与有效版本"]
        model["B1 语义模型与审核<br/>原始 TTL 为成员字节"]
        mapping["A5 Mapping 权威<br/>草稿、正式代次、发布操作"]
        source["C1 来源与资源位置"]
        runtime["C2 派生配置与激活指针"]
        proof["BE-08 执行证据"]
    end

    facts[("真实业务事实｜ecp_abcval_facts<br/>customers · customer_orders · finished_items")]
    artifact["派生部署工件<br/>mapping.obda · ontology.ttl · 启动 properties"]
    ontop["Ontop 虚拟语义查询"]
    context["A4 即时聚合<br/>发现 · 摘要 · 专业 · 执行引用"]
    planned["B2 运营资产、B3 推理与行动资产<br/>设计能力｜本链未验证"]

    model -->|绑定模型| asset
    asset -->|登记资产| lifecycle
    model -->|采用确切模型版本| lifecycle
    source -->|引用三表位置| facts
    model -->|语义定义| mapping
    source -->|资源引用| mapping
    lifecycle -->|当前有效版本| runtime
    mapping -->|正式修订| runtime
    runtime -->|编译并保存派生配置| artifact
    artifact -->|核验并加载| ontop
    ontop -->|受控 SQL 读取| facts
    runtime -->|受控查询回执| consumer["BE-08 执行协调"]
    consumer -->|BE-08 写入证据| proof
    asset -.->|授权资产投影| context
    lifecycle -.->|有效状态| context
    model -.->|模型与审核投影| context
    proof -.->|受权证据引用| context

    classDef durable fill:#e0eff8,stroke:#34718f,color:#102b3b;
    classDef derived fill:#fff0d6,stroke:#a46019,color:#3e290f;
    classDef liveView fill:#dff3e9,stroke:#32765d,color:#143a2b;
    classDef outside fill:#edf0f3,stroke:#737c88,color:#28323d;
    class asset,lifecycle,model,mapping,source,runtime,proof,facts durable;
    class artifact derived;
    class context liveView;
    class planned outside;
```

**业务解释。** B1 说明“客户、订单、成品”是什么意思。C1 指明表在哪里。A5 指定从哪些列读出业务关系，C2 据此生成运行配置。实际订单留在业务表。A4 根据权限把各自的结果组合成一份上下文，A4 本身没有独立持久表。Ontop 即时将语义查询转成 SQL，此链未装载 Neo4j 业务实例。

**存储位置和所有者**

| 模块 | 实际表或工件 |
| --- | --- |
| A1/A2/A3/A6 | `a1_asset`、`a2_asset_metadata`、`a3_asset_responsibility`、`a3_asset_responsibility_history`、`a6_asset_lifecycle_event` |
| A4 | 无独立表。读 A123/A6、B1、兼容证明与 BE-08 受权证据。普通资产 A5 关联由可选 Port 提供，当前工作台未装配。 |
| A5 | `a5_mapping`、`a5_mapping_revision`、`a5_mapping_formal`、`a5_publish_operation` |
| B1 | `b1_model`、`b1_version`、`b1_member`、`b1_entity`、`b1_annotation`、`b1_review`、`b1_reference`。原始 TTL 在 `b1_member.content`，索引存本体定义。 |
| B2/B3 | 本链无已核验的运行入口和数据库表。 |
| C1 | `c1_source`、`c1_resource`、`c1_resource_origin`。三张事实表位于另一个 schema。 |
| C2 | `c2_runtime_slot`、`c2_runtime_config`。部署工件为派生 `mapping.obda`、`ontology.ttl` 与本地启动 properties。 |
| BE-08 | `be08_runtime_evidence` 保存执行依赖、授权引用和结果摘要。工作台会话暂存已核验的返回计数。 |

**实际示例。** A1 行 `317df48ae9394df19c63688e075ada5e` 绑定 `B1 / abc-val / supply-chain`。B1 包版本 `1.1.0`、A6 生效修订 `1`。C1 资源 `abc-customer-orders` r1 指向 `ecp_abcval_facts.customer_orders`。 [结构和现场 A1 行](abc_val_samples/database_schema_and_samples.json) · [现行配置投影](abc_val_samples/c2_config_example.json)

**依据。** [A123 迁移](../../../scripts/migrations/a1_a2_a3/001_create_a123_assets.sql) · [A6 迁移](../../../scripts/migrations/a6/001_create_a6_lifecycle.sql) · [B1 迁移](../../../scripts/migrations/b1/001_create_b1_semantic_assets.sql) · [A5 迁移](../../../scripts/migrations/a5/) · [C1 迁移](../../../scripts/migrations/c1/001_create_c1_metadata.sql) · [C2 迁移](../../../scripts/migrations/c2/001_create_c2_runtime.sql) · [BE-08 迁移](../../../scripts/migrations/be08/001_create_be08_runtime_evidence.sql) · [A4 聚合源码](../../../backend/src/cognitive_platform/domains/a_assets/a4_service.py)

**验证状态**

- **已验证**。ABC-VAL 的 B1 原件与有效版本、A1、C1 三表引用、A5/C2 确切配置、真实 Ontop 与 BE-08 写入、A4 执行证据读回。
- **部分验证**。A2/A3 纳入 A123 真实登记事务和读取模型，当前原始行未另取。A4 可选资产关联 Port 仍未装配。
- **尚未验证**。B2/B3 的现场领域实现和持久化，以及正式 F/D/G 端到端能力。 [真实集成报告](ABC-VAL-04_s2_s3_real_integration_report.md) · [分项证据口径](ABC-VAL-07_abc_storage_and_data_lineage_guide.md)

## 图 2｜初始化与配置阶段架构

```mermaid
flowchart TB
    accTitle: 首次初始化 业务配置变更 Demo 启动

    subgraph first["首次环境初始化｜新隔离环境才执行"]
        preflight["核验实例、授权和隔离边界"]
        ddl["创建专用 schema<br/>显式应用九份模块迁移"]
        seed["导入三张事实表并独立核对 12 行"]
        preflight --> ddl --> seed
    end

    subgraph business["业务配置变更｜按变化更新"]
        b1["B1 导入确切 TTL 包<br/>验证并登记审核"]
        a1["A1 登记模型资产"]
        a6["A6 采用及生效 B1 版本"]
        c1["C1 登记来源与三表资源"]
        draft["A5 创建或修订 Mapping 候选"]
        b1 --> a1 --> a6 --> draft
        c1 --> draft
    end

    subgraph demo["每次 Demo 启动｜复用已初始化的环境"]
        check["取得本机租约<br/>核验实例与专项权限"]
        reuse["读回已存在的 B1、A1、A6、C1<br/>复用两库和事实记录"]
        independent["按本次运行 ID 准备独立 Mapping<br/>绑定可信操作员意图"]
        check --> reuse --> independent
    end

    subgraph deploy["发布与部署｜首次发布或需要新部署时"]
        release["A5 正式发布并登记操作"]
        prepare["C2 准备确切候选<br/>生成 OBDA 和派生 TTL"]
        provision["私有 Ontop 加载工件<br/>核验只读绑定和范围下推"]
        validated["C2 候选验证通过"]
        activate["可信确认后 C2 显式激活"]
        active["读回指针及当前绑定<br/>实际查询成功后才可报告就绪"]
        release --> prepare --> provision --> validated --> activate --> active
    end

    ddl -->|已有元数据表| b1
    seed -->|有可引用事实表| c1
    draft -->|有正式发布意图| release
    independent -->|新运行使用共同发布路径| release

    classDef durable fill:#e0eff8,stroke:#34718f,color:#102b3b;
    classDef derived fill:#fff0d6,stroke:#a46019,color:#3e290f;
    classDef liveView fill:#dff3e9,stroke:#32765d,color:#143a2b;
    class ddl,seed,b1,a1,a6,c1,draft,release,activate durable;
    class prepare,provision,validated derived;
    class active liveView;
```

**业务解释。** 两套 schema 和 12 行基准事实只在新隔离环境初始化。已有环境的业务主题或有效版本变化时，更新对应权威记录，再发布需要变更的 Mapping。Demo 启动首先确认这些记录仍可引用，并为新运行建立独立 Mapping 及可验证的 C2 部署。本机旧实例已经退出时，旧数据库指针用于对账。可查询性由新的实际部署与激活证明决定。当前 Demo 启动器会先确认旧项目已存在，缺少前置数据时停止。

**存储位置。** 首次初始化写入 `ecp_abcval_meta`、`ecp_abcval_facts`，A5 迁移顺序为 `001 → 002 → 003`。业务配置按 B1、A1/A6、C1、A5 的写入权威分别保存。新 Demo 复用已有事实和元数据锚点，在 A5 与 C2 自有表中新增本运行的记录。Ontop 工件在本地受管目录生成，停止进程后保留已写入的配置和证据。

**实际示例。** ABC-VAL-04 指定的基准环境已执行九份迁移并独立读回三表各四行。工作台运行 `abd7250dbcbe404e93feb524101e3db0` 复用模型与事实，发布独立 Mapping `abc-val-workbench-abd7250dbcbe` r1、generation 1。操作 `45f8d84f34fa4eba9870d150f81ffb3e` 对应的当前工件校验退出码为 0，运行回执记录其 HTTP 冒烟通过。 [派生配置回执样本](abc_val_samples/c2_config_example.json) · [现场证据链](ABC-VAL-07_abc_storage_and_data_lineage_guide.md)

**依据。** [阶段一初始化计划](ABC-VAL-01_scenario_baseline_and_execution_plan.md) · [第二阶段执行边界](ABC-VAL-03_stage2_execution_report.md) · [真实迁移与复跑](ABC-VAL-04_s2_s3_real_integration_report.md) · [Demo 工作台报告](ABC-VAL-06_demo_workbench_report.md) · [初始化和授权代码](../../../scripts/poc/abc_val/real_database.py) · [Demo 启动器](../../../scripts/poc/abc_val/demo.py) · [Ontop 装配](../../../scripts/poc/abc_val/real_ontop.py)

**验证状态**

- **已验证**。真实初始化、三表对照、独立 Mapping 的发布、私有 Ontop 验证与 C2 显式激活。ABC-VAL-07 追加了工作台成功运行的证据。
- **部分验证**。认证、意图、审核时证明与 G2 回执按专项角色和可信测试提供方运行。
- **尚未验证**。面向正式平台主体的端到端启动、治理及审批链。 [工作台契约](../../../contracts/ABC-VAL-06_workbench_contract.md) · [真实回执归属](ABC-VAL-07_abc_storage_and_data_lineage_guide.md)

## 图 3｜运行时业务查询与证据架构

```mermaid
flowchart TB
    accTitle: KEY 客户的运行查询与证据链

    ui["本机操作员认证<br/>网页选择 KEY 测试用例"]
    adapter["ABC-VAL 专项 F/D 调用装配<br/>G1 测试双身份与范围、G2 测试回执"]
    scope["真实 BE-02 访问检查与 C2 范围复核<br/>绑定 User、Application、ConfigRef、call_id"]
    ordinary["普通查询<br/>分别请求 places 和 orders"]
    controlled["BE-08 固定 COUNT<br/>授权、兼容、依赖前后复核"]
    c2["C2 核对当前激活与绑定<br/>按确切配置编译受限 SPARQL"]
    ontop["Ontop 按 OBDA 与 TTL<br/>改写并实际执行 SQL"]
    facts[("MySQL 三表事实<br/>SQL 层限制授权客户、订单或成品键")]
    rdf["C2 规范化语义结果<br/>回传实际配置及范围引用"]
    chain["工作台按订单 IRI 关联两个结果<br/>CUST_KEY_01 → SO1002 → FG_A100"]
    saved[("BE-08 自有证据表<br/>与 COUNT 共用 call_id")]
    projected["A4 只读聚合<br/>匹配当前兼容性及受权证据引用"]

    ui --> adapter --> scope
    scope --> ordinary
    scope --> controlled
    ordinary --> c2
    controlled -->|执行一次受控 COUNT| c2
    c2 -->|主体和目标 VALUES 或有界 COUNT| ontop
    ontop -->|WHERE 先筛选再读取或聚合| facts
    facts -->|限定范围的行或聚合值，经 Ontop 回传| rdf
    rdf -->|两次单跳响应| chain
    rdf -->|BE-08 核对 COUNT 回执并写入| saved
    saved -.->|EvidenceReader 授权读回| projected
    c2 -.->|只读当前有效配置与依赖| projected

    classDef durable fill:#e0eff8,stroke:#34718f,color:#102b3b;
    classDef liveView fill:#dff3e9,stroke:#32765d,color:#143a2b;
    classDef outside fill:#edf0f3,stroke:#737c88,color:#28323d;
    class facts,saved durable;
    class rdf,chain,projected liveView;
    class adapter outside;
```

**业务解释。** 工作台分别向 C2 请求“客户下单”和“订单指定成品”，用订单 IRI 连接。操作员选择场景后，后端装配测试用户、应用及数据范围，C2 按授权生成查询。KEY 的 `orders` 语句同时约束订单键 `SO1002` 和成品键 `FG_A100`。VIP 与 KEY 共享成品，SQL 仍只读取本场景获准的订单。BE-08 单独执行有前后复核的 COUNT，并写证据。A4 只读取有效依赖、兼容性和有权披露的证据引用。

**存储位置。** C2 从 `c2_runtime_slot` 和 `c2_runtime_config` 读取当前配置并验证部署，通过 Ontop 读取 `ecp_abcval_facts` 三表。普通查询的 `call_id`、配置、范围引用和语义行是返回值。BE-08 的独立 COUNT 路径持久化到 `be08_runtime_evidence`，写入执行依赖和结果摘要。A4 无本地证据表。

**实际示例。** 当前 KEY 的 `places` 调用是 `4efb0203d8874a3e91439d383fa8ca31`，`orders` 调用是 `3b4899b7e91647039451371a0314303e`。BE-08 实际 COUNT 为 `[1]`，调用及证据 ID 为 `bcfee17cdf7d4b31902a4e4ccb982f9f`。A4 执行上下文返回 `COMPATIBLE`，匹配证据 ID，观测耗时 135.38 ms。历史真实 SQL 原文的摘要与此运行启动检查的同形状 SQL 匹配。 [当前与历史查询对账](abc_val_samples/key_query_readback.json) · [实际 SQL](abc_val_samples/ontop_key_reformulated.sql) · [BE-08 证据](abc_val_samples/be08_evidence_examples.json) · [A4 实测投影](abc_val_samples/a4_context_responses.json)

**依据。** [C2 查询编译](../../../backend/src/cognitive_platform/domains/c_resources/c2_query.py) · [Ontop 适配](../../../backend/src/cognitive_platform/domains/c_resources/c2_ontop.py) · [BE-08 执行](../../../backend/src/cognitive_platform/be08_integration.py) · [BE-08 授权读回](../../../backend/src/cognitive_platform/be08_evidence.py) · [执行引用适配](../../../backend/src/cognitive_platform/be08_a4.py) · [A4 性能修复与原验证边界](ABC-VAL-05_a4_execution_context_fix_report.md) · [工作台调用路径](../../../backend/src/cognitive_platform/abc_val_workbench.py)

**验证状态**

- **已验证**。KEY 单跳、组合结果、真实 SQL 范围下推、BE-08 实际结果及持久化读回、A4 执行引用。共享成品的跨用例边界和证据读取隔离见真实回执。
- **部分验证**。当前 SQL 源码对账采用历史原文与当前形状摘要。当前运行回执保留了调用 ID 和校验结果，未保留每次请求的完整 HTTP 响应。
- **尚未验证**。当前 KEY 证据原始行的所有字段、正式 G1 策略发行、G2 审计与正式 F/D 调用链。 [证据来源与限制](ABC-VAL-07_abc_storage_and_data_lineage_guide.md)

## 图 4｜版本发布、激活及失效流程

```mermaid
flowchart TB
    accTitle: A5 正式发布与 C2 激活及失效

    initial["A5 r1 正式有效<br/>C2 旧配置已 ACTIVE"]
    draft["A5 保存 r2 草稿<br/>正式 r1 及其可用配置继续服务"]
    confirm{"可信发布意图及预期版本匹配"}
    reject["发布被拒绝或代次冲突<br/>本次未提交正式修订"]
    publish["A5 正式发布 r2，generation 加一<br/>旧正式依赖配置停止消费"]
    prepare["C2 准备新候选<br/>核对正式依赖与预期指针"]
    validation{"Ontop 与 C2 候选验证"}
    waitAct["候选 VALIDATED<br/>等待可信确认与显式激活"]
    activate["C2 显式激活<br/>再次核验确认、依赖和部署"]
    ready["确认新指针生效<br/>当前操作可读回 ENABLED"]
    partial["PUBLISHED_NOT_ENABLED<br/>r2 已发布，未确认启用"]
    unknown["STATE_UNKNOWN<br/>按实际状态查明失败"]
    stale["旧配置失效<br/>漂移 STALE，撤销 INVALIDATED"]
    restore["按操作 ID 与指针对账<br/>恢复服务采用新的可信操作"]
    same["同依赖坏候选<br/>仍有效的旧配置可继续服务"]

    initial --> draft --> confirm
    confirm -->|有效且获准| publish
    confirm -->|预检拒绝或冲突| reject
    publish --> prepare --> validation
    validation -->|通过| waitAct --> activate -->|成功并读回| ready
    validation -->|失败且可对账| partial
    activate -->|未提交且可对账| partial
    activate -.->|真实状态无法确定| unknown
    initial -.->|同依赖候选探测失败| same
    ready -->|正式依赖漂移或撤销| stale
    partial --> restore
    unknown --> restore
    stale --> restore

    classDef durable fill:#e0eff8,stroke:#34718f,color:#102b3b;
    classDef derived fill:#fff0d6,stroke:#a46019,color:#3e290f;
    classDef liveView fill:#dff3e9,stroke:#32765d,color:#143a2b;
    classDef attention fill:#fbe8e4,stroke:#a45248,color:#49221e;
    class initial,draft,publish,activate durable;
    class prepare,validation,waitAct derived;
    class ready,same liveView;
    class reject,partial,unknown,stale,restore attention;
```

**业务解释。** 保存 r2 只增加草稿修订。正式发布改变有效依赖，C2 必须重验证并显式激活。验证通过本身不会启用。一次可信“发布并启用”点击可以触发后端编排，确认仍须绑定同一操作者、操作 ID、Mapping 修订及摘要、正式代次、验证后的确切 C2 配置和预期指针。A5 与 C2 分别提交，所以允许出现已发布未启用。已发布的 r2 不会被编排悄悄回退。仍有效旧配置的保护只适用于相同正式依赖下的坏候选，不能用于绕过正式变化或撤销。

**存储位置。** r2 候选在 `a5_mapping_revision`，最新保存指向在 `a5_mapping`。正式选择和代次在 `a5_mapping_formal`，按 `operation_id` 对账走 `a5_publish_operation`。C2 候选、验证绑定和失效信息在 `c2_runtime_config`，当前指针在 `c2_runtime_slot`。查询时发现权威变化即拒绝旧配置。只读状态查询可以投影失效，持久状态和指针变更由 C2 的写事务处理。不能确认真实状态时，以 `STATE_UNKNOWN` 处理当前读回。

**恢复口径。** 相同操作 ID 若绑定相同请求，仅查询状态，包含失败重试。已发布未启用、部署失效或权威撤销后的恢复，须由新的可信操作确认有效依赖，重新核验实时部署和激活，独立对账。工作台的 Demo 重启使用独立 Mapping 和新的操作 ID，保留原来的状态与证据。

**实际示例。** ABC-VAL-04 的真实失败操作 `dae5dc0b1d9f44ada3063c31878d7ceb` 读回为 `PUBLISHED_NOT_ENABLED`，原因为 `ONTOP_VALIDATION_FAILED`，同操作 ID 重入未再次发布或生成候选。同轮还确认了 r2 草稿隔离、真实代次并发的 `WRITE_CONFLICT`、正式切换停用旧配置，以及撤销后的 `MAPPING_UNAVAILABLE`。 [真实负例及复跑](ABC-VAL-04_s2_s3_real_integration_report.md)

**依据。** [D01 决策摘要](ABC-VAL-01_scenario_baseline_and_execution_plan.md) · [D01-B 实施和离线证据](ABC-VAL-02_d01b_implementation_and_offline_report.md) · [A5 发布和撤销实现](../../../backend/src/cognitive_platform/domains/a_assets/a5_service.py) · [可信编排和对账](../../../backend/src/cognitive_platform/a5_publish_enable.py) · [C2 激活、失效和查询](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py) · [C2 公开契约](../../../contracts/BE-10_c2_runtime_provider_contract.md)

**验证状态**

- **已验证**。草稿隔离、同依赖坏候选保护、真实正式发布与 C2 切换、撤销失效、已发布未启用、操作 ID 查询重入。真实并发中一个发布成功，一个代次冲突。
- **部分验证**。确认与审计使用专项可信适配。配置提交不明等故障有离线测试，正式组件的全故障矩阵缺少真实执行。
- **尚未验证**。正式生产权限、签发服务及不同部署策略下的通用恢复。当前验证的恢复模式是隔离 Demo 的重新验证和独立启用。 [D01-B 离线验收](ABC-VAL-02_d01b_implementation_and_offline_report.md) · [运行回执范围](ABC-VAL-07_abc_storage_and_data_lineage_guide.md)

## 数据对象字典

| 对象 | 它标识什么 | 在这条业务链中的例子或要点 |
| --- | --- | --- |
| `asset_id` | A1 登记的一项平台资产 | `317df48ae9394df19c63688e075ada5e` 指供应链 B1 模型资产，A2/A3/A6 据此关联。 |
| `resource_id` | C1 登记的一个可引用资源 | `abc-customer-orders` 指向订单表，修改位置靠资源修订约束。 |
| `mapping_id` | A5 的一套业务映射 | `abc-val-workbench-abd7250dbcbe`。同一 Mapping 之下可以保存多个候选修订。 |
| `revision` | 所属对象自己的修订序号 | A6 生效修订、C1 资源修订、A5 候选修订和 C2 配置修订各自独立。B1 `1.1.0` 是模型包版本号。 |
| `generation` | A5 正式选择的代次，供并发和失效判断 | 发布或撤销推进代次。保存草稿只增加候选修订。 |
| `ConfigRef` | C2 的确切配置引用 | 由 `RuntimeKey(asset_id, mapping_id)`、配置 `revision` 和内容 `digest` 组成。不同修订可能具有相同内容摘要。 |
| IRI | 语义里的类、属性或实例标识 | 订单实例为 `urn:abc-val:customer-order/SO1002`。工作台用它连接两次单跳。 |
| `call_id` | 一次业务调用的关联标识 | 两次普通单跳各用一个。BE-08 将自己生成的同一个 ID 传给本次 COUNT 的 C2 调用。 |
| `evidence_id` | 已持久化且可受权读回的 BE-08 证据引用 | 成功时等于该次 `call_id`，如 `bcfee17cdf7d4b31902a4e4ccb982f9f`。 |

## 维护约定

- 维护图时先核对所属模块的公开服务和迁移。字段级变更同步至 [ABC-VAL-07](ABC-VAL-07_abc_storage_and_data_lineage_guide.md) 和 [样例索引](abc_val_samples/README.md)。图保留表组、边界和主要依赖。
- 更新实例 ID 和验证状态时关联新回执，保留“真实隔离运行”“专项测试适配”“正式平台能力”三者的证据口径。ABC-VAL-06 记载的是交付时状态，后续真实工作台结果以 ABC-VAL-07 的取证为准。
- 四张图使用独立的 `mermaid` 代码块和基础流程图语法。VS Code 中打开此 Markdown，使用“打开预览”查看。每张图可单独维护。
