# BE-06 A1/A2/A3 后端执行报告与 G2-DB 验证

2026-11-21（北京时间）。G0 核验、G1 实现与离线验证、G2-DB 真实隔离 MySQL 验证均已完成。项目负责人已签收 BE-06 并批准继续后续工作。

## S0 只读核验

启动时分支为 `master`，HEAD `3d27ff3`。`git status --short --branch` 显示 `.env.example`、`AGENTS.md`、`README.md`、`requirements.txt` 存在跟踪差异，BE-01—05 源码、测试、契约、历史报告、脚本及 BE-06 说明书等已有未跟踪成果。说明书在 `docs/development/BE-06_a1_a2_a3_unified_asset_management_backend.md`，保留原件。

依据为根 `AGENTS.md`、基线索引、业务蓝图/能力目录/决策日志 V1.2（CAP-001—003、DEC-004/005/007）、产品 V1.1 §2/3/5/7.1/11、技术架构与工程参考 V0.3、修订登记 V0.3 §0/8、H03 V1.1 和技术交接 V0.3、BE06-D01—D14。现场核对了 BE-01 工程边界、BE-02 安全及 A/B/C 契约、BE-03 B1 交付、BE-04 C1 交付及验收、BE-05 S4 和下列源码、脚本及测试。

| 能力 | 仓库事实、现有能力及缺口 | G1 使用方式 |
|---|---|---|
| BE-01 | `main.py` 装配 `/health`。`db.py` 的 Connector 连接工厂由环境配置选库，B1/C1/A5 各自注入连接。 | 沿用显式连接工厂、参数化 SQL 和单独迁移。BE-06 不装配生产连接。 |
| G1 | BE-02 `AccessControl.authorize(evidence, AccessRequest)` 核验 User 及适用的 Application/Agent 和精确范围。生产身份、策略及可指派主体目录缺失。 | 复用公开决策接口。A3 明确指派再经可信目录核验，缺失按默认拒绝处理。 |
| B1 | `Model(domain, model)` 对应 `B1Service.catalog`。B1 迁移中 `domain_key` 主键、`model_key` 唯一。目录返回 `key/label`，无当前确切版本或可信 Owner。 | 始终选择精确逻辑键并校验返回。版本包和 TTL 保持专业权威。 |
| C1 | `C1Service.get_resource` 按 `resource_id` 读取。迁移中 `resource_id` 主键。源和关联数据另有范围；资源标题、类型、修订可独立读取。 | 只投影三类主要资源。历史 BE-04 真实持久化和加载已有回执，正式业务资源登记仍 `NOT_RUN`。 |
| A5 | `A5Service.get` 用 `mapping_id` 读取当前候选，复核 B1/C1 依赖。迁移中 `mapping_id` 主键，修订表以 `(mapping_id, revision)` 为主键。 | 投影配置名、类型、修订。历史 BE-05 `A5_CORE`、`ONTOP_POC_A/B` 为阶段性 `PASSED`，完整 `C1_A5_C2_INTEGRATION` 为 `BLOCKED / NOT_RUN`。 |
| A1/A2/A3 | 现场 `a_assets/` 仅有 A5 源码。已存在 `scripts/migrations/{b1,c1,a5}/001_*.sql`，各自拥有专表。 | 新增 A 域四表、服务及测试。内置专业适配可在白名单内接通公开读入口，无需更改既有模块。 |

G0 计划为先实现确切引用和授权，再实现 A 域事务及 CAS，最后验证专业接口、故障路径和离线回归。拟新增 `a_assets/a123_*.py`、BE-06 单元/契约/集成测试、内部契约、A 域迁移草案及本报告。G2 草案基于历史回环实例 `127.0.0.1:3306`，最终操作范围见下节。本任务未核验实例现场数据或账号，已知 OPEN 为生产身份/主体目录、隔离库现场、A6 正式生效和真实跨域闭环。当前 G1 代码范围未发现需要改变已确认设计的冲突。

## S1 实现与离线证据

A1 预检给出建议显示名、分类与最小 Owner 缺项。登记重新核验同一专业对象和 G1 精确范围，生成 UUID；同一逻辑引用由 InnoDB 唯一键串行化，竞争输方回滚后按授权专业键在新事务读取已提交的 ID。复用已有绑定时不触发 A2/A3 写入。A2 采用有限多维值和标签，过滤只查询经 G1 整体验证的显式 ID。A3 对主 Owner、可选维护主体核验真实性及可指派权限；三类内部修订各自 CAS。A3 更新和历史共同提交，来源快照刷新独立写 A1。

