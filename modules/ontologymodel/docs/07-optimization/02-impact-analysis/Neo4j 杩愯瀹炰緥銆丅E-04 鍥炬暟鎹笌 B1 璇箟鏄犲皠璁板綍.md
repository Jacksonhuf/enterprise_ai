# T04 环境阶段：Neo4j 运行实例、BE-04 图数据与 B1 语义映射记录

- 文档版本：v1.0
- 记录阶段：T04 环境准备第一大步
- 状态：Docker 运行实例已定位；当前 Browser 图规模已观察；数据库版本、批次属性、完整标签/关系及数据内容待只读核验
- 记录依据：
  - 用户提供的 Docker `docker ps -a` 和 `docker inspect` 输出
  - 用户提供的 Neo4j Browser 截图
  - 用户上传的 BE-04 Neo4j 加载、验证和映射脚本
  - 历史 T04-04C-3B-R2 Neo4j 盘点报告
- 建议归档路径：`C:\enterprise-cognitive-platform\modules\ontologymodel\docs\07-optimization\02-impact-analysis\T04-环境-Neo4j现状与BE04图数据记录_v1.0.md`

## 1. 当前运行实例

### 1.1 Docker 容器

用户执行：

`docker ps -a --filter "ancestor=neo4j:5"`

当前结果：

| 容器名 | 容器 ID | 镜像 | 状态 | Host 端口映射 |
|---|---|---|---|---|
| `manufacturing-neo4j` | `8ff85d9cac41` | `neo4j:5` | Up | `7474 → 7474`、`7687 → 7687` |
| `romantic_dijkstra` | `ad8a36ef69cc` | `neo4j:5` | Up | 未发布 Host 端口 |

### 1.2 数据持久化卷

`docker inspect` 返回：

| 容器 | 容器路径 | Docker Volume |
|---|---|---|
| `manufacturing-neo4j` | `/data` | `manufacturing_neo4j_data` |
| `manufacturing-neo4j` | `/logs` | `e79a887d12d4fd825b116d43cbb9b8ebfb0ebfb6c0ddffd05e63385f21de6d41` |
| `romantic_dijkstra` | `/data` | `bb298ee037cfbcbd92e7b427acf21b4e6f59c147ef51f19dd3b97934f32dcdf0` |
| `romantic_dijkstra` | `/logs` | `c30b7b38bd68144dafed9acd97d9376368142dd9600fe600a217bb1a6b387b96` |

两个容器使用不同的数据卷，属于不同的 Neo4j 数据实例。不得删除任一容器或 Volume，直到确认数据归属和备份状态。

### 1.3 当前 Browser 连接判断

用户截图显示：

- Browser URL：`http://localhost:7474/browser/`
- Instance：`neo4j://localhost:7687`
- Database：`neo4j`
- User：`neo4j`
- Browser 显示 Nodes：68
- Browser 显示 Relationships：83

由于 `manufacturing-neo4j` 是当前两个容器中唯一将 Host 7474/7687 映射到容器端口的实例，且 Browser 使用 `localhost:7474` / `localhost:7687`，因此**当前 Browser 连接 `manufacturing-neo4j` 的判断有充分依据**。`romantic_dijkstra` 未发布 Host 端口，不能通过当前 localhost 端口直接访问；它可能供 Docker 网络内其他容器使用，需另行核查用途。

当前 Browser 显示的 68 Nodes / 83 Relationships 与历史 BE-04 加载记录中的 67 个业务/结构节点 + 1 个 `BE04LoadBatch` 节点 + 83 条关系数量吻合。**数量吻合是强线索，但尚未证明当前图的批次、属性、边端点及内容指纹与历史 BE-04 完全一致。**

## 2. 历史 BE-04 图数据加载设计

### 2.1 来源与目标

用户上传的 `neo4j_mapping.json` 声明：

