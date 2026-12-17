# T04-04C-3B-R2 本地 MySQL 与 Neo4j 环境核验执行报告

- 核验日期 2026-12-10（Asia/Shanghai）。模块范围为 A5、B2、C1/C2 的现有环境和目标契约审查。
- 工作区 `C:/enterprise-cognitive-platform`，分支 `codex/t04-abc`，HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`，工作树 Git 目录 `C:/team-project/.git/worktrees/team-project6`，公共 Git 目录 `C:/team-project/.git`。
- 开工读取项目和模块基线、A/B 目标设计、R1 执行报告与阻塞台账。按任务授权先检查本机、再检查真实数据与权限，最后核对架构和工作区。来源如下。[R2 任务](../05-codex-tasks/T04-04C-3B-R2_MySQL环境核验与Neo4j数据盘点任务.md)、[R1 执行报告](T04-04C-3B-R1_AB内装配与MySQL开发环境准备执行报告.md)、[R1 阻塞台账](../02-impact-analysis/T04-04C-3B-R1_FactPorts接缝与本地MySQL阻塞台账.md)、[模块基线](../../00_current_project_baseline_index.md)。

## MySQL 的实库结果

通过用户补充的回环地址定位已认证的客户端会话。实际认证确认 MySQL 8.4.11、3306、数据目录匹配登记配置、管理员身份。实例指纹为 `6b9d0cbbf615`（UUID 哈希前 12 位）。已有 `ontology_demo_database` 25 张基表，`cognitive_platform_data` 7 张基表，均可执行受限盘点 SELECT。两库库存与在途分别 9 和 2 行，均未命中离线 A06 的固定物料。权限元数据筛出严格候选分别 1 个和 3 个。C1 切片的三个候选均具库存和在途整表 SELECT，其中已有 Ontop 用途记录的 be05_ontop_b_ro 优先复核。候选身份实际读权限仍待各自认证。推荐优先核查较小且已有主键的 C1 切片作为后续 Ontop 数据源。来源如下。[实例与目标库报告](../02-impact-analysis/T04-04C-3B-R2_MySQL实例与目标库核验报告.md)。

## Neo4j 的当前核验与历史证据

回环标准 Bolt 和 HTTP(S) 端口均连接超时，未确认运行实例、安装路径、数据库和账号。本轮图认证和数据查询均未运行。BE-04 历史真实加载记录为 5.26.32 Community，`neo4j` 库 68 个节点、83 条关系，保留了可用来匹配来源的图映射、加载批次和指纹。把当前图视为待证资源，后续匹配来源、版本和最小授权后才判断 C1 复用，B 的专业权威继续由各 B 专业资产持有。来源如下。[Neo4j 当前与历史盘点](../02-impact-analysis/T04-04C-3B-R2_Neo4j现有数据与C1-B知识权威映射盘点.md)。

## 状态和创建记录

| 状态 | 实际结果 |
| --- | --- |
| `LOCAL_PROJECT_DEV_CONFIRMED` | 未达到 |
| `DB_REUSED` | 已用现有两个 schema 做只读实库核验。Ontop/项目运行时接入为 `NOT_RUN` |
| `DB_CREATED` | `NOT_RUN`，目标库已存在，隔离归属未完全确认 |
| `READ_ONLY_ACCOUNT_REUSED` | `NOT_RUN`，静态候选存在，真实身份待验证 |
| `READ_ONLY_ACCOUNT_CREATED` | `NOT_RUN`，存在候选且归属未完全确认 |
| `BLOCKED_DB_OWNERSHIP` | 仍适用，监听 PID 与服务 PID 未交叉取得，项目专用或隔离边界未确认 |
| `BLOCKED_DB_ADMIN` | 本轮已认证的客户端管理员会话已解除此项 |
| `BLOCKED_PERMISSION` | 仍适用，未用 Ontop 最小权限候选身份登录并验证对象范围 |
| `OUT_OF_SCOPE_SHARED_INSTANCE` | 未判定为这类实例，实际隔离边界待确证 |
| `NEO4J_READ_ONLY_INVENTORIED` | 未达到 |
| `NEO4J_BLOCKED_AUTH` | 未取得可归属的只读会话，实际认证 `NOT_RUN`，目前先受端点不可达阻塞 |
| 真实 C2 Provider、A06、Ontop、D/F 链路、Neo4j 数据查询 | `NOT_RUN` |

所有数据库创建、账号创建、DDL、DML、初始化与种子、图查询和写入、服务启停均无执行记录。MySQL 的 SQL 仅为附录中五组 SELECT。普通客户端查询编辑器用作临时查询，持久交付仅为此工作树中的五个 Markdown 文件。配置、业务代码、正式基线及其他模块无本轮改动。需复核的设计选项和环境条件已落入对应报告。[架构差异与方案建议](../02-impact-analysis/T04-04C-3B-R2_架构差异与方案建议.md)、[环境阻塞与用户确认](../02-impact-analysis/T04-04C-3B-R2_环境阻塞与用户确认事项.md)。

## 实际命令与结果

| 命令或检查方法 | 本轮结果 |
| --- | --- |
| `git rev-parse HEAD --show-toplevel --git-dir --git-common-dir`，`git -c core.quotePath=false status --short --branch --untracked-files=all`，`git diff --stat` | 工作树、分支、HEAD 符合任务。开工 7 个已修改文件、47 个未跟踪文件 |
| `Get-ItemProperty` 检查 `HKLM:\SYSTEM\CurrentControlSet\Services\MySQL84` 以及常见 Neo4j 服务名，仅选所需字段。`Get-CimInstance Win32_Service`。`sc.exe queryex MySQL84` | 得到 MySQL84 登记配置。CIM 失败，SC 返回拒绝访问 5。已查 Neo4j 服务名缺少对应登记，SC 返回 1060 |
| `Get-NetTCPConnection`、`netstat -ano`、本机 Windows API `GetExtendedTcpTable` owner-PID 表及 `tasklist` | 没有拿到已归属的 PID，owner-PID API 失败 5。Windows 进程工具错误与 MySQL 账号认证无关 |
| 本机 TCP 客户端及 Python socket 对 `127.0.0.1`、`::1` 的 3306、33060、7473、7474、7687 探测，解析 IPv4 3306 MySQL 握手 | MySQL 两端口可达，3306 为协议 10 和版本 8.4.11。Neo4j 三端口六次组合超时 |
| `docker --host npipe:////./pipe/dockerDesktopLinuxEngine container ls`（分别过滤 mysql、neo4j），`wsl.exe --list --verbose` | Docker 本地命名管道不存在，两个 Docker 查询退出 1。WSL 拒绝访问 |
| `Get-StartApps`、服务/卸载登记和有限安装目录检查、桌面应用清单 | 未找到可归属的当前 Neo4j 安装或运行实例 |
| 检查环境变量名、`.env` 文件存在性、`git check-ignore`、`git ls-files`，限定本地凭据引用与 `mysql_config_editor print --all` 的可用性检查 | 未找到模块本地秘密文件或可归属 Neo4j 引用，忽略生效，配置编辑器未提供可复用配置。MySQL 管理员通过现有客户端认证会话复用 |
| VS Code Database Client 既有认证连接，附录 Q1–Q5 | 依次返回 12、12、4、8、4 条结果。Q4 核对数据范围，Q5 核对候选用户名和两张表的整表级 SELECT。未导出业务行或秘密 |
| 样板和历史映射静态读，SHA-256 及 Git 内容比对 | MySQL 25 个建表语句无 `IF NOT EXISTS`，21 个插入。初始化重放未执行。MySQL 样板和 Neo4j 历史映射的 LF 摘要均与 HEAD 一致 |
| `git diff --check`、`git diff --cached --name-only`、`git -c core.autocrlf=false diff --no-index --check -- /dev/null <新文件>`、相对链接路径检查和开工文件 SHA-256 对比 | 工作区校验见下节。本轮没有修改代码，测试套件未运行，历史测试结果只作出处 |

