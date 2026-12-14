# T04 环境阶段：Neo4j 运行实例、BE-04 图数据与 B1 语义映射记录

- 文档版本：v1.3（补齐 BE-04 图转换脚本、B1 TTL 实体/属性核对及 MySQL 七表 ETL 源码审查）
- 记录阶段：T04 环境准备第一大步
- 状态：Neo4j 运行实例、版本、图规模、批次属性已核验；已检查 BE-04 图加载/转换/存储/验证脚本、B1 TTL 和 MySQL 七表 ETL 源码。批次与历史图投影高度吻合；当前 MySQL/Neo4j 的逐项真实复验、A5 正式 Mapping 登记和 Ontop 真实访问仍未完成。
- 记录依据：
  - 用户提供的 Docker `docker ps -a` 和 `docker inspect` 输出
  - 用户提供的 Neo4j Browser 截图
  - 用户上传的 BE-04 Neo4j 加载、验证和映射脚本
  - 历史 T04-04C-3B-R2 Neo4j 盘点报告
  - 2026-12-10 Neo4j Browser 查询：`dbms.components()`、标签统计 CSV、关系类型统计 JSON、约束查询 JSON、BE04LoadBatch 属性查询结果
  - 用户本轮补充的 `graph_plan.py`、`mysql_plan.py`、`B1_supply_chain_ontology_v1.1.ttl`、`mysql_copy.py`、`verify_mysql.py`、`mysql_mapping.json`、`mysql_target_schema.sql`；文件 SHA-256 见第 13 节
- 建议归档路径：`C:\enterprise-cognitive-platform\modules\ontologymodel\docs\07-optimization\02-impact-analysis\T04-环境-Neo4j现状与BE04图数据记录_v1.3.md`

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

## 2. 当前 Neo4j Browser 实际核验结果（2026-12-10）

### 2.1 版本与实例

Browser 返回：

| 项目 | 实际结果 |
|---|---|
| Component | `Neo4j Kernel` |
| Version | `5.26.32` |
| Edition | `community` |
| Browser Database | `neo4j` |
| Browser 连接 | `neo4j://localhost:7687` |
| Browser 页面 | `http://localhost:7474/browser/` |

这与历史 BE-04 记录的 Neo4j 5.26.32 Community 一致。当前 Browser 连接仍高度可信地指向 Docker 容器 `manufacturing-neo4j`，因为它是两个已发现 Neo4j 容器中唯一发布 Host 7474/7687 端口的实例。

### 2.2 节点标签计数

附件 `neo4j_query_table_data_2026-12-10.csv` 返回：

| 标签 | 节点数 |
|---|---:|
| `AlternativeItem` | 1 |
| `BE04BOMHeader` | 3 |
| `BE04Component` | 6 |
| `BE04Entity` | 67 |
| `BE04LoadBatch` | 1 |
| `BOMLevel` | 8 |
| `CapacityModel` | 5 |
| `Customer` | 4 |
| `DeliveryKPI` | 5 |
| `FinishedItem` | 4 |
| `LeadTimeDef` | 5 |
| `OperationTemplate` | 12 |
| `Routing` | 4 |
| `Supplier` | 5 |
| `WorkCenter` | 5 |

标签统计共涉及 15 种标签。各标签计数之和为 135，**不能将该数字视为去重节点总数**：Neo4j 节点可以同时具有多个标签，同一个节点会分别计入多个标签。Browser 显示的去重节点总数仍为 68。`BE04Entity` 标签计数为 67，`BE04LoadBatch` 标签计数为 1，与历史 BE-04 记录的“67 个业务/结构实体 + 1 个加载批次节点”数量吻合，但标签重叠和实体属性仍需以实际节点查询进一步确认。

### 2.3 关系类型计数

附件 `neo4j_query_table_data_2026-12-10 (1).json` 返回：

| 关系类型 | 数量 |
|---|---:|
| `ALTERNATIVE_ITEMS` | 1 |
| `ALTERNATIVE_ROUTINGS` | 1 |
| `ALT_ITEM_REF` | 1 |
| `BE04_BOM_FOR_PARENT` | 3 |
| `BE04_HAS_LEVEL` | 8 |
| `BE04_SUPPLIED_BY` | 6 |
| `BOTTLENECK_WC` | 4 |
| `CAPACITY_MODEL` | 5 |
| `CHILD_ITEM` | 8 |
| `DELIVERY_PERFORMANCE` | 5 |
| `PARENT_ITEM` | 8 |
| `ROUTING_ITEM_REF` | 4 |
| `ROUTING_OPERATIONS` | 12 |
| `SUPPLY_LEAD_TIME` | 5 |
| `TEMPLATE_WC_REF` | 12 |

共 15 种关系类型，计数合计 **83 条关系**，与 Browser 显示的 83 条关系一致。

### 2.4 唯一约束

附件 `neo4j_query_table_data_2026-12-10 (2).json` 返回两条 NODE 唯一性约束：

| 约束名称 | 类型 | 标签 | 属性 | 含义 |
|---|---|---|---|---|
| `be04_instance_id` | `UNIQUENESS` | `BE04Entity` | `instance_id` | BE04Entity 的 instance_id 唯一 |
| `be04_load_dataset` | `UNIQUENESS` | `BE04LoadBatch` | `dataset` | BE04LoadBatch 的 dataset 唯一 |

这两条约束与历史 BE-04 设计记录一致。它们是当前 Neo4j 中已存在的约束证据；本轮没有执行任何约束创建或修改。

### 2.5 BE04LoadBatch 批次属性与历史指纹核验（2026-12-10）

用户提供的 Browser 查询结果：

```cypher
MATCH (b:BE04LoadBatch)
RETURN properties(b) AS batch
LIMIT 5;
```

实际返回：

| 属性 | 当前值 |
|---|---|
| `dataset` | `be04-supply-chain` |
| `batch_id` | `300edcc0-1f74-423b-9be6-7772443db937` |
| `loaded_at_utc` | `2026-11-20T10:55:02.291655+00:00` |
| `mapping_sha256` | `f72c4017bd08fe0557e707aea60140b5b9ebea585b9a8d3be318f65a5352514c` |
| `source_fingerprint` | `929fff7e4edf63621dbac101f059e1a21559679836624621db100ae05ec82b2d` |

核验结果：

1. `dataset` 与 `neo4j_store.py` 中的 `DATASET = "be04-supply-chain"` 一致。
2. `source_fingerprint` 与 T04-04C-3B-R2 记录的 2026-11-20 历史 BE-04 图投影指纹一致。源码核验发现：该字段实际由 `InstanceGraph.fingerprint` 计算，即转换后 nodes/edges 的规范化摘要，不是对 14 张 MySQL 原始表全部原始行的独立摘要；详见第 3.1.10 节。
3. `mapping_sha256` 与当前上传 `neo4j_mapping.json` 的 LF 规范化 SHA-256 一致；但 `graph_plan.configuration()` 对原始文件字节直接计算 SHA-256，不做换行规范化，因此必须以当前仓库实际文件的原始字节哈希复核，不能仅凭 LF 规范化结果认定运行时字节哈希一致。
4. 对当前上传的 `neo4j_mapping.json` 重新计算：
   - 将 CRLF 换行为 LF 后的 SHA-256：`f72c4017bd08fe0557e707aea60140b5b9ebea585b9a8d3be318f65a5352514c`，与批次值完全一致；
   - 当前上传文件原始 CRLF 字节的 SHA-256：`dc4375c83536b86db418dec8496a850d3ae6d24d689dfa5a62cea47b9c150841`。
   - 两者差异来自换行格式；用于本次历史映射比对的是 LF 规范化摘要，不应将原始字节摘要误判为映射内容不一致。