| 项目 | 配置值 |
|---|---|
| 来源 MySQL 数据库 | `ontology_demo_database` |
| 来源表 | 14 张 |
| B1 TTL 文件 | `backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl` |
| B1 模型版本 | `1.1.0` |
| B1 TTL SHA-256 | `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3` |
| 图映射版本 | `be04-graph-v1` |
| 目标 Neo4j 数据库 | 由 `neo4j.env` 中 `NEO4J_DATABASE` 指定；示例为 `neo4j` |

14 张来源表：

1. `customers`
2. `suppliers`
3. `finished_items`
4. `component_items`
5. `work_centers`
6. `bom_headers`
7. `bom_items`
8. `bom_alternatives`
9. `item_suppliers`
10. `routings`
11. `routing_operations`
12. `routing_alternatives`
13. `routing_operation_dependencies`
14. `work_center_setup_matrix`

注意：上述是历史 BE-04 映射配置所定义的来源范围，不代表这些数据已全部在当前 Neo4j 中得到验证，也不代表当前 A5 正式 Mapping 已登记此映射。

### 2.2 历史图投影

`neo4j_mapping.json` 定义了 15 种节点投影类别和 20 种关系类型配置。Browser 当前截图显示的标签包括：

- `AlternativeItem`
- `BE04BOMHeader`
- `BE04Component`
- `BE04Entity`
- `BE04LoadBatch`
- `BOMLevel`
- `CapacityModel`
- `Customer`
- `DeliveryKPI`
- `FinishedItem`
- `LeadTimeDef`
- `OperationTemplate`
- `Routing`
- `Supplier`
- `WorkCenter`

截图显示的关系类型包括：

- `ALT_ITEM_REF`
- `ALTERNATIVE_ITEMS`
- `ALTERNATIVE_ROUTINGS`
- `BE04_BOM_FOR_PARENT`
- `BE04_HAS_LEVEL`
- `BE04_SUPPLIED_BY`
- `BE04_TEMPLATE_PRECEDES`
- `BE04_HAS_TRANSITION`
- `BE04_FROM_ITEM`
- `BE04_TO_ITEM`
- `BOTTLENECK_WC`
- `CAPACITY_MODEL`
- `CHILD_ITEM`
- `DELIVERY_PERFORMANCE`
- `PARENT_ITEM`
- `ROUTING_ITEM_REF`
- `ROUTING_OPERATIONS`
- `SUPPLY_LEAD_TIME`
- `TEMPLATE_WC_REF`

Browser 左侧仅显示可见部分，完整标签/关系及其计数需通过 Cypher 查询确认。

### 2.3 历史执行证据

历史 BE-04 记录（2026-11-20）说明：
- 读取 14 张 MySQL 来源表；
- 选取 59 条来源记录；
- 生成 67 个业务或结构节点；
- 增加 1 个 `BE04LoadBatch` 批次节点；
- 生成 83 条关系；
- 历史 Neo4j 版本为 5.26.32 Community；
- 历史约束包括 `BE04Entity.instance_id` 唯一和 `BE04LoadBatch.dataset` 唯一。

历史源指纹：`929fff7e4edf63621dbac101f059e1a21559679836624621db100ae05ec82b2d`。

以上历史版本、数量、指纹和约束需与当前 Browser 连接的数据库进行比对，不能自动认定当前仍一致。

## 3. 上传脚本用途与安全边界

| 文件 | 用途 |
|---|---|
| `neo4j_mapping.json` | 14 张 MySQL 来源表到 Neo4j 节点/关系/属性的映射配置，并固定 B1 TTL 文件、版本和摘要 |
| `neo4j_sources.example.json` | 14 个来源资源 ID 的示例配置；其中 `be04-src-*` 是示例 ID，不可直接当作当前 C1 已发布资源 ID |
| `neo4j_load.py` | 从 MySQL 读取、转换并可选加载 Neo4j；默认 dry-run；`--execute` 才执行写入 |
| `neo4j_store.py` | Neo4j 连接、只读检查、目标内容比较和原子加载 |
| `verify_neo4j.py` | 重新从 MySQL 读取来源、重新生成图投影，再只读比对目标节点、关系、批次和内容指纹 |
| `neo4j_target_constraints.cypher` | 创建 BE04 唯一约束；属于写操作，不可在未批准目标上执行 |
| `neo4j.env.example` | 本地连接配置模板，不含真实凭据 |
| `README.md` | BE-04 dry-run、加载、复验和安全约束说明 |

