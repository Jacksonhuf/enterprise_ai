# T04-ENV-01B Neo4j 现有图投影内容复验与 A5 映射差异报告

## 本轮实测的容器与服务

`PASS_READ_ONLY_ENV`。按容器名执行本地 Docker Engine 只读 `ps`、`inspect` 及 `network inspect`。两容器均为 Running，使用同一 `neo4j:5` 镜像 ID 前缀 `eaee4488d580`，均接入 Docker 默认 `bridge`。端口 7474 和 7687 的 IPv4 与 IPv6 回环探测可达，HTTP discovery 返回 Neo4j 5.26.32 Community。7474/7687 只由这两个容器中的 `manufacturing-neo4j` 发布，因此本机发现端点可归属该实例。

| 容器 | Host 端口 | 持久卷 | 用途 |
| --- | --- | --- | --- |
| `manufacturing-neo4j`（`8ff85d9cac41`） | 7474/7687 发布到 Host 的 IPv4/IPv6 | `/data` 为 `manufacturing_neo4j_data`，`/logs` 为卷 `e79a887d12d4…` | BE-04 图投影既有实例。目的依据为端口、名称和既有 Browser 批次记录 |
| `romantic_dijkstra`（`ad8a36ef69cc`） | Host 绑定为空，仅容器声明内部端口 | `/data` 为独立卷 `bb298ee037cf…`，`/logs` 为卷 `c30b7b38bd68…` | 用途仍为 `UNKNOWN`。无 Compose 项目标记，重启策略为 `no`，默认网络观测只列这两个容器。同网络不构成共同项目或业务依赖证据 |

两容器无 Compose 项目/服务标签，`manufacturing-neo4j` 的重启策略为 `unless-stopped`。当前任务保留两容器及四个卷。第二容器由本机容器所有者确认用途和保留责任，现有检查未读取它的数据库。来源如下。[使用者的 Neo4j 现场记录 v1.3](T04-环境-Neo4j现状与BE04图数据记录_v1.3.md)、[本轮实际命令](../06-execution-records/T04-ENV-01B_MySQL-Neo4j现有环境验证执行报告.md)。

## 现有图样本与复验状态

现有用户 Browser 证据记录 `neo4j` 数据库、68 个去重节点、83 条关系、15 个标签、15 类关系、两条唯一约束（`BE04Entity.instance_id` 与 `BE04LoadBatch.dataset`）。批次 `300edcc0-1f74-423b-9be6-7772443db937` 对应 `be04-supply-chain`，投影指纹 `929fff7e4edf63621dbac101f059e1a21559679836624621db100ae05ec82b2d`。这些是既有现场和 2026-11-20 历史记录，经本轮实测的容器端口和版本佐证。

独立打开的本机 Neo4j 页面显示 Disconnected 并要求登录。未取得可复用的只读会话，当前 Cypher 抽样为 `BLOCKED_NEO4J_READ_CREDENTIAL`。下表列出先前 Browser 记录、当前已查源码和下一次仅取少量样本的属性。没有将源码投影列当作新观测值，也没有全量导出。

| 代表节点 | 已记录标签数 | 需核验的节点/关系语义 |
| --- | ---: | --- |
| `Customer`、`Supplier` | 4、5 | 只抽取各一条键的非明文形状、`class_iri` 和属性存在性。供应商作为技术供货边终点，区分 B1 `sourced_from` 的正向语义及来源 |
| `FinishedItem`、`BOMLevel` | 4、8 | 核对 `PARENT_ITEM`、`CHILD_ITEM` 两端和 `property_iri`，及 `bom_version` 或有效日期证据 |
| `AlternativeItem` | 1 | 核对 `ALT_ITEM_REF` 和 `ALTERNATIVE_ITEMS` 的端点形状。批准与比率仅属局部 CR-03 事实 |
| `Routing`、`WorkCenter` | 4、5 | 对照 `ROUTING_OPERATIONS`、`TEMPLATE_WC_REF` 的角色端点、IRI 和工艺版本。工作中心的 `plant_id` 是属性证据 |

首次获得当前图只读会话后，可执行如下两条有界查询。样本避开业务名称和完整属性，端点仅取标签。

```cypher
UNWIND ['Customer','Supplier','FinishedItem','BOMLevel','AlternativeItem','Routing','WorkCenter'] AS label
CALL (label) {
  MATCH (n:BE04Entity) WHERE label IN labels(n)
  WITH n ORDER BY n.instance_id LIMIT 1
  RETURN labels(n) AS labels, keys(n) AS property_names, n.class_iri AS class_iri,
         n.bom_version AS bom_version, n.routing_version AS routing_version
}
RETURN label, labels, property_names, class_iri, bom_version, routing_version;
```