5. `neo4j_mapping.json` 声明 B1 TTL 路径为 `backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl`，模型版本 `1.1.0`，声明的 TTL SHA-256 为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`。本轮已收到 TTL 原文件并重新计算，原始字节 SHA-256 完全一致，TTL 文件版本和摘要已实测确认。
6. 结合 68 个节点、83 条关系、15 种标签、15 种关系类型、两条唯一约束及批次属性，当前 `manufacturing-neo4j` 中的数据**高度可信地对应 2026-11-20 BE-04 图加载结果**。

边界：批次元数据和图规模/结构与历史记录吻合，不等于已完成当前 MySQL 源数据到 Neo4j 的逐项内容复验，也不等于 A5 已正式登记/批准该 Mapping。要完成内容级独立复验，仍需使用正确的只读 MySQL 源账号、真实 C1 来源资源 ID 配置和 `verify_neo4j.py`。不得因此重新加载图数据。

### 2.6 当前核验结论

- Neo4j 版本、edition、68 个去重节点、83 条关系、15 种标签、15 种关系类型和两条唯一约束：已确认。
- `BE04LoadBatch` 的 dataset、batch_id、加载时间、mapping_sha256 和 source_fingerprint：已确认。
- B1 TTL 原文件的 SHA-256 与映射配置声明完全一致：已确认。
- 当前图与历史 BE-04 图投影批次：高置信度对应；独立逐节点/逐边复验尚未运行。
- A5 正式 Mapping 登记、C1 正式来源资源 ID、当前源 MySQL 只读数据与 Neo4j 图投影内容级一致性：尚未验证。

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

### 3.1 BE-04 脚本链路与职责（基于本轮实际可读取的上传文件）

README 的模块调用方式为从项目根目录运行 `scripts.data_prep.be04` Python 包。历史 R2 盘点也引用 `scripts/data_prep/be04/neo4j_mapping.json`。用户此前截图另显示备份目录 `C:\team-project\modules\ontologymodel_backup_20261125\scripts\data_setup
eo4j` 下存在 `neo4j` 文件夹。**当前上传文件本身没有保留原始仓库路径元数据，因此不能确认截图中的备份目录与 README 所指 Python 包是同一版本。** 后续 Codex 应以当前团队仓库实际文件为准，核对文件 SHA-256 后再指定权威路径，不要混用备份副本。

#### 3.1.1 Neo4j 图投影配置：`neo4j_mapping.json`

该文件定义 BE-04 图投影的输入、语义模型锚点和目标投影规则：

| 配置项 | 值 |
|---|---|
| `version` | `be04-graph-v1` |
| `source_database` | `ontology_demo_database` |
| `ontology` | `urn:enterprise-cognitive-platform:supply-chain#SupplyChainOntology` |
| `model_file` | `backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl` |
| `model_version` | `1.1.0` |
| `model_sha256` | `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3` |

14 张来源表及映射配置中的业务键：

| 来源表 | 配置业务键 |
|---|---|
| `customers` | `customer_id` |
| `suppliers` | `supplier_id` |
| `finished_items` | `item_id` |
| `component_items` | `item_id` |
| `work_centers` | `wc_id` |
| `bom_headers` | `bom_id` |
| `bom_items` | `bom_item_id` |
| `bom_alternatives` | `alt_id` |
| `item_suppliers` | `id` |
| `routings` | `routing_id` |
| `routing_operations` | `routing_op_id` |
| `routing_alternatives` | `id` |
| `routing_operation_dependencies` | `dependency_id` |
| `work_center_setup_matrix` | `setup_id` |

配置中的节点投影定义有 15 项，覆盖客户、供应商、交付 KPI、提前期、成品、组件、工作中心、产能、BOM 头、BOM 层级、替代物料、Routing、OperationTemplate、SetupTimeMatrix 和 SetupTransition。实际 Neo4j 中通用实体标签为 `BE04Entity`，具体实体另有专用标签；批次节点使用 `BE04LoadBatch`。配置中部分专用技术标签没有出现在当前标签统计中，不能仅因配置存在就认定已有实例。

配置文件声明 20 个关系映射键；其中部分关系由配置指定源字段/关系角色，部分条目的值为 `null`，其实际派生规则需要查看 `graph_plan.py`。当前数据库实际观测到 15 种关系类型、83 条关系。**不要把配置中 20 个关系映射条目直接等同于数据库实际有 20 种关系。**

#### 3.1.2 加载入口：`neo4j_load.py`

该入口的实际调用顺序（从当前上传代码可确认）：

1. `graph_plan.configuration(sources)` 读取图映射和来源资源 ID 配置，生成 `mapping_sha256`。
2. `mysql_plan.connect("GRAPH_SOURCE")` 建立来源 MySQL 连接。
3. `graph_plan.read_tables(...)` 读取映射定义的来源表。
4. `graph_plan.transform(...)` 转换为图节点/关系投影，并计算来源指纹。
5. 输出来源版本、B1 模型版本/摘要、映射摘要、来源指纹、节点/关系数量、表统计和异常。
6. 默认 `--dry-run` 只做转换和报告；`--check-target` 额外只读检查 Neo4j 目标。
7. 只有显式 `--execute`，并提供明确 `--sources` 与 `--target-database`，才进入 Neo4j 写入路径；写入账号默认与读取账号分离。

该入口不是一个任意 SQL/Cypher 导入器；来源和目标有明确的固定配置与安全检查。

#### 3.1.3 Neo4j 存储层：`neo4j_store.py`

当前上传代码确认：

- 只允许 `bolt://localhost`、`127.0.0.1` 或 `::1` 形式的本机连接地址；
- 数据库名称必须明确，不能是 `system`；
- 默认使用 READ_ACCESS；写入需显式切换 WRITE_ACCESS；
- 默认要求单独配置 BE04 Neo4j 写账号；只有显式 `--use-configured-account` 才允许使用配置账号写入；
- 读取目标数据库版本和约束，要求 `BE04Entity.instance_id` 与 `BE04LoadBatch.dataset` 唯一约束；
- 写入时先创建批次节点，再按标签/关系类型分批创建节点和关系；
- 写入完成前回读并比较节点、关系、属性和指纹；
- 已有图与新投影不一致时返回 conflict，不覆盖已有图；
- 同一投影再次运行时可返回 identical，不重复写入。

当前两条约束与该代码要求一致，因此**本轮不得再次运行约束创建脚本**。

#### 3.1.4 独立验证：`verify_neo4j.py`

该脚本调用与加载相同的 `prepare(...)` 流程：
- 重新读取 14 张 MySQL 来源表；
- 使用相同映射和来源资源 ID 生成预期图；
- 以 Neo4j READ_ACCESS 读取当前目标图；
- 比较批次、节点、关系、标签、属性、端点和内容摘要；
- 只有状态为 `identical` 才报告 `verified`。

它是后续验证当前图是否仍与源端一致的优先工具。它不执行 Neo4j 写入，但会读取 MySQL 来源数据。执行前必须确认 MySQL 只读账号和真实 C1 来源资源 ID。

