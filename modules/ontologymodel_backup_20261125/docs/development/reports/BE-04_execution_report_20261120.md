# BE-04 验收与真实运行报告

2026-11-20（北京时间）。**BE-04 已批准的最小后端研发及独立离线数据准备验收通过，可提交项目负责人最终审查。** C1 的真实持久化验收落在隔离测试库；正式平台部署和真实资源的 C1 登记尚未实施。下述结论依据已留存的真实运行记录、测试结果及本次交付文件检查。

## 最终验收结论与适用范围

| 交付范围 | 最终结论 | 验收依据 |
|---|---|---|
| C1 内部后端研发 | 已完成，PASSED | 模型、Repository、内部服务、受控登记/修改/查询、Document 派生关系和授权过滤已交付。单元/契约测试通过，专属隔离库真实集成测试独立执行通过。 |
| 独立离线脚本包 | 已完成，PASSED | MySQL 复制、Neo4j 转换/加载和两类独立校验均有真实源码、固定映射、配置示例、DDL、使用说明及测试。 |
| MySQL 离线数据准备 | 已完成，PASSED | 7 表 85 行已写入 cognitive_platform_data，独立核验和幂等复跑通过。 |
| Neo4j 离线数据准备 | 已完成，PASSED | 14 表 59 行转换后真实写入 67 个业务及结构节点、1 个批次节点、83 条关系。独立校验、来源追溯及幂等复跑通过。 |
| 正式平台部署 | 尚未实施，NOT_RUN；库址 OPEN | 正式平台元数据库尚未选定，C1 迁移仅在 ecp_c1_be04_test 执行。生产可信身份、策略提供方及运行时连接装配尚未接入。当前应用入口仅装配健康路由。 |
| 真实业务资源的 C1 登记 | 尚未实施，NOT_RUN | 隔离库仅有 3 个合成数据源、7 个合成资源和 1 条来源关系。实际源表、复制目标及 Neo4j 实例尚未通过 C1 服务正式登记；图内 be04-src-* 是离线来源清单的稳定引用。 |

研发及离线数据准备的验收结论为 PASSED。正式元数据库部署、生产身份接入、真实 C1 资源登记及 B1 的 A6 正式生效仍需后续任务实施并验收。离线图数据可按源库、表、键和批次追溯，正式 C1 登记的引用闭环待该任务补齐。

## 审批与环境

- D01–D16 获整体批准。G-DB、G-MYSQL-LOAD、G-GRAPH-MAP 获用户确认并放行。用户同意本次离线操作使用现有管理账号。在因历史图数据停止后，用户人工核实并明确授权清理现有 14 个节点、8 条关系，随后直接执行已审批的图加载和验证。
- MySQL `127.0.0.1:3306` 为 8.4.11。Python 3.13.8，MySQL Connector 26.7.0，RDFLib 7.6.0，Neo4j Python 驱动 6.4.1。本次复查 Neo4j 服务端为 **5.26.32 Community**。
- `master`，HEAD `3d27ff3`。BE-04 交付为新增文件。原有四个已跟踪文件仍是既有 `+379/-164` 差异，暂存区为空。

## C1 持久化 · PASSED

在批准的本机隔离库 `ecp_c1_be04_test` 显式应用三表迁移。DDL 通过 `be04_c1_ddl@127.0.0.1` 的表级 `CREATE`/`REFERENCES` 权限执行。`be04_c1_test@127.0.0.1` 使用三表最小权限进行测试，其中更新限制到应用实际更新列。

| 表 | 现场留存合成记录 |
|---|---:|
| `c1_source` | 3 |
| `c1_resource` | 7 |
| `c1_resource_origin` | 1 |

真实 MySQL 集成测试退出 0，一项通过。实际路径覆盖跨连接重读、使用 G1 授权范围过滤结果、持有型/引用型、原生注释快照、图来源更新、Document 与三种派生资源、重复键失败、旧版本失败及并发更新单方获准。