脚本安全特征：

- `neo4j_load.py` 默认 dry-run。
- `--execute` 才写入 Neo4j，且要求明确来源配置、目标数据库名称和写账号选择。
- `neo4j_store.py` 只允许本机 Bolt 地址（localhost/127.0.0.1/::1）。
- `verify_neo4j.py` 使用只读会话，不写入 Neo4j；它会重新读取 MySQL 来源并比对图内容。
- README 明确要求先核对目标版本、独占目标数据库和现有数据，再考虑执行约束或加载。
- 当前不应重新执行 `neo4j_load.py --execute` 或 `neo4j_target_constraints.cypher`，因为 Browser 已显示目标库存在 68 个节点和 83 条关系。

## 4. 与 B1 / A5 / C1 的架构关系

- B1 TTL 是不含业务实例的业务语义本体模型。
- Neo4j 保存选择性图实例和关系，不是 B1 TTL 的替代物。
- 历史 `neo4j_mapping.json` 是 BE-04 加载脚本的历史图投影配置，不等同于 A5 当前正式 Mapping 记录。
- A5 是 Mapping 业务权威；C1 管理资源登记及图访问；C1/C2 不得建立第二套 Mapping 权威。
- 关系型路径：`F → D → C2 → Ontop → cognitive_platform_data`。
- 图路径：`F → D → C1 → Neo4j`。
- Neo4j 当前历史投影使用的 `BE04_*` 技术标签/关系必须由后续 A5 审核其与 B1 语义的映射；不能因名称相似直接认定完全等价。
- B1/B2/B3 的专业资产权威与 Neo4j 图实例存储分开。图中出现 `AlternativeItem` 或 BOM 关系，不等于 CR-03 规则或 B3 替代方案方法已经作为正式知识资产发布。

## 5. 当前已确认 / 未确认状态

| 项目 | 状态 |
|---|---|
| Docker Desktop 中存在两个 `neo4j:5` 容器 | `CONFIRMED` |
| `manufacturing-neo4j` 运行且发布 7474/7687 | `CONFIRMED` |
| `romantic_dijkstra` 运行但没有 Host 端口映射 | `CONFIRMED` |
| 两个容器使用不同 `/data` Volume | `CONFIRMED` |
| 当前 Browser 使用 localhost 7474/7687 | `CONFIRMED` |
| Browser 显示 68 Nodes / 83 Relationships | `CONFIRMED` |
| Browser 当前连接 `manufacturing-neo4j` | `HIGH_CONFIDENCE`（端口映射唯一匹配） |
| 当前 Neo4j 精确版本/edition | `NOT_VERIFIED` |
| 当前批次节点及其 properties | `NOT_VERIFIED` |
| 当前 68 节点、83 关系与历史指纹完全一致 | `NOT_VERIFIED` |
| 当前图是否全部来自 14 张源表的最新快照 | `NOT_VERIFIED` |
| 当前 MySQL 只读来源账号是否可用 | `NOT_VERIFIED` |
| 当前图是否已在 A5/C1 正式登记 | `NOT_VERIFIED` |
| `romantic_dijkstra` 的用途及数据归属 | `NOT_VERIFIED` |

## 6. 下一步只读核验：Neo4j Browser Cypher

当前 Browser 已经连接到 `manufacturing-neo4j` 对应的 localhost 端口。请在 Neo4j Browser 中逐条执行以下只读查询。

### 6.1 确认版本和数据库

```cypher
CALL dbms.components()
YIELD name, versions, edition
RETURN name, versions, edition;

SHOW DATABASES;
```

### 6.2 确认所有标签和节点数量

```cypher
MATCH (n)
UNWIND labels(n) AS label
RETURN label, count(*) AS node_count
ORDER BY label;
```

### 6.3 确认所有关系类型和数量

