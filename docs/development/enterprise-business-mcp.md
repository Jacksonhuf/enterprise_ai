# 企业业务 MCP：配置、使用与验收

MCP 封装位于仓库根目录，仅通过受控 HTTP API 调用 A/B/C/D/E。模型自行发现、调用工具并作答；MCP 返回结构化业务事实、计算结果和证据。部署或升级不应要求使用者重新填写已经正确的连接配置。

## 本机 WorkBuddy / Windows Harness

在客户端的自定义 MCP 设置中启用 `enterprise-business`，传输类型为 stdio。不要在聊天的命令工具里尝试启动它。此配置适用于当前 Windows 与 WSL 工作站；其他工作站的安装路径和 WSL 用户由部署者初次确认。

```json
{
  "mcpServers": {
    "enterprise-business": {
      "command": "wsl.exe",
      "args": [
        "-d", "Ubuntu-24.04", "-u", "xxy_s", "--cd",
        "/mnt/d/XXY/AI大模型/TOB多智能体/代码相关/enterprise_ai/business-mcp",
        "-e", "env", "COGNARA_MCP_CLIENT_TOKEN_FILE=/run/cognara-business-mcp/client-1000",
        "/opt/abc/venv/bin/python", "-m", "business_mcp.mcp_server"
      ]
    }
  }
}
```

已有此配置无需重配。后端由操作员按[本地启动手册](../../business-mcp/runbooks/business-mcp.md)启动和续签；凭据文件路径固定，不将令牌、平台密钥或签发脚本放入客户端配置。工具清单可能被客户端或会话缓存：更新后若仍显示旧版本，重新连接或完整退出客户端再开新会话。握手返回 `serverInfo.version`；当前本地 `2.4.0` 有 12 个工具。能列出工具不等于代理在线、授权有效或所有上游就绪。

## 使用方式

MCP 是面向第三方的统一业务消费入口。已发布且已授权的资产、业务规则说明、数据查询和可执行服务，应当能在这里发现；仅存在于代码、历史样本或默认渠道的能力，不能当作此环境已开放。发现、读取事实与执行业务规则是不同操作，不能用前两者冒充正式计算结果。

| 业务任务 | 入口 |
|---|---|
| 发现资产并理解业务定义 | `discover_business_assets` → `get_asset_context`；目录无匹配不能推断其它数据源没有记录 |
| 读取业务术语、指标、规则和方法的权威说明 | `get_business_context_bundle`，例如 `{"references":[{"asset_id":"<从资产目录取得的资产ID>"}],"level":"STANDARD"}`；它只读已生效、已授权的定义，`LIMITED` 不可当成完整 |
| 查订单、库存等关系事实 | `describe_relational_queries` → `query_relational_facts`；按返回的配置、selector、授权主体查询；`LIST` 不带主体时仍按授权分页，检查 `has_more` |
| 查 BOM 替代关系 | `describe_graph_queries` → `query_graph_facts`；使用目录返回的起点、谓词、方向和深度，勿猜 IRI |
| 补货等长耗时计算 | `list_business_capabilities` → `submit_service_execution` → `get_service_execution_status` → `get_execution_trace`；使用目录给出的版本和入参，以同一个句柄轮询 |

服务目录支持可选 `query`、`limit`、`cursor`。如果本页被发布范围过滤为空而仍有 `next_cursor`，继续读取后页，不据此断言没有服务。异步只在本地代理进程和当次授权内去重。一次意图使用一个非秘密 `request_key`；同键不同参数会被拒绝。重启或过期后查不到句柄、返回 `TIMEOUT_UNKNOWN` 或 `unknown_outcome=true` 时，**不要自动重提**。`SCOPE_DENIED` 不确认资源存在与否；`GRAPH_LIMIT` 表示图查询超过约束。同步入口保留，但 WorkBuddy 的 160 秒长调用用例未通过。

### 能力覆盖与待接入