采用四表实现。A1 在一张表内保存身份、稳定绑定和有限快照，A2 独立保存描述及有界分类字段，A3 独立保存当前责任和追加历史。登记、A2 初始化、A3 当前值与初始历史共享 A 域事务。A5/C1/B1 核验均在 A 写事务之前。操作最小权限与数据形状见 [内部契约](../../../contracts/BE-06_a123_asset_management_contract.md)。

以下从仓库根目录执行，Python 为现有 `.venv` 的 3.13.8。`PYTHON_DOTENV_DISABLED=1` 在导入前设定，真实 MySQL 门禁全部关闭。基本连接冒烟 `test_mysql_connection.py` 未纳入。BE-04 脚本测试使用离线夹具及替身，A5 PoC 回归包含 SQLite 内存和替身，未启动外部组件。

```powershell
$env:PYTHONPATH='backend/src'
$env:PYTHON_DOTENV_DISABLED='1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTEST_ADDOPTS=''
$env:BE06_MYSQL_L2='0'
$env:A5_MYSQL_L2='0'
$env:B1_MYSQL_L2='0'
$env:C1_MYSQL_L2='0'

$base=Join-Path (Resolve-Path .venv) ('be06-unit-' + [guid]::NewGuid().ToString('N'))
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $base backend/tests/unit/test_be06_a123_service.py backend/tests/contract/test_be06_a123_contract.py

$base=Join-Path (Resolve-Path .venv) ('be06-regression-' + [guid]::NewGuid().ToString('N'))
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $base backend/tests/unit backend/tests/contract backend/tests/integration/test_be06_a123_mysql.py backend/tests/integration/test_a5_mysql.py backend/tests/integration/test_b1_mysql.py backend/tests/integration/test_c1_mysql.py scripts/data_prep/be04/tests
```

| 实际运行 | 退出码 | 通过 | 失败 | 跳过 | 详情 |
|---|---:|---:|---:|---:|---|
| BE-06 专项末次运行 | 0 | 23 | 0 | 0 | 0.34 秒。包含实际 B1/C1/A5 服务加合成仓储、内存事务、模拟 Connector 和 DDL 静态检查。 |
| BE-01—06 安全离线回归 | 0 | 224 | 0 | 5 | 7.15 秒。跳过为 BE-06 1、A5 1、B1 2、C1 1。保留 1 条既有 Starlette TestClient 弃用告警。 |

早期专项运行退出 1，20 项通过、1 项失败。模拟 Connector 故障验证发现 Python 的事务上下文管理器保留了底层异常上下文。已修正为仅抛固定 `STORAGE_ERROR` 并清除原始异常上下文，最终专项和回归均通过。

| 验收项 | 结果 | 实际证据 |
|---|---|---|
| AC-01 专业对象与拒绝 | `PASSED`（契约） | 真实公开 B1/C1/A5 应用服务配合合成仓储。覆盖精确键、缺失/无权/不匹配、C1 派生资源拒绝和 A5 依赖授权。 |
| AC-02 自动补全与 Owner | `PASSED`（离线） | 三类预检、明确 Owner 缺项、可信目录、非法/未知主体和候选指派授权。 |
| AC-03 幂等与唯一 | `PASSED`（离线） | 线程同步触发模拟冲突，单 ID、单初始责任历史，重复登记保留 A2/A3。DDL 静态检查复合唯一键。真实并发见 AC-09。 |
| AC-04 原子性 | `PASSED`（离线） | 内存登记/责任更新故障回滚，模拟 Connector 第四条插入失败后调用回滚、未提交。 |
| AC-05 A2 | `PASSED`（离线） | 分类多维多值、去重、受控标签、显式范围过滤、授权与陈旧 CAS。 |
| AC-06 A3 | `PASSED`（离线） | 主 Owner、维护责任设置和移除、可信操作者、旧新值历史和修订、拒绝无权。 |
| AC-07 G1 | `PASSED`（契约） | 默认拒绝、伪造上下文、委托身份、用户或应用范围不足、隐藏绑定不可探测。生产 G1 `NOT_RUN`。 |
| AC-08 来源刷新 | `PASSED`（离线） | 来源更新后保留资产 ID 与 A2/A3；故障或授权拒绝时仍保留旧快照。 |
| AC-09 真实隔离 MySQL | `PASSED`（G2-DB） | MySQL 8.4.11，跨连接读回、唯一绑定并发、CAS、事务回滚和账号授权白名单见 S2。 |
| AC-10 安全回归 | `PASSED`（离线） | 224 通过；TTL 与 BE-04 图映射 SHA-256 对照见 S3。 |

