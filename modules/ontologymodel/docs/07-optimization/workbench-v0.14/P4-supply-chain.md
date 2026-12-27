# P4 供应链资源与映射业务核查

2026-12-25 ｜ [P4 方案](P4.md) · [初始化调整原则](initialization.md) · [统一问题清单](supply-chain-issues.md#资源与映射)

**范围**　只读核查本机 MySQL 实例摘要 `6b9d0cbbf615` 的平台元数据、两个关系库的结构和业务样本；离线读取 [资源计划](../../../scripts/initialization/supply_chain/package/metadata/resources.json)、[映射目录](../../../scripts/initialization/supply_chain/package/mappings/catalog.json)、[图投影](../../../scripts/initialization/supply_chain/package/graph_data/projection.json)及[业务种子](../../../scripts/initialization/supply_chain/package/knowledge/seeds.json)。未执行迁移、登记、配置变更、初始化、Ontop 查询或 Neo4j 在线读取。原始事实只用于核对，不作为应用取数路径。

**统计口径**　下表保留 P4 开始时的供应链基线。后续 [P4-1 实库验证](P4-1-mysql.md)另留 4 个停用的测试来源、4 项资源、1 条关联。它们不计入供应链初始化覆盖率。原始 55 条记录已核对，迁移前各字段未变。 [P4-2 独立实测](P4-2-mysql.md)新增 3 个已撤销测试映射、3 个失效运行配置、4 条发布或启用操作，同样排除。原 OTD 绑定及 4 项贡献已只读复核，下文保留首次核查口径。

## 从物理资源到运行配置

| 核查层次 | 证据及结论 |
|---|---|
| 物理关系表 | ontology_demo_database 31 张表、213 列，cognitive_platform_data 11 张表、106 列。本机两个库均未见视图。按库、表、列逐项比对列顺序、类型、可空性及主键成员，319 列无缺失和差异。未据此推定外键、唯一性或业务粒度均正确 |
| 资源计划 | 3 个逻辑来源，31 个 ERP 引用资源、11 个事实持有资源和 1 个图资源，共 43 项。清单状态为 CANDIDATE |
| C1 实库 | 8 个来源，包括 7 个 MySQL 来源和 1 个 Neo4j 来源。21 个 ERP 引用、4 个事实持有、1 个图资源，共 26 项，来源与资源修订均为 1，有 21 条来源关联。未见文档库、文档及视图登记。物理库名相同的不同来源不可据此合并 |
| A5 | 计划列出 3 组关系映射、3 组图映射。本机另按业务需求落成 5 个正式映射，均为修订 1、代次 1、PUBLISHED。6 个资源引用的来源 ID、来源修订和资源修订均与 C1 匹配。不能用计划组数减去实库条数推算缺失映射 |
| C2 | 三条关系配置的持久状态均为 ACTIVE，所记录 A5 代次证明、修订和结构摘要与对应正式记录一致，依赖 B1 1.2.0、生命周期代次 1。这里只证明库内记录一致，当前端点、授权及可用性仍须运行时复核 |
| A1/A6 | 未见独立的 C1_RESOURCE、A5_MAPPING 资产及相应生命周期事件。A5 发布操作表为 0 行，正式映射表已有 5 行。历史记录不能据此假定经过新编排或具备完整操作回执 |

**登记范围差异**　事实库已登记 work_center_shifts、metric_results、inventory、inventory_inbound。另有 customer_orders、atp_commitments、purchase_orders、production_orders、operations、work_center_calendar、work_center_maintenance_schedule 共 7 张只见物理表，未见对应 C1 登记。ERP 侧除这 7 张以外还有 finished_items、component_items、operation_dependencies 未登记。该差异反映当前接入范围，不能直接断言全部需要补录。

| 实际 mapping_id | 已登记内容 | 当前 C2 修订 / 最后修订 | 验收用途 |
|---|---|---|---|
| t04-work-center-shift-name | 班次，2 个映射项 | 2 / 2 | 最小关系链，检验 A5 版本和 C2 配置号分别处理 |
| t04-otd-result | 履约结果，15 个映射项 | 1 / 1 | 结果行键、逐度量维度、时间、单位和贡献 |
| t04-stock-facts | 库存和在途两张表，18 个映射项 | 1 / 1 | 多集合事实读取、观察点和覆盖范围 |
| t04-bom-line-alternatives | 共享 T04SupplyChain 图集合，清单兼容性为 DECLARED_COMPATIBLE | 不适用 | 核对清单行、替代关系、方向、两端业务键 |
| t04-substitution-evidence | 同一图集合，独立映射和授权依据 | 不适用 | 验证不同映射的可见范围，禁止沿用另一条授权 |

以上映射项数包含类等项目，不等于字段数。两条图映射均没有关系表 items，符合现有清单表示方式。图访问使用 C1 专业能力。

## 业务场景

**履约及时率**　40 条订单、50 条承诺，SO-001 有 3 条承诺。一个订单多次承诺时要按批准规则选定有效记录，再按业务日期筛选。唯一结果行 OTD-JUNE-N 的贡献范围为 P-N/STRATEGIC/2026-06，时间角色 COMMITTED_DATE，期间为 2026-06-01 至 2026-07-01 左闭右开。合格数 3，分母 4，3 ÷ 4 = 75%，与存储值 75.0000 PERCENT 一致。仅验证结果行算术，未重算贡献订单。contributor_scope 为 VARCHAR(200)，可读范围标记无法独立证明授权或覆盖。物化版本 otd-be11-v1-candidate、结果批次 t04-otd-20260702-v1 与 B2 otd 修订 1 应通过获批来源关联，不能按字符串硬配。参见[历史核准逻辑](../../../scripts/initialization/supply_chain/local_02_result.py#L780)。

**库存与采购**　库存 37 行，按物料和工厂去重为 35 组，加库位为 36 组，再加观察时间为 37 组，共 2 个观察时间。以 inventory_id 保留行身份，汇总前核准共同观察点、单位、预留范围。2 行在途数量为正，另有 15 条 PO 在途明细，本次均能按 source_id 对到采购单 po_id 且物料一致。核对不等于可用映射，采购单尚未进入当前事实映射。不得同时把在途汇总和明细计入预计可用。延续 SCU-07、09、10。

**清单及替代关系**　离线投影有 137 个唯一节点、227 条关系、23 种关系类型，未见端点缺失。图资源与投影批次均为 t04-sc-20260601-v1。以下是当前样例，通用实现须从获权图清单读取。

| [原型示例](../target-design/asset_workbench_v0_14.html#L141) | 实际投影及业务意义 |
|---|---|
| BOMLine、line_id、HAS_ALTERNATIVE | BOMLevel 以 bom_line_id 标识，经 has_line_alternative 指向 AlternativeItem，后者使用 alternative_id。再经 alt_item_ref 到物料 |
| 关系属性 quantity_ratio | substitution_ratio 位于 AlternativeItem 节点。另核状态、单位、工厂和有效期，比例不能直接当作可替代结论 |
| 物料直连供应商的示意 | 投影有 ItemSupplier 的 qualification_item 和 qualification_supplier。需要保留资格实体及其范围与有效性，不能只凭图上相连认定资格 |

**原型示例缺口**　[示例表与视图](../target-design/asset_workbench_v0_14.html#L102)中的 mart.order_delivery_summary、bom_leaf_result 及示例文档 purchase-guide.pdf 未在本次已核对的两个关系库和 C1 登记中获得对应资源证明。BOM 叶子需求仍按 SCU-08 处理，不自动创建视图或把计算塞入知识正文。

**结论**　优先沿用已登记链路做 P4 验收。供给扩大、图语义补齐及历史状态完善集中评审，见 SCU-21–24。历史真实组件结果可参考 [CURRENT_STATE](../../../scripts/initialization/supply_chain/CURRENT_STATE.md)，不作为本轮在线验证结论。

## P4-3 补充核查

[在线验收](P4-3-graph.md)使用授权切片核对 BL-02 → ALT-01、ALT-02 和反向读取。两项候选的审批状态分别为 APPROVED、REJECTED。数量、替代比例、状态、单位、有效起止日期共 6 项映射与投影一致。原型的标签、关系类型与属性位置仅为示意。未据此调整初始化，未据邻接直接作替代或供应资格决策。

图快照和旧来源精确比较的兼容问题见 [SCU-22、27](supply-chain-issues.md#资源与映射)。本轮另留 1 个已撤销独立映射及 1 条发布操作。核查初始化时排除 P4-1、P4-2、P4-3 独立测试标识。原 5 条正式映射和原运行配置均未调整。
