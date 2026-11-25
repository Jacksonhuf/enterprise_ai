# BE-00 后端仓库基线报告

> 执行日期：2026-11-19（Asia/Shanghai）  
> 仓库：`C:\enterprise-cognitive-platform`  
> 任务：BE-00，只读仓库审查及新增报告  
> 实际报告：`docs/development/reports/BE-00_backend_baseline_report_20261119.md`  
> 性质：工程现状快照，待项目负责人审核；不替代正式设计或批准 BE-01 实施。  
> 检查对象为当前工作区，包含用户原有未提交文件，并非仅检查 HEAD。

## 1. 执行摘要

当前分支为 `master`，HEAD 为 `3d27ff3`。根目录与 Git 根目录均为上述路径。初始工作区不干净，暂存区无修改。以下变更在本任务开始前已经存在，未覆盖、恢复、暂存或清理：

```text
## master
 M .env.example
 M AGENTS.md
 M README.md
 M requirements.txt
?? backend/src/
?? backend/tests/
?? docs/development/
```

已跟踪文件初始差异统计为 4 files changed, 379 insertions(+), 164 deletions(-)：`.env.example` +11/-3，`AGENTS.md` +172/-111，`README.md` +186/-48，`requirements.txt` +10/-2。只读取统计，未输出完整 Git diff。

**总体判断：最小后端工程基础已存在，业务工程尚处于占位阶段。** FastAPI `/health`、环境配置、基础日志、MySQL 连接函数及两份测试代码均可观察；A—G、API、shared 等目录实际存在，但为空。不能把目录存在认定为模块实现。

项目虚拟环境 Python 为 3.13.8，10 项声明依赖均与安装版本一致，`pip check` 退出码 0，输出 `No broken requirements found.`。这只证明依赖元数据一致性。

健康检查单元测试在隔离 `.env`、禁用缓存和插件自动加载后执行，收集到 1 项，但停留在 `test_health` 执行行，未产生结果；人工中断后工具返回退出码 1。记为 **BLOCKED（已尝试但未完成）**，不能认定断言失败，也不能认定通过。MySQL 集成测试、所有真实专业组件验证及 PoC 均为 **NOT_RUN**。

BE-01 可继续开展任务范围设计与静态工程规范工作；涉及运行验收前应定位单元测试未完成的原因。另需明确 BE-01 的具体授权目录和验收标准，本仓库未提供 BE-01 说明书。没有证据支持大规模重构、引入 ORM 或提前建设业务功能。

## 2. 检查依据、范围与证据口径

### 2.1 已读取资料

按根目录指令和索引读取以下当前文件，路径均可找到：

1. `AGENTS.md`。
2. `docs/00_current_project_baseline_index.md`。
3. `docs/development/BE-00_backend_baseline_inspection.md`。
4. `docs/01-business-design/01_platform_blueprint_v1.2.md`。
5. `docs/01-business-design/01_capability_catalog_v1.2.md`。
6. `docs/01-business-design/01_decision_log_v1.2.md`。
7. `docs/02-product-design/02_platform_product_design_v1.1.md`。
8. `docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md`。
9. `docs/05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md`。
10. `docs/06-handoffs/03_technical_architecture_handoff_v0.3.md`。
11. `README.md`、`requirements.txt`、`.gitignore`；`.env.example` 仅检查变量与非敏感示例值。
12. 后端全部现有 Python 源码及两份测试；TTL 文件头和关键声明；SQL 数据准备脚本的数据库、建表及写入语句；空图加载脚本及部署、契约目录清单。

未涉及产品到技术的历史交接裁决，未进一步分析 `H03_architecture_handoff_v1.1.md`。当前文档多处引用的 `03_baseline_revision_guide_v0.3.md` 在 `docs/` 全量文件清单及按文件名搜索中未找到，不能核实 ARCH-CR 逐项 APPLIED 状态。其余历史源材料未作为证据补造或推定。

### 2.2 本次任务定义

| 项目 | 本次范围 |
|---|---|
| 目标 | 为 BE-01 提供可追溯的实际仓库、环境、测试与架构差异快照 |
| 所属模块 | 跨模块后端工程基础检查，不实现 A—G |
| 输入/输出 | 当前文档、文件、Git 元数据和安全命令结果 / 本报告 |
| 写入权威 | 仅本报告；无业务数据写入 |
| 上下游 | 继承正式业务/产品/架构；向 BE-01—05 提供工程事实 |
| 接口契约 | 无新增或修改；当前业务契约未发现 |
| 允许修改目录 | 仅 `docs/development/reports/` 下本次新报告 |
| 权限/版本 | 不读真实 `.env`；不操作数据库或服务；不改变 Git 分支/索引；依赖版本只检查 |
| 验收/测试 | 完成说明书检查项、如实记录结果、核对唯一文件变更；仅尝试经静态审查的单元测试 |