## 交付与工作区验收

- [MySQL 实例与目标库核验报告](../02-impact-analysis/T04-04C-3B-R2_MySQL实例与目标库核验报告.md)
- [Neo4j 现有数据与 C1/B 知识权威映射盘点](../02-impact-analysis/T04-04C-3B-R2_Neo4j现有数据与C1-B知识权威映射盘点.md)
- [架构差异与方案建议](../02-impact-analysis/T04-04C-3B-R2_架构差异与方案建议.md)
- 本执行报告
- [环境阻塞与用户确认事项](../02-impact-analysis/T04-04C-3B-R2_环境阻塞与用户确认事项.md)

收工分支与 HEAD 同开工。最终 7 个已修改文件、52 个未跟踪文件，共 59 个状态条目。开工的 54 个路径逐文件 SHA-256 保持一致，收工状态较开工仅新增上述 5 个报告，均未跟踪。已有 `git diff --stat` 保持 7 个文件、703 行新增、16 行删除。暂存区为空。已检查已有 diff 和本次五个新 Markdown 的空白检查及相对文件链接。工程测试和真实组件联调状态保持 `NOT_RUN`。

<details>
<summary>开工时全部 Git 状态条目</summary>

```text
## codex/t04-abc
 M modules/ontologymodel/backend/src/cognitive_platform/abc_provider.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_model.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_service.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_validation.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_model.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_service.py
 M modules/ontologymodel/docs/00_current_project_baseline_index.md
?? docs/07-optimization/06-execution-records/T04-01_当前Worktree与本地运行环境只读盘点报告.md
?? modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_fact_evidence.py
?? modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_fact_ports.py
?? modules/ontologymodel/backend/tests/contract/test_t04_c2_fact_ports.py
?? modules/ontologymodel/backend/tests/contract/test_t04_c2_result_evidence.py
?? modules/ontologymodel/backend/tests/contract/test_t04_c2_verified_facts.py
?? modules/ontologymodel/backend/tests/contract/test_t04_metric_contract.py
?? modules/ontologymodel/backend/tests/unit/test_t04_c2_fact_evidence.py
?? modules/ontologymodel/backend/tests/unit/test_t04_supply_facts.py
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_ABC详细设计与代码差异分析.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3B-R1_FactPorts接缝与本地MySQL阻塞台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3_真实环境与跨模块链路验证差异报告.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3_真实组件验证结果与阻塞台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C_A5-C1-C2真实数据访问与证据契约差异分析.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C_A5-C1-C2贡献范围与事实完整性候选契约.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/04-04A-R1_环境恢复与离线验收续执行.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-02_AB目标设计基线归档_v1.1.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-03_ABC详细设计差异分析与开发任务拆分.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04A_供应链离线验收基准实施任务_v1.1.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04B_B2.2指标定义与结果获取优化实施任务.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-1_C2通用结果直读与贡献证据核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-2_C2多事实集合完整性与共同观察核验实施任务.md
?? "modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3B-R1-ABC 内部 FactPorts 装配与本地 MySQL 开发环境就绪.md"
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3B-R2_MySQL环境核验与Neo4j数据盘点任务.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3B_真实FactPorts装配与端到端验证任务_候选.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3_真实组件与旧DF链路验证任务.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-ANALYSIS_A5-C1-C2真实数据访问与证据契约差异分析.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C_A5-C1-C2受控事实访问与证据实施任务_候选.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04_开发环境与测试数据持续授权规则_v1.0.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-01_当前Worktree与本地运行环境只读盘点报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-02_AB专题目标设计归档与模块基线索引更新报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-02_AB目标设计基线归档报告_v1.1.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-03_ABC详细设计与任务拆分报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04A-R1_环境恢复与离线验收报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04A_供应链离线验收基准执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04B_B2.2指标定义与结果获取优化执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-1_C2通用结果直读与贡献证据核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-2_C2多事实集合完整性与共同观察核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-3B-R1_AB内装配与MySQL开发环境准备执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-3_真实组件与旧DF链路验证执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C_ANALYSIS_A5-C1-C2差异分析报告.md
?? modules/ontologymodel/docs/07-optimization/target-design/A模块讨论收敛与T04交接文档_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/B模块整体需求收口与认知网络设计_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/target-design-index.md
?? modules/ontologymodel/scripts/seeds/data/t04_supply_scenarios_v1.json
```

