# 供应链 P2 本机发布与工作台验收记录

2026-12-26 · [业务测试用例与期望结果 HTML](supply-chain-P2-business-cases.html) · [本机资产索引 JSON](supply-chain-P2-catalog.json) · [变更前盘点与原位升级](supply-chain-P2-1-inventory.md) · [实施计划和业务口径](supply-chain-P2.md) · [逐题复核](supply-chain-P2-1-scenarios.md)

## 演示入口

使用 [package_v2](../../../scripts/initialization/supply_chain/package_v2/manifest.json) 2.0.0、[B1 TTL](../../../scripts/initialization/supply_chain/package_v2/ontology/B1_supply_chain_ontology_v1.3.0.ttl) 1.3.0 和批次 `t04-sc-p2-mixed-v2`。模型包摘要 `0de51b2b82e1882ee44ef6cf4954d559ce7facea4f7f96803529f3006c99624d`。B1 模型 ID `ce642777c51940fba9c8327f066ab6e2`，A6 修订 2，EFFECTIVE。A2 显示名为“供应链业务语义本体”。A1 原始快照的“候选”字样不能替代当前显示名或 A6 状态。

前端接入后，以有权的真实用户和应用从工作台查询。A4 治理目录选择 **业务域 supply-chain，标签 supply-chain-p2**。按每页 10 项沿 next_after 翻页，预期 10、10、10、2。核对 32 个唯一 ID，其中模型 1，B2 术语 11、指标 7、规则 8，B3 知识 5。所有本版资产 A2 修订 2，已填写名称、业务摘要、业务域及标签。专业定义和生命周期独立版本化。

1. 先搜“库存”，开术语和“库存即时可用量”。前者可见对象来源及别名，后者可见库存表映射、工厂、物料、库位和计量口径。再查看“库存占用未超现货”的输入和比较条件。
2. 在 C1 来源、资源目录核对下表。打开 A5 的“库存、采购及共同观察事实”，查 inventory、purchase_orders 及关联。查看图映射时核实起点、关系及终点的方向。
3. 在 B3 打开“物料缺口与供给证据核查方法”。应看到“确定测算范围”和“核实缺口及准入”两个步骤，后者引用前一步的结果。

**验证范围**　真实本机专业服务、工作台提供方和 A4 已回读。A4 消费目录按各自有权范围分组复验，治理目录以完整本版范围分页复验。本机 ID 文件用于比对，不授予权限。前端应用须将 G1 双身份、授权目录范围、审核核验器、受保护的 C1 连接及 C2 运行绑定接到正式提供方。空目录或缺权限时排查接线，不能从 JSON 伪造在线结果。尚未开展 F 应用、真实前端、LLM 与全场景端到端验收。

**交接前离线复核**　[原型](../target-design/asset_workbench_v0_14.html)在 Chrome 离线验证了术语按对象、属性或指标选名、空定义保存、别名查重、发布确认与版本切换，并检查了各页发布入口和只读限制。业务用例 HTML 共 68 组，已检查筛选、搜索和展开收起。原型只模拟发布，真实生效须核对授权、审核与服务端回执。[离线回归命令](supply-chain-P2-1-inventory.md)中的 pytest 命令追加 `backend/tests/contract/test_p3_term_workbench.py backend/tests/contract/test_p32_terms.py` 后共 401 项通过，1 条现有 TestClient 弃用提示。初始化包重建结果为 `OFFLINE_MATCH`。

## 真实数据及来源

基于用户授权直接升级原演示数据，未另建隔离库。两张补充业务表为工单逐路径冻结 wo_bom_freeze 及采购观察 purchase_eta_history。加入同名事实表，由业务键关联图中主数据，历史观察不生成额外在途。两库共用样例中的 PO9001、PO9002 补充模拟供方和已收量，不推导额外资质或履约事实。

| 本版 C1 来源 ID | 类型与用途 | 资源 |
|---|---|---:|
| t04-p2-erp | MySQL · ontology_demo_database，持有表的原始来源 | 16 |
| t04-erp-graph-inputs | MySQL · ontology_demo_database，关系图投影输入 | 17 |
| t04-p2-facts | MySQL · cognitive_platform_data，事实与结果 | 16 |
| t04-manufacturing-neo4j | Neo4j · T04SupplyChain，关系分析 | 1 |