| 能力 | 已证实的口径 | 交付前置 |
|---|---|---|
| 业务定义与实际查询 | A4 提供定义与消费上下文；C1/C2 提供授权内的图与表数据 | 按返回的完整性及内容族判读，不从术语推断数据存在或规则已经执行 |
| 补货原始缺口 | `replenishment-gap@v1.3` 保留原 v1.2 的 `columns/rows` 原始缺口字段；SO1002 / 250 仍为芯片 174.6、测试套件 10 | 不抵扣未获资格的事实 |
| 按替代料计算净缺口（合成验收） | `replenishment-gap@v1.5` 保留 `net_columns/net_rows/net_summary/provenance`；当前本地合成资格下芯片净缺口 0、测试套件 10 | 仅对 `SYNTHETIC_LOCAL_TEST_ONLY` 一条合成资格有效；真实业务资格仍缺 |
| ATP 方案比较（合成验收） | `replenishment-gap@v1.5` 返回 `atp_columns/atp_rows/atp_ranked_plan_ids` 等；仅同币种、按期、全量方案按成本排序，不生成置信度 | 仅 SO1002 的 `SYNTHETIC_LOCAL_TEST_ONLY` 合成备选，不是历史承诺或真实供给承诺 |
| 采购在途、供应商准时率、历史 ATP 承诺 | 本地试用发布已验收：分别为 2 条、5 家、2 条，使用各自独立的查询配置 | 仅限源库已存字段，不代表新 ATP 或供应商与采购单挂接 |
| 工作中心日负荷（合成验收） | `replenishment-gap@v1.5` 返回 `load_columns/load_rows` 等；WC_SMT_01 两日计划/实绩负荷比已按同快照容量计算 | 仅 `SYNTHETIC_LOCAL_TEST_ONLY` 合成工时；真实工序日工时仍缺，不能把日历容量当负荷 |

当前本地 `2.4.0` 已切换。在订单资产验收中，上下文为 `LIMITED`，试用授权的 B2 规则、指标目录为空，旧验收指标不在该授权范围。目录支持读取这些专业定义并不等同于当前已发布。下文保留了接入过程和早期探测结果，当前状态以最新发布验收为准。

**当前规划状态（2026-12-24）**：共享应用已升级到 `release_c234f8717ea195c0f97c43ce`，服务版本 `replenishment-gap@v1.5`。原始缺口字段不变，新增/保留净缺口、工作中心日负荷与 ATP 方案比较字段；这是同一服务的版本升级，未增加服务 ID 或 grant。原 stdio 入口执行 `exe_267619f26ff642e586b9fb13583a3031`：证据 `answer` 为原始缺口、`net_gap` 为合成净缺口、`work_center_load` 为合成日负荷、`atp_plan_comparison` 为合成 ATP 方案比较。ATP 对 SO1002 / 250 的同币种 CNY 合成方案排序为 `SYN-LOW-ONTIME`（1250）→ `SYN-MID-ONTIME`（1400）；迟到和不足方案未入选，`confidence_score=null`。三项均只依据明确标记的合成资格、合成工时和合成 ATP 备选；真实业务资格、真实单位、真实工序日工时和真实 ATP 供给仍未完成。旧 v1.2–v1.4 定义保留在 D/E，但 F/G 单应用只能引用一个版本，旧历史段落中的版本可见性描述不再代表当前发布。

隔离合成验收（仅测试，不是当前试用服务；不同于上述 Q13 合成资格已进入本地 D/E）：`python ontoexec/scripts/smoke_synthetic_planning_mcp.py` 以真实 stdio 客户端和 Broker 连接临时回环测试服务，分别提交 `synthetic-planning-q13`、`synthetic-planning-atp`、`synthetic-planning-work-center`，验证发现、同步和异步执行、同键去重、轮询及同次证据。数据统一标记 `SYNTHETIC_LOCAL_TEST_ONLY`；临时凭据、端口和内存证据不会进入默认服务。ATP 与负荷仍只有该临时隔离验收，**没有**进入当前本地 E/MCP 服务。

**已验收的本地只读用例**（`release_efdd3cd6d78cccf045d7ef98`）：用现有配置在 `discover_business_assets` 查各业务主题，再从对应资产的 `describe_relational_queries` 取 `config`；用 `query_relational_facts` 的 `LIST`/`COUNT`，只用该目录声明的字段。可以问：“列出获准查阅的供应商及已存准时率”“查历史 ATP 承诺的订单、版本、承诺日、置信度及历史记录成本”“列出采购在途的采购单号、预计到货日和数量”。前两项已在本地 stdio 实测分别 5 家、2 条，与 MySQL 逐字段一致，越界被拒。该轮未验收 WorkBuddy GUI、未重跑补货，不涉及远端 HTTPS。