#### 3.1.5 来源资源 ID：`neo4j_sources.example.json`

该文件提供 14 个 `be04-src-*` 示例来源 ID。它们只是配置示例，不是已核实的 A5/C1 正式资源 ID。后续执行 `verify_neo4j.py` 必须使用实际经 C1/A5 核实的资源引用配置；不能直接把 example 文件当正式资源清单。

#### 3.1.6 本地连接模板：`neo4j.env.example`

模板列出以下变量名：

- `BE04_MYSQL_HOST`
- `BE04_MYSQL_PORT`
- `BE04_MYSQL_GRAPH_SOURCE_USER`
- `BE04_MYSQL_GRAPH_SOURCE_PASSWORD`
- `NEO4J_URI`
- `NEO4J_DATABASE`
- `NEO4J_USER`
- `NEO4J_PASSWORD`
- `BE04_NEO4J_WRITE_USER`
- `BE04_NEO4J_WRITE_PASSWORD`

这里只记录变量名称，不记录真实值。源 MySQL 读取身份、Neo4j 读取身份和 Neo4j 写入身份应按最小权限分离。示例模板不代表当前本地 `.env` 已存在或变量已配置。

#### 3.1.7 唯一约束脚本：`neo4j_target_constraints.cypher`

该脚本包含两条唯一约束：
- `BE04Entity.instance_id`
- `BE04LoadBatch.dataset`

它们已在当前数据库中存在，当前只需记录，不要重复执行。

#### 3.1.8 `graph_plan.py`：BE-04 固定图转换算法

本轮已收到并审查 `graph_plan.py`。关键实现如下：

- 固定 B1 模型路径：`backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl`。
- 固定 TTL SHA-256：`e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`。
- 固定图映射版本：`be04-graph-v1`。
- 固定本体 IRI：`urn:enterprise-cognitive-platform:supply-chain#SupplyChainOntology`。
- 固定 14 张 MySQL 来源表及各自业务键。
- 来源总行数上限：`MAX_SOURCE_ROWS = 20_000`。
- `configuration()` 校验映射版本、源库、本体 IRI、TTL 文件路径、TTL 原始字节摘要和 14 张表定义；来源资源 ID 必须覆盖全部 14 张表、非空、唯一并符合格式。
- `read_tables()` 使用 MySQL `REPEATABLE READ`、`consistent_snapshot=True`、`readonly=True`；检查 14 张表的列名、列类型、可空性和唯一业务键，并检查读取行数是否在快照期间变化。
- `transform()` 对来源表列和业务键进行类型校验，生成节点、关系和问题清单。
- 转换逻辑包含明确的 `_build_bom()`、`_build_routings()`、`_build_setup()`，并非完全由 JSON 配置驱动的通用图 ETL 引擎。
- `InstanceGraph.fingerprint` 实际返回 `digest(nodes, edges)`，摘要覆盖转换后的图节点/边及其属性，不是对所有原始 MySQL 行的原始字节摘要。没有投影到节点/边的源字段、来源行数和非阻断 issue 不一定影响该图指纹。
- `provenance()` 为节点/边保存源数据库、源表、源业务键、来源资源 ID、B1 模型 IRI/版本/摘要、映射版本/摘要。

**定位结论：** `graph_plan.py` 是一个有明确范围、固定供应链 14 表、固定业务关系构造逻辑的 BE-04 数据准备/投影脚本。它适合作为历史图投影复现工具，不应被当作平台未来面向任意 B1 本体、任意新业务实体的通用数据加载引擎。其固定场景逻辑不等于平台运行时硬编码；但也不能拿它证明平台已有通用图 ETL 能力。

#### 3.1.9 `neo4j_load.py` / `neo4j_store.py` / `verify_neo4j.py`

- `neo4j_load.prepare()` 调用 `graph_plan.configuration()`、MySQL 只读读取和 `graph_plan.transform()`，将 `graph.fingerprint` 写入报告字段 `source_fingerprint`。
- 默认 `--dry-run` 只读取 MySQL 并转换；`--check-target` 才额外只读检查 Neo4j；只有显式 `--execute` 才进入 Neo4j 写入路径。
- 写入需要显式来源资源 ID 配置和目标数据库名称；写账号默认与读账号分离。
- `neo4j_store.session()` 只允许本机 Bolt URI、明确数据库、READ_ACCESS/WRITE_ACCESS 分离；默认检查 `BE04Entity.instance_id` 和 `BE04LoadBatch.dataset` 唯一约束。
- `neo4j_store.inspect()` 不只比较节点/关系数量，还检查批次、映射摘要、图投影指纹、节点 ID、标签、属性、边端点及最终图摘要。
- `verify_neo4j.py` 重新读取当前 MySQL 来源并重新执行同一投影，再只读比对当前 Neo4j 图；它验证的是当前投影结果与图数据库是否一致，不证明全部源表未映射字段均已进入图，也不替代 A5 正式 Mapping 审核。

#### 3.1.10 批次 `source_fingerprint` 与映射摘要的精确含义

源码给出的精确计算路径：

```python
# graph_plan.py
@property
def fingerprint(self):
    return digest(self.nodes, self.edges)

# neo4j_load.py
source_fingerprint=graph.fingerprint
```

因此，Neo4j 批次属性中的 `source_fingerprint` 应准确理解为 **BE-04 转换后图投影摘要**。它能够帮助确认同一映射下转换出的节点、关系和被投影属性是否一致，但不等于 14 张原始表全字段的源快照摘要。

映射摘要有另一个重要细节：

- `graph_plan.configuration()` 使用 `raw = path.read_bytes()`，随后 `sha256(raw).hexdigest()`。
- 它没有执行 CRLF/LF 换行规范化。
- 本轮上传的 `neo4j_mapping.json` 原始 CRLF 字节 SHA-256 为 `dc4375c83536b86db418dec8496a850d3ae6d24d689dfa5a62cea47b9c150841`。
- 同一文件将 CRLF 规范化为 LF 后 SHA-256 为 `f72c4017bd08fe0557e707aea60140b5b9ebea585b9a8d3be318f65a5352514c`，与 Neo4j 批次中的 `mapping_sha256` 一致。

这说明批次摘要对应上传映射文件的 LF 规范化内容；但由于代码按原始字节计算，后续 Codex 必须核对当前仓库实际 `neo4j_mapping.json` 的原始字节哈希和 Git 换行策略。不要在未核对仓库原文件前，宣称当前 CRLF 文件可以直接复现同一个批次摘要。

#### 3.1.11 来源资源 ID 和本地配置

`neo4j_sources.example.json` 中的 `be04-src-*` 仅是示例资源 ID。`graph_plan.configuration()` 要求 14 个唯一来源 ID，但并不验证这些 ID 已在当前 A5/C1 正式发布或授权。后续内容级复验必须使用真实经 A5/C1 核实的来源引用，不能直接使用示例值。

`neo4j.env.example` 中变量包括：

- `BE04_MYSQL_HOST` / `BE04_MYSQL_PORT`
- `BE04_MYSQL_GRAPH_SOURCE_USER` / `BE04_MYSQL_GRAPH_SOURCE_PASSWORD`
- `NEO4J_URI` / `NEO4J_DATABASE`
- `NEO4J_USER` / `NEO4J_PASSWORD`
- `BE04_NEO4J_WRITE_USER` / `BE04_NEO4J_WRITE_PASSWORD`

