# 供应链 P2-1 · 实库盘点、双时点初始化包与原位应用

2026-12-26 · 基点 main b7689938。[总体方案](supply-chain-P2.md) · [首轮预检及 A4 测量](supply-chain-P2-1.md) · [四个场景和 56 组问答对照](supply-chain-P2-1-scenarios.md) · [SCU](supply-chain-issues.md) · [2.0.0 清单](../../../scripts/initialization/supply_chain/package_v2/manifest.json)

**当前演示采用初始化 2.0.0 / B1 1.3.0。** 原库和原子图已按授权升级。第一节是变更前的记录，实际结果见第三节。[本机发布记录](supply-chain-P2-release.md) · [F/G 业务用例与期望结果 HTML](supply-chain-P2-business-cases.html)。

## 一、升级前只读盘点

MySQL 8.4.11 本机连接，用已有登录配置在只读事务内检查 information_schema 和必要的业务行，结束回滚。源、事实按旧包列顺序、类型、可空性和主键逐值核对，集合与内容相符。下表为读时快照，不能代替应用前的并发、授权和依赖预检。

| 逻辑库 | 表 / 列 | 主键 / 外键 / 唯一约束 | 内容 |
|---|---|---|---|
| ontology_demo_database | 31 / 213 | 31 / 37 / 6 | 392 行 |
| cognitive_platform_data | 11 / 106 | 11 / 4 / 2 | 226 行 |
| cognitive_platform_metadata | 35 / 225 | 35 / 25 / 9 | 29 条 CHECK，按模块核关键状态，未导出管理正文 |

- 两侧 SO-006、SO-007 仍为 OPEN，SO1001、SO1002 不存在。在途 15 行来自 15 个采购来源，无法证明多次延期。源和事实共 618 行，含同源重复投影。
- 管理库与 25 个空库迁移的建表定义及增量对照，已见 C1 enabled、指标审核 purpose 含 FACTS、B3 审核含 B3.2 和工作台增量表。当前建议管理库迁移数为 0。空库计划不能在本机重放，仍要核真实结构差异和约束。
- A1 全库 42 项。按 A6 最新事件统计 16 项 EFFECTIVE，其中模型 1、指标 5、规则 5、B3 五类各 1，术语 0。其余 26 项不能视为已生效。这里未逐项核专业审核、可执行性和用户可见范围。
- C1 共 12 来源，启用 7 个 MySQL、1 个 Neo4j。30 个资源中引用 23、持有 4、图 2、文档 1。已有持有表为 inventory、inventory_inbound、metric_results、work_center_shifts。其余 12 张候选事实表按需要核来源、授权、结构和登记。表级 SELECT 授权记录在三库分别为 27、11、31，只是聚合线索，不能替代实际服务身份和 G1 数据范围验证。
- A5 全库正式记录 20，T04 发布 5 组，涉及 BOM 替代、OTD 结果、库存、替代证据、班次。C2 全库 17 个槽，T04 班次修订/代次 2/2，库存与 OTD 为 1/1。保留原指针，不按全库数量重建或回收。
- 只读访问 manufacturing-neo4j，Community 5.26.32，库 neo4j。T04SupplyChain 范围 137 个唯一节点、227 条唯一关系、23 种谓词，存在 t04_supply_chain_iri 唯一约束。批次 t04-sc-20260601-v1，模型 1.2.0，共用投影摘要 `9f23b5ce7a402abd381de31f0b930af51aac341ed826f9cb7ac05b3b543cac65` 与旧文件一致。抽核 BL-02 的 ALT-01 获批、比例 0.5，ALT-02 拒绝、比例 1。未把图上存的摘要当作全部属性逐项重算。

## 二、按业务用途生成新包

[生成器](../../../scripts/initialization/supply_chain/v2.py)从旧版六月固定输入、[四月源样本](../../../scripts/initialization/supply_chain/business_data/april.py)和受审查的差量构建。四月 SQL 仅按文本解读，规范换行后核 SHA-256，未执行其中的命令。新包共 18 个文件（含清单），清单 SHA-256 为 `6a0da9015fb2931a275ac714161e29e7b4d317b47971a11f654b0856c6a5ca09`。批次 t04-sc-p2-mixed-v2。容器以本机已核实的 manufacturing-neo4j 为准。