`A1_CORE`、`A2_CORE`、`A3_CORE`、`A123_ATOMIC_REGISTRATION`、`A123_G1_CONTRACT`、`CROSS_MODULE_REFERENCE_CONTRACT`、`BE01_05_REGRESSION` 在上述离线/契约边界内记 `PASSED`。`A123_MYSQL_REAL = PASSED`（G2 隔离测试），`META_DB_DEPLOYMENT = NOT_RUN`。

## S2 G2-DB 真实隔离 MySQL 验证

项目负责人随后明确批准按集中申请继续执行。在本机提示窗口中隐藏输入 DBA 密码。迁移和应用测试分别使用专用回环账号，两个临时账号的口令由 MySQL 生成并在进程内传递。凭据没有在命令行、证据、仓库或聊天中输出。

| 阶段 | 现场证据 |
|---|---|
| 预检 | MySQL **8.4.11**，`127.0.0.1:3306`。核对回环实例端口、主机和可写状态。候选库 `ecp_a123_be06_test` 与两个专用账号均不存在。随后在迁移、应用及后验连接中核对同一实例 UUID。 |
| 迁移 | 创建一个隔离库、两名专用账号。核对批准的 DDL 摘要，并以 `a123_be06_migrate@127.0.0.1` 逐条执行四个 `CREATE TABLE`。核对四表均为 InnoDB，三个外键限于本库，专业绑定复合唯一键和主键符合草案，主 Owner 列不可空，无触发器。 |
| 权限及初态 | 两名账号均无活动角色，`SHOW GRANTS` 与下方表级和列级白名单精确相符，未发现跨库授权或授权转授。应用连接核对当前账号、数据库和严格 SQL 模式。四表初态 `(0,0,0,0)`。 |
| 故障回滚 | 对历史必填列注入 `NULL`，在真实 MySQL 上触发登记事务最后一步失败。另连接确认四表仍为零。对 A3 更新注入相同故障，另连接确认当前责任和历史均回滚。 |
| 并发及读回 | 两个连接竞争同一专业引用，最终返回同一 `asset_id` 且只有一套初始记录。独立连接按资产 ID 和专业键读回。A2 CAS 成功；两个连接竞争同一 A3 修订，一个成功、一个返回 `WRITE_CONFLICT`，历史旧值和新值与实际记录相符。 |
| 结果与终态 | 11:13:57（北京时间），助手末态 `FINAL_PASSED`、退出 `0`。pytest 退出 `0`，**1 通过、0 失败、0 跳过**，耗时 0.76 秒。独立应用连接复核终态 `(1,1,1,2)`，留下一个合成资产、一条元数据、一条主责任、两条责任历史。 |

实际入口为 `.\.venv\Scripts\python.exe -I -B .\.venv\be06_g2_run.py`。本机助手使用项目现有 Connector 逐条迁移。应用测试子进程执行下方 pytest 命令。迁移及核验共享助手退出码。脱敏机器证据见 `.venv/be06_g2_evidence.json`。隔离库、专用账号及合成记录按授权保留。

### 获批范围与复现命令