本轮只检查模板变量名，不代表当前真实 `.env` 已配置；报告和版本库不得记录秘密值。

#### 3.1.12 尚未提供的 BE-04 相关材料

本轮已补齐 `graph_plan.py`、`mysql_plan.py`、B1 TTL、`mysql_copy.py`、`verify_mysql.py`、`mysql_mapping.json` 和 `mysql_target_schema.sql`。仍需从当前有效仓库确认：

- `mysql.env.example`（仅模板，不含凭据）；
- BE-04 自动化测试目录及测试文件；
- B1 TTL 来源设计文档《供应链本体模型设计详细说明.md》；
- 当前 A5/C1 正式 Mapping/资源登记及其发布版本；
- 当前仓库中的全部 BE-04 文件原始字节哈希及路径，确认上传文件与当前仓库版本一致。

---

### 3.2 B1 TTL 本体模型的实际内容与核验

本轮已收到 `B1_supply_chain_ontology_v1.1.ttl` 原文件，并使用 RDF/Turtle 解析核验：

| 项目 | 核验结果 |
|---|---:|
| `owl:versionInfo` | `1.1.0` |
| `dcterms:modified` | `2026-11-17` |
| 核心业务实体类 | 11 |
| 全部 OWL/RDFS 类 | 28 |
| ObjectProperty | 54 |
| DatatypeProperty | 132 |
| 原始文件 SHA-256 | `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3` |

11 个核心业务实体：

1. `Customer`
2. `CustomerOrder`
3. `FinishedItem`
4. `WorkCenter`
5. `ProductionOrder`
6. `Operation`
7. `Inventory`
8. `BOMLevel`
9. `Supplier`
10. `Routing`
11. `ATPCommitment`

TTL 明确说明：
- B1 定义业务语义实体、属性、关系和基础 OWL/RDFS 公理；
- 不包含业务对象实例；
- 不包含 B2 指标计算公式、触发规则、业务约束、流程、决策逻辑和行动规则；
- 当前命名空间 `urn:enterprise-cognitive-platform:supply-chain#` 在文件注释中标为暂定命名空间，正式 URI/IRI 规范尚待确认；
- 源文档总览文字称 10 个核心实体，但详细清单列出 11 个；TTL 按 11 项清单建模并在注释中保留了该差异。

**重要结论：** B1 TTL 是语义模式定义，不是 Neo4j 实例图，也不是 MySQL 表结构。物理字段、表、节点和关系如何对应 B1 类/属性/关系，必须通过 A5 正式 Mapping 管理；历史 BE-04 JSON 不能替代 A5 权威。

---

### 3.3 历史 BE-04 图投影与 B1 TTL 的实际对应

#### 3.3.1 节点类映射覆盖

`neo4j_mapping.json` 有 15 种节点投影定义：

| 图投影类别 | Neo4j 标签 | B1 class IRI | 类型判断 |
|---|---|---|---|
| customer | Customer | Customer | 核心实体 |
| supplier | Supplier | Supplier | 核心实体 |
| lead_time | LeadTimeDef | LeadTimeDef | 值对象 |
| delivery | DeliveryKPI | DeliveryKPI | 值对象 |
| finished | FinishedItem | FinishedItem | 核心实体 |
| component | BE04Component | 无 | BE-04 技术扩展节点 |
| center | WorkCenter | WorkCenter | 核心实体 |
| capacity | CapacityModel | CapacityModel | 值对象 |
| header | BE04BOMHeader | 无 | BE-04 技术辅助节点 |
| bom_level | BOMLevel | BOMLevel | 核心实体 |
| alternative | AlternativeItem | AlternativeItem | 值对象 |
| routing | Routing | Routing | 核心实体 |
| template | OperationTemplate | OperationTemplate | 值对象 |
| matrix | SetupTimeMatrix | SetupTimeMatrix | 值对象 |
| transition | BE04SetupTransition | 无 | BE-04 技术辅助节点 |

当前图投影明确对应 6 个 B1 核心实体类（Customer、Supplier、FinishedItem、WorkCenter、BOMLevel、Routing）和 6 个 B1 值对象类；另外 3 个节点类别没有 `class_iri`，属于 BE-04 技术辅助节点。

B1 中另外 5 个核心实体类（CustomerOrder、ProductionOrder、Operation、Inventory、ATPCommitment）没有在当前 Neo4j 图投影中创建实例。`OperationTemplate` 是 B1 值对象，不等于核心实体 `Operation`。

这属于历史 BE-04 选择性图投影范围，不意味着 B1 本体定义不完整；但后续场景必须确认缺失实例由平台 MySQL 还是其他正式数据资源提供。

#### 3.3.2 关系映射覆盖

`neo4j_mapping.json` 配置 20 种关系类型，其中 13 项配置了 B1 ObjectProperty term，7 项 `null` 表示没有指定 B1 属性 IRI。

当前实际图中 15 种关系：
- 12 种有 B1 `property_iri` 对应；
- 3 种是无 B1 `property_iri` 的 BE-04 技术关系：`BE04_BOM_FOR_PARENT`、`BE04_HAS_LEVEL`、`BE04_SUPPLIED_BY`。
- 配置中另有若干关系没有在当前数据中生成，例如 `SETUP_MATRIX`、`BE04_TEMPLATE_PRECEDES`、`BE04_HAS_TRANSITION`、`BE04_FROM_ITEM`、`BE04_TO_ITEM`；需以当前图查询为准。

需特别审查的语义边界：

- `BE04_SUPPLIED_BY` 连接 `component_items` 与 `suppliers`；B1 `sourced_from` 的 domain/range 是 `BOMLevel → Supplier`，二者起点业务类型不同，不能仅因名称相近就映射为同一个 B1 属性。
- `BE04_BOM_FOR_PARENT` 和 `BE04_HAS_LEVEL` 通过 `BE04BOMHeader` 辅助节点表达 BOM 结构；不能不经语义审查就将其中任一边等同于 B1 `bom_ref` / `defined_by`。
- `BE04_TEMPLATE_PRECEDES`（如未来产生）连接的是 `OperationTemplate`，而 B1 `precedes` 的 domain/range 是 `Operation → Operation`，不是天然等价关系。
- BE04 图中的技术边可在图数据库内部保留，但若要作为平台认知资产关系供 A4/B3/D 消费，需要 A5 对应的正式 Mapping/关系语义决策。

#### 3.3.3 属性映射边界

`graph_plan.InstanceGraph.node()` 为具有 B1 类的节点写入 `class_iri`，但节点属性字段由 `neo4j_mapping.json` 的字段名直接写入 Neo4j properties；代码没有为每一个节点属性单独写入 `property_iri`。关系边则在 mapping term 非空时写入 `property_iri`。

本轮对字段名与 TTL DatatypeProperty 做了核对：
- 大多数映射字段名能够在 TTL 中找到同名 DatatypeProperty；
- `component_items.base_unit` 在当前 TTL 中没有同名 DatatypeProperty；
- `work_center_setup_matrix.setup_time_hours` 在当前 TTL 中没有同名 DatatypeProperty；
- `component`、`header`、`transition` 三类节点没有 B1 `class_iri`。