</details>

## 附录：实际执行的只读汇总查询

在管理员的既有客户端会话中执行。Q3 仅输出计数，范围限定为权限元数据。Q4 仅输出聚合和字段名。Q5 从只读授权元数据核对候选用户名、主机类别和对象授权，未查询认证凭据。

### Q1 实例与候选库

```sql
SELECT 'instance_version' AS item, VERSION() AS detail
UNION ALL SELECT 'instance_port', @@port
UNION ALL SELECT 'instance_fingerprint', LEFT(SHA2(@@server_uuid,256),12)
UNION ALL SELECT 'registered_data_directory', IF(LOWER(TRIM(TRAILING '/' FROM REPLACE(@@datadir,CHAR(92),'/')))='c:/programdata/mysql/mysql server 8.4/data','match','different')
UNION ALL SELECT 'session_user', IF(SUBSTRING_INDEX(CURRENT_USER(),'@',1)='root','configured administrator','other')
UNION ALL SELECT 'session_schema', COALESCE(DATABASE(),'(none)')
UNION ALL SELECT 'session_roles', IF(CURRENT_ROLE()='NONE','none','active')
UNION ALL SELECT s.schema_name, CONCAT('tables=',SUM(t.table_type='BASE TABLE'),', views=',SUM(t.table_type='VIEW')) FROM information_schema.schemata s LEFT JOIN information_schema.tables t ON t.table_schema=s.schema_name WHERE LOWER(s.schema_name) IN ('ontology_demo_database','cognitive_platform_data','abc_issue_fix_c2_facts','ecp_abcval_facts','ecp_be10_facts') GROUP BY s.schema_name;
```