代码采用可信连接工厂，内部用例使用显式稳定 ID 集，通过 revision 比较更新。数据源仅有结构化定位和凭据引用字段。正式平台元数据库仍未指定，验证数据保留在隔离库。

## MySQL 离线复制 · PASSED

在批准的同实例目标 `cognitive_platform_data` 显式创建七张表。`be04_data_ddl@127.0.0.1` 使用七表 `CREATE` 权限。实际 `SHOW CREATE TABLE` 的七表摘要与审批清单逐表一致，目标触发器为零。初始化后七表为空，无源库权限变更。数据复制按最终指示使用原管理账号，源连接始终处于只读一致性事务，目标为单独事务连接。

第一次专用写入账号尝试因 `SELECT ... FOR UPDATE` 的权限前提返回 MySQL 1142，在写入前回滚。修正为 `SELECT ... FOR SHARE` 保留目标锁定读，并使用显式获批的同账号模式复跑。`be04_data_read`、`be04_data_insert` 已按目标表权限创建，最终批次用现有管理账号。数据库在线事务失败可回滚未提交数据，提交状态不明确时通过独立校验确定结果。

| 运行阶段 | 运行 ID | 现场结果 |
|---|---|---|
| 目标只读计划 | `d1a967b4-2885-41e9-89df-6ce96e415415` | `empty`，退出 0 |
| 首次复制 | `279593ae-d561-4028-ae6c-06e4c18f8138` | `copied`，退出 0 |
| 独立只读核验 | `5b7a2f1e-efec-45ee-be1e-55e9be148986` | `verified`，退出 0 |
| 显式幂等复跑 | `8c4170ff-ba2b-41f5-8625-3d658e172bf8` | `identical`，退出 0 |
| 复跑后独立核验 | `3ba635fc-7a49-490c-bd15-0d608b1df9b9` | `verified`，退出 0 |

最终复制批次于北京时间 18:20:22 提交。以下为复跑后源目标一致结果。摘要由稳定键排序后的原始业务键及全部映射列生成。

| 表 | 源行数 | 目标行数 | 业务键 SHA-256 | 全列 SHA-256 |
|---|---:|---:|---|---|
| `inventory` | 9 | 9 | `5ef9a961f04844e4f9f99cd47cd8e2dd4c4e92847f074103bdf305360955f036` | `af4d07f8002cd03fd914ef1b87f34179f85d14e02494208727d7afd06b31312f` |
| `inventory_inbound` | 2 | 2 | `6b53f2066b2d79cc20d5920068621df49c1d3c98ca3e79b47f01a8650c1619ad` | `0b13148a9cec59d17f9676dfd7732ea55e207eee2e2aa52c619588b070ea34b3` |
| `purchase_orders` | 2 | 2 | `0389c02a3fe7de077ae87f7b95c7ca0329d469be37b1047564bfbaadef625754` | `31b77d744efe4956f778d36479c594ec62076ce7af7d9c385b8a8920d0d9271c` |
| `work_center_calendar` | 70 | 70 | `773782a97abfe71c566bf70349d39fdce01d81bb68eeb363e0e1b1240ca1bc55` | `2d39a885448c51ff96d817d3b15128f795f107492d0f5e8f9f4f7c084451cc1e` |
| `work_center_shifts` | 0 | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `work_center_maintenance_schedule` | 0 | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `atp_commitments` | 2 | 2 | `aca6b646e59a253ce33d993076d0ef4bfe9d2dfafe47986cdb8b459e7c7b86c1` | `b6accb8d2e2a274817f0832c0def9a1df192f93bf2db1d1f241b2283fa213b44` |

## Neo4j 转换及现场状态

用户指定的 14 表，合计 59 行，全部在真实 MySQL 上完成转换，无缺失或歧义引用。两次转换使用相同 TTL、映射和示例来源资源 ID，摘要相同。空的路由模板依赖与换型矩阵通过非空合成样例测试。