已进一步从本地权威演示 MySQL 只读核对待发布数据，不再把有数据但未映射的项目记为“没有数据”：`inventory_inbound` 2 行、`purchase_orders` 2 行、`suppliers` 5 行、`work_centers` 5 行、`work_center_calendar` 70 行、`atp_commitments` 2 行。这些是源表行数，不是 MCP 可见数。应逐批发布、查询及核对：在途按来源单和状态展示；供应商按实际 `on_time_rate` 字段及其业务口径展示；工作中心日历是**可用工时，不是负荷**；历史承诺记录是**已存快照，不是重新计算的承诺日或方案排序**。

可从仓库根目录用本地 MySQL 维护身份运行 `python deployment/local/profile_business_fact_sources.py`。只读取固定源表的总行数、唯一键和非空计数。实测 2 条采购订单的 `supplier_id` 都为空：采购单仍可查，但不能把它和供应商绩效强行关联。发布前必须核对生效本体字段与数据语义，并在 A5/C2 中正式发布；源表探测不构成授权或 MCP 验收。

采购在途首批候选已编制：A5 仅映射 `InTransitItem`、`PurchaseOrder`、预计到货日、明细数量与采购单引用。采用单独的 PO 类型过滤视图，避免把其他来源的同名 ID 错连采购单；源库两条在途都是 `PO`，均有真实采购单匹配。B1 词项、数据类型及对象关系已通过自动检查。状态、去向工厂和供应商没有进入该候选；视图和映射尚未应用或发布，不改变任何当前试用结果。

本地 `deployment/local/probe_inbound_purchase_candidate.py` 已用真实 MySQL 复核 A5 生成的 SQL：在途身份、预计到货日、明细数量、采购单引用各 2 行，与独立源查询逐行一致。运行仅创建连接级临时表，无持久变更。该结果不是 Ontop、受控 C2 或 MCP 的通过记录；发布仍须登记资源和生效模型、固定审批版本，再做原协议正反向授权回归。

本地 `mcp_purchase_inbound` 视图已单独创建并复核：`SQL SECURITY INVOKER`、两条唯一在途记录、零条无对应采购单的引用。未新增访问权限，未登记 C1 资源或切换现有关联。另核实本地 B1 数据库只有 `supply-chain` 1.1.0/1.1.1 和 `supply-chain-replenishment` 1.1.1；仓库里用于该候选对照的 `supply-chain` 1.2.0 尚不在本地 B1 版本库。不能用候选的测试摘要替换已生效的模型引用，须通过正式导入/审查，或确认现有生效版本已定义同一语义再复验。原 MCP 授权图目录在创建视图后仍可读。

已从本地 B1 实际登记的模型包核实：上述三个版本均定义 `InTransitItem` 和标量 `po_id:string`、`expected_arrival:date`、`in_transit_detail_quantity:decimal`。因此首批可先发布标量采购单号、到货日和数量，无需等新版里的采购单对象关系；后者仍是不同的候选，不得混称。窄版生成的采购单号 SQL 也已对账两行。正式登记时仍须使用实际生效资产、审批版本及查询权限。

部署边界：不能用在途 manifest 覆盖补货的现行 manifest。`deployment/local/stage_inbound_query_scope.py` 仅接收独立在途 mapping，并只对已经审查的应用、用户和行身份生成 COUNT 及三个字段的 LIST；额外源行、未授权应用或覆盖现有作用域均拒绝。预生产 ABC 宿主已实现可选 `ABC_C2_MANIFEST_FILES`（逗号分隔、绝对路径、最多 8 个不同资产；与旧 `ABC_C2_MANIFEST_FILE` 互斥）。按精确配置及对应授权分发，测试确认订单和在途不会串用应用范围、错误 digest 不会路由。旧单 manifest 保持不变。该宿主扩展和 staging 工具尚未在运行环境启用，不是已开放的 MCP 功能；独立候选还需完成 A5/C2 正式发布、Ontop 装配及应用的资产发现验证。

