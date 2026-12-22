# ISSUE-021 · 补齐本地 MCP 规划事实、计算与同轮证据

| 项 | 内容 |
|---|---|
| 责任模块 | A/B/C（受控事实与映射）、D/E（计算、发布和证据） |
| 类型 | 能力缺口 |
| 状态 | 开放；部分实现已具备本地验收记录，整体未完成 |

## 现状与复现

- 当前本地共享试用：原 MCP 配置已验证订单和在途、图查询、补货原始缺口与异步证据。范围及复跑见[本地 MCP 说明](../development/enterprise-business-mcp.md)。
- 运行 `python deployment/local/check_qualified_planning_sources.py`（需本地维护身份），分别检查替代资格、工序日工时。表存在或非空不等于事实已核验；缺失不能解释为零。
- Q13 `replenishment-gap@v1.2` 只返回原始缺口。不得用替代库存数量推断净缺口。参考 ATP 和历史承诺不能替代此次受控执行。
- 供应商名称和准时率、历史 ATP 承诺已有本地源库对账，有独立候选映射，尚未对试用主体发布。
- 本地已用实际生效 B1 模型提取词项并通过正式 B1/A1 接口登记两个未生效候选：供应商 `e6fef189117f4e9985d15d066d84b3db`（摘要 `99ee88069b37611df3113b660f3bbd3ee1fb0edf170e37df024f8a3e75c84fea`），历史承诺 `2b783c735856419d98b9efbc2190c2c2`（摘要 `d85c2be4ca42df972c79ef695a65399081219142c6b35626fe827aa88c94bcb9`）。实查两者均无 A6 事件、无 C2 槽位，未授予读取权限。`deployment/local/prepare_planning_fact_assets.py` 默认只预览；登记不会审核、生效或发布。
- 本地已登记对应只读 C1 资源，准备 A5 `abc-val-supplier-performance` 与 `abc-val-commitment-history` 草稿 r1（`deployment/local/prepare_planning_fact_mappings.py --register-draft`）；重复读回一致。历史承诺使用 invoker 视图，只对齐订单关联列的排序规则，不改业务源表。两份草稿均未正式发布，无新增 C2 槽位；本地代理在线，原订单和在途槽位保留。
- 已添加 `deployment/local/smoke_planning_fact_mcp.py`（本地只读，stdin 接受独立源库预期值），验证可发现、资产自己的精确配置、逐字段对账及越界拒绝。当前以原条目启动 MCP 的负向实测明确拒绝验收：两个候选均不在当前授权发布的可见资产中。不是连接参数错误，也不计为真实取数通过。
- D/E 新增 `ontoexec/app/substitution_source.py`，把预先受控读取的资格记录与选中的 BOM 行、版本、主料和单位精确匹配，保留效期、显式换算和源修订，再交计算模块。它不自行证明权限或来源真实性、未注册正式服务；Q13 仍不得记净缺口通过。
- 用户已明确批准本地试用范围。两项资产均已用精确包摘要通过 B1 审核 r1 与 A6 生效 r1，A5 r1 正式发布，C2 r1 编译和独立 Ontop 工件已生成（`PREPARED`），尚未激活或更新本地 MCP 发布引用。旧本地 MCP 在线。
- 用户提供的 [Onto-SupplyChain 固定版本 `9599214`](https://github.com/sharptoolbox/Onto-SupplyChain/tree/9599214ca97152a2c7d1cfa2b7fabb114298aad8) 为参考来源。其演示 SQLite 中，`ALT_A100_1`、`INV007` 与本地历史记录相符，但仍缺替代资格的工厂、日期和单位。其 12 条工序也没有逐日计划/实际占用记录；两条 ATP 为历史承诺，不是新的正式计算。不能把相同来源当成独立证明，未从该仓复制记录进入业务库。
- 两项本地 C2 r1 已激活。隔离回环 Ontop 使用限定列的只读身份；供应商 5 行/4 个选择器，历史承诺 2 行/7 个选择器，真实源逐项一致。激活后 C2 计数复验通过。`start_planning_fact_ontop.py` 与 `activate_planning_fact_runtime.py` 是操作入口，私有运行文件不提交。旧在途/补货槽位未改，仍需将两份清单挂到本地宿主并更新试用应用，才能验收 MCP 调用。

## 完成条件

**本地只读发布实测通过**：ABC 固定回环端口同时加载原订单、原在途与两份新增清单。试用应用发布 `release_efdd3cd6d78cccf045d7ef98` 仅新增两项 `asset.context.read`，不授予执行或管理权限。原 stdio 启动方式下，供应商 5 条/3 字段及历史承诺 2 条/6 字段（含关联）均与 MySQL 对账，另验计数和越界拒绝。不是 WorkBuddy GUI 复验，不是新 ATP 执行。

- [ ] A/B/C 接通同一 BOM 行及版本的替代资格，核对工厂、有效期、单位、库存快照与范围完整性。
- [ ] A/B/C 接通工序级日排程和实际占用，与产能日历、工艺和成本事实对齐；不把历史数据或理论容量作为实际占用。
- [ ] D/E 用获授权、有回执的事实计算 Q13 原始缺口、抵扣量和净缺口，返回同轮证据；不改变既有原始缺口语义。
- [ ] D/E 新 ATP 及负荷由正式服务计算，缺资料时明确失败或部分结果；不得从参考结果补盲。
- [x] 按获准用户和字段发布供应商及历史 ATP；本地 MCP 逐行对账并验证越界拒绝。
- [ ] 以原本地 MCP 配置验证上述新增功能及原有订单、在途、图谱、补货回归。远端 HTTPS 不在范围内。

关联 [#470](https://github.com/Jacksonhuf/enterprise_ai/issues/470)。不以代码提交、夹具测试或数据库建表代替端到端验收，不在验收前关闭。