```cypher
MATCH ()-[r]->()
RETURN type(r) AS relationship_type, count(*) AS relationship_count
ORDER BY relationship_type;
```

### 6.4 确认 BE04 批次信息

```cypher
MATCH (b:BE04LoadBatch)
RETURN properties(b) AS batch
LIMIT 5;
```

只需查看批次 ID、dataset、mapping SHA、source fingerprint、loaded_at_utc 等非秘密元数据；不要输出任何凭据。

### 6.5 确认唯一约束和索引

```cypher
SHOW CONSTRAINTS;
SHOW INDEXES;
```

### 6.6 抽样检查业务节点（少量、脱敏）

```cypher
MATCH (n:BE04Entity)
RETURN labels(n) AS labels,
       n.instance_id AS instance_id,
       n.source_resource_id AS source_resource_id,
       n.class_iri AS class_iri,
       n.bom_version AS bom_version,
       n.routing_version AS routing_version,
       n.effective_from AS effective_from,
       n.effective_to AS effective_to,
       n.approval_status AS approval_status
LIMIT 10;
```

不要返回全部 properties，也不要导出完整业务数据。

### 6.7 统计核心业务标签

```cypher
MATCH (n)
WHERE any(label IN labels(n) WHERE label IN [
  'Customer', 'Supplier', 'FinishedItem', 'BE04Component',
  'WorkCenter', 'BE04BOMHeader', 'BOMLevel',
  'AlternativeItem', 'Routing', 'OperationTemplate'
])
RETURN labels(n) AS labels, count(*) AS count
ORDER BY labels;
```

将以上查询结果发回 ChatGPT。完成后即可把第 6 节的查询结果补入本记录，形成 Neo4j 当前数据结构与内容清单。

## 7. 当前禁止操作

- 不删除或重建 `manufacturing-neo4j` 或 `romantic_dijkstra` 容器。
- 不删除或清理任何 Docker Volume。
- 不执行 `neo4j_load.py --execute`。
- 不执行 `neo4j_target_constraints.cypher`。
- 不导入、更新、删除 Neo4j 节点或关系。
- 不修改 Neo4j 用户、密码、角色或权限。
- 不将示例 `be04-src-*` 来源 ID 当成正式 C1 资源 ID。
- 不把历史 BE-04 映射直接当成当前 A5 正式 Mapping。
- 不将当前节点/关系数量吻合写成数据完整性验证通过。

## 8. 后续处理建议

1. 先完成第 6 节只读 Cypher 查询，确认当前 `manufacturing-neo4j` 中的数据、版本、批次和约束。
2. 如果数据与历史 BE-04 指纹和结构一致，保留现有图，不重新加载。
3. 再检查 Docker `romantic_dijkstra` 的用途；在确认数据归属前不停止、不删除。
4. 核对 `neo4j.env`、`neo4j_sources.json` 的实际配置是否存在（仅检查文件名和变量名，不输出秘密）。
5. 用 `verify_neo4j.py` 进行独立验证前，必须确认：
   - 当前项目 `.venv` 中的 BE-04 脚本模块存在；
   - 原始 MySQL `ontology_demo_database` 只读连接可用；
   - `neo4j_sources.json` 使用实际经 C1/A5 核实的资源引用，而非示例 ID；
   - `neo4j.env` 指向 `manufacturing-neo4j` 的实际 localhost Bolt 端口和目标数据库；
   - 当前 Neo4j 用户具有只读权限。
6. 独立验证若失败，先判断是 MySQL 来源数据变化、TTL/映射版本变化、来源资源 ID 不匹配，还是 Neo4j 图内容变化；不自动重新加载。
7. 完成 Neo4j 环境记录后，再进入第二大步：按 A05/A06/A07/B3.2 场景梳理 B 资产、平台 MySQL 事实、Neo4j 图实例、B1 TTL 和 A5 Mapping 的对应及缺口。

本记录只记录当前现场和历史 BE-04 设计，不修改正式项目基线，也不代表真实组件完整性或端到端验收已通过。