### Q2 表、键及时间字段

```sql
SELECT CONCAT(t.table_schema,'/',t.table_name) AS item,
 CONCAT(COALESCE(t.engine,t.table_type),' pk=',COALESCE((SELECT GROUP_CONCAT(s.column_name ORDER BY s.seq_in_index) FROM information_schema.statistics s WHERE s.table_schema=t.table_schema AND s.table_name=t.table_name AND s.index_name='PRIMARY'),'-'),
 ' idx=',(SELECT COUNT(DISTINCT s.index_name) FROM information_schema.statistics s WHERE s.table_schema=t.table_schema AND s.table_name=t.table_name),
 ' timing=',COALESCE((SELECT GROUP_CONCAT(c.column_name ORDER BY c.ordinal_position) FROM information_schema.columns c WHERE c.table_schema=t.table_schema AND c.table_name=t.table_name AND c.column_name REGEXP '(^last_updated$|date|time|^effective_|^valid_|batch|snapshot|observation)'),'-')) AS detail
FROM information_schema.tables t WHERE t.table_schema IN ('ontology_demo_database','cognitive_platform_data') AND t.table_name IN ('customers','customer_orders','inventory','inventory_inbound','atp_commitments')
UNION ALL SELECT 'exact count ontology/inventory',COUNT(*) FROM ontology_demo_database.inventory
UNION ALL SELECT 'exact count ontology/inventory_inbound',COUNT(*) FROM ontology_demo_database.inventory_inbound
UNION ALL SELECT 'exact count ontology/customer_orders',COUNT(*) FROM ontology_demo_database.customer_orders
UNION ALL SELECT 'snapshot/reservation named objects',COUNT(*) FROM information_schema.tables WHERE table_schema IN ('ontology_demo_database','cognitive_platform_data') AND table_name REGEXP 'reservation|snapshot|observation|coverage|manifest';
```