| 层 | 本版规模 | 归属与校验 |
|---|---|---|
| [B1 TTL](../../../scripts/initialization/supply_chain/package_v2/ontology/B1_supply_chain_ontology_v1.3.0.ttl) | 44 类、78 对象属性、286 数据属性，2,202 三元组 | TTL 文件摘要 934c649a…，B1 模型包摘要 0de51b2b…，见清单。记录级属性区分订单、客户默认值、库存、采购观察、工单冻结、工序依赖、供应及工艺。损耗乘数 1.02 归一为额外损耗率 0.02，计算一次 |
| [模拟源库](../../../scripts/initialization/supply_chain/package_v2/business_data/source-schema.sql) | 33 表、256 列、582 行 | 原 392 行加四月 185 行、冻结 2 行、采购历史 3 行。六月期后两张订单状态校正为 DELIVERED。源为业务输入权威，保留来源及缺失 |
| [平台事实及结果库](../../../scripts/initialization/supply_chain/package_v2/business_data/facts-schema.sql) | 16 表、144 列、383 行 | 增 157 行。保留订单、承诺、库存、采购、在途、日历、班次、维护、工单、工序、既有结果。增成品及组件角色定量策略、实际工序依赖和两张证据表。保留一个固定 OTD 样例，禁止写入历史推荐答案 |
| [Neo4j](../../../scripts/initialization/supply_chain/package_v2/graph_data/projection.json) | 17 类来源、199 节点、311 关系，23 谓词、28 种有向端点组合 | 增 62 节点、84 关系。按 IRI 逐条比旧文件，旧业务载荷保持一致。物料、工厂、库位、客户合同、供应与认证、BOM 版本/行/替代、中心、路线、模板及依赖适于路径分析。模板依赖在图，实际执行依赖在事实库。批次与摘要已变，不能复用旧写入回执 |
| [C1](../../../scripts/initialization/supply_chain/package_v2/metadata/resources.json) 与 [A5](../../../scripts/initialization/supply_chain/package_v2/mappings/catalog.json) | 33 引用 + 16 持有 + 1 图资源，关系三组共 156 项，图按 28 个有向端点组合发布 | 关系覆盖 16 表。已在本机核对来源、结构和图清单，A5 正式发布，C2 三组激活。图和关系用稳定键关联，不将整图复制入事实库 |

### 两张新增源表及同名持有表

[字段与绑定](../../../scripts/initialization/supply_chain/business_data/extension.py)保留同名列、类型、业务键、时间和血缘。两类记录需要按时间选择、审计、回放和聚合，可在事实库用键定位图中版本或主体，无须在图上重复维护观察历史。

| 表与粒度 | 主键和唯一键 | 内容与独立预期 |
|---|---|---|
| wo_bom_freeze，每工单每次冻结每自制件路径一行 | freeze_id，唯一 (prod_order_id, freeze_batch, line_path) | bom_id、item_id、plant_id、need_date、frozen_at UTC、origin。WO-01-F1 模拟冻结根 / 对 BH-01，/BL-01 对 BH-02，需求日 06-10，回放 M002/003/004 为 180/120/120。缺路径、额外路径和厂料不符停止。不能推定四月有冻结 |
| purchase_eta_history，每采购行每观察时刻一行 | observation_id，唯一 (po_id, observed_at) | observation_batch、supplier_id、item_id、plant_id、storage_location、unit、expected_arrival_date、origin。PO-04 的 05-30、05-31 为模拟历史，06-01 为当前快照，ETA 依次 06-07、06-09、06-11。三次观察不可累计为三批到货。缺观察返回证据不足 |

### 时点、输入假设和缺失证据