这些是需要 A5/B1 专业审查的语义映射缺口，不应由 Codex 自动添加 TTL 属性或把字段映射到看起来相似的属性。当前 BE-04 图投影是属性图加 `class_iri`/部分关系 `property_iri` 的投影，不是将整个 TTL 和全部实例直接转换为 RDF 三元组。

---

### 3.4 MySQL 七表离线 ETL：源码与当前环境的对应

本轮已收到并检查：
- `mysql_mapping.json`
- `mysql_target_schema.sql`
- `mysql_plan.py`
- `mysql_copy.py`
- `verify_mysql.py`
- BE-04 `README.md`

#### 3.4.1 设计范围

固定来源和目标：

- Source：`ontology_demo_database`
- Target：`cognitive_platform_data`
- Mapping version：`be04-mysql-v1`

七张被选择性复制的表：

| 表 | 业务键 | 主要内容 |
|---|---|---|
| `inventory` | `inventory_id` | 物料/工厂/库位库存快照、现货、在途、预留、可用量、更新时间、来源 |
| `inventory_inbound` | `inbound_id` | 在途来源单据、物料、预计到货日期、数量、状态 |
| `purchase_orders` | `po_id` | 采购订单、供应商/物料、数量、预计到货和状态 |
| `work_center_calendar` | `calendar_id` | 工作中心逐日可用、维护和加班工时 |
| `work_center_shifts` | `shift_id` | 工作中心班次时间和适用工作日 |
| `work_center_maintenance_schedule` | `maintenance_id` | 工作中心维护时间窗口、类型和状态 |
| `atp_commitments` | `commitment_id` | ATP 承诺版本、承诺日期、风险、快照、实际交付和偏差 |

`mysql_mapping.json` 对每张表明确记录业务键、字段清单、时间字段和源/目标 `CREATE TABLE` DDL SHA-256。该 ETL 对这 7 张表执行同名表、同名列的技术复制，并不是原始库所有 25 张表到平台库所有业务数据的一一映射，也不是业务语义对应关系的完整规范。

#### 3.4.2 执行和校验机制

- `mysql_plan.connect()` 只允许本机 `localhost`/`127.0.0.1`/`::1` 端点；Source 和 Target 使用不同角色变量。
- `inspect_source()` 使用 `REPEATABLE READ`、一致性快照和只读事务。
- 检查源/目标数据库、MySQL Server UUID、账号身份、固定表集合和 `SHOW CREATE TABLE` 摘要。
- `snapshot()` 按业务键排序，分别计算行数、业务键摘要和整行数据摘要；十进制保留精度，时间列以 MySQL 原生文本读取。
- 默认 `mysql_copy.py` 是 dry-run；未配置目标只读账号时，可能只检查 Source 并报告 `target_not_checked`，退出码 0 不等于目标端已核验。
- `mysql_copy.py --execute` 仅在目标 7 张表全部为空时执行插入；若目标已与来源完全一致，报告 `identical`；若目标部分有数据或数据不同，报告 conflict 并停止，不做 UPSERT、不覆盖、不增量合并。
- 写入路径先获取 MySQL 命名锁、锁定目标读取、插入后重新核对行数/键摘要/数据摘要，事务提交；失败回滚。
- 默认拒绝 Source 和 Target 使用同一数据库账号，除非显式传入 `--allow-shared-account`。
- `verify_mysql.py` 使用两端只读连接和独立快照，要求两端位于同一 MySQL `server_uuid`，比较七张表全部行数据摘要；不执行写入。
- 该设计与用户当前“同一个 MySQL 实例、两个独立数据库”的环境方向一致。

#### 3.4.3 DDL 安全说明

`mysql_target_schema.sql`：
- 以 `CREATE DATABASE cognitive_platform_data ...` 创建目标数据库；
- 创建七张目标表；
- 没有 `IF NOT EXISTS`；
- 不包含自动覆盖现有表的 DROP/TRUNCATE，但在已存在数据库/表上重跑会因对象已存在而失败；
- README 将其定位为需单独授权的 G-MYSQL-LOAD 显式建库建表脚本。

**当前 `cognitive_platform_data` 已存在且已有 7 张表，因此不要再次运行 `mysql_target_schema.sql`。** 应先使用只读 `verify_mysql.py` / dry-run 检查实际 DDL 和数据；若结构与 mapping 不符，再形成专门迁移方案，不能重放初始化脚本。

#### 3.4.4 当前已知表数与 ETL 对照

用户提供的当前行数：

| 表 | `ontology_demo_database` | `cognitive_platform_data` |
|---|---:|---:|
| `inventory` | 9 | 9 |
| `inventory_inbound` | 2 | 2 |
| `atp_commitments` | 2 | 2 |
| `purchase_orders` | 未提供本次行数 | 2 |
| `work_center_calendar` | 未查 | 未查 |
| `work_center_shifts` | 未查 | 未查 |
| `work_center_maintenance_schedule` | 未查 | 未查 |

两库已确认存在同一七表集合；当前行数只能说明部分表计数相同，不能证明字段值一致。必须运行只读 `verify_mysql.py` 并核验 DDL 哈希后才能确认七表 ETL 数据一致。

#### 3.4.5 用户的双数据库架构理解与代码实际行为

用户已确认：
- `ontology_demo_database` 是模拟 ERP/原始业务系统数据源；
- `cognitive_platform_data` 是平台关系型数据层；
- 两者共享同一个 MySQL 实例，但逻辑数据库独立；
- 平台数据通过离线 ETL 复制或加工；
- 不要求对原始库与平台库建立全量业务语义一一对应关系。

本次源码审查补充：当前 BE-04 七表 ETL 对选定七张表确实定义了技术层面的字段复制映射，并要求复制后内容摘要一致。这只是这七张表的特定 ETL 合同，不应扩大解释成平台所有原始数据与平台数据必须逐表逐行对应。

平台 MySQL 与 Neo4j 若要在同一业务场景中共同表达某个业务实体，则仍需要稳定的业务语义身份/引用，并由 A5 Mapping 和 C1 资源能力组织访问；这与“原始库到平台库不需要业务语义一一对应”不是同一个问题。

---

### 3.5 当前两条数据准备路径

| 路径 | 来源 | 目标 | 数据范围 | 当前脚本 |
|---|---|---|---|---|
| 关系型平台 ETL | `ontology_demo_database` | `cognitive_platform_data` | 7 张交易/库存/产能相关表 | `mysql_copy.py` / `mysql_mapping.json` / `mysql_target_schema.sql` / `verify_mysql.py` |
| BE-04 图投影 | `ontology_demo_database` | Neo4j `neo4j` | 14 张主数据、BOM、供应关系、工艺结构等表 | `neo4j_load.py` / `neo4j_mapping.json` / `graph_plan.py` / `neo4j_store.py` / `verify_neo4j.py` |

原始数据库当前共有 25 张表。按两条历史脚本的范围，14 张图投影来源表 + 7 张关系型 ETL 来源表 = 21 张；原始库中还有 `customer_orders`、`production_orders`、`operations`、`operation_dependencies` 4 张表未纳入这两条历史加载范围。

这不是自动判定的错误：应按后续业务场景决定这些交易/生产事实是否需要进入平台 MySQL。若需要，它们应作为新的平台关系型数据准备范围，经 A5/C2 语义映射后访问；不应为了“表数完整”而全部复制。

---

### 3.6 对当前 B1 核心实体实例覆盖的初步判断

按当前 B1 TTL 与两条历史数据加载范围：