### Q3 授权聚合与候选筛选

```sql
WITH scoped AS (
 SELECT table_schema db, grantee, privilege_type, is_grantable FROM information_schema.schema_privileges
 UNION ALL SELECT table_schema, grantee, privilege_type, is_grantable FROM information_schema.table_privileges
 UNION ALL SELECT table_schema, grantee, privilege_type, is_grantable FROM information_schema.column_privileges
), targets AS (SELECT 'ontology_demo_database' db UNION ALL SELECT 'cognitive_platform_data'),
candidates AS (
 SELECT DISTINCT p.db, u.User account_user, u.Host account_host, u.account_locked, u.password_expired, p.grantee
 FROM scoped p JOIN mysql.user u ON p.grantee=CONCAT(QUOTE(u.User),'@',QUOTE(u.Host))
 WHERE p.db IN ('ontology_demo_database','cognitive_platform_data') AND p.privilege_type='SELECT'
)
SELECT 'authenticated global privilege summary' AS item,
 CONCAT('global write/admin types=',COUNT(DISTINCT CASE WHEN privilege_type IN ('INSERT','UPDATE','DELETE','CREATE','DROP','ALTER','SUPER','CREATE USER') THEN privilege_type END), ', grantable types=',SUM(is_grantable='YES')) AS detail
 FROM information_schema.user_privileges WHERE grantee=CONCAT(QUOTE(SUBSTRING_INDEX(CURRENT_USER(),'@',1)),'@',QUOTE(SUBSTRING_INDEX(CURRENT_USER(),'@',-1)))
UNION ALL SELECT 'mandatory roles setting',IF(COALESCE(@@mandatory_roles,'') IN ('','NONE'),'none configured','configured')
UNION ALL SELECT t.db, CONCAT('direct select principals=',COUNT(c.grantee),', strict candidates=',SUM(CASE WHEN c.grantee IS NOT NULL AND c.account_locked='N' AND c.password_expired='N'
 AND NOT EXISTS(SELECT 1 FROM information_schema.user_privileges g WHERE g.grantee=c.grantee AND (g.privilege_type<>'USAGE' OR g.is_grantable='YES'))
 AND NOT EXISTS(SELECT 1 FROM scoped s WHERE s.grantee=c.grantee AND (s.db<>t.db OR s.privilege_type<>'SELECT' OR s.is_grantable='YES'))
 AND NOT EXISTS(SELECT 1 FROM mysql.global_grants d WHERE d.USER=c.account_user AND d.HOST=c.account_host)
 AND NOT EXISTS(SELECT 1 FROM mysql.role_edges e WHERE e.TO_USER=c.account_user AND e.TO_HOST=c.account_host)
 AND NOT EXISTS(SELECT 1 FROM mysql.proxies_priv x WHERE x.User=c.account_user AND x.Host=c.account_host)
 THEN 1 ELSE 0 END)) FROM targets t LEFT JOIN candidates c ON c.db=t.db GROUP BY t.db;
```

### Q4 库存、在途及 A06 固定样例