| 项目 | 申请范围与执行条件 |
|---|---|
| 实例及目标 | `127.0.0.1:3306` 的专用开发验证实例，候选库 `ecp_a123_be06_test`。历史 BE-03/05 报告记录 MySQL 8.4.11。G2 放行后由有权限的操作方核对当前实例标识、版本、端口和只针对候选库名的 `information_schema.SCHEMATA` 元数据。确认目标库和两个同名回环账号此前不存在后才创建。发现已有库或账号即停，保护现有数据。 |
| 创建与迁移 | 由获准的 DBA 通道显式创建候选库（`utf8mb4`），创建下表两名回环账号。仅执行 [`001_create_a123_assets.sql`](../../../scripts/migrations/a1_a2_a3/001_create_a123_assets.sql) 的四个 `CREATE TABLE`，均为 InnoDB。SHA-256 `217f995fa4bbc17751a0a7bda5c618f0cfdca6bc8f08da8d1608b53e95da4d86`。 |
| 迁移账号 | `a123_be06_migrate@127.0.0.1`。只对四个目标表 `CREATE`，对外键父表 `a1_asset` 和 `a3_asset_responsibility` 加 `REFERENCES`。 |
| 应用测试账号 | `a123_be06_app@127.0.0.1`。四表 `SELECT, INSERT`，以下列级 `UPDATE`。无管理员权限、授权转授、全局权限、继承角色、DDL、`DELETE`、表外数据权限。 |
| 凭据 | G2 放行后为临时账号生成独立强随机口令，经非仓库的受保护通道注入。测试进程使用 `BE06_MYSQL_PASSWORD`。审查和证据输出只包含非敏感身份/权限与计数。DBA 凭据只用于获批准备和只读核验。 |
| 校验及数据规模 | 动作前核对权限、四张表/外键/唯一键、严格 SQL 模式和 `(0,0,0,0)`。两个合成专业引用中，一个尝试失败并回滚，另一个经两个独立连接竞争只形成一套 A1/A2/A3。核对另连接按 ID 和专业引用读取、A2 CAS、A3 更新回滚与 CAS 单赢家、新旧历史。终态计数 `(1,1,1,2)`。使用 `SHOW GRANTS` 检查两账号无越界授予，只查看相关隔离元数据及合成记录。 |
| 留存和停止 | 一次运行后保留候选库、四表及测试记录供核验。实例身份不符、已有库或账号、非空初始终态、权限过宽或不足、DDL 部分成功、提交结果不明、计数不符或其他失败时立即停止。事务内 DML 应回滚；MySQL DDL 隐式提交，发生部分建表即留现场并报告实际状态，后续修复、重跑或清理另行审批。 |

| 应用账号列级 `UPDATE` | 授权列 |
|---|---|
| `a1_asset` | `title, technical_type, source_revision, verified_at, snapshot_revision` |
| `a2_asset_metadata` | `metadata_json, revision` |
| `a3_asset_responsibility` | `owner_kind, owner_subject, maintainer_kind, maintainer_subject, revision` |
| `a3_asset_responsibility_history` | 无，历史追加 |

下方是申请时列出的等价手工迁移命令。本次执行使用 Connector。`$be06MigrationClientOptions` 指向经批准通道提供的临时受保护客户端配置，仅注入迁移账号连接凭据。当前实验库已留存合成记录，重新执行需按批准范围单独处理现有记录。

```powershell
$be06Migration = 'scripts/migrations/a1_a2_a3/001_create_a123_assets.sql'
Get-Content -Raw -Encoding utf8 $be06Migration |
    mysql "--defaults-extra-file=$be06MigrationClientOptions" --protocol=TCP --host=127.0.0.1 --port=3306 --database=ecp_a123_be06_test --batch
```

```powershell
$env:PYTHONPATH='backend/src'
$env:PYTHON_DOTENV_DISABLED='1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTEST_ADDOPTS=''
$env:PYTEST_PLUGINS=''
$env:BE06_MYSQL_SCHEMA='ecp_a123_be06_test'
$env:BE06_MYSQL_L2='1'
# BE06_MYSQL_PASSWORD 由已批准的秘密通道注入应用账号子进程
.\.venv\Scripts\python.exe -B -m pytest -v -rs -p no:cacheprovider --tb=short backend/tests/integration/test_be06_a123_mysql.py
```

目标为候选隔离库与合成记录。正式 `cognitive_platform_meta`、已有 B1/C1/A5 表、源业务 Schema/COMMENT、Neo4j、Ontop、生产 G1、业务 REST 与破坏性操作仍属另外的授权范围。

## S3 差异、保护和交接