本地窄版已通过 `deployment/local/prepare_inbound_mapping_draft.py --apply-draft` 登记 C1 视图资源并创建 A5 `abc-val-purchase-inbound` 草稿 r1；候选摘要 `6612059af08e1a79f35dbeb6b8bfbd7ae3a77c0474d8fd79a890c3aac05b35b5`，重复运行复核一致，正式发布仍不存在。脚本核对本地生效 A6/B1 摘要，不使用样例摘要。旧补货和本地 MCP 就绪状态未变。

本地代理的操作员配置兼容新增 `query_manifests`（与旧 `query_manifest` 互斥）。每个清单独立检查试用用户、应用和发布引用；读取目录还须匹配 A4 返回的当前 config 版本及摘要。实查本地生效的两个 B1 资产分别为 `abc-val/supply-chain@1.1.0` 和 `abc-val-replenishment/supply-chain-replenishment@1.1.1`。现有在途草稿仍锚定补货模型；同一资产不能同时配两个执行目录，因此正式发布前需让在途绑定独立且生效的数据资产，不覆盖补货资产。代理聚合测试不代表在途已接入运行环境。

复核现有 C2 槽位后确认：通用 `supply-chain` 资产也已有两个 ACTIVE 槽位，不能仅通过改用该资产来假定没有冲突。已实现独立在途 B1 提案的纯转换，从已有模型中提取精确原词项与字段类型，不加工出新业务事实；进入 B1 前仍须走导入、审查和 A6 生效。未改动当前任何槽位、草稿发布或授权。

独立模型已通过正式 B1 导入接口登记为候选 `abc-val-inbound/purchase-inbound@1.0.0`，从真实生效模型提取 20 条声明，包摘要 `b60f78715e789fda2cf30ba423272f12a7ffab88258aab55bf21889b61767ef5`。两次导入读回相同版本和摘要；尚无审查、A1/A6 资产生效或 C2 槽位。操作入口 `deployment/local/prepare_inbound_model_package.py` 默认只预览，`--import-draft` 仅导入候选，权限不含审批或生效。

随后使用同一工具的 `--register-asset` 将候选登记到独立 A1 资产 `c9f09c8bd98341afbc1502a12a07d480`。实测该资产零条 A6 生效事件、零个 C2 槽位；补货仍为原 C2 修订 7。登记不等于审查或发布，未授予消费权限。本地试用代理授权到期后已续签，并用原客户端读取了真实授权图目录。

评审交接可使用同一工具的 `--review-status` 只读核对确切资产、版本和摘要。实测 B1 审查列表为空、A6 无事件、C2 槽位为 0。审批对象限此本地演示资产的三个只读字段及已审查的两条采购在途身份，不包含去向工厂、供应商、替代料抵扣、补货现有配置或任何远端授权。不得用候选导入或任务继续确认代替审核记录。

已补独立 B1 审批的宿主支持：预生产宿主可以通过 `ABC_PREPROD_EXTRA_APPROVAL_FILES`（逗号分隔的绝对路径）在原审批之外加载补充审批；只按同一专业键、版本和摘要选择证明，实际审核行、审核人、时效和撤权仍由原验证器检查。不存在相应证明时返回不可用，不回退到原补货审批。此机制尚未在本地或远端启用，不生成任何审批记录。

用户明确授权开放本地试用后：通过正式 B1 审核和 A6 接口激活独立在途资产 `c9f09c8bd98341afbc1502a12a07d480`（B1 审核 r2、A6 生效 r1）。首次审核在 MySQL 默认本地时区下被 UTC 校验拒绝，未激活；保留原记录并以 UTC 会话追加经过校验的审核，不跳过时效核验。A5 `abc-val-purchase-inbound` 已发布 r2（摘要 `3348c17738716f99cbd82e7b7c2b6522194b51a85f964d0d615db260f536de35`）。尚无 C2 激活及 MCP 消费授权，远端未变更。