| B1 核心实体 | 当前候选物理实例位置 | 现状 |
|---|---|---|
| Customer | Neo4j | 已有图投影 |
| CustomerOrder | 原始 MySQL 有表；平台 MySQL ETL/Neo4j 图投影未包含 | 平台实例路径缺口 |
| FinishedItem | Neo4j | 已有图投影 |
| WorkCenter | Neo4j；平台 MySQL 也有工作中心日历/班次等辅助事实 | 部分覆盖 |
| ProductionOrder | 原始 MySQL 有表；两条平台加载范围均未包含 | 平台实例路径缺口 |
| Operation | 原始 MySQL 有表；图投影的 `OperationTemplate` 是值对象，不是 Operation | 平台实例路径缺口 |
| Inventory | 平台 MySQL | 有表和记录，语义/实际数据待核验 |
| BOMLevel | Neo4j | 已有图投影 |
| Supplier | Neo4j | 已有图投影 |
| Routing | Neo4j | 已有图投影 |
| ATPCommitment | 平台 MySQL | 有表和 2 条记录，场景覆盖待核验 |

这是基于当前两个历史加载脚本范围的初步覆盖矩阵，不代表 A5 已正式发布所有映射，也不排除其他平台存储中有额外实例。

---

### 3.7 对 A05 / A06 / A07 / B3.2 场景的数据含义和缺口提示

| 场景 | 已有数据基础 | 需要重点核验/补充 |
|---|---|---|
| A05 OTD | 原始 MySQL 有 `customers` 4、`customer_orders` 4、`atp_commitments` 2；平台 MySQL 有 `atp_commitments` 2，但没有 `customer_orders`/`customers` 表；Neo4j 图投影有 Customer，但没有 CustomerOrder | 若通过平台 Ontop 计算 OTD，需确认订单、承诺版本、实际交付日期、客户分层等所需事实在平台访问路径上是否齐备；当前 2 条 ATP 记录不能证明已覆盖 24/30 样例或全部统计切片。 |
| A06 时点可用库存 | 平台 MySQL 有 `inventory` 9、`inventory_inbound` 2；原始库同名表也是 9、2；`inventory` 包含 `on_hand_qty`、`in_transit_qty`、`reserved_qty`、`available_qty`，另有 `inventory_inbound.quantity` 明细 | 必须检查实际行、业务键、工厂/物料/库位、单位、观察时点、状态和完整性；特别避免把库存快照 `in_transit_qty` 与 `inventory_inbound` 明细重复相加。当前表结构没有独立 reservation 明细表，`reserved_qty` 是库存记录字段，是否足以表达预留业务口径需确认。 |
| A07 CR-03 替代料 | 原始库有 `bom_headers` 3、`bom_items` 8、`bom_alternatives` 1、`component_items` 6、`suppliers` 5；Neo4j 有 BOMLevel 8、AlternativeItem 1、BE04Component 6、Supplier 5 等历史投影 | 图中已有替代批准状态和替代比例候选数据，但尚未确认四类证据全部具备：批准及适用、换算库存、质量认证、客户合同。当前图映射未投影客户 `contract_terms`，也未见独立质量认证实例；必须查源数据及正式 B3/B2 资产，不得仅凭 AlternativeItem 节点认定 CR-03 可执行。 |
| B3.2 物料齐套综合分析 | Neo4j 有 BOM、物料、供应商、Routing、工序模板和工作中心关系；平台 MySQL 有库存、在途、ATP、采购订单和工作中心相关表 | 当前平台路径未加载 CustomerOrder、ProductionOrder、Operation；需要判断订单需求和生产执行事实是否应加入平台 MySQL，Neo4j 提供 BOM/供应/工艺上下文。共同场景需通过稳定业务实体引用和 A5 Mapping 组合两种数据路径。 |

固定场景数据（例如库存 140、缺口 20、OTD 80%）是独立验收预期，不代表当前数据库已经有相同事实。后续必须先只读检查真实行内容，再决定最小 ETL/Seed 补充。

## 4. 与 B1 / A5 / C1 的架构关系

1. B1 TTL 是不含业务实例的业务语义本体模型；本轮已核验其原始文件摘要与 BE-04 映射声明一致。
2. Neo4j 保存选择性图实例和关系，不是 B1 TTL 的替代物。
3. 历史 `neo4j_mapping.json` 是 BE-04 专项图投影配置，不等同于 A5 当前正式 Mapping 记录。
4. A5 是 Mapping 业务权威；C1 管理数据资源登记和专业图访问；C2 管理关系型受控语义访问。C1/C2 不得建立第二套 Mapping 权威。
5. 关系型目标访问路径：`F → D → C2 → Ontop → cognitive_platform_data`。
6. 图数据目标访问路径：`F → D → C1 → Neo4j`。
7. BE04 技术标签/关系不能仅因名字相近就自动等同 B1 类/属性/关系；需要 A5 正式 Mapping 审核。
8. B1/B2/B3 专业资产权威与 Neo4j 图实例存储分开。图中有 `AlternativeItem`、BOM 关系，不等于 CR-03 规则或 B3 替代方案方法已经作为正式知识资产发布。
9. 用户确认的双 MySQL 结构是一个 MySQL 实例、两个独立数据库。原始库到平台库不要求全量业务语义一一对应；当前七表 ETL 的技术字段映射仅是这七张表的特定离线复制规则。
10. 平台 MySQL 和 Neo4j 若要在同一查询/分析中共同提供同一业务实体的事实与关系，仍需通过稳定业务身份、B1 语义和 A5 Mapping 建立可验证引用；这不等于要求原始库和平台库建立一一对应关系。

## 5. 当前已确认 / 未确认状态

| 项目 | 状态 |
|---|---|
| MySQL 单实例、两个目标数据库存在 | `CONFIRMED`（用户 Workbench 查询） |
| `ontology_demo_database` 25 张表 | `CONFIRMED` |
| `cognitive_platform_data` 7 张表 | `CONFIRMED` |
| 两个库的部分关键表行数 | `CONFIRMED`（仅用户已查询的表） |
| MySQL 七表 ETL 源码/映射/目标 DDL | `INSPECTED`（本轮上传文件） |
| MySQL 七表实际 DDL 哈希与 `mysql_mapping.json` 一致 | `NOT_VERIFIED` |
| MySQL 七表 Source/Target 实际行数据指纹一致 | `NOT_VERIFIED`（尚未运行 `verify_mysql.py`） |
| MySQL Source/Target 使用同一 server_uuid | `CONFIRMED`（Workbench 实例信息；脚本运行时仍应复核） |
| MySQL 只读账号实际认证和 grants | `NOT_VERIFIED` |
| Neo4j 两个 Docker 容器及数据卷 | `CONFIRMED` |
| `manufacturing-neo4j` 发布 7474/7687 并供 Browser 访问 | `HIGH_CONFIDENCE` |
| Neo4j 版本 5.26.32 Community | `CONFIRMED` |
| Neo4j 68 节点、83 关系、15 标签、15 关系类型 | `CONFIRMED` |
| Neo4j 两条唯一约束 | `CONFIRMED` |
| BE04LoadBatch 实际属性 | `CONFIRMED` |
| B1 TTL 原始文件 SHA 与映射声明一致 | `CONFIRMED` |
| 批次 mapping_sha 与当前上传映射文件 LF 规范化哈希一致 | `CONFIRMED`；运行时原始字节哈希需核对当前仓库文件 |
| 批次 source_fingerprint 与历史 BE-04 图投影摘要一致 | `HIGH_CONFIDENCE`；该字段实际为转换后 nodes/edges 摘要 |
| 当前图与当前 MySQL 源端逐节点/逐边内容一致 | `NOT_VERIFIED`（尚未运行 `verify_neo4j.py`） |
| BE04 历史图映射等同 A5 正式 Mapping | `NOT_CONFIRMED` |
| A5/C1 正式资源 ID 和 Mapping 发布版本 | `NOT_VERIFIED` |
| Ontop 真实连接 `cognitive_platform_data` | `NOT_VERIFIED` |
| C2 新 FactPorts 真实来源装配 | `BLOCKED/NOT_VERIFIED`（依赖来源和 G 证据） |
| Neo4j `romantic_dijkstra` 的用途和数据归属 | `NOT_VERIFIED` |

