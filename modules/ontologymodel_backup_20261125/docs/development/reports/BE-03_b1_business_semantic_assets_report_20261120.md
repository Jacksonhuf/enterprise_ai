# BE-03｜B1 业务语义资产管理执行报告

2026-11-20（北京时间） · 工程执行 `COMPLETED / READY_FOR_HUMAN_REVIEW` · 人工验收 `PENDING_APPROVAL`。

已交付获准范围内的八项 B1 最小后端能力。46 项 B1 单元/契约测试、1 项原健康回归通过；MySQL 8.4.11 隔离库迁移创建并核对 7 张表，2 项真实集成测试通过（退出码 0）。工程证据齐备，可提交负责人验收；不是人工验收已通过，也不代表生产上线。

## 1. 依据、起点与实际差异

核对了 `AGENTS.md`、正式基线索引及其业务 V1.2 / 产品 V1.1 §6.2 / 架构 V0.3 §4.1—4.3、§8 / 工程参考 V0.3 §3.7、§3.13—3.16、§6.10 / 修订与技术交接；三份 BE-03 批准文件、BE-01 V1.0.1 与工程约定、BE-02 V1.0、两份 BE-02 Contract、BE-00/01/02 本地历史报告均能定位。历史 BE-01 诊断报告的任务书文件缺口当前不存在。历史 BE-02 报告的安全测试及工程状态未作为此次验收数据。

开工时 B1 源码目录为空；`main.py` 只装配既有健康路由，`config.py` 导入时调用 dotenv，`db.py` 只提供基础连接。BE-02 的 `AccessControl.authorize`、默认拒绝、双身份和范围包含语义与现行 Contract 一致。开发复用这些公开类型和已有 Connector，不改基础装配；B1 不访问其他模块 Repo 或表。输入为显式领域/模型/版本、内存 TTL 成员和可信装配的 G1 证据；输出为 B1 技术候选、校验、原始字节、专业索引、标注、审核和版本固定引用。

仓库 `C:/enterprise-cognitive-platform`，起止 `master` / `3d27ff31fd0a236871c61c8bdc65f1e69a3e46cb`；起止无暂存。原有 4 个未暂存已跟踪文件（`.env.example`、`AGENTS.md`、`README.md`、`requirements.txt`）和 29 个未跟踪文件（既有后端/安全代码和测试、BE-02 契约、修订登记、开发任务书及历史报告）保留。起止非本任务变更的有序 `porcelain=v1` 状态与 SHA-256 组合指纹均为 `9D6591BAAC710A36CFEAF1C4A40C5D5218B36FF9224FB6705FEB52A97B416E16`；`.env.example` 在指纹中仅比较状态，不提取值；真实 `.env` 未读。Git 证据命令：`git --no-optional-locks rev-parse --show-toplevel`、`branch --show-current`、`rev-parse HEAD`、`status --porcelain=v1 --untracked-files=all`、`diff --cached --stat`；新文件逐个 `diff --no-index --check -- /dev/null <path>`，无空白错误。普通 `git diff` 不含未跟踪文件，以下以 `??` 差异核对；没有 Git 写操作。