- 审批通过的 B1 锚点为 TTL `1.1.0` 和原始 SHA-256。正式 A6 生效状态仍为 OPEN。本图范围为 14 张来源表的选择性持久化。
- 干跑 ID `6c54c8d3-7c78-464c-8dab-7772018211bc`，生成 67 个业务/结构节点、83 条关系。覆盖报告按表给出输入、映射、拒绝、节点、边及来源 ID。
- 图指纹 `929fff7e4edf63621dbac101f059e1a21559679836624621db100ae05ec82b2d`。再次执行检查目标时，源端计算仍为该指纹。
- 历史预检 `a9d8bed1-cfe3-421b-b596-660d12af09ca` 返回 `ServiceUnavailable`。本次条件式执行已成功连入项目 `.env` 配置的 `bolt://localhost:7687` / `neo4j`，现场核对结果见下表。
- Neo4j 转换、加载代码及独立验证已交付。替身测试通过加载及同图重跑检查，验证了内容冲突阻断。

### G-NEO4J-WRITE 历史预检

| 检查 | 本轮现场结果 |
|---|---|
| 实例和目标库 | Neo4j 5.26.32 Community。实际目标为标准数据库 `neo4j`，在线、读写模式、无别名。 |
| 认证和权限 | `SHOW CURRENT USER` 确认已认证用户 `neo4j`，无需变更口令。只读预检查询成功。因目标冲突停在写入前，建约束与写入权限的实际验证为 `NOT_RUN`。 |
| B1 与映射一致性 | TTL `1.1.0`，原始 SHA-256 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`。映射 SHA-256 `f72c4017bd08fe0557e707aea60140b5b9ebea585b9a8d3be318f65a5352514c`。本轮 14 表转换仍为 67 个业务及结构节点、83 条关系，无阻断引用，图摘要与已批准映射此前的转换证据一致。 |
| 目标已有数据 | **14 个节点、8 条关系**。与空目标和匹配投影所需的 67 个业务及结构节点加一个批次节点、83 条关系均不符。预检返回 `GRAPH_TARGET_COUNTS_DIFFER`，条件式执行停止。 |
| 目标约束 | `SHOW CONSTRAINTS` 返回 0 条。约束创建、节点和关系写入、加载后来源与一致性验证及现场幂等复跑均为 `NOT_RUN`。本轮新增节点 0、关系 0。 |

以上为清理授权前的历史预检。后续实际执行结果如下。

### 获清理授权后的真实加载 · PASSED

2026-11-20 北京时间 **18:55:02–18:55:04**，目标为 `bolt://localhost:7687` 的 `neo4j` 数据库，Neo4j 5.26.32 Community，使用获批的项目配置账号。实际清理前在事务内再次核对 14 个节点、8 条关系，删除计数完全一致，清理后计数为零。随后显式执行已审批的 `neo4j_target_constraints.cypher`，创建 `be04_instance_id` 和 `be04_load_dataset` 两个唯一性约束。首次加载事务、独立验证及复跑均成功。

| 阶段 | 运行 ID | 实际结果 |
|---|---|---|
| 首次加载 | `300edcc0-1f74-423b-9be6-7772443db937` | `loaded`，退出 0 |
| 独立只读校验 | `bd6d9dde-a9c3-4f11-9252-a40ed52bce45` | `verified`，退出 0 |
| 幂等复跑 | `63b88f69-6a58-450d-8394-4956d0695eed` | `identical`，退出 0，沿用首次加载批次 |
| 复跑后独立校验 | `fad47933-3f79-48d3-9a2a-38874f731f9c` | `verified`，退出 0 |

最终数据库实有 **68 个节点、83 条关系**。其中 **67 个业务及结构节点、1 个加载批次节点**。独立验证重新读取全部 14 表，比较各实例标签、属性、关系类型、端点、稳定身份、来源属性及批次摘要。源与目标全量指纹均为 `929fff7e4edf63621dbac101f059e1a21559679836624621db100ae05ec82b2d`。再次加载后节点数、关系数和首次批次完全一致。额外来源查询确认节点和关系的来源字段缺失数各为 **0**。

