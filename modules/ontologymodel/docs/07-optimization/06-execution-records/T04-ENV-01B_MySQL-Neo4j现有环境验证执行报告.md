# T04-ENV-01B MySQL / Neo4j 现有环境验证执行报告

执行日期 2026-12-10（Asia/Shanghai）。工作树 `C:/enterprise-cognitive-platform`，分支 `codex/t04-abc`，HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`，Git 目录 `C:/team-project/.git/worktrees/team-project6`，公共目录 `C:/team-project/.git`。任务依据为用户提供的 T04-ENV-01B v1.0 附件，开工核对了根及模块 AGENTS、模块 Index、A/B 目标、MySQL 与 Neo4j 现场资料、T04-04C-3、R1 和 R2 的成果。现状和正式设计分别沿各自证据。来源如下。[模块基线](../../00_current_project_baseline_index.md)、[A/B 目标设计](../target-design/target-design-index.md)、[R1](T04-04C-3B-R1_AB内装配与MySQL开发环境准备执行报告.md)、[R2](T04-04C-3B-R2_本地MySQL与Neo4j环境核验执行报告.md)。

## 结论

**可关闭环境现状盘点，第一大步的真实连接和独立内容复验仍未完成。** 环境实测、MySQL 内容交叉核对已取得结果，两种专用 MySQL 读身份未全部通过实际验证，Neo4j 逐项复验受只读连接及正式 C1 ID 阻塞。建议先解决下表门禁，再进入第二大步的实装。第二大步分析优先处理 A06 在途重复、范围与共同观察，然后补 A05 实际履约及客户维度、A07 资格/合同以及 B3.2 正式方法引用。

| 验收项 | 状态 | 现场结果或解除条件 |
| --- | --- | --- |
| MySQL 实例、两个独立库边界 | `PASS_READ_ONLY_ENV` | 3306、8.4.11、主机、UUID、数据目录匹配。Windows 服务父/子进程 PID 5844/8016。两库基表分别 25/7 |
| 七表现有数据与结构元数据 | `PASS_DATA_VERIFICATION`（独立只读 SQL） | 两侧 7/7 表的键、全行摘要和列定义摘要一致，主键差异符合目标方案。缺账号导致指定脚本的实际 DDL 字节摘要仍未验证 |
| 平台事实只读账号 | `BLOCKED_MYSQL_TARGET_CREDENTIAL` | `be05_ontop_b_ro` 授权元数据为七张表级 SELECT。用户本机安全配置提供该账号引用后验证实际身份、有效角色和 grants |
| 原始库源只读账号 | `BLOCKED_MYSQL_SOURCE_READER` | 未找到覆盖固定七表的现有最小读身份，另缺十四表图源身份。由本机连接管理员通过安全认证入口提供或准备专用读身份 |
| `verify_mysql` 与 `mysql_copy --dry-run` | `NOT_RUN` | 已核对路径、SHA-256、只读代码和 CLI 帮助。实际数据脚本依赖独立源、目标凭据 |
| Neo4j 容器、网络、卷与发现 API | `PASS_READ_ONLY_ENV` | 两容器在线且各用独立卷，`manufacturing-neo4j` 发布端口且 HTTP discovery 返回 5.26.32 Community。`romantic_dijkstra` 无 Host 绑定或 Compose 标签，用途待本机所有者确认 |
| Neo4j 当前代表样本及独立复验 | `BLOCKED_NEO4J_READ_CREDENTIAL`、`BLOCKED_C1_RESOURCE_ID`、`BLOCKED_MYSQL_GRAPH_SOURCE_READER` | 需要 `neo4j` 库的现有只读会话、14 表正式 C1 来源映射和最小源账户。独立脚本 `NOT_RUN`，`PASS_GRAPH_VERIFICATION` 未达到 |
| Ontop 安装与配置 | `PASS_READ_ONLY_ENV`（安装/版本） | 已安装 5.5.0。当前仓库 BE-10 示例指向隔离 `ecp_be10_facts`。当前所检环境未发现可确认的 A5 派生运行文件、ACTIVE ConfigRef 或指向 `cognitive_platform_data` 的正式运行配置 |
| A05 / A06 / A07 / B3.2 | 事实覆盖已盘点，正式场景验收 `NOT_RUN` | 按覆盖矩阵确认范围，再由业务、资源和连接责任人验证相应门禁 |

## 实际命令及结果

| 检查 | 实际命令或方式 | 结果 |
| --- | --- | --- |
| Git 基点和既有改动 | `git rev-parse HEAD --show-toplevel --git-dir --git-common-dir`、`git -c core.quotePath=false status --short --branch --untracked-files=all`、`git diff --stat` | 退出 0。开工 62 个状态条目，7 个已修改、55 个未跟踪 |
| Windows 服务和监听 | `sc.exe queryex MySQL84`、`Get-CimInstance Win32_Service`、`Get-NetTCPConnection -State Listen -LocalPort 3306,7474,7687`、`Get-CimInstance Win32_Process` | 常规会话 SC 拒绝访问（错误 5）。经批准的只读进程查询取得服务、监听及父子进程，整次脚本退出 0 |
| MySQL 双库实查 | 现有 VS Code Database Client SQL 会话执行下附 Q1、Q2、Q3。Q2 使用语句级摘要限制 | 返回 10、7、1 个证据行。仅结果查询，无 CLI 退出码。场景查询的早期 UNION 写法未取得新结果，改为单行 JSON 汇总后成功，报告使用成功结果 |
| 端点和 Neo4j 版本 | PowerShell `TcpClient.ConnectAsync` 探测回环，Python HTTP GET 读取 7474 根路径发现信息 | 3306、7474、7687 在 IPv4/IPv6 回环均可达，8080 超时。HTTP 版本 5.26.32 Community，查询退出 0 |
| Docker只读检查 | `docker --host npipe:////./pipe/dockerDesktopLinuxEngine container ls --all`（按两个名称过滤）、`inspect --type container --format …`、`network inspect bridge --format …` | 默认权限 Docker 引擎拒绝访问，退出 1。经批准后查询成功，两次容器详情及网络详情退出 0。只选取状态、卷、端口、项目标签和网络字段 |
| Neo4j 会话检查 | 独立打开本机 Browser 页面 | 现有 Chrome 窗口的完整无障碍读取被自动审批拒绝，原因是页面包含与本任务无关的私人账单信息。改查独立本机 Neo4j 页面，返回 Disconnected 和登录提示。未执行 Cypher，未验证只读账号 |
| 本地配置和秘密引用 | 查看模板变量名称、项目和相关现有本地路径的文件存在性、`git check-ignore` 与 `git ls-files`，检查匹配的凭据引用数量 | 找到已支持的模块 `.env` 忽略规则，未找到可用安全配置文件或可归属凭据引用。未写入本地秘密文件 |
| 脚本哈希及 CLI | Python `Path.read_bytes()`、`git show HEAD:<path>`、SHA-256；`python -B -m scripts.data_prep.be04.{verify_mysql,mysql_copy,verify_neo4j} --help` 分别执行 | 工件检查退出 0，三个 `--help` 各退出 0，正式连接与数据脚本的退出码均未产生 |
| Ontop | `java -cp 'C:\ontop\lib\*;C:\ontop\jdbc\*' it.unibz.inf.ontop.cli.Ontop --version`，查 `ABC_C2_MANIFEST_FILE` 是否存在并检查本地文件路径 | 退出 0，报告 5.5.0。预生产宿主的 manifest 设置未配置，所检目录只有文档中的 OBDA 片段及仓库示例，没有确认的 ACTIVE 指向。Ontop Endpoint、validate、query 均未启动或执行 |