| 实际文件（均新增，未暂存） | 作用 |
|---|---|
| `backend/src/cognitive_platform/domains/b_cognition/b1_model.py` | B1 范围键、原始成员、限制、包指纹与校验错误记录。 |
| `backend/src/cognitive_platform/domains/b_cognition/b1_rdf.py` | 隔离解析进程、Windows 硬终止、四级状态汇总。 |
| `backend/src/cognitive_platform/domains/b_cognition/b1_worker.py` | RDFLib Turtle 校验、有限 OWL 投影、外部引用提示和显式 SHACL 闸门。 |
| `backend/src/cognitive_platform/domains/b_cognition/b1_service.py` | B1 内部用例、G1 授权、版本与引用协作。 |
| `backend/src/cognitive_platform/domains/b_cognition/b1_mysql.py` | MySQL 事务、目录/版本/字节、索引、修订、审核、引用和范围 SQL。 |
| `backend/tests/unit/test_b1_semantics.py` | 真实 RDFLib 和子进程，隔离业务替身验证版本/标注/引用。 |
| `backend/tests/contract/test_b1_contract.py` | 调用真实 G1；记录 SQL 参数、提交/回滚调用；不连接数据库。 |
| `backend/tests/integration/test_b1_mysql.py` | L2 显式选入的两项真实 MySQL 集成测试代码。 |
| `backend/tests/fixtures/b1/source.ttl` | 源领域类、属性及限制。 |
| `backend/tests/fixtures/b1/relations.ttl` | 源新版本的第二成员，声明可命中和未知目标的真实关系。 |
| `backend/tests/fixtures/b1/target.ttl` | 另一领域的目标对象及原始标签/说明，也是 Semantica 正例输入。 |
| `backend/tests/fixtures/b1/invalid.ttl` | RDF 语法失败反例、Semantica 拟用反例。 |
| `contracts/BE-03_b1_business_semantic_contract.md` | 公开 B1 服务、版本、权限、状态和失败口径。 |
| `scripts/migrations/b1/001_create_b1_semantic_assets.sql` | 七条 B1 InnoDB `CREATE TABLE`；已获准在隔离库手工执行并读回。 |
| `docs/development/reports/BE-03_b1_business_semantic_assets_report_20261120.md` | 本执行报告。 |

收尾开始时仍在同一分支和 HEAD，无暂存；较初期证据，原未跟踪的 `docs/development/BE-03_codex_start_prompt.md` 已不在当前工作区，原因不明，本次未恢复。除本报告外，收尾前后以同口径复核工作区状态和文件摘要。

## 2. 八项能力逐项自检与数据边界

| B1 能力 | 自检结果与证据（集成用例见 §4） |
|---|---|
| ① 领域/模型目录 | 通过：`register/catalog` 按授权键登记和读取；真实 MySQL 拒绝一域多模型或一模型多域；原样本内部四类标签不拆域（U01）。 |
| ② 权威模型与统一版本 | 通过：单/多成员统一版本，`(model_key, version_key)` 唯一；顺序变化仍幂等、异内容冲突、并发同版本只创建一次（U01、U05）。 |
| ③ 原始 TTL 导入 | 通过：`MEDIUMBLOB` 储存原始字节；跨连接读回字节与 SHA-256 一致。真实重复键故障回滚，新版本不可见、旧版本不受影响；包限额和硬超时另有离线实测（U02、U03、U05、U10）。 |
| ④ 四级校验、候选与浏览 | 通过适用范围：真实 RDFLib 和有限 OWL 提取类、属性、关系和限制；语法/硬错误与专业 OPEN 分离，候选及专业审核独立读回。无获准 Shape，L4 为 `NOT_APPLICABLE`；未验证 A6（U04、U06）。 |
| ⑤ 独立标注 | 通过：对象、属性覆盖层与修订历史真实写入并读回；原标签保留，跨版本不继承，重导/派生索引重建不抹历史或改 TTL（U05、U06）。 |
| ⑥ 跨领域对象搜索 | 通过：真实索引支持名称/别名和精确 IRI；显式领域、模型、版本范围下有正向结果与越权拒绝，不把外部占位当权威对象（U07、U09）。 |
| ⑦ 源新 TTL 建立外部关系 | 通过：从新源包的 `ObjectProperty/domain/range` 提取实际关系；真实库验证未知、歧义及明确目标版本绑定（U07）。 |
| ⑧ 正反向引用 | 通过：真实 SQL 双向查询固定目标版本，限制可见的来源和目标；目标新增版本、同内容重导及索引重建均不改绑（U08、U09）。 |

审核 `b1_review` 独立按版本追加，仅存 G1 成功核验主体的类型与摘要，不保存身份凭证与原始主体；读取专业审核不等同于 A6 发布。导入失败只返回有限诊断，不另存失败 TTL 或异常堆栈。派生实体和图摘要可从核验后的原始字节重算，保留标注、审核和原引用证据；若重算外部边与登记证据冲突则停止，不重新解析已有绑定。

## 3. 运行证据（BE-03 §8—9）

解释器 Python 3.13.8；实装 RDFLib 7.6.0、pytest 9.1.1、FastAPI 0.161.1、python-dotenv 1.2.4、mysql-connector-python 26.7.0、Semantica 0.7.0/MIT；未安装 PySHACL；隔离 MySQL 服务端实测 8.4.11。L1 测试导入链先经静态审查：B1 repo 只导入 Connector 类型，离线 G1 测试使用内存或记录连接；健康导入链不含 `db.py`；dotenv 禁用分支在查找/打开文件前返回，路由检查中的 `find_dotenv` 抛错哨兵未触发。