## 6. 后续独立验证前置

当前 Browser 的版本、标签、关系、约束和批次属性查询已经完成，无需重复执行原查询。

下一步如需验证历史图内容，应按以下顺序：

1. 在当前有效团队仓库中确认 BE-04 脚本真实路径，并将本轮上传文件与仓库文件计算 SHA-256 比较。
2. 确认当前仓库 `B1_supply_chain_ontology_v1.1.ttl` 的 SHA-256 与 `e30820...` 一致。
3. 确认 MySQL `ontology_demo_database` 只读账号可用，并核验目标表结构与 14 张图来源表一致。
4. 取得真实 A5/C1 来源资源 ID，不使用 `neo4j_sources.example.json` 的 `be04-src-*` 示例 ID。
5. 确认 Neo4j 只读账号和 `.env` 配置实际指向 `manufacturing-neo4j` 的 `localhost:7687`、数据库 `neo4j`。
6. 运行 `verify_neo4j.py`；它会重新读取 MySQL 来源、重新生成 BE-04 图投影并只读比对 Neo4j。
7. 若结果不是 `identical/verified`，先区分源数据变化、TTL/映射版本差异、来源资源 ID 差异、换行导致的 mapping SHA 差异或图内容变化；不得自动重新加载。

对于 MySQL 七表 ETL：
1. 核对当前两个库的 `SHOW CREATE TABLE` 摘要与 `mysql_mapping.json` 预期 SHA-256。
2. 配置 Source 只读账号和 Target 只读账号；默认不使用同一个账号。
3. 先执行 `mysql_copy.py --dry-run`，确认目标端比较状态；若需独立数据一致性结论，再运行 `verify_mysql.py`。
4. 只有在目标 7 表全部为空、实例/结构/账号条件满足且获得专门 G-MYSQL-LOAD 授权时，才考虑 `mysql_copy.py --execute`。当前目标库已有数据，不能直接执行。
5. 不运行 `mysql_target_schema.sql`，因为 `cognitive_platform_data` 已存在且已有 7 张表；该 SQL 是一次性建库建表 DDL。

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

1. 保留当前 `manufacturing-neo4j` 图数据，不重新加载、不删除 Volume；`romantic_dijkstra` 继续保持未确认用途状态，不停止、不删除。
2. 优先完成只读 `verify_mysql.py` 和 `verify_neo4j.py` 的运行前置：账号、真实来源资源 ID、Schema 哈希和当前仓库文件哈希。
3. 不要求原始 MySQL 与平台 MySQL 建立全量业务语义一一对应；按场景确定平台数据层需要哪些交易事实。当前 BE-04 七表 ETL 只覆盖其映射文件声明的七表。
4. 对 A05/A06/A07/B3.2，先只读查看实际行和字段，不立即补数据：
   - A05：平台库缺 `customer_orders`/`customers`，ATP 只有 2 行；确认 OTD 结果直读或计算所需事实。
   - A06：`inventory` 与 `inventory_inbound` 同时包含在途相关字段/事实，先确定唯一口径，避免重复计算；固定 140/20 需按实际业务键、单位和时间补足。
   - A07：Neo4j 有 BOM/AlternativeItem 基础，但质量认证和客户合同证据尚未确认。
   - B3.2：Neo4j 有 BOM/供应/工艺结构，平台 MySQL 有库存/在途/ATP/采购订单；CustomerOrder、ProductionOrder、Operation 当前未进入两条平台加载范围。
5. B1 TTL 当前 11 个核心实体中，历史图投影明确覆盖 6 个；平台 MySQL 有 Inventory 和 ATPCommitment 候选实例；CustomerOrder、ProductionOrder、Operation 的平台实例路径需后续设计确认。
6. 由 A5 审查历史图映射中技术边、未映射属性和 BE04 技术辅助节点；不要把 `BE04_SUPPLIED_BY` 直接映射成 B1 `sourced_from`。
7. MySQL/Neo4j 两条数据访问路径真实验证后，再进入第二大步的业务场景数据和 B1/B2/B3 专业资产补齐。
8. 本轮没有写入数据库、没有执行加载、没有创建约束、没有修改 Docker Volume、没有修改正式基线。

## 9. v1.1 更新记录

- 更新日期：2026-12-10
- 新增当前 Browser 版本：Neo4j Kernel 5.26.32 Community。
- 新增 15 种节点标签及其计数。
- 新增 15 种关系类型及其计数（合计 83）。
- 新增两条唯一约束：`BE04Entity.instance_id`、`BE04LoadBatch.dataset`。
- 明确标签计数允许重叠，标签计数总和不能当作去重节点总数。
- 明确批次属性查询实际返回行尚未提供，历史源指纹仍未核验。
- 未修改或删除任何 Neo4j 数据、容器、Volume、约束或配置。


## 10. v1.2 更新记录与批次核验结论

- 更新日期：2026-12-10。
- 新增 `BE04LoadBatch` 实际属性：
  - `dataset=be04-supply-chain`
  - `batch_id=300edcc0-1f74-423b-9be6-7772443db937`
  - `loaded_at_utc=2026-11-20T10:55:02.291655+00:00`
  - `mapping_sha256=f72c4017bd08fe0557e707aea60140b5b9ebea585b9a8d3be318f65a5352514c`
  - `source_fingerprint=929fff7e4edf63621dbac101f059e1a21559679836624621db100ae05ec82b2d`
- 新增 `neo4j_mapping.json` 与批次 `mapping_sha256` 的 LF 规范化哈希核验。
- 新增批次 `source_fingerprint` 与历史 BE-04 源指纹的匹配结论。
- 新增 BE-04 脚本链路、配置文件、TTL 锚点、来源表/业务键、节点投影和关系配置说明。
- 明确 MySQL 七表 ETL 与 Neo4j 14 表图投影是两条不同的数据准备流程。
- 当时 `graph_plan.py`、`mysql_plan.py`、MySQL ETL 映射/DDL/执行脚本和 B1 TTL 原文件尚未收到；已在 v1.3 中补齐并检查。
- 本次只更新文档，没有运行加载、约束创建或数据库写入。

## 11. 关键脚本与配置文件指纹

以下 SHA-256 根据本轮收到的文件计算。`neo4j_mapping.json` 同时记录原始 CRLF 字节哈希和 LF 规范化哈希；批次 `mapping_sha256` 对应 LF 规范化哈希。