```sql
SELECT 'source inventory' AS item, CONCAT('rows=',COUNT(*),', distinct-key=',COUNT(DISTINCT inventory_id),', demo-item=',SUM(item_id='DEMO-T04-MATERIAL')) AS detail FROM ontology_demo_database.inventory
UNION ALL SELECT 'source inbound',CONCAT('rows=',COUNT(*),', distinct-key=',COUNT(DISTINCT inbound_id),', demo-item=',SUM(item_id='DEMO-T04-MATERIAL')) FROM ontology_demo_database.inventory_inbound
UNION ALL SELECT 'copy inventory',CONCAT('rows=',COUNT(*),', distinct-key=',COUNT(DISTINCT inventory_id),', demo-item=',SUM(item_id='DEMO-T04-MATERIAL')) FROM cognitive_platform_data.inventory
UNION ALL SELECT 'copy inbound',CONCAT('rows=',COUNT(*),', distinct-key=',COUNT(DISTINCT inbound_id),', demo-item=',SUM(item_id='DEMO-T04-MATERIAL')) FROM cognitive_platform_data.inventory_inbound
UNION ALL SELECT CONCAT(table_schema,'/',table_name,' dimensions'),GROUP_CONCAT(column_name ORDER BY ordinal_position) FROM information_schema.columns WHERE table_schema IN ('ontology_demo_database','cognitive_platform_data') AND table_name IN ('inventory','inventory_inbound') AND column_name IN ('plant_id','item_id','storage_location','reserved_qty','unit','capture_at','observation_id','batch_id','last_updated','expected_arrival_date') GROUP BY table_schema,table_name;
```

### Q5 现有只读候选与库存、在途授权范围

```sql
WITH scoped AS (
 SELECT table_schema db, NULL AS scoped_table, NULL AS scoped_column, grantee, privilege_type, is_grantable FROM information_schema.schema_privileges
 UNION ALL SELECT table_schema, table_name, NULL, grantee, privilege_type, is_grantable FROM information_schema.table_privileges
 UNION ALL SELECT table_schema, table_name, column_name, grantee, privilege_type, is_grantable FROM information_schema.column_privileges
), targets AS (SELECT 'ontology_demo_database' db UNION ALL SELECT 'cognitive_platform_data'),
candidates AS (
 SELECT DISTINCT p.db, u.User account_user, u.Host account_host, u.account_locked, u.password_expired, p.grantee
 FROM scoped p JOIN mysql.user u ON p.grantee=CONCAT(QUOTE(u.User),'@',QUOTE(u.Host))
 WHERE p.db IN ('ontology_demo_database','cognitive_platform_data') AND p.privilege_type='SELECT'
)
SELECT c.db, c.account_user AS candidate_user,
 CASE WHEN c.account_host IN ('localhost','127.0.0.1','::1') THEN 'loopback'
      WHEN c.account_host='%' THEN 'any-host pattern' ELSE 'other restricted host' END AS host_scope,
 MAX(CASE WHEN s.scoped_table IS NULL THEN 1 ELSE 0 END) AS schema_select,
 MAX(CASE WHEN s.scoped_column IS NULL AND (s.scoped_table IS NULL OR s.scoped_table='inventory') THEN 1 ELSE 0 END) AS inventory_select,
 MAX(CASE WHEN s.scoped_column IS NULL AND (s.scoped_table IS NULL OR s.scoped_table='inventory_inbound') THEN 1 ELSE 0 END) AS inbound_select
FROM candidates c JOIN scoped s ON s.db=c.db AND s.grantee=c.grantee AND s.privilege_type='SELECT'
WHERE c.account_locked='N' AND c.password_expired='N'
AND NOT EXISTS(SELECT 1 FROM information_schema.user_privileges g WHERE g.grantee=c.grantee AND (g.privilege_type<>'USAGE' OR g.is_grantable='YES'))
AND NOT EXISTS(SELECT 1 FROM scoped other WHERE other.grantee=c.grantee AND (other.db<>c.db OR other.privilege_type<>'SELECT' OR other.is_grantable='YES'))
AND NOT EXISTS(SELECT 1 FROM mysql.global_grants d WHERE d.USER=c.account_user AND d.HOST=c.account_host)
AND NOT EXISTS(SELECT 1 FROM mysql.role_edges e WHERE e.TO_USER=c.account_user AND e.TO_HOST=c.account_host)
AND NOT EXISTS(SELECT 1 FROM mysql.proxies_priv x WHERE x.User=c.account_user AND x.Host=c.account_host)
GROUP BY c.db,c.account_user,c.account_host ORDER BY c.db,c.account_user;
```