| 本轮新增文件 | 内容 |
|---|---|
| `backend/src/cognitive_platform/domains/a_assets/a123_model.py` | A 域值类型、引用和责任约束。 |
| `backend/src/cognitive_platform/domains/a_assets/a123_sources.py` | B1/C1/A5 公开读取适配与有限投影。 |
| `backend/src/cognitive_platform/domains/a_assets/a123_service.py` | 预检、登记、读回、筛选、A2/A3 CAS、责任历史和快照刷新。 |
| `backend/src/cognitive_platform/domains/a_assets/a123_mysql.py` | A 域显式事务、唯一冲突恢复边界、参数化查询和持久化。 |
| `backend/tests/unit/test_be06_a123_service.py` | 服务、内存事务、并发、CAS 及授权测试。 |
| `backend/tests/contract/test_be06_a123_contract.py` | 专业公开服务、Connector 替身、迁移草案校验。 |
| `backend/tests/integration/test_be06_a123_mysql.py` | G2 门禁下的隔离真实测试。 |
| `contracts/BE-06_a123_asset_management_contract.md` | 内部服务与授权范围。 |
| `scripts/migrations/a1_a2_a3/001_create_a123_assets.sql` | A 域四表手工迁移草案。 |
| `docs/development/reports/BE-06_s0_s1_s3_and_g2_db_request_20261121.md` | 本报告。 |

本轮差异为 10 个新增未跟踪文件。已有跟踪差异仍为 `.env.example`、`AGENTS.md`、`README.md`、`requirements.txt` 四项。保留既有 Git 工作，无提交或推送。原 TTL 的 SHA-256 为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`，BE-04 原 Neo4j 映射为 `f72c4017bd08fe0557e707aea60140b5b9ebea585b9a8d3be318f65a5352514c`，均与 BE-05 S4 证据一致。真实 MySQL 操作仅限获批回环实例和 BE-06 专用库及账号。测试进程未读真实 `.env`，未接触现有专业库、源业务数据、Neo4j 或 Ontop。正式设计文档当前无需回写，实施命名、分类字典注入方式、CAS 修订和内部范围均记录在 BE-06 契约。

BE-06 主要 Python 文件新增简短模块说明，写明用途、主要输入与返回或副作用。补充说明后的离线回归沿用 S1 参数，环境另设 `PYTEST_PLUGINS=''`，临时目录前缀为 `be06-g2-regression-`。退出 `0`，224 通过、5 跳过、0 失败，耗时 6.62 秒。跳过为真实数据库用例，其中 BE-06 的真实运行证据见 S2。

`git diff --check` 退出 0。对 10 个未跟踪交付文件逐一运行 `git -c core.autocrlf=false diff --no-index --check -- /dev/null <file>`，均无空白诊断。关闭换行转换后检查所有历史跟踪差异时，Git 报告已有 `.env.example` 和 `requirements.txt` 的混合换行，保留原文件。

BE-07 接收稳定 `asset_id` 做 A6 关联，保留正式生效和兼容判定待办。BE-08 使用精确 `ProfessionalRef` 及实际 B1/C1/A5 公开服务，仍需真实 C1 登记、确切专业版本和 C2 持久化闭环验证。BE-05 `C1_A5_C2_INTEGRATION` 仍为 `BLOCKED / NOT_RUN`。BE-09 可消费受控资产读取、反查与分类筛选，统一发现及 Get Context 后续由 A4 处理。后续顺序为 BE-07 A6、BE-08 集成、BE-09 A4、BE-10 C2、BE-11 B2、BE-12 B3。

### BE-07 接手核验

仓库尚无 BE-07 专项任务书或 A6 实现。CAP-006、DEC-037、产品 V1.1 §12 和技术架构 V0.3 §4.3 已确认 A6 的版本权威和兼容消费原则。专业确认映射、停用/恢复转换及兼容判据需要明确后才能实现正式生效。

| 可复用入口 | 当前证据与限制 |
|---|---|
| A1 `get_asset` | 以精确 `asset_id` 授权读取稳定专业绑定，可核对候选归属。 |
| B1 `read_package` | 提供确切版本、包摘要、技术校验及按修订排序的 G1 专业审核历史。可用来验证首条生效链。 |
| C1 `get_resource` | 返回当前修订。资源原位更新，公开接口无法读回指定历史修订。 |
| A5 `get(revision=…)` | 支持确切候选修订；静态校验与 A6 生效、C2 运行就绪各自独立。 |

`PROPOSED` 的较小首期范围为 B1。复用 A1 和 G1，按确切 B1 包及最新专业审核记录做显式生效与停用，记录包摘要、审核修订及变更历史。兼容性未知时拒绝默认消费，失效后不自动回退。离线验收覆盖批准后可生效、缺审核或最新审核拒绝时不生效、不同资产引用拒绝、停用后不可消费，以及并发更新冲突。C1/A5 纳入生效范围需另行确定证据口径。待负责人确认首期范围及生命周期规则后，再进入 BE-07 实现。
