# BE-04 离线数据准备

从项目根目录运行，使用已有 Python 环境中的 MySQL Connector、Neo4j 驱动和 python-dotenv。FastAPI、C1 服务和平台元数据库均无须启动。图设计依据见 [TTL 映射审查](../../../docs/development/reports/BE-04_neo4j_instance_design_and_ttl_mapping_review_20261120.md)。

## MySQL 配置与检查

同一台本机 MySQL 的固定来源为 ontology_demo_database，固定目标为 cognitive_platform_data。mysql_mapping.json 列出 7 张表、各字段的一对一列映射、候选业务键和源目标结构摘要。mysql_target_schema.sql 是 G-MYSQL-LOAD 的显式迁移。脚本默认使用分别授权的账号，通过当前进程环境或 --env-file 提供设置，变量名见 [配置模板](mysql.env.example)。

| 连接 | 权限范围 |
|---|---|
| SOURCE | 仅对固定 7 源表授予 SELECT。读取走只读一致性快照。 |
| TARGET_READ | 仅对 7 张目标表授予 SELECT。用于计划对照和独立校验。 |
| TARGET_WRITE | 仅授予目标 7 表 SELECT、INSERT。迁移及确认既有目标无触发器须由独立 DDL 权限账号完成。 |

默认 dry-run。配置了目标读取账号才连接目标。退出码为 0 的 target_not_checked 仅证明源端检查成功，目标比较仍未运行。

~~~powershell
.\.venv\Scripts\python.exe -B -m scripts.data_prep.be04.mysql_copy
.\.venv\Scripts\python.exe -B -m scripts.data_prep.be04.mysql_copy --dry-run --env-file <本机私有连接配置路径>
~~~

## 复制、独立验证与复跑

在获批的 G-MYSQL-LOAD 实例应用 mysql_target_schema.sql，一次性建库建表并核对目标触发器。已就绪的目标直接运行复制与验证。现有结构或数据发生冲突时，停止并核对差异。

~~~powershell
.\.venv\Scripts\python.exe -B -m scripts.data_prep.be04.mysql_copy --execute
.\.venv\Scripts\python.exe -B -m scripts.data_prep.be04.verify_mysql
~~~

- 目标 7 表全部为空时，按业务键读取固定列，每批最多 250 行，在一次 InnoDB 事务中插入。提交前重新核对目标的行数、业务键摘要及每一列综合摘要。
- 两侧业务键和所有列一致时，复跑报告 identical，保持目标数据。存在部分记录、不一致的同键行、额外记录、结构漂移、重复键或空白键时停止。--execute 先取得数据库实例内互斥锁，再通过目标表全范围锁定读核验。
- 表列注释、类型、默认值和排序规则保留。目标每表主键使用经过本次源快照核验的候选键。十进制摘要保留精度，日期及时间使用 MySQL 的原生文本表示，JSON 保留 MySQL 读回文本。两张无源行的表仍须有受审结构。
- JSON 报告记录运行 ID、UTC 时间、映射版本、组件版本、各表键名和摘要、计数、异常码与比较结果。可将 stdout 重定向到私有批次日志。来源记录可通过固定源库、源表、列映射和保留在目标中的源业务键按批次追溯。
- 退出码 2 表示失败，报告包含错误类别与可用的表名。事务内的任何失败由回滚或断开连接撤销。DDL 会独立提交，发生部分建表时保留现场并审查恢复范围。遇提交状态未知先运行只读验证，再决定是否复跑。已经提交的数据发生非预期差异时需要独立恢复授权。
- 本次经明确批准以现有 MySQL 管理账号连接两侧。通过各角色的变量传入同一账号，并在复制、dry-run 或独立校验命令加 --allow-shared-account。源侧仍是固定表的只读一致性快照，运行报告记录 shared_account。

## Neo4j 转换、加载和复验

neo4j_mapping.json 固定 14 张源表的字段、键、投影和全部语义 IRI，校验 B1 TTL 原始字节摘要。neo4j_sources.example.json 提供 14 个示例来源资源 ID。以获准的实际来源资源 ID 填写自己的同格式配置文件，供执行和复验共同使用。配置变量见 [Neo4j 模板](neo4j.env.example)。Neo4j 连接读取项目 .env 或当前进程环境的实际设置。

默认 dry-run 只连接 MySQL，按只读一致性快照转换并打印各表覆盖、异常、节点/边数量及摘要。--check-target 额外只读核对 Neo4j 版本、约束和数据。14 张源表的合计上限为 20,000 行，超限退出。

~~~powershell
.\.venv\Scripts\python.exe -B -m scripts.data_prep.be04.neo4j_load --dry-run --env-file .env
.\.venv\Scripts\python.exe -B -m scripts.data_prep.be04.neo4j_load --dry-run --check-target --env-file .env --sources <来源资源ID配置>
~~~

确认目标版本、已批准的独占数据库及现存数据后，在目标图单独执行 neo4j_target_constraints.cypher。执行模式显式指定目标库名和来源资源 ID。默认为独立加载账号。本次现场允许用项目已配置的管理账号，在执行命令添加 --use-configured-account。

~~~powershell
.\.venv\Scripts\python.exe -B -m scripts.data_prep.be04.neo4j_load --execute --env-file .env --target-database <已核验目标库> --sources <来源资源ID配置>
.\.venv\Scripts\python.exe -B -m scripts.data_prep.be04.verify_neo4j --env-file .env --sources <来源资源ID配置>
~~~

- 必需引用缺失、歧义、源 Schema 或 TTL 摘要变化均阻断加载。技术属性及 TTL 语义属性按审查清单投影。可空换型端点作为报告记录。
- 首次事务从空目标开始，按标签或关系类型每批最多 250 条。提交前回读节点、边和来源。批次节点的唯一约束限制并发首批，业务和结构节点的实例 ID 唯一。
- 相同图与同一来源重新执行返回 identical，沿用已有批次。未预期数据、来源或属性不同则停止。失败事务一起回滚，约束迁移独立。数据库仅用于已批准的投影，已有无关对象也视为冲突。
- 独立校验重新读取 14 张源表，并逐项对照图的标签、属性、边端点、来源及批次摘要。校验连接为只读。

## 测试

~~~powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider scripts/data_prep/be04/tests
~~~

测试覆盖固定列与 DDL 指纹、TTL 属性域和关系端点、14 表覆盖、业务键规则、默认只读、目标冲突、提交前核验、重复运行和独立验证。替身测试与真实运行证据分别记录。