账户创建、授权变更、数据库创建、DDL、DML、复制加载、Neo4j 写入和容器启停均无执行记录。源端确有专用授权缺口，凭现有客户端可用性无法同时满足本机安全配置、新账号密码不回显及脚本实际认证条件，故未从普通查询窗口创建。目标现有账号无需重复创建。没有修改 A5、C1、B1 TTL、FactPorts、D/E/F/G 或正式契约。来源如下。[MySQL 报告](../02-impact-analysis/T04-ENV-01B_MySQL双库结构与七表数据一致性验证报告.md)、[Neo4j 报告](../02-impact-analysis/T04-ENV-01B_Neo4j现有图投影内容复验与A5映射差异报告.md)、[场景矩阵](../02-impact-analysis/T04-ENV-01B_A05-A06-A07-B3.2真实数据覆盖矩阵.md)。

## 脚本和工件 SHA-256

除最后一项 TTL 位于模块 `backend/resources/ontology/`，其余文件位于 `scripts/data_prep/be04/`。LF 规范化后逐个与当前 HEAD blob 字节一致。TTL 原始字节即匹配。用户现场 v1.3 记录含参考值的文件均匹配对应原字节值，Neo4j 映射另核对了规范化值。来源如下。[现场哈希记录 v1.3](../02-impact-analysis/T04-环境-Neo4j现状与BE04图数据记录_v1.3.md)、[仓库 BE-04 README](../../../scripts/data_prep/be04/README.md)。

