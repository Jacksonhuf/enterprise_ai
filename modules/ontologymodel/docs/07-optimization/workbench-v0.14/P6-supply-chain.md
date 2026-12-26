# P6 · 供应链六条规则业务核查

2026-12-25 · [实施建议](P6.md) · [统一问题清单](supply-chain-issues.md#业务规则专项) · [D 计划](../../../../../ontoexec/docs/workbench-v0.14/P6.md)

[P6-3 复核及验收](P6-3.md)更新了 Q3、BOM 选版及 CR-03 数量折算的结论。以下为阶段开始时的记录。

## 依据与范围

核对[六条种子](../../../scripts/initialization/supply_chain/knowledge/seeds.json)、[原型三个可编辑样例](../target-design/asset_workbench_v0_14.html#L124)、[子规则转换](../../../scripts/initialization/supply_chain/local_02_metrics.py#L60)、[正式版本转换](../../../scripts/initialization/supply_chain/local_02_supply.py#L29)、[固定场景预期](../../../scripts/initialization/supply_chain/package/scenarios/independent-oracle.json)和[历史验收范围](../../../scripts/initialization/supply_chain/CURRENT_STATE.md#L10)。

本机 MySQL 只读事务核对 cognitive_platform_metadata 的 b2_object、b2_version、a1_asset、a6_asset_lifecycle_event。按 RULE 对象、当前专业修订和 A1 的 technical_type=B2_RULE 关联，比较 A6 专业版本及完整摘要。下表五个当前版本均为 V2、HARD、STRONG_KLEENE，A6 生效事件修订及审核修订均为 1。cr03@1 另有专业记录，未查到对应生效事件。六条种子均标 PENDING，不能用该字段判断线上状态。a4_search_projection 当前 0 行，未据此判断其他发现路径。

另核对源样例库 ontology_demo_database 的订单、工单、BOM、库存、替代、资格、认证和合同，以及 cognitive_platform_data 的库存、在途、工单和承诺。以下为独立业务对账，未执行发布、映射切换、D 判断或 F/G 联调。未启动 Ontop 或 Neo4j。正式执行仍需经授权的服务和完整证据。

## 逐条结论

| 规则与实库修订（摘要前 12 位） | 样本独立判断 | 缺口和必须保留的反例 |
|---|---|---|
| 库存满足 stock-sufficient@1 · b95b9054fa75 | SC-02，P-N 的 M002，6 月 1 日观察、6 月 10 日需求。现货 120 − 他单预留 30 + 在途 70 = 160 EA。WO-01 数量 60 × BL-02 用量 3 = 180 EA，故**不满足**，差 20 EA | 专业定义引用预计可用 @2，输入只有 item、plant、at、demand。核准观察点和需求日的不同来源。complete-authorized-evidence 不能将越权或缺证变为不适用。需求为 160 时应满足，需求缺失不得按零处理 |
| BOM 版本有效 bom-validity@1 · a7eb90a114ad | SC-04，P-N、P001 需生产，按起日包含、止日不含，2026-05-31 命中 BH-OLD，06-01 和 06-10 仅 BH-01。WO-01 引用 BH-01 | 现有定义依赖外部 released-count-half-open。原型 header…12 是模拟字段。需按版本头唯一键计数，排除南厂 BH-S1。完整集合 0 或多版不满足，未证全量不能认定唯一。选版和冻结快照核对另做，见 SCU-03 |
| 认证有效性 cert-validity@1 · 921c472c31ba | SC-03，M005、P-N，QUAL-01 与 CERT-01 均批准，证书用途 SUBSTITUTION，2026-06-10 在两者有效期内 | 证书须对应同一资格、物料、工厂和用途。错用其他供应资格、失效或缺证分验，不能仅凭图上存在关系认定通过 |
| 合同适用与许可 contract-allows@1 · ae36ac9b4907 | SO-001 对应 C01、P001、P-N。CT-01 的 CV-01 当日有效且明确允许替代。C02 的 CV-02 明确禁止，不能串用 | 正式转换将多项适用检查置于判断中。需明确合同身份与版本键、唯一适用性、已证不适用、禁止及无证的差异。不能用其他客户合同作本单反证 |
| CR-03 替代料许可 cr03@2 · a0a35bb71440 | SC-03，BL-02 的 ALT-01 获批，ALT-02 被拒。M005 现货净量 48 EA，若按样本净量折算，48 × 0.5 = 24 EA ≥ 20 EA，另两项见上。固定样本四项预期满足 | 专业定义引用 alt-equivalent@2 和上述两个 @1 子规则。需证明行、候选、时点、合同及资格同属本次判断。正式折算和受控证据尚未闭合，不能发放替代许可，更不能自动扣减或冲销库存 |
| 实际交付异常 delivery-exception · 仅种子 | SC-01，按固定有效承诺 ATP-001-B、002、003、004 对账，差 −1、0、−2、+3 天，只有 SO-004 满足“发生异常”。ATP-005 未交付 | 同日不异常，缺日期未知。先锁定有效承诺再筛期间，不能将过期版或 ATP-001-A 混入。异常成立的业务含义不能渲染为订单合格。没有正式版本，不纳入已生效数 |

## 为什么不能用预期值代替正式依赖

- 从两条正式规则的判断节点提取引用，按类别、对象和专业修订比对 b2_version，四项完整摘要均一致。库存满足指向预计可用 @2（ac9513bbe1d8），CR-03 指向替代等效量 @2（b462da4ee609）、认证有效性 @1、合同适用与许可 @1。该检查只证明引用内容一致。
- P5-3 的 [160 EA](P5-3-mysql.md) 来自已停用的独立验证资产。不得把该回执换成种子 projected-availability@2 的执行证明。P6 验收应给独立规则绑定实际获准的新指标版本，另查原依赖的就绪情况。
- M005 的 IN-08 至 IN-15 均在 6 月 15 日到货。6 月 10 日前无合格在途行。样本净量可独立核算，现有 [D 三项公式](../../../../../ontoexec/app/metric_facts.py#L89)在任一集合为空时返回未知。净量折算应使用独立核准的输入口径，不能借用预计可用并暗补零。
- [CR-03 样本政策](../../../scripts/initialization/supply_chain/validation/test_initialization.py#L195)中四项有一项假且另一项缺证时，默认强三值 AND 得不满足，显式要求完整时得未知。两者都禁止许可。不适用如何参加组合仍按 Q3 后议。