后续已准备 C2 r1（`PREPARED`），导出固定版本的 Ontop 工件，使用仅能读在途过滤视图和必要源列的独立 MySQL 身份在 `127.0.0.1:18733` 启动 Ontop。真实 `InTransitItem` ASK 返回 `true`。旧 Ontop 与订单运行配置未替换。下一验收步骤为按四个 scope selector 对账并激活 C2、发布应用引用，再经 MCP 验证授权与原功能兼容；此处不是 MCP 已开放记录。

已完成 C2 激活：`prepare_inbound_runtime.py --activate` 对现行依赖和固定工件做核验后，使用真实 Ontop 对在途计数及三个字段逐行与 MySQL 核对，均为两条正确记录。独立 `abc-val-purchase-inbound` C2 r1 已 `ACTIVE`，并通过激活后的受控 COUNT；原补货仍为 C2 r7。本地代理在线。私有清单生成，尚未挂到运行中的 ABC 宿主或应用发布，仍不能当成 MCP 交付。

隔离 ABC 候选（回环 `18084`）已同时加载原订单与在途清单，按相同本地试用主体做正负向验证：在途 COUNT=2、原订单 COUNT=4、指定越界在途返回 403、在途执行上下文 200。候选政策只为该用户与应用追加独立资产及精确资源，未修改原 `18082` 的政策或应用发布。下一步是正式应用引用和从原 WorkBuddy stdio 端验收，不以候选 ABC 验收替代 MCP。

**在途已开放给本地共享试用 MCP**：ABC 已在原 `18082` 同时启用两份清单；F/G `release_ef8960ef5b118bbaedb3ea31` 仅追加在途只读资产 `c9f09c8bd98341afbc1502a12a07d480`，保留原服务引用。默认代理以原 WorkBuddy 配置验证了两条记录的三个字段逐项匹配 MySQL、越界被拒绝、原订单 COUNT=4 且原补货 `v1.2` 仍可发现。本次未重跑新的补货测算，也未在 WorkBuddy GUI 或远端验收。使用 `describe_relational_queries` 获得 config 后，使用 `query_relational_facts` 的 `inbound` 和目录返回的字段；采购单号为标量事实，不是供应商或采购单明细关联。

原 stdio 入口另已通过不预填资产 ID 的发现复验：通用 `discover_business_assets` 包含在途与订单资产；在途三个字段各分两页，主体一致、末页 `has_more=false`。可用 `PYTHONPATH=. python tools/smoke_inbound_demo.py --token-file <本地客户端凭据路径>` 复跑，不提交任何测算。

在途发布后的原服务执行回归：同一 `2.4.0` stdio 入口已实测异步提交、同键去重、状态轮询和证据回查，SO1001 目标 300 的执行 `exe_bfaf1716ab1346ec8d4296ea969b26a1` 逐物料对账通过。此测试不覆盖 WorkBuddy 界面长调用或公网。

下一项供应商准时率：本地五个供应商均有有效源值，`DECIMAL(8,4)`，实测范围 `0.7900–0.9600`。已准备独立候选，使用 B1 明确的 `Supplier → DeliveryKPI → on_time_rate`，不会把准时率误写成采购订单属性。该数据是库内已存指标，非实时重算；尚未登记、评审、发布，不在此次明确授权的在途范围内。

`deployment/local/probe_supplier_performance_candidate.py` 的真实 MySQL 只读复验已通过：供应商身份、名称、指标身份、供应商到指标引用、准时率共五类映射各五行，按源标识逐条匹配。脚本拒绝空缺字段、重复标识和非 0–1 比例，不移动或扩张授权。发布需要明确独立的试用范围；候选对账不等于 C2、MCP 或生产数据验收。

`deployment/local/stage_supplier_performance_scope.py` 已实现候选的独立 scope 构建：只接受已审批的供应商及其指标记录，同时限制关系的目标集合。不会从数据表自动生成授权，不修改原 scope，不可覆盖旧配置。当前未对试用者发布该目录，只有现有在途的已确认授权可用。

历史承诺也已准备未发布的独立映射候选：两条源记录有唯一承诺 ID、匹配的订单、已存承诺日、置信度（84 与 91）及成本记录。候选使用 B1 `ATPCommitment` 的承诺字段及订单引用，保留版本，不从历史成本推导排序、不生成新承诺结果。承诺库和订单表的 `order_id` 排序规则不同；草稿视图只对接键转换为订单表排序规则，比较仍保留精确身份校验，不改变源表，更不把跨资产查询权限合并。历史承诺和供应商均未纳入先前在途授权。