| 文件 | 工作树原始 SHA-256 | HEAD SHA-256（LF） | 现场参考 |
| --- | --- | --- | --- |
| `mysql_plan.py` | `c324e0072397f18f545f890e8d39035907b26ae0f9e9969bdaae10df6ebe3db1` | `f99de07b795b30130fde73d0abce3768050e3537a5a69edee3edf271300bac2f` | 匹配 |
| `verify_mysql.py` | `ebf01355c2b8598363bd9533d02cf8169d8dc5926549b9e54cf0b3d1fd52128e` | `aab527100a4b8a261cae07cebfde87afb7011fd550d4bc0f55b56ec84604564e` | 匹配 |
| `mysql_copy.py` | `87ea7546f71c3f5d2e9c26eb6141f52cf22b053abb4a6f808ca792a95552035d` | `9f09b5aa52a19c4f2f29ec02e09f333834c29a32bea38a770ae8c193a83356a8` | 匹配 |
| `mysql_mapping.json` | `c4220fed8c38c012fbdbdafd5e9d253f51b98ded18da6422bd0742ee26ddc22c` | `b07c54d65469023589b5f099f75895c32b2cca710713abf6552cfcae03a3ed38` | 匹配 |
| `mysql_target_schema.sql` | `9012629ebe8452ba902d148461e56e8a3f0801d469fe554a4e413b7e574a93d7` | `678eb346663ef5961ab2d28880606effeb4e36747b333c88f344d3531a17a0c6` | 匹配 |
| `graph_plan.py` | `7c8928ed2186e63a3f9c215acdf342071b9f0e1b88ecd6ad692ccc4b61e6ab85` | `ba1f90a2b899996248b027fd8d3890138da42ac4c1b7b0c6c25365ea5eb0e1b5` | 匹配 |
| `neo4j_mapping.json` | `dc4375c83536b86db418dec8496a850d3ae6d24d689dfa5a62cea47b9c150841` | `f72c4017bd08fe0557e707aea60140b5b9ebea585b9a8d3be318f65a5352514c` | 匹配 |
| `neo4j_sources.example.json` | `e271ac826069244081f22610f1377115bcefc3638727f0abfa39ea09fd126359` | `f49c1c274c4f414a363495a97aa84438ebff7d40333a0c7b279e38142e484569` | 匹配 |
| `neo4j_load.py` | `5afe012d750cee4fab75c34c1e5c869cc8e52ba6e4e1cf79b9e779e6f3ef6063` | `13e91e01b6e79a06cb5e7fa2f0c0f1475ecd1f6d69fb26f81b13e2e029489666` | 匹配 |
| `neo4j_store.py` | `f35b03c632fe7ee4ed4e441afcb839ba555f8b4ae08b71893aa4dde8a59d3e52` | `6e71b918cec8d72bcff8efb14f8386bfecf63aee37924a1a3d08c7d43760d72a` | 匹配 |
| `verify_neo4j.py` | `94a64cf342d6e5a1c1d9feca76df8152c0f205d484c9bc77f1bc4f18ecd4577b` | `9e65c22911e159ebc47bd51810d15e5d23a87adb247477e61ccb650789e146e0` | 匹配 |
| `neo4j.env.example` | `0061c13b0cea29988c0cc4b64de7988e111fae05a13ca001211717e4d2af8de5` | `adc10c1eb86dcfc9164cfbcf9962bc2cc486090aa615228f42934997e638a99e` | 匹配 |
| `mysql.env.example` | `a3aeff592927e1393d11621c1f4c010cf6cab4553b1b9e6a0c3cfe8592ad668a` | `502411f57450424640d18860d8e98bbf7bafc9a4b23232e7de6b82871054522c` | 无上载参考值 |
| `neo4j_target_constraints.cypher` | `97eda22e6454b61b503041a52e346572ae3c8e9f503e882f2b2b29422cde444d` | `25cc73e8d35e59e59fac10fcbbfaadcf086f57003e0c189a7e6e42207426d19e` | 匹配 |
| `README.md` | `079e0dffa2d973c1a8f758e94b6cc7af037f4e7e3b483366f120921dd604d1c4` | `ea70157b6a36eb2a4066695e9be918653365a4fa07ac42d47cb2f04a3e5ac51a` | 匹配 |
| `B1_supply_chain_ontology_v1.1.ttl` | `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3` | `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3` | 匹配 |

## 后续正式复验

在模块根目录、已装载独立最小权限的本地设置后运行下列命令。第一、二条分别执行独立验证和 dry-run。第三条仅在取得真实 C1 配置、本地 Neo4j 只读身份、源码原始字节和历史谱系核对均完成后执行。禁止将示例资源 ID 文件当作正式输入。

```powershell
& .\.venv\Scripts\python.exe -B -m scripts.data_prep.be04.verify_mysql --env-file .env
& .\.venv\Scripts\python.exe -B -m scripts.data_prep.be04.mysql_copy --dry-run --env-file .env
& .\.venv\Scripts\python.exe -B -m scripts.data_prep.be04.verify_neo4j --env-file .env --sources $c1SourceReferenceFile
```

## Git 与交付校验

新增本报告及三份影响分析，共四个未跟踪 Markdown。最终 7 个既有已修改文件、59 个未跟踪文件，合计 66 条工作区状态。开工的 62 个路径逐个 SHA-256 核对一致，已有 diff 仍为 7 个文件、703 行新增、16 行删除，分支和 HEAD 相同，暂存区为空。已有 diff 和新增 Markdown 的空白检查、相对链接校验通过。业务代码未改动，未运行工程测试套件，也未执行任何 Git 提交或推送。