`OBSERVED` 表示直接观察到；`PARTIAL` 表示仅部分基础；`NOT_FOUND` 限于本次扫描范围；`NOT_VERIFIED` 表示没有足够运行证据；`NOT_RUN` 表示未执行；`BLOCKED` 表示检查或验收未能完成。设计的 CONFIRMED 不等于技术 PASSED。

## 3. 仓库结构清单

根目录一级目录实际有 `.git/`、`.pytest_cache/`、`.tmp/`、`.venv/`、`.vscode/`、`backend/`、`contracts/`、`deployment/`、`docs/`、`frontend/`、`scripts/`；文件有 `.env`、`.env.example`、`.gitignore`、`AGENTS.md`、`README.md`、`requirements.txt`。`.env` 只检查存在性和 Git 元数据。依赖、缓存与生成目录不用于认定平台实现。

```text
backend/
├── resources/ontology/B1_supply_chain_ontology_v1.1.ttl
├── src/cognitive_platform/
│   ├── __init__.py                  # 0 字节
│   ├── main.py
│   ├── config.py
│   ├── db.py
│   ├── logging_config.py
│   ├── api/                         # 空
│   ├── shared/                      # 空
│   └── domains/
│       ├── a_assets/                # 空
│       ├── b_cognition/             # 空
│       ├── c_resources/             # 空
│       ├── d_execution/             # 空
│       ├── e_services/              # 空
│       ├── f_apps/                  # 空
│       └── g_governance/            # 空
└── tests/
    ├── unit/test_health.py
    ├── integration/test_mysql_connection.py
    ├── fixtures/                    # 空
    ├── contract/                    # 空
    └── e2e/                         # 空
contracts/                           # 空
frontend/                            # 空；仅只读清单检查
deployment/
├── docker/                          # 空
├── mysql/                           # 空
├── neo4j/                           # 空
└── ontop/                           # 空
scripts/data_setup/
├── mysql/create-database.sql         # 26,490 字节，实际 SQL
└── neo4j/load_graph.py               # 0 字节，占位
docs/development/
├── BE-00_backend_baseline_inspection.md
└── reports/                         # 检查开始时已存在且为空
```

证据：`Get-ChildItem -Force`；对上述关键目录执行递归清单并排除缓存；`rg --files --hidden` 排除 `.git/.venv/__pycache__/.pytest_cache/node_modules/dist/build` 及真实 `.env`。

实际根目录和后端路径与 README、AGENTS、架构第 8.2 节方向一致，无需迁移。目录层面的目标已部分预留，分层代码、契约和部署配置尚未建立。Git 不跟踪空目录，其存在性不能作为可克隆、可重建工程的保证。

`backend/resources/ontology/` 和 SQL 准备脚本是实物资产，不能因 AGENTS 第 17 节只列最小基础而忽略；但也不能据此宣称 B1/C1 或数据库初始化机制已实现。

## 4. 现有后端能力核查表

以下路径以仓库根目录为基准。

