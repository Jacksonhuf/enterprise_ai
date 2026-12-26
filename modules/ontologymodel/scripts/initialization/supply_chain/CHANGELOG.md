# T04 ABC 初始化工程变更记录

## 2026-12-26 ｜供应链 P2 原位升级与正式发布

当前 [2.0.0 / B1 1.3.0](package_v2/manifest.json) 已原位应用，含四月和六月样本、工单冻结和采购观察。33 张业务源表、16 张事实及结果表，Neo4j 199 节点、311 关系。C1 本版 4 来源、50 资源。31 项 A5 映射已发布，三组关系映射的 C2 均已激活。A4 按 supply-chain-p2 筛选返回 1 模型和 31 项业务资产。[本机发布记录](../../../docs/07-optimization/workbench-v0.14/supply-chain-P2-release.md) · [F/G 业务用例与期望结果 HTML](../../../docs/07-optimization/workbench-v0.14/supply-chain-P2-business-cases.html)。下方为历史记录。

## T04-05O 工程交付 · 2026-12-13

包仍为 1.0.0。无数据、种子、模型、oracle 或签发摘要变更。[当前状态](CURRENT_STATE.md)将原种子、05I/L/M 正式版本与实际回执逐组连接。[操作指南](README.md)拆分已有实例及全新隔离环境。包目录固定 LF，避免 Windows 检出破坏字节校验。旧 LOCAL-01 一次性工具以当前用户主目录定位同一备份子目录，未重放。换机不得沿用历史审批。

## T04-05A 核验工具及任务收口 · 2026-12-11

新增只读管理库结构核验入口及 B1/C1 离线候选范围输出。SC-01–08 作为统一验收基准，后续事项纳入原 T04-04 清单。已部署工件继续使用 1.0.0。 [执行记录](../../../docs/07-optimization/06-execution-records/T04-05A_ABC统一任务收口与管理库基础接入执行报告.md)

## 1.0.0 / LOCAL-01 已部署 · 2026-12-11

本节记录已部署基础数据和仍待生效的候选。源 31 表/392 行、事实 11 表/226 行、管理库 29 表及 Neo4j 137 节点/227 条关系已通过读回。修复了管理库列类型和 MySQL 自动命名 CHECK 的验收识别，未改动 17 个既有迁移。 [当前状态](CURRENT_STATE.md)

| 项目 | 变化与下游处理 |
| --- | --- |
| MySQL 原始库 | 保留上一版 25 个表名，增加 `plants`、`storage_locations`、`items`、`customer_contracts`、`quality_certifications`、`metric_results`。新增稳定键和来源/时间定义。 |
| MySQL 事实库 | 7 张旧同名表增加业务范围及观察字段，新增 `customer_orders`、`production_orders`、`operations`、`metric_results`。承诺移出旧成本、风险、解释链、容量和库存等字段，新增承诺量和单位。工作班次名及维护描述长度变化。 |
| 编码及字段 | `SO1001/SO1002`、`PLANT1` 继续由 ONTOEXEC 历史 SQLite 样板供应。新示例使用 `SO-001…`、`P-N/P-S`、`Mxxx`。工单、工序与 BOM 行增加独立键。 [同名表字段及类型差异](validation/LOCAL-01_SCHEMA_DELTA.md) |
| Neo4j | 已替换专用图库内获准的旧 BE-04 批次。新版使用稳定 IRI 和 `T04SupplyChain`，增加物料多角色、BOM 头/行/替代、资质、合同及模板关系。旧标签的直接消费者切换仍需所有者确认。 |
| TTL | V1.1 工件保留，候选 V1.2.0 新增统一 Item 身份和角色，库存、BOM、替代项指向 Item。 [语义兼容差异](ontology/REVIEW.md) |
| 知识资产 | 41 个 B2/B3 草案，含履约、观察点库存、CR-03、齐套综合方法、流程和制度。正式审核及 A4 投影待 LOCAL-02。 |
| 旧工程 | ONTOEXEC 旧样板继续保留。历史库、旧脚本、旧配置改动另行评审。 [清理候选](validation/LOCAL-01_CLEANUP_CANDIDATES.md) |