<details>
<summary>开工完整 Git 状态</summary>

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
?? "modules/ontologymodel/docs/07-optimization/02-impact-analysis/MySQL 现状、数据结构与场景缺口记录.md"
?? "modules/ontologymodel/docs/07-optimization/02-impact-analysis/Neo4j 运行实例、BE-04 图数据与 B1 语义映射记录.md"
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_ABC详细设计与代码差异分析.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3B-R1_FactPorts接缝与本地MySQL阻塞台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3B-R2_MySQL实例与目标库核验报告.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3B-R2_Neo4j现有数据与C1-B知识权威映射盘点.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3B-R2_架构差异与方案建议.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3B-R2_环境阻塞与用户确认事项.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3_真实环境与跨模块链路验证差异报告.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3_真实组件验证结果与阻塞台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C_A5-C1-C2真实数据访问与证据契约差异分析.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C_A5-C1-C2贡献范围与事实完整性候选契约.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-环境-Neo4j现状与BE04图数据记录_v1.3.md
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
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-3B-R2_本地MySQL与Neo4j环境核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-3_真实组件与旧DF链路验证执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C_ANALYSIS_A5-C1-C2差异分析报告.md
?? modules/ontologymodel/docs/07-optimization/target-design/A模块讨论收敛与T04交接文档_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/B模块整体需求收口与认知网络设计_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/target-design-index.md
?? modules/ontologymodel/scripts/seeds/data/t04_supply_scenarios_v1.json
```

</details>

## 附录：成功的 MySQL 只读查询

### Q1 双库、业务键、内容及结构摘要

```sql
WITH rowstats AS (
SELECT 'inventory' tbl,0 side,COUNT(*) n,COUNT(DISTINCT `inventory_id`) nk,COALESCE(SUM(IF(`inventory_id` IS NULL OR LENGTH(`inventory_id`)=0 OR BINARY `inventory_id`<>BINARY TRIM(`inventory_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`inventory_id`) AS CHAR),256) ORDER BY BINARY `inventory_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`inventory_id`,`item_id`,`plant_id`,`storage_location`,`on_hand_qty`,`in_transit_qty`,`reserved_qty`,`available_qty`,`reorder_point`,`last_updated`,`data_source`) AS CHAR),256) ORDER BY BINARY `inventory_id` SEPARATOR ''),''),256) rh
 FROM ontology_demo_database.inventory
UNION ALL SELECT 'inventory' tbl,1 side,COUNT(*) n,COUNT(DISTINCT `inventory_id`) nk,COALESCE(SUM(IF(`inventory_id` IS NULL OR LENGTH(`inventory_id`)=0 OR BINARY `inventory_id`<>BINARY TRIM(`inventory_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`inventory_id`) AS CHAR),256) ORDER BY BINARY `inventory_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`inventory_id`,`item_id`,`plant_id`,`storage_location`,`on_hand_qty`,`in_transit_qty`,`reserved_qty`,`available_qty`,`reorder_point`,`last_updated`,`data_source`) AS CHAR),256) ORDER BY BINARY `inventory_id` SEPARATOR ''),''),256) rh
 FROM cognitive_platform_data.inventory
UNION ALL SELECT 'inventory_inbound' tbl,0 side,COUNT(*) n,COUNT(DISTINCT `inbound_id`) nk,COALESCE(SUM(IF(`inbound_id` IS NULL OR LENGTH(`inbound_id`)=0 OR BINARY `inbound_id`<>BINARY TRIM(`inbound_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`inbound_id`) AS CHAR),256) ORDER BY BINARY `inbound_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`inbound_id`,`item_id`,`source_type`,`source_id`,`expected_arrival_date`,`quantity`,`status`) AS CHAR),256) ORDER BY BINARY `inbound_id` SEPARATOR ''),''),256) rh
 FROM ontology_demo_database.inventory_inbound
UNION ALL SELECT 'inventory_inbound' tbl,1 side,COUNT(*) n,COUNT(DISTINCT `inbound_id`) nk,COALESCE(SUM(IF(`inbound_id` IS NULL OR LENGTH(`inbound_id`)=0 OR BINARY `inbound_id`<>BINARY TRIM(`inbound_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`inbound_id`) AS CHAR),256) ORDER BY BINARY `inbound_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`inbound_id`,`item_id`,`source_type`,`source_id`,`expected_arrival_date`,`quantity`,`status`) AS CHAR),256) ORDER BY BINARY `inbound_id` SEPARATOR ''),''),256) rh
 FROM cognitive_platform_data.inventory_inbound
UNION ALL SELECT 'purchase_orders' tbl,0 side,COUNT(*) n,COUNT(DISTINCT `po_id`) nk,COALESCE(SUM(IF(`po_id` IS NULL OR LENGTH(`po_id`)=0 OR BINARY `po_id`<>BINARY TRIM(`po_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`po_id`) AS CHAR),256) ORDER BY BINARY `po_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`po_id`,`supplier_id`,`item_id`,`ordered_quantity`,`expected_arrival_date`,`status`) AS CHAR),256) ORDER BY BINARY `po_id` SEPARATOR ''),''),256) rh
 FROM ontology_demo_database.purchase_orders
UNION ALL SELECT 'purchase_orders' tbl,1 side,COUNT(*) n,COUNT(DISTINCT `po_id`) nk,COALESCE(SUM(IF(`po_id` IS NULL OR LENGTH(`po_id`)=0 OR BINARY `po_id`<>BINARY TRIM(`po_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`po_id`) AS CHAR),256) ORDER BY BINARY `po_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`po_id`,`supplier_id`,`item_id`,`ordered_quantity`,`expected_arrival_date`,`status`) AS CHAR),256) ORDER BY BINARY `po_id` SEPARATOR ''),''),256) rh
 FROM cognitive_platform_data.purchase_orders