| 检查对象 | 观察到的实现及证据 | 状态 | 边界/备注 |
|---|---|---|---|
| FastAPI 入口 | `backend/src/cognitive_platform/main.py:1–16`，创建 app、调用日志配置、注册 GET `/health`，返回固定字典 | OBSERVED | 仅最小入口，无业务路由注册；不代表服务已启动 |
| 配置 | `backend/src/cognitive_platform/config.py:1–17`，导入时 `load_dotenv()`，APP_NAME/LOG_LEVEL 默认值，MySQL 参数从环境获取 | PARTIAL | 无配置对象、必填校验、环境分层；端口直接转 int；这些为后续按需评估，不在 BE-00 修改 |
| MySQL 连接 | `backend/src/cognitive_platform/db.py:1–6`，直接调用 `mysql.connector.connect(**get_mysql_config())` | PARTIAL | 无 Repository、连接生命周期封装或错误映射；调用者负责关闭；未证明连接成功 |
| 日志 | `backend/src/cognitive_platform/logging_config.py:1–17`，标准 logging、级别回退、时间/级别/名称/消息格式 | PARTIAL | 无文件 Handler；当前初始化消息不含秘密；无通用脱敏过滤，不能保证未来任意日志安全 |
| 健康检查单测 | `backend/tests/unit/test_health.py:1–10`，TestClient 调用并断言 200 与 JSON | OBSERVED | 文件存在；本次执行 BLOCKED，详见第 6 节 |
| MySQL 集成测试 | `backend/tests/integration/test_mysql_connection.py:1–9`，连接、is_connected、finally close | OBSERVED | 不含 SQL 写入；真实连接和凭据依赖；本次 NOT_RUN |
| A—G 模块 | `backend/src/cognitive_platform/domains/` 下 7 个命名目录 | PARTIAL | 全部为空，无业务实现 |
| 四层结构 | `api/` 空；无 Application/Domain/Infrastructure 实现 | NOT_FOUND | 不能把预留目录认定为分层完成 |
| Repository/数据访问层 | 仅根包 `db.py` 基础连接；无模块 Repository、ORM 或表模型 | PARTIAL | 未发现跨业务模块数据访问；业务模块缺席，尚不能验证其隔离性 |
| 共享 Contract/Port | `contracts/`、`shared/` 均为空 | NOT_FOUND | 无业务请求响应 Schema/公开 Application Service/Port |
| Schema/迁移/初始化 | `scripts/data_setup/mysql/create-database.sql` 有业务建库、建表、插入语句 | PARTIAL | 是模拟业务数据准备 SQL；非平台元数据 Schema，非迁移机制；未执行 |
| 模块依赖约束测试 | `backend/tests/contract/` 空，未发现依赖检查配置/代码 | NOT_FOUND | 后续有模块代码后建立有意义的边界检查 |
| 统一错误 | 未发现自定义错误模型/异常处理器 | NOT_FOUND | FastAPI 自带行为不能当作平台业务错误契约 |
| 可信身份/权限 | 未发现 principal、安全中间件、权限校验 | NOT_FOUND | 当前只有无业务数据的健康接口；不等于已存在业务越权路径 |
| 审计/追溯 | 仅初始化普通日志 | NOT_FOUND | 无 G2 事件或 D3 执行证据 |
| B1 模型实物 | `backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl:1–31`，OWL 本体、版本 1.1.0、暂定命名空间说明 | OBSERVED | 未解析、未验证、未登记、无模型包发布/版本流程；不是 B1 完整实现 |

SQL 静态事实：第 1 行创建 `Ontology_Demo_Database`，第 5 行起为非限定库名的表，含多处 INSERT，共 25 条 CREATE TABLE（按行首 `CREATE TABLE` 计数）；未找到 USE 语句。未来执行前必须明确会话目标库，不能假设 CREATE DATABASE 自动切库。多处 CREATE TABLE/INSERT 未形成可证明的重复执行保护。这里只记录脚本行为，不评价既有数据库数据是否正确，不执行脚本。

## 5. 环境和依赖核查

### 5.1 解释器

| 对象 | 本次直接观察 |
|---|---|
| 未激活环境的 `python` | `C:\Users\Richard\AppData\Local\Programs\Python\Python313\python.exe`，3.13.8 |
| 项目显式解释器 | `C:\enterprise-cognitive-platform\.venv\Scripts\python.exe`，3.13.8 |
| 项目 pip | 25.2，位于项目 `.venv/Lib/site-packages/pip` |
| 检查环境选择 | 依赖核查和单元测试均显式使用项目解释器；未修改 PATH、激活脚本或持久环境变量 |

默认 `python` 并非项目虚拟环境，README 命令的环境激活前置条件需保留。没有检查或改变全局依赖集；以下版本只对应项目虚拟环境。

### 5.2 声明与实际版本

通过 `importlib.metadata` 查询元数据，没有导入 Semantica、Neo4j、RDFLib 或执行其 API。