| 来源表 | 源行数 | 业务及结构节点 | 关系 | 拒绝记录 |
|---|---:|---:|---:|---:|
| customers | 4 | 4 | 0 | 0 |
| suppliers | 5 | 15 | 10 | 0 |
| finished_items | 4 | 4 | 0 | 0 |
| component_items | 6 | 6 | 0 | 0 |
| work_centers | 5 | 10 | 5 | 0 |
| bom_headers | 3 | 3 | 3 | 0 |
| bom_items | 8 | 8 | 24 | 0 |
| bom_alternatives | 1 | 1 | 2 | 0 |
| item_suppliers | 6 | 0 | 6 | 0 |
| routings | 4 | 4 | 8 | 0 |
| routing_operations | 12 | 12 | 24 | 0 |
| routing_alternatives | 1 | 0 | 1 | 0 |
| routing_operation_dependencies | 0 | 0 | 0 | 0 |
| work_center_setup_matrix | 0 | 0 | 0 | 0 |
| 合计 | 59 | 67 | 83 | 0 |

来源资源引用沿用已批准干跑的 `neo4j_sources.example.json` 中 `be04-src-*` 稳定标识，作为本次离线来源清单引用。对应 C1 实际资源登记未包含在本次图写入操作中。两张空表的非空转换规则已有合成测试证据，现场仅验证空输入覆盖。TTL 与图映射文件 SHA-256 在加载前后均与审批值一致。

实际执行复用了现有 CLI 的 `neo4j_load --execute --target-database neo4j --sources scripts/data_prep/be04/neo4j_sources.example.json --use-configured-account` 与 `verify_neo4j --sources scripts/data_prep/be04/neo4j_sources.example.json`。MySQL 来源凭据仅在本机过程环境内注入。清理、约束、四次运行和最终来源统计的完整脱敏证据保存在 [真实运行记录](BE-04_neo4j_real_run_20261120.json)。

## 文件与测试

- C1 模型、内部服务和 Repository 位于 `backend/src/cognitive_platform/domains/c_resources/`。相应单元、契约和真实 MySQL 测试位于 `backend/tests/`。迁移位于 `scripts/migrations/c1/001_create_c1_metadata.sql`。
- 关系型和图命令行工具、两个映射、非敏感配置、目标结构、测试及操作说明位于 [独立离线包](../../../scripts/data_prep/be04/README.md)。
- [S0 现场字段和注释](BE-04_s0_read_only_20261120.md)、[MySQL 审批范围](BE-04_mysql_gates_review_20261120.md)、[图设计审查](BE-04_neo4j_instance_design_and_ttl_mapping_review_20261120.md)。

~~~powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --tb=short backend/tests/unit backend/tests/contract backend/tests/integration/test_c1_mysql.py backend/tests/integration/test_b1_mysql.py scripts/data_prep/be04/tests
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider backend/tests/integration/test_c1_mysql.py
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --tb=no backend/tests/integration/test_mysql_connection.py
.\.venv\Scripts\python.exe -B -m pip check
~~~

普通回归命令使用 `PYTHONPATH=backend/src`、禁用 dotenv 与写入型测试开关。图加载完成后本轮重新执行普通回归，**166 通过、3 跳过、1 条 Starlette TestClient 弃用警告，耗时 8.12 秒，退出 0**。三项跳过涵盖 C1 一项与 BE-03 两项，C1 在上述独立执行中已获真实通过。BE-03 两项真实写入本轮未复跑。原 MySQL 连接冒烟 **1 通过**，`pip check` 通过，后两项为前一阶段证据。

### 3 项跳过测试的逐项说明