UNION ALL SELECT 'work_center_calendar' tbl,0 side,COUNT(*) n,COUNT(DISTINCT `calendar_id`) nk,COALESCE(SUM(IF(`calendar_id` IS NULL OR LENGTH(`calendar_id`)=0 OR BINARY `calendar_id`<>BINARY TRIM(`calendar_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`calendar_id`) AS CHAR),256) ORDER BY BINARY `calendar_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`calendar_id`,`wc_id`,`work_date`,`available_hours`,`maintenance_hours`,`overtime_hours`) AS CHAR),256) ORDER BY BINARY `calendar_id` SEPARATOR ''),''),256) rh
 FROM ontology_demo_database.work_center_calendar
UNION ALL SELECT 'work_center_calendar' tbl,1 side,COUNT(*) n,COUNT(DISTINCT `calendar_id`) nk,COALESCE(SUM(IF(`calendar_id` IS NULL OR LENGTH(`calendar_id`)=0 OR BINARY `calendar_id`<>BINARY TRIM(`calendar_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`calendar_id`) AS CHAR),256) ORDER BY BINARY `calendar_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`calendar_id`,`wc_id`,`work_date`,`available_hours`,`maintenance_hours`,`overtime_hours`) AS CHAR),256) ORDER BY BINARY `calendar_id` SEPARATOR ''),''),256) rh
 FROM cognitive_platform_data.work_center_calendar
UNION ALL SELECT 'work_center_shifts' tbl,0 side,COUNT(*) n,COUNT(DISTINCT `shift_id`) nk,COALESCE(SUM(IF(`shift_id` IS NULL OR LENGTH(`shift_id`)=0 OR BINARY `shift_id`<>BINARY TRIM(`shift_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`shift_id`) AS CHAR),256) ORDER BY BINARY `shift_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`shift_id`,`wc_id`,`shift_name`,`start_time`,`end_time`,`available_days`) AS CHAR),256) ORDER BY BINARY `shift_id` SEPARATOR ''),''),256) rh
 FROM ontology_demo_database.work_center_shifts
UNION ALL SELECT 'work_center_shifts' tbl,1 side,COUNT(*) n,COUNT(DISTINCT `shift_id`) nk,COALESCE(SUM(IF(`shift_id` IS NULL OR LENGTH(`shift_id`)=0 OR BINARY `shift_id`<>BINARY TRIM(`shift_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`shift_id`) AS CHAR),256) ORDER BY BINARY `shift_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`shift_id`,`wc_id`,`shift_name`,`start_time`,`end_time`,`available_days`) AS CHAR),256) ORDER BY BINARY `shift_id` SEPARATOR ''),''),256) rh
 FROM cognitive_platform_data.work_center_shifts
UNION ALL SELECT 'work_center_maintenance_schedule' tbl,0 side,COUNT(*) n,COUNT(DISTINCT `maintenance_id`) nk,COALESCE(SUM(IF(`maintenance_id` IS NULL OR LENGTH(`maintenance_id`)=0 OR BINARY `maintenance_id`<>BINARY TRIM(`maintenance_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`maintenance_id`) AS CHAR),256) ORDER BY BINARY `maintenance_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`maintenance_id`,`wc_id`,`maintenance_type`,`start_datetime`,`end_datetime`,`status`,`description`) AS CHAR),256) ORDER BY BINARY `maintenance_id` SEPARATOR ''),''),256) rh
 FROM ontology_demo_database.work_center_maintenance_schedule
UNION ALL SELECT 'work_center_maintenance_schedule' tbl,1 side,COUNT(*) n,COUNT(DISTINCT `maintenance_id`) nk,COALESCE(SUM(IF(`maintenance_id` IS NULL OR LENGTH(`maintenance_id`)=0 OR BINARY `maintenance_id`<>BINARY TRIM(`maintenance_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`maintenance_id`) AS CHAR),256) ORDER BY BINARY `maintenance_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`maintenance_id`,`wc_id`,`maintenance_type`,`start_datetime`,`end_datetime`,`status`,`description`) AS CHAR),256) ORDER BY BINARY `maintenance_id` SEPARATOR ''),''),256) rh
 FROM cognitive_platform_data.work_center_maintenance_schedule
UNION ALL SELECT 'atp_commitments' tbl,0 side,COUNT(*) n,COUNT(DISTINCT `commitment_id`) nk,COALESCE(SUM(IF(`commitment_id` IS NULL OR LENGTH(`commitment_id`)=0 OR BINARY `commitment_id`<>BINARY TRIM(`commitment_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`commitment_id`) AS CHAR),256) ORDER BY BINARY `commitment_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`commitment_id`,`order_id`,`commitment_version`,`committed_date`,`commitment_type`,`confidence_score`,`risk_level`,`reason_chain_json`,`cost_impact`,`capacity_snapshot`,`inventory_snapshot`,`competing_orders`,`created_by`,`created_at`,`actual_delivery_date`,`deviation_days`) AS CHAR),256) ORDER BY BINARY `commitment_id` SEPARATOR ''),''),256) rh
 FROM ontology_demo_database.atp_commitments