```cypher
UNWIND ['BE04_SUPPLIED_BY','BE04_BOM_FOR_PARENT','BE04_HAS_LEVEL','PARENT_ITEM',
        'CHILD_ITEM','ALTERNATIVE_ITEMS','ALT_ITEM_REF','ROUTING_OPERATIONS','TEMPLATE_WC_REF'] AS rel
CALL (rel) {
  MATCH (a:BE04Entity)-[r]->(b:BE04Entity) WHERE type(r)=rel
  WITH a,r,b ORDER BY r.edge_id LIMIT 1
  RETURN labels(a) AS from_labels, labels(b) AS to_labels, r.property_iri AS property_iri
}
RETURN rel, from_labels, to_labels, property_iri;
```

来源如下。[用户现场图证据](T04-环境-Neo4j现状与BE04图数据记录_v1.3.md)、[BE-04 历史执行和批次](../../development/reports/BE-04_execution_report_20261120.md)、[TTL 映射审查](../../development/reports/BE-04_neo4j_instance_design_and_ttl_mapping_review_20261120.md)。

## 当前仓库与独立复验门禁

- 审查了 `graph_plan.py`、`neo4j_mapping.json`、`neo4j_sources.example.json`、`verify_neo4j.py`、`neo4j_load.py` 和 `neo4j_store.py`。原始字节 SHA-256 与现场记录中相应上传副本一致，LF 规范化后与 HEAD blob 一致。B1 TTL 原始哈希和配置声明一致。各文件双哈希见执行报告。
- 原始工作树 `neo4j_mapping.json` SHA-256 是 `dc4375c83536b86db418dec8496a850d3ae6d24d689dfa5a62cea47b9c150841`。HEAD 的 LF 字节哈希为 `f72c4017bd08fe0557e707aea60140b5b9ebea585b9a8d3be318f65a5352514c`，与历史批次声明一致。脚本按原始字节计算 `mapping_sha256`，目标校验会精确比较批次和节点/边证据。复验前应从 HEAD 提取核验过的 LF 文件到隔离的验证副本，当前工作树无需改动。
- `source_fingerprint` 覆盖转换后的节点和关系、属性及来源。它的输入依赖固定 14 张源表的选择性投影。历史 `be04-src-*` 为离线样例 ID。仓库及历史 C1 证据没有提供该批次可确认的正式来源 ID 映射，状态 `BLOCKED_C1_RESOURCE_ID`。
- 此外 `BLOCKED_MYSQL_GRAPH_SOURCE_READER` 和 `BLOCKED_NEO4J_READ_CREDENTIAL` 尚未解除。`verify_neo4j.py` 已确认目标访问使用 `execute_read`，本轮为 `NOT_RUN`，无退出码，`PASS_GRAPH_VERIFICATION` 未达到。由 C1 资源负责人提供 14 表的真实有效 ID 与版本，由数据所有者和本机连接管理者提供可用最小读身份。
- 即使后来取得正式 C1 ID，也需要处理与历史图的谱系差异。逐项校验和摘要都包含 `source_resource_id`，正式 ID 替换历史样例 ID 时，元数据和投影摘要可能合法不同。建议保留既有批次，对照正式登记和历史键的映射及其审批证据，再确认受审验证口径。现有校验器对不同值应如实报差异。

来源如下。[源码和全部档案摘要](../06-execution-records/T04-ENV-01B_MySQL-Neo4j现有环境验证执行报告.md)、[图计划](../../../scripts/data_prep/be04/graph_plan.py)、[只读图对照](../../../scripts/data_prep/be04/verify_neo4j.py)、[图存储对照条件](../../../scripts/data_prep/be04/neo4j_store.py)。

## A5、C1 与 B 的职责

BE-04 是固定供应链关系投影。覆盖 B1 十一个核心实体中的部分实体，订单、生产订单和实际操作由合适的业务事实来源提供。历史 `BE04_SUPPLIED_BY` 的起点和 B1 `sourced_from` 的 domain/range 有差异，`BE04_BOM_FOR_PARENT` 与 `BE04_HAS_LEVEL` 属技术边。`component_items.base_unit` 和 `setup_time_hours` 须按 B1 语义定义、源字段及实际验证样本审查。C1 管理图资源及查询身份，A5 管理正式 Mapping 与版本，B 持有语义与专业知识。历史投影或摘要相符无法代替 A5 审核。保留目标图访问路径 `F → D → C1 → Neo4j`。来源如下。[A/B 目标设计](../target-design/target-design-index.md)、[BE-04 TTL 对照](../../development/reports/BE-04_neo4j_instance_design_and_ttl_mapping_review_20261120.md)。
