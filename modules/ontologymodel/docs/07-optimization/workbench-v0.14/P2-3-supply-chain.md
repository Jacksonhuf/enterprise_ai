# P2-3 供应链业务核查

[实施记录](P2.md) · [初始化原则](initialization.md) · [可复现核查](../../../backend/tests/contract/test_p2_b1_references.py)

## 核查口径

使用[初始化清单](../../../scripts/initialization/supply_chain/package/manifest.json)中的 `supply-chain / supply-chain / 1.2.0` 和[原始 TTL](../../../scripts/initialization/supply_chain/package/ontology/B1_supply_chain_ontology_v1.2.0.ttl)。以原成员名、原字节导入隔离存储，包摘要与[校验记录](../../../scripts/initialization/supply_chain/package/ontology/validation.json)一致，为 `00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b`。测试中的审核和 A6 生效仅用于验证接口。

[种子 1.0.0](../../../scripts/initialization/supply_chain/package/knowledge/seeds.json) 共 41 项。其中 33 项声明语义类，涉及 13 个不同类，全部可定位。另 8 项未声明该字段。[历史状态](../../../scripts/initialization/supply_chain/CURRENT_STATE.md#L39)记录 15 项已生效、8 项延期、18 项草案，B1 另计。历史 `projected-availability`、`alt-equivalent`、`cr03` 使用修订 2。[映射清单](../../../scripts/initialization/supply_chain/package/mappings/catalog.json)的 6 组配置均为 CANDIDATE / PENDING / NOT_RUN。本次没有查询当前库内审核、A6、A5 或 C2 运行代次。

## 固定样本复验

对照[场景输入](../../../scripts/initialization/supply_chain/package/scenarios/scenarios.json)、[独立预期](../../../scripts/initialization/supply_chain/package/scenarios/independent-oracle.json)及[样本生成逻辑](../../../scripts/initialization/supply_chain/business_data/seed.py#L86)。以下计算仅用于复验样本。

| 场景 | 核查结果 |
|---|---|
| SC-04 工单选版 | WO-01 的物料 P001、北厂 P-N、60 EA，冻结键 BH-01。按已发布且起日包含、止日不含选择，2026-05-31 对应 BH-OLD，06-01 和 06-10 对应 BH-01/V2。日期来自场景，不能由计划开工日推算。冻结与当日适用恰好一致，未验证变更后的优先策略 |
| SC-04 多级需求 | BH-01 的 BL-02 给 M002 贡献 60 × 3 = 180。M001 经 BH-02 给 M003 贡献 120。M004 直接路径 60，加上经 M001 的 60，合计 120，三项与独立预期一致 |
| SC-02 可用与缺口 | 观察时点 2026-06-01 00:00 UTC，需求截至 06-10 含当日。相同厂、物料和单位下，INV-01/02 现货 120 减他单预留 30，加 IN-01/02/03 有效在途 70，得到 160。排除异厂、错快照、逾期、取消，不再叠加库存表在途列。M002 缺口 20，与 SC-04 一致 |

## 候选调整与职责

本节保留 P2-3 的原始核查依据。后续状态、跨阶段证据和处理结论统一维护在[供应链待优化清单 SCU-01 至 SCU-11](supply-chain-issues.md#模型映射和事实)。

以下均为建议，未改种子、原包、预期值或正式版本。修改须由相应资产责任人确认，当前审批与变更后复验均未执行。

| 核查对象与依据 | 风险与建议 |
|---|---|
| 工单、工厂、单位。[物理列](../../../scripts/initialization/supply_chain/business_data/schema.py#L233)与[映射生成](../../../scripts/initialization/supply_chain/mappings/catalog.py#L52) | TTL 中 `ProductionOrder.production_order_item_ref → FinishedItem` 和 `planned_quantity` 均至多一个值。现有候选把 quantity 指向 `owl:Thing` 上的 planned_amount，还用于采购量和工时。item_id、plant_id 指向通用键，unit、bom_id 未进入该组字段。建议 A5 单独核对计划量和成品连接，B1 明确工单单位、工厂、需求日角色及冻结键。CustomerOrder.unit 和 Item.item_base_unit 不能代替工单单位 |
| BOM 路径和版本。[图映射](../../../scripts/initialization/supply_chain/mappings/catalog.py#L95)与[版本规则](../../../scripts/initialization/supply_chain/local_02_supply.py#L54) | FinishedItem 可经 bom_ref 或 defined_by 直达 BOMLevel，也可继承 Item 的 has_bom_header 后经 contains_bom_line 到行，再沿 child_item 到 Item。后两段头、行选择缺单值证明。bom_id、bom_version、effective_from/to 声明在行，BOMSnapshot 缺内部结构。released-count-half-open 等于 1 只能证明数量，不能返回冻结 ID。建议区分历史冻结和按日选版，校验厂、物料、唯一版本及行贡献。重叠、缺版或错物料停止 |
| 共享属性与未知结构 | applicable_plant 被六类来源复用，valid_from、valid_to_exclusive 也跨类复用，均无具名定义域。不要直接全部归入 BOMHeader，也不要用多个 RDFS domain 表示并集。建议按业务主体明确专属属性或共同父类。active_pos、capacity_snapshot、inventory_snapshot 的值域仍为 owl:Thing，暂不生成跳转 |
| SC-01 与 SC-02。[B2 转换](../../../scripts/initialization/supply_chain/knowledge/payloads.py#L17) | CustomerOrder 经 generates 到 ATPCommitment 后，承诺日期是单值，但整条路径缺单值证明。保留先选最新有效承诺、再过滤期间的业务条件。订单等级、工厂键和现货、预留等字段同样缺单值声明。按真实粒度、单位与快照复核，再决定是否增加约束。沿用旧定义，不追溯改写 |
| BOM 需求来源。[资源清单](../../../scripts/initialization/supply_chain/package/metadata/resources.json)与[专业转换](../../../scripts/initialization/supply_chain/local_02_supply.py#L34) | metric_results 样本只有 OTD-JUNE-N。已有 SUM_PATH_PRODUCTS 定义，但未发现独立的叶子需求结果表及批次、行贡献证明。建议先核准结果来源，或交 D/E 组织受控计算服务。保留每条路径贡献及覆盖信息，B3 只引用结果，不承载展开算法 |
| 五类 B3 与 SC-05。[经验与行动](../../../scripts/initialization/supply_chain/local_02_knowledge.py#L42)及[决策](../../../scripts/initialization/supply_chain/local_02_supply.py#L73) | supply-risk 需核同厂采购余额、资格及观察期。follow-up 的 risks 可选引用该经验。root-cause 在 evidence_basis 必需引用预计可用。select-alternative 整体必需依赖 cr03。readiness-method 保持 S01 需求、S02 可用、S03 两者计算缺口、S04 缺口与适用 BOM 行、S05 准入后推荐、S06 汇总，后续补验 S01 行证据到 S04 以及 S06 跳过可选分支 |

当前验证覆盖静态对账、隔离接口和固定样本复算。没有执行实际取数、算法服务、六步运行、真实权限联调或数据库迁移。
