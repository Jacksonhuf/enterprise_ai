# ISSUE-021 · 补齐本地 MCP 规划事实、计算与同轮证据

| 项 | 内容 |
|---|---|
| 责任模块 | A/B/C（受控事实与映射）、D/E（计算、发布和证据） |
| 类型 | 能力缺口 |
| 状态 | 开放；部分实现已具备本地验收记录，整体未完成 |

## 最新进展（2026-12-24，合成验收）

Q13 已通过**实际 A/B/C → D/E → 本地 MCP** 的合成验收，但仍不是真实业务替代资格或生产承诺：

- 用户授权构造合理验收数据后，只向专用表 `mcp_substitution_qualification` 写入 1 条明确标记 `SYNTHETIC_LOCAL_TEST_ONLY:q13-alt-2026-04` 的资格：BOM 行 `BOMI_A100_1@V1`、主料 `COMP_CHIP_X1`、替代料 `COMP_CHIP_X1_ALT`、`PLANT1`、有效期 `2026-04-01` 至 `2026-05-01`、主/替代单位合成假设 `EA`、比例 1。已有订单、BOM、库存及替代行未改；主料单位在 `component_items` 为空，故单位明确标为合成语义。
- 新 B1 模型 `abc-val-qualification/substitution-qualification@1.0.0` 已审核生效，资产 `c305d7944bdb4d3ba56918206449755f`；A5 `abc-val-substitution-qualification` r1 已发布；独立 C2 r1 已激活并使用回环只读 Ontop `18736`。ABC 在原 `18082` 同时加载 5 份清单，原 4 份保留。
- 当前 E 服务为 `replenishment-gap@v1.3`：保留 v1.2 的原始缺口字段 `columns/rows`，并新增 `net_columns/net_rows/net_summary/provenance` 等字段；证据保留原始缺口答案，并附 `net_gap` 合成净缺口表。`v1.2` 定义仍保留在 D/E，但 F/G 同一应用仅允许一个服务版本，当前发布只引用 v1.3，且 F/G 只允许既有 `replenishment-gap` 服务授权；未新增服务 ID、未放宽 grant。
- 原 stdio 客户端（默认 broker URL、原凭据路径）实测：发现 `replenishment-gap@v1.3`，提交 SO1002 / 目标 250 / 要求日期 2026-04-02，同键去重，轮询成功。执行 `exe_a0c01b53fd0d4f508f93655fe56f5d85`，handle `pUkrpzHg2CiWbJSoh3cyA24F8T8WJe2Yreah_h1LjF8`。原始缺口芯片 174.6、测试套件 10；净缺口芯片 0、测试套件 10；证据 `answer` 保留原始缺口，`net_gap` 附抵扣量 174.6 / 0 与合成资格标识。来源与同轮回执可查；正常结果不能作为真实替代批准或交期承诺。
- 原异步补货回归在 v1.3 重新通过：SO1001 / 300 的 `exe_92863924704b46098c715f913ec3b0de` 以旧原始字段对账；订单/在途/图谱读取和分页也复验通过。该验证只证明原始字段兼容及本次合成资格抵扣，不证明其他订单有真实替代资格。
- 三项（Q13 净缺口、工作中心日负荷、ATP 方案比较）已用明确标记的合成数据通过实际 A/B/C → D/E → 本地 MCP。仍缺真实业务替代资格与单位、真实工序逐日计划/实绩、真实 ATP 方案/成本/时点数据；不把合成验收当成真实业务验收。

**工作中心日负荷数据准备（随后已发布，见下段）**：新建独立合成验收表 `mcp_work_center_load_acceptance`，写入 WC_SMT_01 / OP2001（WO1002、SO1002）在 2026-04-03、2026-04-04 的计划 4.5/5.5 小时与实绩 4.2/5.0 小时，快照 2026-04-02 08:00 UTC、时区 Asia/Shanghai，全部标记 `SYNTHETIC_LOCAL_TEST_ONLY:work-center-2026-04`。写入前已逐项核对 `work_center_calendar` 的 16/0/4 小时；原日历、production_orders、operations 未改。`seed_synthetic_work_center.py` 可幂等预览，实际仅写专用表。新增未发布的 A/B/C 映射候选 `work_center_acceptance_mapping.py`（14 个字段，含资源工时与日历容量），2 项映射测试通过；尚无 B1/A1/A5/C2/服务接入，不能计作负荷已交付。新 ATP 仍缺方案/成本数据。