历史承诺通过真实 MySQL 对账：`deployment/local/probe_commitment_history_candidate.py` 对两条记录的身份、订单引用、版本、承诺日、置信度、承诺类型和记账成本七类投影逐行核对；置信度执行业务定义的 0–100 检验。测试仅创建连接级临时表，无持久改动。未发布历史承诺、未增授订单引用权限；不计为 MCP 已开放能力。

历史承诺的候选查询范围构建已实现：`deployment/local/stage_commitment_history_scope.py` 只接受已审查的历史记录和关联订单，订单仅是关系目标，不是该资产下的查询根。测试确认未知历史记录、未审查订单、重复记录及覆盖既有授权都被拒绝。尚未发布到本地试用应用。

下一批试用审批可分别选择：① 现有本地试用主体只读查询 5 家供应商的名称、已存准时率；② 同主体只读查询 2 条历史承诺的订单引用、版本、类型、承诺日、置信度、记录成本。两项均不开放数据写入，不继承跨资产查询、不视为对远端或重新计算 ATP 的批准。复核本地 C2 槽位：在途和原订单/补货仍有效，供应商和历史承诺没有活动槽位。

### 本地后端补全验收（远端 HTTPS 不在本轮范围）

- **替代抵扣**：候选包的数据字典明确定义比例为“每一替代单位可覆盖的原料单位”，并要求 BOM 行、工厂、起止日期、批准状态和替代单位。该包的示例 `BL-02 → ALT-01` 属于另一套物料和工厂，不能移用到 Q13。当前旧演示库 `ALT_A100_1` 没有这组作用域字段，对应主料和替代料在 `component_items` 的单位查询均无值。后端必须保存可核验的限定事实，不能因比例碰巧为 1 就默认同单位或同工厂。
- **工作中心**：本地 5 个工作中心均有已存标准工时（日容量 12–20 小时），已建立按 B1 `WorkCenter → CapacityModel` 的窄版映射候选。真实 `operations` 12 行中，实际准备和加工工时均为空，且没有工序级计划或实际起止字段。工单级窗口不等同于工序级排班；不能算作每日实际负荷，缺值也不能当作 0。
- **验收方式**：新的业务规则通过现有 MCP 服务发现、提交、状态与取证链路验证；只读事实用该资产自己的 C2 目录，从 MCP 与源表逐条对账。仅以隔离夹具通过的算法不得记为当前本地试用应用的真实运行结果。

Q13 的本地 MySQL 已核对到 `ALT_A100_1` 确实连接 `FG_A100` 的 BOM 行 `BOMI_A100_1`、主料 `COMP_CHIP_X1` 与候选 `COMP_CHIP_X1_ALT`，记录值为 `Approved`、比例 `1.000000`；`INV007` 为 PLANT1、2026-04-02 08:00，快照可用量 180。当前替代关系源表没有工厂、替代行独立有效期及单位；需以正式业务口径确认这些字段是否由 BOM/物料继承，再发布权威关联和比例语义。MCP 和 D/E 当前未读取该关联来抵扣，因此 Q13 净缺口仍未验收。

## 远端接入与验收

服务器运维入口及已核验 SSH 指纹见[开发服务器访问说明](dev-server-access.md)。SSH 只用于管理员部署，不是其他 Harness 的 MCP 配置。

**域名确认（2026-12-20）**：沿用 `app.bennusoar.com`；`/assets/ontology-models` 是现有 Cognara 页面，计划使用同一域名上的独立 `https://app.bennusoar.com/mcp`。服务器实测原页面正常；当前 `/mcp` 的 GET 和 POST 都返回 HTTP 200 的 Cognara HTML 页面，**还不是 MCP 地址**。现有 Cloudflare Tunnel 以令牌方式管理，未发现本地 ingress 配置。上线需在受信的 Tunnel 管理入口为 `/mcp` 增加独立路径规则，置于现有页面回退规则之前，指向经真实后端验收的回环 MCP HTTP 上游；不替换现有站点路由。