| 包 | requirements.txt | 实际安装 | 结论 |
|---|---|---|---|
| semantica | 0.7.0 | 0.7.0 | OBSERVED，一致 |
| fastapi | 0.161.1 | 0.161.1 | OBSERVED，一致 |
| uvicorn | 0.54.0 | 0.54.0 | OBSERVED，一致 |
| pydantic | 2.14.1 | 2.14.1 | OBSERVED，一致 |
| httpx | 0.28.1 | 0.28.1 | OBSERVED，一致 |
| mysql-connector-python | 26.7.0 | 26.7.0 | OBSERVED，一致 |
| neo4j | 6.4.1 | 6.4.1 | OBSERVED，一致 |
| rdflib | 7.6.0 | 7.6.0 | OBSERVED，一致 |
| pytest | 9.1.1 | 9.1.1 | OBSERVED，一致 |
| python-dotenv | 1.2.4 | 1.2.4 | OBSERVED，一致 |
| PySHACL | 未声明 | 未安装 | NOT_FOUND；按需组件，不是当前必须补装项 |

`pip check` 退出码 0，仅表示安装包之间没有报告依赖冲突，不代表 API 兼容、许可证核实或真实集成通过。未运行安装、升级、卸载或下载。

### 5.3 配置安全

- `.env` 存在；`git ls-files .env .env.example` 只输出 `.env.example`，退出码 0；真实 `.env` 当前未跟踪。
- `git check-ignore -v .env` 退出码 0，匹配 `.gitignore:7:.env`。未读取真实 `.env` 内容，也未将其纳入文件内容哈希检查。
- `.env.example` 变量为 APP_NAME、MYSQL_HOST、MYSQL_PORT、MYSQL_DATABASE、MYSQL_USER、MYSQL_PASSWORD。模板为本地地址/端口、应用名称、模拟库名等非敏感示例；用户和密码项为空。LOG_LEVEL 未在模板列出，代码有 INFO 默认值。不在报告复制凭据。
- `config.py` 获取密码后放入供连接函数使用的内存字典，未发现持久化或打印该字典的代码。此连接配置不是未来 C1 的 credential_ref 模型；当前没有 C1 登记功能。
- 默认导入会调用 `load_dotenv()`。运行单测前读取已安装 `dotenv/main.py:22–29,388–424`，确认 `PYTHON_DOTENV_DISABLED=1` 会在查找和打开文件前返回，故用进程级开关避免间接读真实 `.env`。
- 未枚举或打印环境变量值，未读取外部凭据文件；未进行 Git 历史秘密扫描，不能据此保证全部历史无秘密。

## 6. 测试与验证记录

### 6.1 静态副作用审查

全部项目测试共两份；根目录和 backend 范围未发现 `pytest.ini`、`pyproject.toml`、`conftest.py`、`setup.cfg`、`tox.ini`。健康单测只调用进程内 TestClient，无显式外部网络、数据库、服务管理或文件写入；其导入链有配置加载和标准日志初始化，已按第 5.3 节禁用 `.env` 加载。

MySQL 测试只连接、检查和关闭，不含业务数据写入，但会访问真实组件并通常加载凭据。不能在不读 `.env` 的前提下确认当前目标及用户为本次准备情况；BE-00 默认只读测试代码，本次不执行连接。README 的历史 MySQL 8.4.11 和 AGENTS 的历史“两项通过”均只作为文档记录，未沿用为本次结果。

### 6.2 实际尝试的单元测试命令