**工作中心日负荷已通过实际 A/B/C → D/E → 本地 MCP 合成验收（2026-12-24）**：B1 `abc-val-workcenter/work-center-acceptance@1.0.0` 资产 `f0c9bd327aa947ff9634bfc55e1d446b` 已审核生效；A5 `abc-val-work-center-acceptance` r1 发布；独立 C2 r1 在 `18737` 激活，4 条事实、15 个选择器与专用表逐项对账。ABC 宿主同时加载 6 份清单，应用发布 `release_81fabc8c1be955528b6a5059` 引用 `replenishment-gap@v1.4`（保留 v1.2 原始缺口字段与 v1.3 净缺口字段，新增 `load_columns/load_rows/load_summary/load_status/work_center_id/...`）。原 stdio 入口执行 `exe_39cd49688af348a7a95943248d9b159a`：WC_SMT_01 在 2026-04-03 可用 16、计划 4.5、实绩 4.2，计划/实际负荷比 0.281250/0.262500；2026-04-04 可用 16、计划 5.5、实绩 5.0，负荷比 0.343750/0.312500。`include_approved_overtime=false`，证据 `work_center_load` 附表及合成来源；原日历与业务记录未改。该验收使用合成工时，不代表真实工作中心占用。

**ATP 方案比较已通过实际 A/B/C → D/E → 本地 MCP 合成验收（2026-12-24）**：新增独立合成表 `mcp_atp_plan_acceptance`，四条明确标记的 SO1002 备选方案（每方案一条合成收货、统一 CNY，比较基准 2026-04-01，要求日 2026-04-02、数量 250）：`SYN-LOW-ONTIME` 04-02 全量、成本 1250；`SYN-MID-ONTIME` 04-01 全量、成本 1400；`SYN-LATE` 04-05 全量、成本 800；`SYN-PARTIAL` 04-02 仅 100、成本 300。B1 `abc-val-atp-acceptance/atp-plan-acceptance@1.0.0` 资产 `732740dddadd47f28f78c376ca1b3b59` 审核生效，A5 r1 发布，独立 C2 r1 在 `18738` 激活（4 条、11 个选择器）。ABC 同时加载 7 份清单，应用发布 `release_c234f8717ea195c0f97c43ce` 引用 `replenishment-gap@v1.5`，保留原始缺口、净缺口、负荷字段并新增 `atp_status/atp_columns/atp_rows/atp_ranked_plan_ids/atp_confidence_score/...`。
原 stdio 入口的同一执行 `exe_267619f26ff642e586b9fb13583a3031` 同时返回三项：净缺口芯片 0、测试套件 10；两日负荷比 0.281250/0.262500 与 0.343750/0.312500；ATP 全量按期排序仅 `SYN-LOW-ONTIME`（成本 1250）→ `SYN-MID-ONTIME`（成本 1400），`SYN-LATE`（800）与 `SYN-PARTIAL`（300）未入选，`confidence_score=null`。证据 `atp_plan_comparison` 与 `net_gap`、`work_center_load` 同轮返回；ATP 方案只对 SO1002 的合成验收数据有效，不代表真实供给、历史承诺或可信承诺置信度。原订单、历史承诺、日历、工单、工序和库存业务记录未改。

## 现状与复现