实际环境：测试子进程使用 `PYTHON_DOTENV_DISABLED=1`、`PYTHONDONTWRITEBYTECODE=1`、`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`、`PYTHONPATH=<repo>/backend/src`，清空 `PYTEST_ADDOPTS`、`PYTEST_PLUGINS`，启用 UTF-8 输出。L1 不连接数据库；获准的 L2 只执行 §4 中的新 B1 测试。从未运行全量或原 MySQL 用例。子进程使用 `subprocess.run(argv, timeout=<seconds>)` 有界执行。

| 实际命令或等价 argv / 范围 | 退出、收集与结果 |
|---|---|
| `python -B -m pytest backend/tests/unit/test_b1_semantics.py backend/tests/contract/test_b1_contract.py -v --tb=short -p no:cacheprovider --noconftest --confcutdir=. --rootdir=. -c NUL -o addopts= -o log_file=`，90 s | 最终退出 0；收集/完成 46，21 单元 + 25 契约均通过，失败 0、跳过 0、无套件超时，8.43 s。 |
| 同范围首轮 `-q`；第二轮 `-v --tb=short`；加固后 `-q --tb=short` | 首轮退出 1：45 完成、37 通过、8 失败；RDFLib 延迟加载内存 Store/UTF-8 BOM 编解码器被 I/O 守卫阻止。固定可信启动预热后第二轮退出 0、45 通过。加固后退出 1：46 完成、45 通过、1 失败；Connector 异常仍挂到 contextmanager 异常链，显式清除后最终通过。均无套件超时/跳过。 |
| `python -B -m pytest backend/tests/unit/test_health.py -v --tb=short -p no:cacheprovider --noconftest --confcutdir=. --rootdir=. -c NUL -o addopts= -o log_file=`，30 s | 默认沙箱收集 1、完成 0、超时退出 124；相同安全参数经运行器授权复跑退出 0，收集/完成/通过各 1，失败/跳过/超时 0；既有 Starlette/httpx 弃用警告 1 条。 |
| `python -B -c`：15 s 子进程检查 `find_dotenv` 哨兵、`app.openapi()['paths']` | 退出 0；仅 `GET /health`，无新业务 REST。 |
| `python -B -c`：`ast.parse` 8 个 B1/Pytest 文件；匹配 SQL 七个 B1 InnoDB 声明、拒绝破坏性语句；`importlib.metadata.version`、`hashlib.sha256` | 退出 0；静态证据，不表示 MySQL 语法或集成通过。 |
| `python -I -B -c`：执行 Semantica 审计保护子进程，25 s，命令要点见下 | 两次均退出 5；无超时；正、反例均未开始。 |
| `test_b1_mysql.py` 的两项 L2 测试，120 s，实际命令见 §4 | MySQL 8.4.11 上退出 0，收集/完成/通过各 2，失败、跳过及超时 0，4.93 s。 |

U01：领域/模型、单多成员、版本独立；U02：真实供应链样本、字节摘要和顺序幂等；U03：坏成员、容量边界、重复三元组、前缀展开预算、硬终止、禁止本地/网络 I/O。硬超时用休眠 60 s 且不读 stdin 的实子进程和 1 MiB 输入证明 watchdog 可杀死并回收 Windows 子进程，另用实际解析工作进程的极短预算验证阻断。`owl:imports` 的 `file:`/`https:` 仅作为图元数据。RDFLib 进程固定解释器和可信初始化，无调用者指定外部资源；审计约束是纵深防御，不是运行任意代码的 OS 隔离。

U04：四级状态和 OPEN 样例；无已批准 Shape 时 L4 `NOT_APPLICABLE`，隔离分支用真实子进程强制引擎缺失返回 `BLOCKED`；真实 SHACL 验证 `NOT_RUN`。U05/U06：幂等、冲突、回滚、对象/属性修订和 TTL 不变。U07/U08：两个权威领域、源新版本 TTL 声明、未知/歧义、双向查询、目标新版不自动重绑。U09：缺策略/缺范围/越权/故障/代理少一主体拒绝早于连接；双身份契约及真实 SQL 范围验证通过；生产身份 `NOT_RUN`。U10：隔离库真实迁移、跨连接持久化、事务回滚、并发及授权范围通过，未访问事实库。U12：原 `/health` 断言依旧为 200 和 `{"status":"ok"}`。

