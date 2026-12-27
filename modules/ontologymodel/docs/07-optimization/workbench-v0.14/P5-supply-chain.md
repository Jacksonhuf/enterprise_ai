# P5 · 供应链初始化指标业务核查

[实施方案](P5.md) · [统一问题清单](supply-chain-issues.md#业务指标专项) · [P4 核查](P4-supply-chain.md)

**2026-12-25，只读。** 对照[知识种子 1.0.0](../../../scripts/initialization/supply_chain/package/knowledge/seeds.json#L157)、[固定场景](../../../scripts/initialization/supply_chain/package/scenarios/scenarios.json)、[事实样本](../../../scripts/initialization/supply_chain/business_data/seed.py#L62)、[正式转换](../../../scripts/initialization/supply_chain/local_02_supply.py#L29)与[历史验收](../../../scripts/initialization/supply_chain/CURRENT_STATE.md#L13)。本机 MySQL 只读事务核对 cognitive_platform_metadata、cognitive_platform_data 与源系统样例 ontology_demo_database 的相关记录。以下数值为独立核算，未调用生产取数接口，未重跑初始化、Ontop、Neo4j、D 或 F/G。

## 结论和证据层次

- **11 项种子，5 项有生效专业版本，6 项仅有种子。** 种子中的 PENDING 与样本包版本不能覆盖实库状态。按 METRIC 和指标标识关联 b2_object、b2_version、a1_asset、a6_asset_lifecycle_event，核对专业修订和完整摘要。7 个专业版本中 5 个当前版本与 A6 EFFECTIVE 相符，生效事件及审核修订均为 1。另两个是 projected-availability 和 alt-equivalent 的 @1，没查到对应 A6 生效事件，不能按修订序号断言曾生效或已失效。
- **来源与执行需单独验收。** t04-otd-result 和 t04-stock-facts 均有 A5 正式修订 1、代次 1 和 C2 活动配置记录 1。既有专用验证见 [T04-05M](../06-execution-records/T04-05M_ABC综合知识依赖与真实业务事实供给闭环执行报告.md#L84)和[P4-2](P4-2-mysql.md)。未据此认定当前在线、任意切片获批、用户有权或 D 可执行。
- **正式内容与可发现性分查。** 本机 a4_search_projection 行数为 0，仅说明此次未从该表取得检索证据。四项数量计算定义在 A4 v1 完整正文通道会遇到[兼容限制](../../../backend/tests/contract/test_t04_integrated_supply.py#L45)。B2 专业读取、A4 检索、完整正文及 D 能力应独立验证。

## 逐项业务核对

@ 后为 B2 专业修订，摘要只列前 12 位便于定位。“仅种子”表示未在本机核得该指标的专业版本，不推定存在工作稿。带条件的推算不作为正式服务结论。

| 场景与指标 | 实库版本 | 业务核算 | P5 判断 |
|---|---|---|---|
| SC-01 履约及时率 otd | @1 d86144c8caa4 | 3 ÷ 4 × 100 = **75%** | CustomerOrder。首个 RESULT 样例。原结果与订单明细一致，跨组另验 |
| SC-01 交付偏差 delivery-deviation | 仅种子 | SO-001 至 004 分别为 −1、0、−2、+3 天 | ATPCommitment。逐单带符号日期差，未交付为未知，不能自动汇总为平均延误 |
| SC-02 观察点现货 on-hand | 仅种子 | 50 + 70 = **120 EA** | Inventory。按同一观察点跨库位汇总，排除旧快照 |
| SC-02 观察点他单预留 reserved | 仅种子 | 10 + 20 = **30 EA** | Inventory。只认他单占用，核对范围再扣减 |
| SC-02 需求日前有效在途 effective-inbound | 仅种子 | 15 + 25 + 30 = **70 EA** | InTransitItem。含需求日当天，需证明 quantity 确为未到货余额 |
| SC-02 当前可用 current-availability | 仅种子 | 120 − 30 = **90 EA** | Inventory。与预计可用的时间含义不同 |
| SC-02 预计可用 projected-availability | @2 ac9513bbe1d8 | 90 + 70 = **160 EA** | Inventory。SUM_DIFFERENCE_PLUS_SUM，首个 FACTS 样例 |
| SC-03 替代等效可用量 alt-equivalent | @2 b462da4ee609 | (48 − 0) × 0.5 = **24 EA** 原料等效量 | AlternativeItem。CONVERT_NET。仅数量可覆盖 20，不能直接判定允许替代 |
| SC-04 BOM 叶子需求量 bom-demand | @1 29c8861e58b3 | M002、M003、M004 分别 **180、120、120 EA** | BOMHeader。SUM_PATH_PRODUCTS。需受控展开或有贡献证据的结果 |
| SC-04 需求缺口 shortfall | @1 4a480f678603 | 对应替代前缺口 **20、0、0 EA**，后两项以覆盖完整为前提 | Item。POSITIVE_DIFFERENCE。明确需求和可用量的版本、时点和分摊规则 |
| SC-07 工作中心净工时 net-hours | 仅种子 | 8 + 0 − 1 = **7 小时** | WorkCenter。仅为日容量，不能推导完整排产承诺 |

## 可复核的取样与反例

### SC-01　原粒度比率

[原型](../target-design/asset_workbench_v0_14.html#L108)选承诺交期月。先按订单分组，承诺版本、承诺 ID 依次降序取首行，再筛 P-N、STRATEGIC、承诺日 [2026-06-01, 2026-07-01) 和实际交付非空。ATP-001-B、ATP-002、ATP-003、ATP-004 入分母，前三项实际交付不晚于承诺。SO-001 排除同版 ATP-001-A 及旧版，SO-005 未交付，SO-006 最新承诺在期外，SO-007 碰右边界。该选行规则只适用于本指标已确定的口径。

唯一物化行 OTD-JUNE-N、批次 t04-otd-20260702-v1，75.0000 PERCENT。otd-be11-v1-candidate 与 otd@1、PERCENT 与 % 须沿用获批对应关系。范围文本不能替代授权贡献证明。无分母时无值。多度量、跨组、重算和下钻不得从该行外推。

### SC-02　独立事实集合

[原型](../target-design/asset_workbench_v0_14.html#L109)把状态与到货日条件只挂在在途项。核对 P-N、M002、EA、2026-06-01T00:00:00Z 观察点和 06-10 需求日。INV-01、02 入选，排除异厂和旧快照 999。IN-01 至 03 在截止日内且为 SHIPPED 或 CONFIRMED。IN-04 晚到、05 取消、06 异厂、07 旧快照。库存自带在途合计也是 70，不能与在途明细重复相加。

两行库存与三行在途若只按物料、工厂直连，错误结果为 (120 − 30) × 3 + 70 × 2 = 410。正确做法是先按各集合业务键独立汇总，再对齐。当前种子中采购量减已收量等于在途量，仍需另验分批到货、退回和同一采购行多笔在途。

### SC-03 和 SC-04　数量与决策分开

- 对照 [P4-3 图核查](P4-3-graph.md)与初始化行，BL-02 只取获批 ALT-01，排除 REJECTED 的 ALT-02。北厂 M005 净量 48，按每替代单位覆盖原料 0.5 计算。尚需核实资格、合同、适用范围与共享库存分配，不能把 24 自动冲抵缺口。
- 以 SC-04 指定的 P001、P-N、2026-06-10、60 EA 为准。WO-01 数量与样例相符，不能据此把客户订单、生产工单及需求日期互换。按日选 BH-01 V2、BH-02 V1，排除 BH-OLD 和异厂版本。损耗均为零。BL-02 用量 3 得 M002 180。BL-01 经 M001 到 BL-04 得 M003 120。BL-03 与 BL-01 → BL-05 对 M004 各贡献 60，须保留两条路径。
- [原型](../target-design/asset_workbench_v0_14.html#L123)按 Item 读取 bom_leaf_result.leaf_qty，正式定义关联 BOMHeader。现有结果登记缺该批次和行级证明。建议先区分展开根与输出叶子，明确工单、厂、时间、冻结版本、批次与行贡献，避免按同名直接改绑。
- 用同观察点的 M002 160、M003 140 − 10、M004 120 − 0 对应需求。后两者按无新增在途且供给完整推算。四项数量定义顶层 references 各见一项 B1 类引用，未见精确 B2 指标引用。不能把操作数名称当成已连接的跨指标依赖，也不能默认多订单各自占用全量库存。

### SC-07　净工时

WC-N1 2026-06-10 的 CAL-WC-N1-10 日历基础 8、审核加班 0、维护 1。MT-01 为计划维护 10:00–11:00 UTC，日历已计入一次，不能再减。班次 SHIFT-WC-N1 08:00–16:00 仅作参照。跨日、时区、重叠维护及工单占用需要另外验证。已有班次名称映射不提供净工时执行能力。

业务问题归入 [SCU-01–04、07–11、21–23、28–31](supply-chain-issues.md)。保持现有测试场景、初始化定义和预期不变。

**P5-2 补充**　[独立正式指标验证](P5-2-mysql.md)复用了 SC-01 只读业务行，两次均通过独立审核和 C2 受控读取取得 75.00%。测试版本与初始化 otd 保持独立。已补充 SCU-23 的证据，未增加重复问题，原五项指标、六项种子和测试预期不变。

**P5-1 至 P5-3**　[SCU-31](supply-chain-issues.md#业务指标专项)保留原型模拟字段待绑定提示。原 A5 已将状态列映射到通用 fact_status，未据此自动推定在途业务范围。[本轮](P5-3-mysql.md)单独核准来源过滤和观察点，预计可用正式执行结果与独立预期 160 EA 一致。原预计可用 @2 和初始化数据未调整。