- 四月以 PLANT1、[逐表主键范围](../../../scripts/initialization/supply_chain/package_v2/business_data/april-keys.json)及 04-02 08:00 为界。时区按 UTC 假设。EA 按角色显示台或件。无终止日的主数据采用 2026 年演示窗口。工单按物料关联样例 BOM 和标准路线，工时按准备加单位加工乘计划量推算，属于测算依据。承诺数量按整单假设，非实际分批承诺。路线 REFERENCE、供货 LISTED 不构成批准。
- 源订单优先级、客户费率与阈值、资源效率、路线批量、切换条件和供应表现可查询。PO9001、PO9002 依据唯一供货记录补 SUP001、SUP005，按在途分拆总量等于订购量模拟已收 0。未补造资格认证。组件安全库存及工序状态无依据时保留空值。芯片现货 180、占用 220、超占 40、即时余额 0，含 100 延迟在途的源报告余额 60 单列。对外承诺仍须核日期、来源、分配、占用和授权。
- 六月计划为 06-01 00:00 UTC，需求日 06-10，履约截止 07-02 00:00 UTC。期后状态不得用于计划回放。混合包依赖查询时显式选范围，四月主键清单不能代替访问控制。旧六月 OTD 75% 和计划反例继续验收。四月排程、完整补料及风险评分后置，B2/B3 编制和真实消费分别在 P2-2/3 处理。

## 三、已授权原位升级 · 2026-12-26

用户确认在现有演示库直接完善数据，原隔离提案 SUPERSEDED。保留工厂、时点、用途和权限边界。没有另建数据库、整库覆盖、清空子图或重放历史审核。

1. 原始库和事实库按旧主键、载荷及外部依赖预检。备份三库和原图后，分别应用 12 和 8 条结构差量。源库新增两表，事实库新增五表，保留原有物理外键及两项角色表约束。采购供方和已收数量保持非空。管理库无 DDL。
2. 两库分别增加 190 和 157 行，各修正 SO-006、SO-007 状态。逐行核对目标数据。新包 SQL 供空库使用，现库只用受保护的增量脚本。
3. 对原 T04 子图检查全部旧属性和外部边，在单一图事务内合并升级并核对目标。未执行标签删除。提交后核实 199 节点、311 关系及批次。未做灾备恢复演练。
4. B1、C1、A5、C2 与业务定义分别由专业服务处理。导出工件不携带发布权或本机凭据，运行状态见[本机发布记录](supply-chain-P2-release.md) · [F/G 业务用例与期望结果 HTML](supply-chain-P2-business-cases.html)。

## 四、可复验范围

在 modules/ontologymodel 下，PYTHONPATH 指向本工作区 backend/src 和模块根。复用相邻工程已有 Python 3.13.8 虚拟环境，未安装依赖。禁用 dotenv、字节码和 pytest 缓存。

```powershell
python -B -m scripts.initialization.supply_chain.v2 preview
python -B -m scripts.initialization.supply_chain.v2 prepare
python -B -m scripts.initialization.supply_chain.v2 check
python -B -m pytest -q -p no:cacheprovider --tb=short -o addopts= scripts/initialization/supply_chain/validation backend/tests/contract/test_p1_a4_consumer_v2.py backend/tests/contract/test_a4_consumer_bundle.py backend/tests/unit/test_be09_a4_service.py backend/tests/contract/test_be09_a4_contract.py backend/tests/contract/test_opt03_trusted_a4_fixture.py backend/tests/contract/test_be12_discovery_contract.py backend/tests/contract/test_opt04_a4_provider.py backend/tests/contract/test_p1_a4_quantity.py backend/tests/contract/test_t04_a4_shared_read.py backend/tests/contract/test_t04_c1_a5_structure.py backend/tests/contract/test_t04_c1_graph_access.py backend/tests/contract/test_t04_a5_publish_gate.py
```

首次导出 EXPORTED，重建逐文件 OFFLINE_MATCH。371 项通过，包含内存 SQLite 回放，1 条现有 TestClient 弃用提示。新增[初始化包回归](../../../scripts/initialization/supply_chain/validation/test_v2.py)覆盖双样本、映射编译、数量变体、损耗变化、版本冲突、分批到货、跨厂、时间和缺证反例。历史 ATP 参考库只读对照另见场景报告。未以离线验证替代数据库执行、真实图装载、业务验收或正式发布。
