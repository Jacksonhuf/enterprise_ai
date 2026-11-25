# BE-04 实施与验证状态

2026-11-20（北京时间）。这是专项批准前的阶段记录，当时状态为 **PARTIAL**。最新审批与执行结果见 [BE-04 验收与真实运行报告](BE-04_execution_report_20261120.md)。

## C1 实施

- C1 持有 Data Source、Data Resource 和资源来源批次的写入权威。内部服务提供登记、按 revision 更新、精确范围列表、名称/ID 子串搜索及详情。改版冲突、对象类型不兼容、非 Document 派生目标等情况有确定的错误结果。
- 关系资源区分持有型和引用型，登记物理位置与带时区的原生注释采集时间。图元数据的加载证据使用可选批次 ID。Document 为主要资源，Chunk、Vector、Index 通过 Document 关联使用。数据源连接字段为结构化定位及 credential_ref。
- 使用 BE-02 G1 既有公开接口。每次访问校验精确动作和稳定 ID 选择集，每个选择集最多 32 个 ID。来源与父项或来源关联独立受范围约束。查询 SQL 对授权 ID 进行参数绑定，返回值的关联也按授权过滤。默认身份和策略缺失时拒绝。
- 连接工厂由可信装配注入。Repository 使用独占表和显式事务，更新使用 revision 比较，来源关联随资源更新原子替换。初次装配与实际 SQL 迁移等待 G-DB。

## 交付文件

| 路径 | 内容 |
|---|---|
| backend/src/cognitive_platform/domains/c_resources/c1_model.py、c1_service.py、c1_mysql.py | C1 类型、内部服务、MySQL 事务和查询。 |
| backend/tests/unit/test_c1_metadata.py、backend/tests/contract/test_c1_contract.py、backend/tests/integration/test_c1_mysql.py | 模型、真实 G1 接口契约与 SQL 参数、获准后运行的真实 MySQL 测试。 |
| scripts/migrations/c1/001_create_c1_metadata.sql | 待批准的 C1 专属三表迁移。 |
| scripts/data_prep/be04/mysql_copy.py、mysql_plan.py、verify_mysql.py | 独立命令行复制、结构和行摘要核对、只读独立校验。 |
| scripts/data_prep/be04/mysql_mapping.json、mysql_target_schema.sql、mysql.env.example、README.md、tests/test_mysql_tools.py | 固定列映射、待审目标 DDL、配置示例、使用说明和回归测试。 |
| docs/development/reports/BE-04_*.md | S0 现场证据、MySQL 审批材料、图设计审查和本任务状态。 |

Git 基线为 master / 3d27ff3；BE-04 差异均为上述新增文件，暂存区为空。起止已跟踪差异均为已有 4 文件 +379/-164。新增 Python 文件通过 AST 和行尾空白检查；已跟踪差异通过 git diff --check。

## 验证证据

Python 3.13.8，mysql-connector-python 26.7.0，MySQL 8.4.11，RDFLib 7.6.0，Neo4j Python 驱动 6.4.1。执行 pytest 时已设置 PYTHONPATH 指向 backend/src，普通测试禁用 dotenv、缓存与真实写入开关。

~~~powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --tb=short backend/tests/unit backend/tests/contract backend/tests/integration/test_c1_mysql.py backend/tests/integration/test_b1_mysql.py scripts/data_prep/be04/tests
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --tb=no backend/tests/integration/test_mysql_connection.py
.\.venv\Scripts\python.exe -B -m pip check
~~~

| 验证 | 状态 |
|---|---|
| 单元、契约和离线工具替身测试 | 158 通过。其中既有 BE-01/02/03 回归 116，C1 单元/契约 32，MySQL 工具 10。有一条 Starlette TestClient 弃用警告。 |
| 真实 MySQL 连接冒烟 | 1 通过，当前应用配置、原连接测试。 |
| 真实 MySQL 业务源 dry-run | 使用既有连接在子进程内运行 mysql_copy --dry-run，用户凭据由既有配置安全传给连接器。7 表 85 行，源结构及键摘要已核对，运行 ID 3bcdb5ec-3c64-465a-a7b4-d84a35dda1cc，状态 target_not_checked，退出 0。 |
| 真实 C1、BE-03 持久化回归 | 显式写入测试共 3 项跳过，其中 C1 1 项、BE-03 2 项，均为 NOT_RUN。 |
| 真实 7 表目标 DDL、复制、独立验证和重复运行 | NOT_RUN。现场目标库尚未发现。 |
| Neo4j 目标实例与真实加载 | 项目配置的本机 Bolt 端点只读连接返回 ServiceUnavailable，TCP 探测超时。实例版本和现有图写入条件仍未查实。图代码待设计批准，真实写入 NOT_RUN。 |

## 未决与审批记录

| 审批 | 状态和下一阶段 |
|---|---|
| G0 | 用户明确批准 D01–D16。Neo4j 补充要求将设计批准设为图代码的前置关口，数据范围严格为 14 张表。 |
| G-DB | 待批。建议明确选址的 ecp_c1_be04_test 及 C1 合成记录测试范围。正式平台元数据库选址仍 OPEN。 |
| G-MYSQL-LOAD | 待批。根据现场源快照提交了 7 表、85 行、列与注释、受控账号、事务、空目标/同比对和回退说明。 |
| G-GRAPH-MAP | 待批。Git 中的 B1 TTL 1.1.0 和摘要已定位；正式生效记录未查实。14 表映射含明确技术边、开放端点、排除范围和稳定 IRI。预测 67 节点、83 条关系，实际转换证据待图设计通过后的工具实现。 |
| G-NEO4J-WRITE | 待目标、账号、约束和写入范围实检后独立审批。 |

回滚与恢复见 [MySQL 审批草案](BE-04_mysql_gates_review_20261120.md) 和 [Neo4j 图设计审查](BE-04_neo4j_instance_design_and_ttl_mapping_review_20261120.md)。正式设计的 OPEN 状态延续，包括生产 G1 策略接入、A6 的 B1 正式生效证据及图扩展语义。已取得的证据无需调整正式业务设计。