| 文件 | SHA-256 / 说明 |
|---|---|
| `neo4j_mapping.json`（LF 规范化） | `f72c4017bd08fe0557e707aea60140b5b9ebea585b9a8d3be318f65a5352514c` |
| `neo4j_mapping.json`（上传文件原始 CRLF 字节） | `dc4375c83536b86db418dec8496a850d3ae6d24d689dfa5a62cea47b9c150841` |
| `neo4j_load.py` | `5afe012d750cee4fab75c34c1e5c869cc8e52ba6e4e1cf79b9e779e6f3ef6063` |
| `neo4j_store.py` | `f35b03c632fe7ee4ed4e441afcb839ba555f8b4ae08b71893aa4dde8a59d3e52` |
| `verify_neo4j.py` | `94a64cf342d6e5a1c1d9feca76df8152c0f205d484c9bc77f1bc4f18ecd4577b` |
| `neo4j_sources.example.json` | `e271ac826069244081f22610f1377115bcefc3638727f0abfa39ea09fd126359` |
| `neo4j.env.example` | `0061c13b0cea29988c0cc4b64de7988e111fae05a13ca001211717e4d2af8de5` |
| `neo4j_target_constraints.cypher` | `97eda22e6454b61b503041a52e346572ae3c8e9f503e882f2b2b29422cde444d` |
| BE-04 `README.md` | `079e0dffa2d973c1a8f758e94b6cc7af037f4e7e3b483366f120921dd604d1c4` |
| B1 TTL（本轮已对原始文件实测，且与映射声明一致） | `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3` |

## 12. 仍需从当前团队仓库确认的材料

本轮已收到并检查以下源码/模型文件：
- `graph_plan.py`
- `mysql_plan.py`
- `B1_supply_chain_ontology_v1.1.ttl`
- `mysql_copy.py`
- `verify_mysql.py`
- `mysql_mapping.json`
- `mysql_target_schema.sql`

仍需从当前有效仓库确认：
1. `mysql.env.example`（仅模板，不含凭据）。
2. `scripts/data_prep/be04/tests/` 下的 BE-04 测试及其固定预期。
3. B1 TTL 来源设计文档《供应链本体模型设计详细说明.md》。
4. 当前 A5/C1 正式 Mapping、资源登记、版本发布和权限配置的真实代码/数据证据。
5. 当前仓库中的所有 BE-04 文件原始字节哈希和实际路径，确认本轮上传副本是否与团队仓库一致。
6. `romantic_dijkstra` 容器的数据用途和所属项目（只读核验）。

本轮上传文件未携带仓库相对路径元数据，因此文件在当前仓库中的真实路径应由 Codex 只读定位；不要直接覆盖团队仓库文件或将上传副本当成当前 HEAD 的证明。

## 13. v1.3 更新记录与文件指纹

### 13.1 本轮更新内容

- 更新日期：2026-12-10。
- 补充 `graph_plan.py` 的实际转换、14 张表校验、业务键、快照、行数限制、节点/关系构造和图指纹计算。
- 纠正 `source_fingerprint` 的技术含义：它是转换后 nodes/edges 的图投影摘要，不是原始 MySQL 全表原始数据摘要。
- 补充 `mapping_sha256` 对原始字节敏感的事实，说明 LF/CRLF 需要与当前仓库实际文件复核。
- 补充 B1 TTL 原文件实际 SHA-256 与映射声明一致的核验结果。
- 补充 B1 的 11 个核心类、28 个总类、54 个 ObjectProperty、132 个 DatatypeProperty。
- 补充 BE04 节点类/值对象/技术辅助节点与 B1 的覆盖差异。
- 补充 20 个关系配置、B1 属性 IRI 映射、未映射技术边及 `sourced_from` 语义差异。
- 补充 `mysql_mapping.json`、`mysql_target_schema.sql`、`mysql_plan.py`、`mysql_copy.py`、`verify_mysql.py` 的七表 ETL 实际机制。
- 明确七表 ETL 只做选定表的技术字段复制，不代表原始库与平台库需要全量业务语义一一对应。
- 补充当前 A05/A06/A07/B3.2 场景的数据覆盖缺口。
- 修正已完成的 Browser 查询不再列为待执行项。
- 本次只更新文档和分析，没有执行任何 MySQL/Neo4j 写入、加载、DDL、约束创建或 Docker 操作。

### 13.2 本轮收到文件 SHA-256

| 文件 | SHA-256（上传文件原始字节） |
|---|---|
| `graph_plan.py` | `7c8928ed2186e63a3f9c215acdf342071b9f0e1b88ecd6ad692ccc4b61e6ab85` |
| `mysql_plan.py` | `c324e0072397f18f545f890e8d39035907b26ae0f9e9969bdaae10df6ebe3db1` |
| `B1_supply_chain_ontology_v1.1.ttl` | `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3` |
| `mysql_copy.py` | `87ea7546f71c3f5d2e9c26eb6141f52cf22b053abb4a6f808ca792a95552035d` |
| `verify_mysql.py` | `ebf01355c2b8598363bd9533d02cf8169d8dc5926549b9e54cf0b3d1fd52128e` |
| `mysql_mapping.json` | `c4220fed8c38c012fbdbdafd5e9d253f51b98ded18da6422bd0742ee26ddc22c` |
| `mysql_target_schema.sql` | `9012629ebe8452ba902d148461e56e8a3f0801d469fe554a4e413b7e574a93d7` |
| `neo4j_load.py` | `5afe012d750cee4fab75c34c1e5c869cc8e52ba6e4e1cf79b9e779e6f3ef6063` |
| `neo4j_store.py` | `f35b03c632fe7ee4ed4e441afcb839ba555f8b4ae08b71893aa4dde8a59d3e52` |
| `neo4j_mapping.json`（原始 CRLF） | `dc4375c83536b86db418dec8496a850d3ae6d24d689dfa5a62cea47b9c150841` |
| `neo4j_mapping.json`（CRLF→LF 后） | `f72c4017bd08fe0557e707aea60140b5b9ebea585b9a8d3be318f65a5352514c` |
| `neo4j_sources.example.json` | `e271ac826069244081f22610f1377115bcefc3638727f0abfa39ea09fd126359` |
| `neo4j.env.example` | `0061c13b0cea29988c0cc4b64de7988e111fae05a13ca001211717e4d2af8de5` |
| `neo4j_target_constraints.cypher` | `97eda22e6454b61b503041a52e346572ae3c8e9f503e882f2b2b29422cde444d` |
| BE-04 `README.md` | `079e0dffa2d973c1a8f758e94b6cc7af037f4e7e3b483366f120921dd604d1c4` |

### 13.3 当前文件使用限制

- 上表哈希用于确认本轮 ChatGPT 实际审阅的文件内容；Codex 必须与当前团队仓库实际文件哈希比较后，才能认定它们就是当前有效版本。
- `neo4j_mapping.json` 的历史批次摘要为 LF 规范化值，但代码对原始 bytes 求哈希；实际仓库换行方式需核验。
- B1 TTL 摘要与映射声明完全一致。
- 任何历史脚本都不自动成为当前正式平台导入机制；A5/C1 正式 Mapping 仍须独立确认。

本记录是 T04 环境和 BE-04 历史数据技术档案，不修改正式项目基线，不冻结公共 API/Schema，也不代表 MySQL/Neo4j 两条真实数据访问链路或端到端验收已经通过。