目标开发服务器为 `120.76.61.91`。正式连接契约是固定的 **HTTPS `/mcp` + Streamable HTTP + Bearer**；内部分发和服务版本更新不改此入口。完成部署后由操作员单独提供经实测的 URL 和访问凭据，不能将下列占位值当成可用地址：

```json
{
  "mcpServers": {
    "enterprise-business": {
      "url": "https://<已验收域名>/mcp",
      "headers": { "Authorization": "Bearer <单独签发的客户端令牌>" }
    }
  }
}
```

如客户端使用表单，选择 Streamable HTTP，分别填 URL 与认证头；具体 JSON 字段取决于客户端。不要改成匿名入口来绕过客户端限制。

按[远端部署手册](../../business-mcp/runbooks/remote-deployment.md)实施：校验管理入口、保留既有服务，代理与 HTTP 应用仅监听回环，由 HTTPS 反代暴露 `/mcp`。先核对 A4/C1/C2/D/E 真实上游及授权，不能以健康状态或 mock 数据代替验收。验收须包括异机 TLS、匿名拒绝、工具列表、真实订单、图、异步补货和证据回查。[^tracker]

**当前状态（2026-12-20）**：WorkBuddy `2.3.0` 的 11 工具注册、BL-02 正反向、越权拒绝、`GRAPH_LIMIT`、关系取数及执行证据读取已经验证。异步提交、去重、轮询与取证在本地 stdio 通过，WorkBuddy 界面的实际异步任务仍未验收。远端 SSH 管理入口已核验；D/E 健康接口可达。公网 MCP 路由与远端业务主链尚未验收，当前不交付远端连接配置。发布规则和复跑步骤见[固定接入契约](../../business-mcp/runbooks/public-contract.md)。

[^tracker]: [#470：统一执行轨迹、业务证据及 MCP 联调跟踪](https://github.com/Jacksonhuf/enterprise_ai/issues/470)。

**远端预部署更新（2026-12-20）**：已用控制台提供的 ED25519 指纹严格核验主机并用既有公钥登录；独立 MCP 2.3.0 已上传到隔离目录 `/opt/enterprise-business-mcp/stage-20261220-2.3.0`，归档 SHA-256 校验通过，远端 51 项测试通过。短时回环 TLS 实例通过证书校验、匿名 401、握手与 11 工具列表，测试后已停止；不是持久或公网部署。未重启原服务。当前远端 A4/C2 就绪，但其 C2 manifest 中的应用在现有 F/G 状态中未匹配到，A/B/C 也未提供 MCP 所需的新版 C1 图查询路由；D/E 配置报告 C2 为 `mock`。F/G 用户不在 C2 另建账户。须验证 F/G → D/E → A4 执行配置 → C2 的受控调用和同轮证据，再用客户端信任的 HTTPS 入口做异机验收。详细状态见[远端端到端验收](remote-full-chain-acceptance.md)。不要关闭 TLS 校验或公开内部端口。

**远端验收前置（已核实）**：远端 HTTPS 端口 443 当前无监听，现有证书目录未发现可复用的托管证书；需确认对外域名及客户端信任的证书链。现有 F/G 有发布应用并引用 `replenishment-gap@v1.1`，不能假定本机演示 `v1.2` 已同步。远端 A4 `/readyz` 200 仅证明就绪探针过线；无委托的消费者目录探测为 503，不算真实取数。C1 `/c1/v1/graph-capabilities` 404，内部 E 服务发现无凭据时 401。发布时应分别验证授权后的非空服务发现、真实 C2、真实图查询、执行和证据；不能仅凭回环 TLS 握手将公网入口宣告可用。

远端服务管理器实测为 systemd 239；[兼容单元](../../business-mcp/deploy/systemd-239/)已上传至隔离目录并在服务器上通过 `systemd-analyze verify`，未安装到活动单元目录或启动。独立代理与 HTTP 入口应分别使用自己的私有凭据。待交接项是现有 `app.bennusoar.com` 的 Tunnel 路径配置，以及能通过正常身份验证、确实指向隔离 D/E 候选的 F/G 测试入口。不要求 F/G 用户在 C2 另建账户，也不需要再确认 SSH 或域名。