供应链原件为 63,987 字节，SHA-256 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`；真实解析保留 `OPEN_EXTERNAL_ENTITY`、`OPEN_STRUCTURE`、`SQL_ONLY_PROPOSED_OPEN`。新 fixtures SHA-256（文件名序 `invalid/relations/source/target`）分别是 `678a2cc6d395f65ade33b2b33574f012510e203197a687dd44ee3f4f22cea890`、`5904f8acb24d83a1ef94a993254f98dfa086ec12497a2407d20bf6901b52d680`、`14e64a268166f768277b3cbcdc244fb64329fe5704af956f5b368e83c9a4de0e`、`2187e0906780c99ca16f5c5f56d2d294f8f25237f15770e25566d89f1891050c`。

**U11 Semantica：OPEN（PoC 启动受阻、解析正反例 NOT_RUN）。** 已核验本机 0.7.0 wheel 的元数据、MIT 许可证位置及公开的 `OntologyIngestor.ingest_ontology`。隔离子进程的导入尝试两次退出 5；`ctypes.dlopen` 被守卫拒绝，外层报 `AttributeError`，未放宽隔离。静态复核当前 B1 生产源码，无 Semantica 导入或调用。导入及重建均由 `b1_service.py` 调用 `b1_rdf.inspect_version`，启动 `b1_worker.py`，由 RDFLib 的 `Graph.parse(data=..., format="turtle")` 实际解析内存 TTL。RDFLib 是当前实际实现；不为关闭 PoC 状态而接入 Semantica。

## 4. 隔离 MySQL L2 执行记录

负责人批准隔离端点、库和最小权限，并追加授权在缺失时创建库、两个专用账号及授予必要权限。2026-11-20 12:37:58（北京时间），实测 **MySQL 8.4.11**，`127.0.0.1:3306`，InnoDB 页大小 16,384 字节；实例可写，测试库 `ecp_b1_be03_test` 当时不存在。以下记录来自已完成的 L2 操作；收尾未重新连接或执行 SQL。

### 实际命令与执行边界

- 实际入口为本机交互 `pwsh.exe -NoLogo -NoProfile -EncodedCommand <启动脚本>`，调用 `.venv/Scripts/python.exe -I -B -c <交互配置与验收助手>`。管理员凭据只在本机窗口输入，密码隐藏输入；两个专用账号的随机口令在进程内传递，不写入文件、命令行、日志或 `.env`。
- 预检执行 `SELECT VERSION(), @@port, @@innodb_page_size, @@read_only, @@super_read_only`，通过 `information_schema.SCHEMATA` 检查库是否存在，并检查两个专用账号有无同名冲突。随后执行 `CREATE DATABASE ecp_b1_be03_test CHARACTER SET utf8mb4`，用 `CREATE USER … IDENTIFIED BY RANDOM PASSWORD` 创建仅允许回环连接的 `b1_be03_ddl@127.0.0.1` 和 `b1_be03_test@127.0.0.1`。
- 迁移账号按表获 `CREATE`，仅外键父表另获 `REFERENCES`。以该账号执行 `SELECT DATABASE(), CURRENT_USER()` 核对身份和目标库，再通过 Connector 逐条执行 `scripts/migrations/b1/001_create_b1_semantic_assets.sql` 的七条 `CREATE TABLE`。用 `SHOW TABLES` 核对七表：`b1_model`、`b1_version`、`b1_member`、`b1_entity`、`b1_annotation`、`b1_review`、`b1_reference`。日志为 `MIGRATION_PASSED tables=7`；迁移在交互助手内执行，无单独的迁移进程退出码。
- 测试账号只获七表 `SELECT/INSERT`，以及 `b1_model.label`、`b1_version.graph_metadata`、`b1_entity.is_object/data/search_text` 的列级 `UPDATE`。助手确认测试账号身份后，在 §3 的隔离环境下以 `B1_MYSQL_L2=1`、批准的回环端点和测试库，通过 `subprocess.run(..., timeout=120)` 运行以下实际子进程命令：

```powershell
.\.venv\Scripts\python.exe -B -m pytest backend/tests/integration/test_b1_mysql.py -v --tb=short -p no:cacheprovider --noconftest --confcutdir=. --rootdir=. -c NUL -o addopts= -o log_file=
```

### 实际结果

| 用例 | 结果与关键断言 |
|---|---|
| `test_mysql_u01_through_u09_reads_back_versions_and_scopes` | 通过：领域/模型一对一、跨连接读回多成员原始 TTL 字节与校验哈希、版本冲突、候选/审核隔离、对象/属性标注、索引重建、授权域及版本内搜索、未知/歧义/版本固定正反向引用。 |
| `test_mysql_u05_u10_failed_insert_rolls_back_and_concurrent_retry_is_idempotent` | 通过：插入重复关系触发真实数据库错误后，新版本不可见、原版本与原字节保持；并发同版本导入一次创建、一次幂等返回。 |

集成 pytest **退出 0**；收集 2、完成 2、通过 2、失败/错误/跳过/超时均为 0，耗时 **4.93 秒**；助手末态 `FINAL PASSED`，时间 12:38:04。脱敏原始记录：`C:\Users\Richard\AppData\Local\Temp\be03-mysql-20261120043704.status`。未访问生产库、共享库或业务事实库；未执行 `DROP`、`DELETE`、`TRUNCATE`，未扩大账号权限。隔离库、合成测试记录和两个专用账号保留；后续复用或处置由管理员单独管理凭据与权限。

## 5. 决策复核、OPEN 和交接（BE-03 §10—12）

| 项 | 复核证据 / 边界 |
|---|---|
| DEC-01、02、03、04、05 | §2 八项映射、权威域/多成员统一版本、独占 MySQL 元数据、三类状态独立；隔离库持久化验证见 §4。 |
| DEC-06、07、08、09 | §3 四级/真实 RDFLib/SHACL 关口/Semantica 阻塞，OPEN 和引用歧义不冒充合格绑定，标注隔离。 |
| DEC-10、11、12、13、14 | TTL 关系、版本固定、内部契约、真实 G1 默认拒绝；不注册 REST；迁移和测试代码交付，真实库见 §4。 |
| DEC-15、16、17、18、19、20 | 分类不拆域，原始字节幂等/事务、限额与硬终止；文件白名单与本地 Git/依赖证据；仅执行已获准的 L2，无 L3 操作。 |
| SUP-01、02、03 | G1 隔离替身只在测试，无生产入口；隔离 MySQL 实测通过；无获准 Shape，L4 为 `NOT_APPLICABLE`。 |
| SUP-04、05、06 | IRI 歧义与范围限制、无旧绑定/审核/标注重置、迁移文件只在明确规定的单一落点。 |

遗留事项：

- **解析和规则**：Semantica PoC、正式 IRI、`owl:versionInfo` 一致性策略、获准 Shape 仍 OPEN。实际 SHACL 执行未验证；无 Shape 不视为校验通过。当前有限 OWL 提取不等同于完整推理。
- **生产授权**：生产 G1 可信身份、实际策略/数据范围和可信专业审核来源未验收；未开放业务 REST。隔离账号及真实 SQL 验证不等于生产接入。批量搜索、引用容量及生产规模未验收。
- **模块交接**：A 可按 B1 契约读取候选；A6 仍负责正式生效、发布和撤销，A5 拥有唯一 Mapping，C2 负责 Ontop 候选验证和切换。跨版本兼容算法尚 OPEN，不用 B1 技术候选或测试审核替代正式生效。
- **范围与交付**：未改正式设计、G1、入口、健康、依赖、已有测试、前端或部署，未启动 BE-04/05；收尾只更新本报告，不重复执行数据库或测试，不启停组件、不执行 Git 写操作。

**自检结论：可提交人工验收。** 八项获准最小后端能力均有对应代码及适用的 L1/L2 证据。负责人仍须人工核对报告、差异和权限边界；状态保持 `PENDING_APPROVAL`。以上 OPEN 与后续模块职责不构成该最小范围的工程阻塞，也不因本次提交而关闭。
