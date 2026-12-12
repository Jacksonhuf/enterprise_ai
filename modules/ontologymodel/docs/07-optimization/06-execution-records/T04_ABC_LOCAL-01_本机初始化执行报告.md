# T04 ABC LOCAL-01 本机初始化执行报告

2026-12-11 17:14:13（Asia/Shanghai）｜状态 **VERIFIED / PASS**

工作树 `C:/enterprise-cognitive-platform`、分支 `codex/t04-abc`、HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`。G1–G4 已审阅。用户授权本任务，并明确 ONTOEXEC 旧订单及 SQLite 样板不纳入迁移。已收到认证预检并核对对象范围。

| 验收项 | 实际结果 |
| --- | --- |
| 离线包 | **PASS**。1.0.0 的 22 个文件重新生成后逐字节一致，清单 SHA-256 `3d49ed209c43e513714be3bc9615c130562a9b6390facaf9d68c4d5080826125`。 |
| MySQL 范围 | **PASS**。认证确认 8.4.11、3306、小写模式 1、UUID 摘要 `6b9d0cbbf615`。25/7 张 InnoDB 基表均匹配批准名单。正式管理库未出现。预检可见范围内未发现外键、依赖视图、触发器、例程或事件。 |
| 图对象范围 | **PASS**。专用 `manufacturing-neo4j` 容器使用 `manufacturing_neo4j_data:/data`，认证库名为 `neo4j`。67 个旧实体、1 个已知标记、83 条旧内部边。外部节点、新命名空间节点和跨边界边均为 0；旧唯一约束保留。 |
| 凭据入口 | 首轮预检通过。17:02:48 和 17:04:58 两次在 Neo4j 登录收到 `AuthError`。随后用户在同一端点的 Neo4j Browser 验证凭据，再次执行，两端认证均通过。 |
| 消费者及影响 | **PASS**（代码与仓库结构核对）。旧 BE-04、BE-05、旧 C2 seed 和源/事实库有直接关联。ONTOEXEC 的旧订单、旧字段以及 SQLite 由独立供给文件/转换路径维护，本次保留。Go/ONTOEXEC 仍有真实 A4/C2 HTTP 客户端，当前部署和现行配置依赖待实际核查。新版 ATP 旧风险/解释链、工单/工序/BOM 旧键和其他旧字段的调整需旧直连所有者确认。 |
| 备份及恢复 | Neo4j 离线 dump **PASS**，38 个归档条目，由同镜像 `load --info` 检查，原容器恢复启动。归档 59,721 字节，SHA-256 `a781b7a94ae76ccef41b67025f892d2d9fcee546e63b0e86907c06c2df3819a9`。MySQL 源 25 表和事实 7 表的档案均通过对象名单、完整标记和哈希检查。来源归档哈希 `2a7dc1a59bcb6866373f45d0834b8528565a6f4abfcd891fb6291c2b7e644a3b`，事实归档哈希 `4f0b900f97304ee45e296a2db613bc904026b5e1895ae691f3cb39e90fb2fa5e`。已实际用于本次两库恢复，恢复后名单和 25/7 表数符合。 |
| 实际装载与数据验收 | **PASS**。正式管理库沿用本轮执行的 17 个迁移，核对 29 表、166 列、19 个具名及自动命名的 `CHECK`、主键和外键。源库 31 表/392 行，事实库 11 表/226 行。两库读取实表定义、键和完整内容，共有表逐行一致。专用 Neo4j 数据库 `neo4j` 回读 137 个新版节点、227 条关系，逐项验证 ID、端点、标签、属性及与 MySQL 同源的投影。旧 BE-04 批次已由批准的范围替换，提交后再次回读。 |
| 后续发布 | B 资产发布、Ontop 激活、FactPorts 与实际 D/F/G **NOT_RUN**，交接到 LOCAL-02。 |

主要命令：`git rev-parse HEAD --show-toplevel`、`git status` 和 `initialize check --output scripts/initialization/supply_chain/package` 退出 0。认证预检 SQL/Cypher 已由本机对话框执行。Neo4j 的 `stop`、`neo4j-admin database dump`、`database load --info` 和 `start` 全部成功。隔离归档辅助容器提示无法解析自身主机名，归档和归档信息均核验通过。

第一次实际导入后，校验器遗漏 `b1_reference.edge_digest BINARY(32)` 和 `c1_source.port SMALLINT UNSIGNED`，触发两库恢复，管理库保留。第一次续跑又因漏计 MySQL 自动命名的 `CHECK` 停在只读预检。修正两处校验后，最后一次续跑复用已验证的管理库，生成新 MySQL 备份、装载并读回通过。两次恢复路径的输出与最终验收分开留存。

最终执行日志 SHA-256 `346b472bf2c8299d8bd8f2a2e0ee83a5e626b4cd8588c2f2ad0b40310f0d88f0`，记录 `stage=VERIFIED`、`status=PASS`、`management=REUSED_VERIFIED`。原备份和续跑备份均保留在本机专用备份目录，最后一轮 MySQL 归档置于 `mysql-retry-ykkk4g3l` 目录。源归档 SHA-256 `5d1e19ea2701287ab383bf682e6a2a678e07aae07f96828fd3feef1208b42206`（57,551 字节），事实归档 SHA-256 `59cb66ef0536d149fe1f1dfa2ed8ce6af8c01b48c3ba40c76699f68cc0bb402d`（19,559 字节），归档重新计算的哈希均匹配。

本次更新初始化 README、CHANGELOG、CURRENT_STATE 和 ABC 模块基线状态索引，新增结构预检、白名单、恢复方案、执行对话框和验收。平台代码、D/E/F/G、运行配置、历史试验库及 ONTOEXEC 旧订单和 SQLite 样板未改。管理库结构已部署，正式应用接入与专业资产生效待 LOCAL-02。

[读回验收证据](T04_ABC_LOCAL-01_已验证证据.json) · [审批与备份恢复](../../../scripts/initialization/supply_chain/validation/LOCAL-01_APPROVAL.md) · [结构及字段差异](../../../scripts/initialization/supply_chain/validation/LOCAL-01_SCHEMA_DELTA.md) · [后续清理候选](../../../scripts/initialization/supply_chain/validation/LOCAL-01_CLEANUP_CANDIDATES.md) · [LOCAL-02 任务](../05-codex-tasks/T04_ABC_LOCAL-02_平台通用能力及知识初始化任务.md)