- 本机 MySQL 源 33 表 582 行、事实 16 表 383 行，逐行 MATCH。管理库未执行 DDL。图 199 节点 311 关系，按属性、类型、方向、批次检查 MATCH。尚未验证整套线上图查询场景。
- C1 工作台在本版范围内列出 4 个启用来源和 50 资源。管理库全量为 14 个来源、54 个资源。A5 本版正式映射 31，三个关系映射、28 个图映射，均为修订 1、发布代 1。管理库另有旧映射 5 项。原有治理、审批和依赖记录留存，不以全库数量验收本版。
- 本机 A1 共 73 个身份。按最新 A6 事件，47 项 EFFECTIVE，含本版 32 项和此前的 15 项。历史生效状态不能证明旧依赖仍匹配。使用本版标签选取，禁止按同名旧定义补位。旧登记和旧审核未物理清除。
- 历史 package 1.0.0 仍是生成器、原图差量及回归校验的输入，不能直接删除。新包不分发历史业务正文、旧审核、实例凭据或历史生效事件。清单是可重建输入，PENDING、NOT_RUN 等模板字段不表示当前服务器状态。正式 ID、修订、结构摘要和审批由目标环境签发。
- 本机授权账户和回执绑定当前 Windows 身份与本机实例。临时 B1 评审写权和 A2 两列更新权限已恢复。原位变更前的三库 DPAPI 备份和图投影保存在本机本次工作目录外的 `p2-restore`，未纳入 Git。只核过备份可解密和数据一致性，未做恢复演练。恢复须先停用依赖，按当时备份与治理状态协调恢复，禁止在现库重放空库脚本。

## C2 和正式定义

三组 Ontop 5.5.0 由本机隐藏监督进程保留运行，仅绑定回环地址和私有路径，使用事实库只读身份。以下均为 C2 第 1 版、ACTIVE。探针同时核对业务键、值和 SQL 范围。验证证据与会话仅在本机保护目录保存。

| A5 映射 | C2 摘要前缀 | 真实探针 | 本版来源范围 |
|---|---|---|---|
| t04-p2-stock-and-purchasing | e9cffffb5038 | INV-01 现货 50 | 库存 45 条，采购 16 条，排除各一条 05-31 旧观察 |
| t04-p2-fulfilment | 4e3620b4d916 | OTD-JUNE-N 为 75% | 订单 44 条，履约结果 1 条 |
| t04-p2-production-and-capacity | 0f62becbc0b5 | WO-01 计划 60 | 工单 13 条 |

本机服务按每个实例启动后最多 30 天保留，约至 2027-01-25。撤销、退出、重启或过期会中断，未注册系统自启。过期后需重新验证会话和部署绑定，不能把历史 ACTIVE 当作可用证明。指标审核窗口截至 2027-12-26 00:00 UTC 且受实际授权有效期限制。不得沿用失效或不同实例的回执。

- [术语与知识](../../../scripts/initialization/supply_chain/package_v2/knowledge/workbench.json)含 11 项对象命名术语，及经验、分析方法、判断、决策、行动各一。B3 方法保存前核对上一步结果签名。
- [指标](../../../scripts/initialization/supply_chain/package_v2/knowledge/metrics.json)采用正式 V3 定义。库存现货、预留、即时可用、采购未收、客户订单需求和工单计划采用 FACTS。战略客户准时交付率采用 RESULT，仅对六月 P-N 战略客户月度结果有效，不汇总百分比。三项库存量按厂别和物料查看，四月 PLANT1 与六月 P-N/P-S 各取各自的基准快照，禁止跨时点做单厂可供量承诺。真实窗口取数、审核、绑定与工作台 executable 回读已验证。D 端实际应用请求和执行回执尚待联调。
- [规则](../../../scripts/initialization/supply_chain/package_v2/knowledge/rules.json)涵盖到货、批量、数量覆盖、交期后移、模拟交期、收货、库存超占和安全库存。八项均按输入参数比较，须先取得同一业务范围内的证据。缺值不作肯定判断。
- [原八组预期](../../../scripts/initialization/supply_chain/package_v2/scenarios/june-oracle.json)保留业务意图。SC-05 为扩展目标，SC-06 为独立领域测试。历史六步与当前两步不可混用。有效在途与预计可用的跨表贡献、替代综合准入、递归物料需求和净工时等仍需正式执行验收。排程、分配、预测、评分等需后续 E 或受控算法。B2.4/5 未纳入本次重编。

## 复核方式

在 modules/ontologymodel 根目录运行，使用已登记的本机解释器和保护目录，模块搜索路径含当前 backend/src、模块根及仓库 ontoexec。指标、规则依赖现有 D 环境。容器和私有监听检查需要相应本机权限。以下是顺序执行的核验入口，不启动服务或重跑发布。

```powershell
python -B -m scripts.initialization.supply_chain.v2 check
python -B -m scripts.initialization.supply_chain.local_v2 verify
python -B -m scripts.initialization.supply_chain.local_v2_mappings verify
python -B -m scripts.initialization.supply_chain.local_v2_assets verify
python -B -m scripts.initialization.supply_chain.local_v2_assets verify-rules
python -B -m scripts.initialization.supply_chain.local_v2_metrics verify all
python -B -m scripts.initialization.supply_chain.local_v2_catalog verify
```

真实安装顺序为业务库及事实库、图、B1 生效、C1/A5、私有 C2 候选验证与激活、工作台审核发布和 A2 目录完善。专用本机工具不自动随应用运行。[离线回归命令及结果](supply-chain-P2-1-inventory.md)单列。A4 大规模查询性能继续后置。