以下变量仅存在于该次命令进程中。禁用插件自动加载、父级配置和 conftest，避免未审查扩展；`-B`、PYTHONDONTWRITEBYTECODE 和 no:cacheprovider 避免字节码及 pytest 缓存写入；`NUL` 为 Windows 空设备，不创建配置文件。未修改测试源码。

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$env:PYTHONPATH = (Resolve-Path .\backend\src).Path
.\.venv\Scripts\python.exe -B -m pytest .\backend\tests\unit -v -p no:cacheprovider --noconftest --confcutdir=. --rootdir=. -c NUL -o addopts= -o log_file=
```

输出显示 Python 3.13.8、pytest 9.1.1、pluggy 1.7.0，rootdir 为项目根，configfile 为 `\\.\NUL`，`collected 1 item`。随后停在 `backend/tests/unit/test_health.py::test_health`，多次等待无新增输出，经该工具会话发送 Ctrl+C 后返回退出码 1，没有 pytest 完成汇总或异常栈。

**结论：BLOCKED；收集 1 项；通过/断言失败/跳过数量均无法确认，未观察到任何完成项。** 退出码 1 来自中断后的工具结果，不能等同 pytest 已判定某项断言失败。根因 NOT_VERIFIED，不能断言为代码错误、TestClient 兼容问题或沙箱问题。未请求扩大权限，也未再次运行。

为识别挂起进程，尝试只读 `Get-CimInstance Win32_Process`，受到“无法从客户端中访问 CIM 资源”限制，该诊断 BLOCKED；未提权或改用服务管理操作。测试通过原工具会话中断，无须停止任何专业服务。

### 6.3 命令与结果表

| 命令/检查 | 是否执行 | 退出码/结果 | 状态及范围 |
|---|---|---|---|
| `git --no-optional-locks rev-parse --show-toplevel`、`branch --show-current`、`rev-parse --short HEAD` | 是 | 0；根路径、master、3d27ff3 | OBSERVED |
| `git --no-optional-locks status --short --branch`、`diff --stat`、`diff --cached --stat` | 是 | 0；初始修改如第 1 节，暂存为空 | OBSERVED；仅统计 |
| `.\.venv\Scripts\python.exe -B -c "import sys; print(sys.executable); print(sys.version.split()[0])"` | 是 | 0；项目解释器、3.13.8 | OBSERVED |
| 默认 `python -B -c` 输出解释器及版本 | 是 | 输出全局解释器、3.13.8 | OBSERVED；未检查全局包 |
| 项目 Python 查询 `importlib.metadata.version` | 是 | 重试后成功输出第 5.2 节全部版本 | OBSERVED；只查元数据 |
| `.\.venv\Scripts\python.exe -B -m pip --version` | 是 | pip 25.2 | OBSERVED |
| `.\.venv\Scripts\python.exe -B -m pip check` | 是 | 0；No broken requirements found. | 此项检查通过，不外推集成 |
| 第 6.2 节单测命令 | 已尝试并中断 | 工具返回 1；收集 1，完成计数未知 | BLOCKED，不能写 PASSED |
| MySQL 集成测试 | 否 | —；通过/失败/跳过不适用 | NOT_RUN；外部连接与凭据依赖 |
| 全量测试、契约测试、端到端测试 | 否 | — | NOT_RUN；不默认全测，contract/e2e 空 |
| compileall | 否 | — | NOT_RUN；避免生成字节码，不沿用历史结果 |
| `docker --version` | 是 | 0；29.9.2，build a82e528 | OBSERVED；只证明 CLI 可用 |
| `docker compose version` | 是 | 0；v5.6.1 | OBSERVED；未访问 daemon/容器 |
| `git ls-files .env .env.example`、`git check-ignore -v .env` | 是 | 均 0；未跟踪、已忽略真实 .env | OBSERVED；不读秘密 |
| SQL、图加载、迁移、组件 PoC、服务启动 | 否 | — | NOT_RUN；无授权且不属于本次执行范围 |

检查工具有两次非项目问题：首次包版本内联命令因 PowerShell 引号转义产生 SyntaxError，改为内存管道脚本后成功；首次对 rg 传入路径中的 `*.py` 在当前 Windows 调用中报路径错误，改为目录配合 `-g '*.py'` 后成功。部分文件不存在检查令批次退出码为 1，不能据此判定代码失败。未以工具重试修改任何项目文件。

## 7. 专业组件集成状态

| 组件 | 正式设计目标 | 声明/环境 | 代码接入与测试证据 | 本次真实验证与缺口 |
|---|---|---|---|---|
| MySQL | 一实例两逻辑库，模块数据权威隔离 | mysql-connector-python 26.7.0；模板单个库参数 | db.py 连接；集成测试文件；业务数据准备 SQL | PARTIAL；连接测试 NOT_RUN；服务器版本、两库实际存在、权限和内容 NOT_VERIFIED |
| Neo4j | 核心实体/关系选择性持久化，独立幂等离线加载，查询/加载账户分离 | neo4j 6.4.1 | 无适配/查询/测试；load_graph.py 为 0 字节，deployment/neo4j 空 | NOT_VERIFIED；PoC NOT_RUN；不因驱动安装判定服务器安装或运行 |
| Ontop | C2 派生并验证运行配置，SPARQL→SQL，last-good | Python 依赖不要求声明 Java 引擎；deployment/ontop 空 | 未发现 OBDA/JDBC 配置、接口、调用或测试 | NOT_FOUND（仓库接入）；运行/版本 NOT_VERIFIED；验证 NOT_RUN |
| RDFLib | B1 基础 RDF 解析 | rdflib 7.6.0 | 有 TTL 实物，无应用导入使用及验证代码 | NOT_VERIFIED；未执行 TTL 解析/结构校验 |
| Semantica | 公开 API 优先、按模块薄封装的局部复用 | semantica 0.7.0 | backend/src 和 tests 未发现使用 | NOT_VERIFIED；API、保真、兼容性及 PoC NOT_RUN |
| PySHACL | 按需验证显式 SHACL 约束 | 未声明、未安装 | 无接入/约束验证代码 | NOT_FOUND；验证 NOT_RUN；不是 BE-01 必装依赖 |
| Docker/Compose | 单机专业组件部署，按场景启用 | CLI 29.9.2 / Compose v5.6.1 | deployment 子目录为空，无 Dockerfile/Compose 配置 | PARTIAL；daemon、镜像、容器和服务运行 NOT_VERIFIED；未启动或查询服务 |
| 文档 RAG/WeKnora | 文档检索与 F Runtime 分工，集成 DEFERRED | 未发现依赖/配置 | 无接入与测试 | 设计 DEFERRED；本次 NOT_RUN；不列为当前缺陷或补建要求 |

TTL 文件头标明暂定命名空间，并引用仓库清单未提供的 `供应链本体模型设计详细说明.md`；不能据此认定其语义已正式审核。未执行任何解析器，也未自动跟随外部模型引用。

## 8. 与正式架构的差异

依据总体架构第 2—9 章、工程参考第 3.14—3.18/7—9 章，逐项区分如下。

| 对照维度 | 实际情况 | 判断/后续归属 |
|---|---|---|
| Python 模块化单体与 A—G | 单个 FastAPI 应用；7 个模块空目录，无微服务实现 | 方向符合；模块实现尚未开展，不能认定完整模块边界通过 |
| API/Application/Domain/Infrastructure | 仅根包最小基础，分层目录/实现未完成 | 部分符合；BE-01 按实际任务逐步补齐，简单模块允许合并，不强制堆空目录 |
| 数据写入权威/跨模块调用 | 无业务 Repository、Service、Port 和跨模块调用 | 证据不足；未发现违规，不等于已验证隔离；BE-01/02 定义规则，业务任务落实 |
| MySQL 两逻辑库 | 模板/连接只有单目标库；有业务准备 SQL，无平台 Schema | 部分基础；两库隔离 NOT_VERIFIED，业务/平台持久化后续任务，不在 BE-00 建库 |
| B1 TTL 权威 | 原始 TTL 在 resources/ontology；无导入/校验/整包版本管理 | 部分实物，B1 管理能力后续 BE-03；命名空间仍需确认 |
| C1 持有/外部引用 | 无 Data Source/Data Resource/credential_ref 实现 | 后续 BE-04；基础连接不等于 C1，不要求此时托管外部数据 |
| A5/C2 权威 | 无 Mapping/派生配置/查询实现 | 后续模块任务；不将其列为当前基线缺陷，不另建 C2 Mapping 权威 |
| Neo4j/加载 | 只有驱动和空脚本 | 后续授权 PoC；不能说已实现幂等、来源追溯或账户隔离 |
| G1 双身份/默认拒绝/数据范围 | 无受保护业务接口及安全实现 | 安全基础缺口，BE-02 及业务接入前落实；健康接口本身不证明业务权限缺陷 |
| 凭据与日志 | 本地 env 注入；真实 env 未跟踪且已忽略；普通日志无脱敏机制 | 当前代码未发现主动泄密；最小权限账户、credential_ref、安全异常输出 NOT_VERIFIED |
| 前后端/contracts | 独立顶层目录已预留，frontend/contracts 空 | 方向符合，协作契约未实现；不创建前端代码 |
| 测试与 PoC 真实性 | 两份测试文件；本次单测未完成、集成/PoC 未运行 | 历史两项通过不作为本次通过证据；不能将安装版本外推为能力就绪 |

未发现需要改变正式模块职责的代码冲突。主要差异是“目标工程结构/功能尚未实现”和“验证证据不足”，不代表后续 A—G 或后置能力必须纳入 BE-01。

正式文档层面的待澄清：工程参考第 5 章仍将 FastAPI 列为 CANDIDATE，而当前工作区已采用 FastAPI；这是本地实现事实与正式选型状态的区别。建议后续确认记录，不据此自行升级为架构 CONFIRMED 或替换现有框架。DEC-019—021 编号冲突、IR/Mapping/兼容性、安全上下文等 OPEN 保持原状态。

## 9. 风险和待确认事项

| 编号 | 事实与影响 | 建议 | 是否阻塞 BE-01 |
|---|---|---|---|
| R1 | 最小后端及说明书属于原有未提交工作；报告依赖工作区而非可复现提交 | 负责人审核后另行决定版本管理；本任务不提交或暂存 | 不阻塞只读设计；实施需保留现有工作 |
| R2 | 健康单测收集成功但执行未完成；无栈，不能确定根因 | 在后续获授权的诊断任务中复现，收集有超时边界的线程栈/环境证据，再决定是否改代码 | 阻塞“单测通过”的运行验收，不阻塞静态规范设计 |
| R3 | 默认 python 指向全局解释器 | 使用显式项目解释器或按 README 激活；不要修改全局环境 | 不阻塞 |
| R4 | api/domains/shared/contracts 多为空，Git 不保留空目录 | 只在确有实现/规范承载时添加内容，避免空壳代表完成 | 不阻塞；正是 BE-01 输入 |
| R5 | load_dotenv 在导入期执行；普通单测默认依赖本地 env | 后续考虑可控测试配置入口；本次已用经核实开关隔离，无代码改动 | 不阻塞静态工作，运行验收需保持隔离 |
| R6 | db.py 不负责关闭、无显式超时/平台错误映射；真实权限未知 | 明确调用者关闭责任；仅在后续数据访问任务中按需要定义连接与失败契约 | 不阻塞；不要求先引入连接池/ORM |
| R7 | SQL 有建库建表/插入且无 USE，非限定表名受会话默认库影响 | 将来执行前核对目标逻辑库、脚本可重复性和授权；严禁挂普通启动 | 不阻塞 BE-01；阻塞直接认定脚本安全可复现 |
| R8 | 无统一错误、安全上下文、审计和契约 | BE-01 留清晰模块边界，BE-02 冻结必要契约；业务访问开放前落实 G1 | 不阻塞最小结构；受保护业务运行的前置条件 |
| R9 | 修订指导文件未提供，TTL 来源说明未提供，命名空间暂定 | 负责人后续提供/定位；不得反向修改模型或擅自关闭 OPEN | 不阻塞最小工程；限制修订追溯和 B1 专业验收 |
| R10 | FastAPI 在参考文档仍 CANDIDATE；Python 3.13.8 为本地验证版本 | 明确 BE-01 是否只沿用现状，正式选型/版本政策另行记录 | 不阻塞复用；不擅自升格或替换 |

本仓库 `docs/development/` 未提供 BE-01—05 独立任务说明书；衔接名称只来自 BE-00。详细接口、授权矩阵、数据模型及全局排期不在本报告冻结。

## 10. BE-01 输入建议（PROPOSED，未实施）

### 10.1 复用与最小范围

复用 `main.py`、`config.py`、`db.py`、`logging_config.py`、现有健康和 MySQL 测试、根目录 `.venv`、固定依赖、README 命令及现有顶层目录。保留 TTL 和数据准备脚本，按后续模块任务分别审核；不将它们迁入 shared。

应补齐的是轻量工程规则及其可验证承载：应用装配与模块公开入口的职责、API 到 Application 的调用方向、业务数据权威、局部 Infrastructure/Adapter 位置、shared 只放技术类型、测试分层及契约归属。按真实模块代码的需要逐步建立层次，不为七个空模块复制模板类、Repository 或占位 API。

BE-01 不应为了目录整齐搬动全部四个基础文件，不提前引入 SQLAlchemy/Alembic、全局 Adapter 注册中心、复杂 DDD 框架、通用权限引擎或业务数据库表；不建设 E/F、RAG、图加载和 Ontop 运行栈；不把 ENG-OPS 全集变成当前验收项。

### 10.2 建议最小实施顺序及验证

1. **冻结任务边界**：由 BE-01 任务明确允许目录、预期文件、输入输出及验收。确认 FastAPI/解释器沿用方式和公共规范归属；不将文档示例当冻结 Schema。
2. **定位运行基线问题**：独立复现健康单测未完成原因。以得到完成汇总和退出码为成功标准；若仍受限则记录 BLOCKED，禁止以 Mock 或静态函数返回代替通过。
3. **建立最少工程规范与实际入口**：保留包路径，按首个明确模块任务安排分层；明确每模块公开 Application Service/Port，禁止跨模块 Repository/表访问。同进程调用，不用 HTTP 回环。
4. **补最必要验证**：保持单元测试不读真实凭据、不连外部服务；有实际模块依赖后才加入有意义的边界测试。跨模块接口变更先有契约及契约测试，不写只证明空目录存在的测试。
5. **审查差异与交接**：检查文件范围、现有工作保留、无新增依赖/服务/数据库副作用；按实际结果给出验收，再由 BE-02 承接错误、双身份、安全及版本契约。正式文档变更另行授权。

## 11. 后续任务衔接

| 任务 | 本报告可提供 | 使用限制 |
|---|---|---|
| BE-01 工程结构与分层 | 实际目录、空占位、四个基础文件、解释器及测试未完成证据 | 不能以目录齐全或 pip check 作为分层/运行验收 |
| BE-02 模块契约与安全上下文 | 当前 contracts/错误/可信身份/审计均无实现，配置和日志基础可复用 | 不冻结 OPEN 的认证、权限、版本、错误 Schema；业务保护须真实落实 |
| BE-03 B1 | TTL 路径、版本头、暂定 IRI、RDFLib/Semantica 安装版本、PySHACL 未安装 | 无解析/导入/保真/SHACL/真实 API 验证；必须另行授权 PoC |
| BE-04 C1 | 连接函数、env 方式、业务 SQL、连接测试代码及其未运行状态 | 不把连接等同资源登记，不能推定两库隔离、只读账户或 credential_ref 已建立 |
| BE-05 A1/A2/A3 | a_assets 为空、无资产持久化和公共契约 | 按正式设计新建最小闭环；不能假设 A4/A5/A6 或 C1 已存在 |

所有建议不构成研发排期或对后续任务的扩大授权。WeKnora 集成 DEFERRED，ENG-OPS FUTURE_ITERATION，POC-PLAN-01—03 PROPOSED 均保持。

## 12. 本任务文件变更与验收记录

唯一新增：`docs/development/reports/BE-00_backend_baseline_report_20261119.md`。保存前确认目标不存在，采用全新文件名，未覆盖旧报告；reports 目录原已存在。

本任务未修改现有代码、测试、配置、依赖或其他文档；未读取真实 `.env` 内容；未访问数据库、启动或停止服务，未执行 Git 状态变更命令。

核对方式：

- Git 查询使用 `--no-optional-locks`，不执行 commit/push/reset/clean/checkout/switch/rebase/stash/add。
- 报告写入前核对 26 个非秘密项目文件 SHA-256，与检查期间快照完全一致；排除 `.git`、`.venv`、`.tmp`、缓存/生成目录和真实 `.env`，不据此声称检查了依赖树或 Git 内部所有文件。
- 单测前后另对 39 个项目文件的路径、长度、LastWriteTimeUtc 核对一致，包含已有 pytest/字节码缓存和 `.env` 元数据，未读取 `.env`；此元数据快照排除 `.git/.venv/.tmp/node_modules/dist/build`。未观察到测试新增或修改项目文件。
- 最终再次核对报告之外文件哈希、上述元数据、Git 分支/HEAD、暂存统计及工作区清单。原有修改保留，仅新增本报告；默认 `git status --short` 将报告折叠在原有 `?? docs/development/` 下，须用 `--untracked-files=all` 看到新增报告。
- 初始与结束 Git 分支、HEAD、索引和已有文件状态保持一致；工作区因授权新增报告而多一个未跟踪文件，不表述为绝对零差异。Git diff 摘要仍为原有 4 文件 +379/-164，暂存为空；新报告不计入 tracked diff。

| BE-00 验收项 | 本次记录 |
|---|---|
| 指令/索引/必读基线、目录/Git/源码核查 | 已完成只读核查 |
| Python、依赖及 pip check | 已核查，pip check 退出 0 |
| 秘密与副作用控制 | 未读取真实 env；无数据库/组件操作 |
| 架构差异和 BE-01 输入 | 已形成，OPEN 保持 |
| 指定报告 | 本文件 |
| 单元测试运行验证 | BLOCKED：已尝试但未完成，需后续定位 |
| MySQL、专业组件、PoC、全量测试 | NOT_RUN；不作为本次通过项 |
| 最终审核 | 待项目负责人审核；不将报告完成等同所有验证通过 |

需要后续考虑更新的正式记录：若确认 FastAPI 或统一 Python 版本，维护正式技术决策；若补齐缺失修订指导，恢复 ARCH-CR 追溯；后续基础代码/测试状态改变时同步 README、AGENTS 和任务状态。本次均未修改。