UNION ALL SELECT 'atp_commitments' tbl,1 side,COUNT(*) n,COUNT(DISTINCT `commitment_id`) nk,COALESCE(SUM(IF(`commitment_id` IS NULL OR LENGTH(`commitment_id`)=0 OR BINARY `commitment_id`<>BINARY TRIM(`commitment_id`),1,0)),0) bad,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`commitment_id`) AS CHAR),256) ORDER BY BINARY `commitment_id` SEPARATOR ''),''),256) kh,
 SHA2(COALESCE(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(`commitment_id`,`order_id`,`commitment_version`,`committed_date`,`commitment_type`,`confidence_score`,`risk_level`,`reason_chain_json`,`cost_impact`,`capacity_snapshot`,`inventory_snapshot`,`competing_orders`,`created_by`,`created_at`,`actual_delivery_date`,`deviation_days`) AS CHAR),256) ORDER BY BINARY `commitment_id` SEPARATOR ''),''),256) rh
 FROM cognitive_platform_data.atp_commitments
), structure AS (
SELECT c.TABLE_SCHEMA db,c.TABLE_NAME tbl,COUNT(*) col_count,
 SHA2(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(c.ORDINAL_POSITION,c.COLUMN_NAME,c.COLUMN_TYPE,c.IS_NULLABLE,c.COLUMN_DEFAULT,c.EXTRA,c.CHARACTER_SET_NAME,c.COLLATION_NAME,c.COLUMN_COMMENT,c.GENERATION_EXPRESSION) AS CHAR),256) ORDER BY c.ORDINAL_POSITION SEPARATOR ''),256) col_hash
 FROM information_schema.COLUMNS c WHERE c.TABLE_SCHEMA IN ('ontology_demo_database','cognitive_platform_data') AND c.TABLE_NAME IN ('inventory','inventory_inbound','purchase_orders','work_center_calendar','work_center_shifts','work_center_maintenance_schedule','atp_commitments') GROUP BY c.TABLE_SCHEMA,c.TABLE_NAME
), summary AS (
SELECT 0 seq,CONCAT('instance | ',@@hostname,' | ',@@port,' | ',VERSION(),' | ',IF(LOWER(@@server_uuid)='<REDACTED_INSTANCE_UUID>','UUID matches','UUID different'),' | ',IF(LOWER(TRIM(TRAILING '/' FROM REPLACE(@@datadir,CHAR(92),'/')))='c:/programdata/mysql/mysql server 8.4/data','datadir matches','datadir different'),' | ',CURRENT_USER(),' | ',CURRENT_ROLE()) verdict
UNION ALL SELECT 1,CONCAT(TABLE_SCHEMA,' | base=',SUM(TABLE_TYPE='BASE TABLE'),' | views=',SUM(TABLE_TYPE='VIEW'))
 FROM information_schema.TABLES WHERE TABLE_SCHEMA IN ('ontology_demo_database','cognitive_platform_data') GROUP BY TABLE_SCHEMA
UNION ALL SELECT 2,CONCAT(a.tbl,' | rows=',a.n,'/',b.n,' | distinct=',a.nk,'/',b.nk,' | invalid=',a.bad,'/',b.bad,
 ' | keys=',IF(64*GREATEST(a.n,b.n)<=@@group_concat_max_len,IF(a.kh=b.kh,CONCAT('match:',LEFT(a.kh,12)),'differ'),'over-limit'),
 ' | rows-sha=',IF(64*GREATEST(a.n,b.n)<=@@group_concat_max_len,IF(a.rh=b.rh,CONCAT('match:',LEFT(a.rh,12)),'differ'),'over-limit'),
 ' | cols=',s.col_count,'/',t.col_count,'/',IF(64*GREATEST(s.col_count,t.col_count)<=@@group_concat_max_len,IF(s.col_hash=t.col_hash,'match','differ'),'over-limit'),
 ' | PK=',COALESCE((SELECT GROUP_CONCAT(COLUMN_NAME ORDER BY SEQ_IN_INDEX) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA='ontology_demo_database' AND TABLE_NAME=a.tbl AND INDEX_NAME='PRIMARY'),'-'),'/',
 COALESCE((SELECT GROUP_CONCAT(COLUMN_NAME ORDER BY SEQ_IN_INDEX) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA='cognitive_platform_data' AND TABLE_NAME=a.tbl AND INDEX_NAME='PRIMARY'),'-'))
 FROM rowstats a JOIN rowstats b ON a.tbl=b.tbl AND a.side=0 AND b.side=1
 JOIN structure s ON s.tbl=a.tbl AND s.db='ontology_demo_database' JOIN structure t ON t.tbl=b.tbl AND t.db='cognitive_platform_data'
)
SELECT verdict AS evidence FROM summary ORDER BY seq,verdict;
```

### Q2 授权候选与日历的完整摘要

```sql
WITH privs AS (
SELECT TABLE_SCHEMA db, NULL tbl, GRANTEE who, PRIVILEGE_TYPE p, IS_GRANTABLE g, 'schema' level_name FROM information_schema.SCHEMA_PRIVILEGES
UNION ALL SELECT TABLE_SCHEMA,TABLE_NAME,GRANTEE,PRIVILEGE_TYPE,IS_GRANTABLE,'table' FROM information_schema.TABLE_PRIVILEGES
UNION ALL SELECT TABLE_SCHEMA,TABLE_NAME,GRANTEE,PRIVILEGE_TYPE,IS_GRANTABLE,'column' FROM information_schema.COLUMN_PRIVILEGES
), accounts AS (
SELECT u.User uname,u.Host h,u.account_locked lk,u.password_expired ex,CONCAT(QUOTE(u.User),'@',QUOTE(u.Host)) who FROM mysql.user u
WHERE (u.User IN ('be05_ontop_b_ro','be05_ontop_a_ro') OR EXISTS(
 SELECT 1 FROM privs WHERE who=CONCAT(QUOTE(u.User),'@',QUOTE(u.Host)) AND db IN ('ontology_demo_database','cognitive_platform_data') AND p='SELECT'))
), grants_summary AS (
SELECT a.uname,a.h,a.lk,a.ex,
 COALESCE(SUM(p.level_name='schema' AND p.p='SELECT' AND p.db IN ('ontology_demo_database','cognitive_platform_data')),0) db_select,
 COUNT(DISTINCT IF(p.db='ontology_demo_database' AND p.p='SELECT' AND p.level_name='table' AND p.tbl IN ('inventory','inventory_inbound','purchase_orders','work_center_calendar','work_center_shifts','work_center_maintenance_schedule','atp_commitments'), p.tbl,NULL)) src7,
 COUNT(DISTINCT IF(p.db='ontology_demo_database' AND p.p='SELECT' AND p.level_name='table' AND p.tbl IN ('customers','suppliers','finished_items','component_items','work_centers','bom_headers','bom_items','bom_alternatives','item_suppliers','routings','routing_operations','routing_alternatives','routing_operation_dependencies','work_center_setup_matrix'), p.tbl,NULL)) src14,
 COUNT(DISTINCT IF(p.db='cognitive_platform_data' AND p.p='SELECT' AND p.level_name='table' AND p.tbl IN ('inventory','inventory_inbound','purchase_orders','work_center_calendar','work_center_shifts','work_center_maintenance_schedule','atp_commitments'),p.tbl,NULL)) tgt7,
 COALESCE(SUM(p.db NOT IN ('ontology_demo_database','cognitive_platform_data') OR p.p<>'SELECT' OR p.g='YES' OR (p.level_name='table' AND p.db='cognitive_platform_data' AND p.tbl NOT IN ('inventory','inventory_inbound','purchase_orders','work_center_calendar','work_center_shifts','work_center_maintenance_schedule','atp_commitments'))),0) extra,
 (SELECT COUNT(*) FROM information_schema.USER_PRIVILEGES x WHERE x.GRANTEE=a.who AND (x.PRIVILEGE_TYPE<>'USAGE' OR x.IS_GRANTABLE='YES')) glob,
 (SELECT COUNT(*) FROM mysql.global_grants x WHERE x.USER=a.uname AND x.HOST=a.h) dynamic_count,
 (SELECT COUNT(*) FROM mysql.role_edges x WHERE x.TO_USER=a.uname AND x.TO_HOST=a.h) roles,
 (SELECT COUNT(*) FROM mysql.proxies_priv x WHERE x.User=a.uname AND x.Host=a.h) proxies
FROM accounts a LEFT JOIN privs p ON p.who=a.who
GROUP BY a.uname,a.h,a.lk,a.ex,a.who
), cal_rows AS (
 SELECT 0 side,calendar_id,SHA2(CAST(JSON_ARRAY(`calendar_id`,`wc_id`,`work_date`,`available_hours`,`maintenance_hours`,`overtime_hours`) AS CHAR),256) rh FROM ontology_demo_database.work_center_calendar
 UNION ALL SELECT 1,calendar_id,SHA2(CAST(JSON_ARRAY(`calendar_id`,`wc_id`,`work_date`,`available_hours`,`maintenance_hours`,`overtime_hours`) AS CHAR),256) FROM cognitive_platform_data.work_center_calendar
), cal_stats AS (
 SELECT side,COUNT(*) n,LENGTH(GROUP_CONCAT(rh ORDER BY BINARY calendar_id SEPARATOR '')) bytes,
 SHA2(GROUP_CONCAT(SHA2(CAST(JSON_ARRAY(calendar_id) AS CHAR),256) ORDER BY BINARY calendar_id SEPARATOR ''),256) kh,
 SHA2(GROUP_CONCAT(rh ORDER BY BINARY calendar_id SEPARATOR ''),256) vh FROM cal_rows GROUP BY side
), evidence AS (
SELECT 0 seq,CONCAT('calendar | ',s.n,'/',t.n,' | bytes=',s.bytes,'/',t.bytes,' | ', IF(s.bytes=s.n*64 AND t.bytes=t.n*64 AND s.kh=t.kh AND s.vh=t.vh,CONCAT('match keys=',LEFT(s.kh,12),' rows=',LEFT(s.vh,12)),'differ or truncated')) line
 FROM cal_stats s JOIN cal_stats t ON s.side=0 AND t.side=1
UNION ALL SELECT 1,CONCAT('mandatory_roles=',IF(COALESCE(@@mandatory_roles,'') IN ('','NONE'),'NONE','configured'),' | target_triggers=',(SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA='cognitive_platform_data'))
UNION ALL SELECT 2,CONCAT(uname,'@',IF(h IN ('localhost','127.0.0.1','::1'),h,'other-host-pattern'),
 ' | ',src7,'/7 ',src14,'/14 ',tgt7,'/7 | schemaSelect=',db_select,' extra=',extra,' G=',glob+dynamic_count,' roles=',roles,' proxies=',proxies,' locked/expired=',lk,'/',ex)
 FROM grants_summary
)
SELECT /*+ SET_VAR(group_concat_max_len=8192) */ line AS evidence FROM evidence ORDER BY seq,line;
```

### Q3 真实场景聚合

```sql
SELECT CAST(JSON_OBJECT(
'A05',JSON_OBJECT('customers',(SELECT COUNT(*) FROM ontology_demo_database.customers),'orders',(SELECT COUNT(*) FROM ontology_demo_database.customer_orders),'atp_actual',(SELECT COUNT(actual_delivery_date) FROM cognitive_platform_data.atp_commitments),'atp_orders',(SELECT COUNT(DISTINCT order_id) FROM cognitive_platform_data.atp_commitments),'link',(SELECT COUNT(*) FROM cognitive_platform_data.atp_commitments a JOIN ontology_demo_database.customer_orders o ON CAST(o.order_id AS BINARY)=CAST(a.order_id AS BINARY)),'due_from',(SELECT MIN(committed_date) FROM cognitive_platform_data.atp_commitments),'due_to',(SELECT MAX(committed_date) FROM cognitive_platform_data.atp_commitments)),
'A06',(SELECT JSON_OBJECT('material_plant_loc',COUNT(DISTINCT item_id,plant_id,storage_location),'plants',COUNT(DISTINCT plant_id),'locations',COUNT(DISTINCT storage_location),'times',COUNT(DISTINCT last_updated),'snapshot',MIN(last_updated),'positive_transit',SUM(in_transit_qty>0),'reserved',SUM(reserved_qty>0),'formula',SUM(available_qty=on_hand_qty-reserved_qty+in_transit_qty),'demo',SUM(item_id='DEMO-T04-MATERIAL')) FROM cognitive_platform_data.inventory),
'inbound',(SELECT JSON_OBJECT('statuses',GROUP_CONCAT(DISTINCT status ORDER BY status),'eta_from',MIN(expected_arrival_date),'eta_to',MAX(expected_arrival_date),'demo',SUM(item_id='DEMO-T04-MATERIAL')) FROM cognitive_platform_data.inventory_inbound),
'transit_overlap',(SELECT COUNT(*) FROM cognitive_platform_data.inventory_inbound b JOIN cognitive_platform_data.inventory i ON CAST(i.item_id AS BINARY)=CAST(b.item_id AS BINARY) AND i.in_transit_qty>0 AND i.in_transit_qty=b.quantity),
'po_match',(SELECT COUNT(*) FROM cognitive_platform_data.inventory_inbound b JOIN cognitive_platform_data.purchase_orders p ON b.source_type='PO' AND CAST(b.source_id AS BINARY)=CAST(p.po_id AS BINARY) AND CAST(b.item_id AS BINARY)=CAST(p.item_id AS BINARY) AND b.expected_arrival_date=p.expected_arrival_date AND b.quantity=p.ordered_quantity),
'A07',(SELECT JSON_OBJECT('all',COUNT(*),'approved',SUM(approval_status='Approved'),'valid_ratio',SUM(substitution_ratio>0)) FROM ontology_demo_database.bom_alternatives),
'alt_unit',(SELECT COUNT(*) FROM ontology_demo_database.bom_alternatives a JOIN ontology_demo_database.component_items i ON CAST(a.alt_item_id AS BINARY)=CAST(i.item_id AS BINARY) WHERE NULLIF(TRIM(i.base_unit),'') IS NOT NULL),
'alt_stock',(SELECT COUNT(*) FROM ontology_demo_database.bom_alternatives a JOIN cognitive_platform_data.inventory i ON CAST(a.alt_item_id AS BINARY)=CAST(i.item_id AS BINARY)),
'alt_supplier',(SELECT COUNT(*) FROM ontology_demo_database.bom_alternatives a JOIN ontology_demo_database.item_suppliers i ON CAST(a.alt_item_id AS BINARY)=CAST(i.item_id AS BINARY) JOIN ontology_demo_database.suppliers s ON CAST(s.supplier_id AS BINARY)=CAST(i.supplier_id AS BINARY)),
'B3.2',JSON_OBJECT('production',(SELECT COUNT(*) FROM ontology_demo_database.production_orders),'operations',(SELECT COUNT(*) FROM ontology_demo_database.operations),'BOM',(SELECT COUNT(*) FROM ontology_demo_database.bom_headers),'BOM_lines',(SELECT COUNT(*) FROM ontology_demo_database.bom_items),'routes',(SELECT COUNT(*) FROM ontology_demo_database.routings),'templates',(SELECT COUNT(*) FROM ontology_demo_database.routing_operations),'workcenters',(SELECT COUNT(*) FROM ontology_demo_database.work_centers),'po_supplier',(SELECT COUNT(supplier_id) FROM cognitive_platform_data.purchase_orders)),
'named_coverage_objects',(SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA IN ('ontology_demo_database','cognitive_platform_data') AND TABLE_NAME REGEXP 'reservation|snapshot|observation|coverage|manifest|otd|certif|contract')
) AS CHAR) evidence;
```