| 文件与测试 | 此次普通回归的跳过条件 | 独立验证证据及验收口径 |
|---|---|---|
| backend/tests/integration/test_c1_mysql.py · test_mysql_metadata_survives_reconnect_with_authorized_results_and_link_updates | 未开启 C1_MYSQL_L2=1，按测试模块的 skipif 跳过 | 已在本任务获准的 ecp_c1_be04_test 独立运行，1 项通过，耗时 0.87 秒，退出 0。该次独立结果支持 C1 隔离持久化验收，普通回归统计仍记 SKIPPED。 |
| backend/tests/integration/test_b1_mysql.py · test_mysql_u01_through_u09_reads_back_versions_and_scopes | 未开启 B1_MYSQL_L2=1，按测试模块的 skipif 跳过 | BE-04 本轮未重跑该真实写入测试，状态 NOT_RUN。BE-03 历史证据留在其交付报告，本次验收计数不纳入该项通过。 |
| backend/tests/integration/test_b1_mysql.py · test_mysql_u05_u10_failed_insert_rolls_back_and_concurrent_retry_is_idempotent | 未开启 B1_MYSQL_L2=1，按测试模块的 skipif 跳过 | BE-04 本轮未重跑该真实写入测试，状态 NOT_RUN。现有 BE-03 单元和契约回归包含在 166 项通过结果内。 |

以上 166 项通过、3 项跳过是图加载完成后的实际命令结果。本次最终报告整理只进行文件、记录和 Git 检查，沿用该次证据。Neo4j 真实加载、两次独立校验及一次幂等复跑分别有运行 ID，均退出 0。

真实离线命令为 `python -B -m scripts.data_prep.be04.mysql_copy --dry-run --allow-shared-account`、`python -B -m scripts.data_prep.be04.mysql_copy --execute --allow-shared-account`、`python -B -m scripts.data_prep.be04.verify_mysql --allow-shared-account`，在本机过程内安全注入角色设置。图执行了 `python -B -m scripts.data_prep.be04.neo4j_load --dry-run` 与只读 `--check-target`。

已提交目标备有完整行数与键/列摘要，图备有首次加载批次、全量实例摘要和实际来源统计。若需撤销部署，应明确受影响的库、表或图批次，再单独批准恢复范围。历史 Demo 数据的清理已按本次明确授权完成。当前业务蓝图、G1 契约和 TTL 权威边界继续适用。任务获批的最小工程与离线加载范围已完成，正式元数据库部署、生产身份和 A6 发布状态作为 OPEN 继续记录。

## 最终交付文件与 Git 检查

本次核对交付文件的存在性、Python 语法、JSON 格式、报告链接、运行记录一致性及 TTL/映射摘要。交付清单共 30 个文件。

| 目录 | 文件清单 |
|---|---|
| backend/src/cognitive_platform/domains/c_resources/ | c1_model.py、c1_mysql.py、c1_service.py |
| backend/tests/ | unit/test_c1_metadata.py、contract/test_c1_contract.py、integration/test_c1_mysql.py |
| scripts/migrations/c1/ | 001_create_c1_metadata.sql |
| scripts/data_prep/be04/ | mysql_copy.py、mysql_plan.py、verify_mysql.py、graph_plan.py、neo4j_load.py、neo4j_store.py、verify_neo4j.py、mysql_mapping.json、neo4j_mapping.json、neo4j_sources.example.json、mysql.env.example、neo4j.env.example、mysql_target_schema.sql、neo4j_target_constraints.cypher、README.md、tests/test_mysql_tools.py、tests/test_neo4j_tools.py |
| docs/development/reports/ | BE-04_execution_report_20261120.md、BE-04_implementation_status_20261120.md、BE-04_mysql_gates_review_20261120.md、BE-04_neo4j_instance_design_and_ttl_mapping_review_20261120.md、BE-04_neo4j_real_run_20261120.json、BE-04_s0_read_only_20261120.md |

工作区为 master，HEAD 3d27ff3。暂存区为空。已有四个已跟踪修改为 .env.example、AGENTS.md、README.md、requirements.txt，合计 +379/-164；后端源码、测试、契约、开发文档及迁移等已有未跟踪文件继续保留。BE-04 上述 30 个交付文件均为未跟踪文件，尚未纳入 Git 提交。

本次最终报告整理仅修改本文件。对 Git 可见文件逐个比较整理前后的 SHA-256，唯一内容变化为本文件，文件集合一致。git diff --check 通过。Git 保留原分支、HEAD 和索引状态，提交与推送均未执行。