- 当前本地共享试用：原 MCP 配置已验证订单和在途、图查询、补货原始缺口与异步证据。范围及复跑见[本地 MCP 说明](../development/enterprise-business-mcp.md)。
- 运行 `python deployment/local/check_qualified_planning_sources.py`（需本地维护身份），分别检查替代资格、工序日工时。表存在或非空不等于事实已核验；缺失不能解释为零。
- Q13 `replenishment-gap@v1.2` 只返回原始缺口。不得用替代库存数量推断净缺口。参考 ATP 和历史承诺不能替代此次受控执行。
- 供应商名称和准时率、历史 ATP 承诺已有本地源库对账，有独立候选映射，尚未对试用主体发布。
- 本地已用实际生效 B1 模型提取词项并通过正式 B1/A1 接口登记两个未生效候选：供应商 `e6fef189117f4e9985d15d066d84b3db`（摘要 `99ee88069b37611df3113b660f3bbd3ee1fb0edf170e37df024f8a3e75c84fea`），历史承诺 `2b783c735856419d98b9efbc2190c2c2`（摘要 `d85c2be4ca42df972c79ef695a65399081219142c6b35626fe827aa88c94bcb9`）。实查两者均无 A6 事件、无 C2 槽位，未授予读取权限。`deployment/local/prepare_planning_fact_assets.py` 默认只预览；登记不会审核、生效或发布。
- 本地已登记对应只读 C1 资源，准备 A5 `abc-val-supplier-performance` 与 `abc-val-commitment-history` 草稿 r1（`deployment/local/prepare_planning_fact_mappings.py --register-draft`）；重复读回一致。历史承诺使用 invoker 视图，只对齐订单关联列的排序规则，不改业务源表。两份草稿均未正式发布，无新增 C2 槽位；本地代理在线，原订单和在途槽位保留。
- 已添加 `deployment/local/smoke_planning_fact_mcp.py`（本地只读，stdin 接受独立源库预期值），验证可发现、资产自己的精确配置、逐字段对账及越界拒绝。当前以原条目启动 MCP 的负向实测明确拒绝验收：两个候选均不在当前授权发布的可见资产中。不是连接参数错误，也不计为真实取数通过。
- D/E 新增 `ontoexec/app/substitution_source.py`，把预先受控读取的资格记录与选中的 BOM 行、版本、主料和单位精确匹配，保留效期、显式换算和源修订，再交计算模块。它不自行证明权限或来源真实性、未注册正式服务；Q13 仍不得记净缺口通过。
- D/E `substitution_execution.py` 已串起资格匹配、分配与结构化证据投影，输出精确分数而非默默舍入。缺少可信回执、范围不完整或资格不匹配时，不把原始缺口冒充净缺口。它仍未接入正式 E 服务；本地资格与工序分配均为空。已复跑替代来源、分配、投影以及 v1.2 回归（69 项），不能记为真实 Q13 抵扣通过。
- D/E `substitution_read.py` 已接上严格回执读法：对内部独立确认的主体全集读取每个资格字段，逐字段核对相同的主体与唯一回执，拒绝分页截断、遗漏、额外记录和身份错配。未证明范围时不读取、返回未知；只有空范围确经证实且每列都有回执时才认作完整空集。读层仍未上线服务，需正式 C2 映射及服务端范围证明。含替代料和 v1.2 回归共 76 项通过。
- A/B/C `substitution_qualification_mapping.py` 新增未发布的 B1/A5 候选，独立声明替代资格的有效期、比例、单位和来源版本，不复用 BOM 行自己的生效期。候选输出与 D/E 读层一致的资产身份及字段名。5 项映射回归通过，实际资格表仍为 0 行；未导入或生效该模型、未运行 C2 或增加权限。
- `deployment/local/probe_substitution_mapping.py` 已在本地真实 MySQL 核验字段类型并执行编译生成的 15 个投影；均可执行、资格表仍 0 行。此探测仅验证 SQL 和空表路径，不能证明某条资格有效、范围完整或受控 C2 已接通。
- 用户已明确批准本地试用范围。两项资产均已用精确包摘要通过 B1 审核 r1 与 A6 生效 r1，A5 r1 正式发布，C2 r1 编译和独立 Ontop 工件已生成（`PREPARED`），尚未激活或更新本地 MCP 发布引用。旧本地 MCP 在线。
- 用户提供的 [Onto-SupplyChain 固定版本 `9599214`](https://github.com/sharptoolbox/Onto-SupplyChain/tree/9599214ca97152a2c7d1cfa2b7fabb114298aad8) 为参考来源。其演示 SQLite 中，`ALT_A100_1`、`INV007` 与本地历史记录相符，但仍缺替代资格的工厂、日期和单位。其 12 条工序也没有逐日计划/实际占用记录；两条 ATP 为历史承诺，不是新的正式计算。不能把相同来源当成独立证明，未从该仓复制记录进入业务库。
- 两项本地 C2 r1 已激活。隔离回环 Ontop 使用限定列的只读身份；供应商 5 行/4 个选择器，历史承诺 2 行/7 个选择器，真实源逐项一致。激活后 C2 计数复验通过。`start_planning_fact_ontop.py` 与 `activate_planning_fact_runtime.py` 是操作入口，私有运行文件不提交。旧在途/补货槽位未改，仍需将两份清单挂到本地宿主并更新试用应用，才能验收 MCP 调用。

## 完成条件

**本地只读发布实测通过**：ABC 固定回环端口同时加载原订单、原在途与两份新增清单。试用应用发布 `release_efdd3cd6d78cccf045d7ef98` 仅新增两项 `asset.context.read`，不授予执行或管理权限。原 stdio 启动方式下，供应商 5 条/3 字段及历史承诺 2 条/6 字段（含关联）均与 MySQL 对账，另验计数和越界拒绝。不是 WorkBuddy GUI 复验，不是新 ATP 执行。

**隔离合成验收通过**：从仓库根执行 `python ontoexec/scripts/smoke_synthetic_planning_mcp.py`。使用真实 stdio 客户端及 Broker，通过临时回环测试 HTTP 上游运行 Q13、ATP 计划比较、日负荷；验证发现、提交、同键去重、轮询、结果及测试证据摘要，越界业务服务和证据被拒。数据和证据统一标记 `SYNTHETIC_LOCAL_TEST_ONLY`。临时端口、凭据和内存证据不进入正式试用；不写业务库，不修改客户端。不等于部署中的 D/E、A4/C2 和真实业务输入通过，下列真实验收项保持原状态。

上述测试上游已从脚本内桩抽成独立的 `ontoexec/app/synthetic_planning_gateway.py`：以三个明确命名的测试服务提供 E 口径的发现、执行、证据读取，要求由运营方显式注入的临时凭据及用途头，校验服务版本/渠道/空入参，同键同载荷去重、同键不同载荷拒绝。证据摘要绑定当次返回；HTTP 认证、错误路径、幂等和绑定测试通过。仍是隔离测试基础设施，不部署到默认实例，不能当作生产身份、真实 A4/C2 或业务计算通过的证据。

- [ ] A/B/C 接通同一 BOM 行及版本的替代资格，核对工厂、有效期、单位、库存快照与范围完整性。
- [ ] A/B/C 接通工序级日排程和实际占用，与产能日历、工艺和成本事实对齐；不把历史数据或理论容量作为实际占用。
- [ ] D/E 用获授权、有回执的事实计算 Q13 原始缺口、抵扣量和净缺口，返回同轮证据；不改变既有原始缺口语义。
- [ ] D/E 新 ATP 及负荷由正式服务计算，缺资料时明确失败或部分结果；不得从参考结果补盲。
- [x] 按获准用户和字段发布供应商及历史 ATP；本地 MCP 逐行对账并验证越界拒绝。
- [ ] 以原本地 MCP 配置验证上述新增功能及原有订单、在途、图谱、补货回归。远端 HTTPS 不在范围内。

关联 [#470](https://github.com/Jacksonhuf/enterprise_ai/issues/470)。不以代码提交、夹具测试或数据库建表代替端到端验收，不在验收前关闭。
