# BE-01 后端最小工程实施报告

## 1. 执行摘要

2026-11-19（北京时间），`C:\enterprise-cognitive-platform`，`master`，HEAD `3d27ff3`。**BE-01 执行状态 COMPLETED，待项目负责人审查。** 最小健康路由拆分已实施并回归通过。本任务属于后端应用装配，无业务数据写入，输入为现有 FastAPI 应用和健康单测，输出为等价 HTTP 入口、工程约定与本报告。

已重读 AGENTS、现行路径下的 BE-01 V1.0.1、BE-00 报告和 BE-01 诊断报告，沿用此前已读的正式基线及技术架构 §8.2–8.5、ENG/ENG-INT。与 BE-00 相比，负责人已提供正式修订登记和 BE-01 任务书。修订登记哈希前缀 `a7990d5dfb24a0dc` 核对一致，第 0 章及第 8 章的现行状态为 23 项 APPLIED、3 项 PARTIALLY_APPLIED、0 项完全 PENDING。历史 PENDING 不用于现状判断。

## 2. Git 起止与实际变更

初始已有四项未暂存修改，即 `.env.example`、`AGENTS.md`、`README.md` 和 `requirements.txt`，合计 +379/-164。初始另有以下未跟踪文件：

```text
backend/src/cognitive_platform/__init__.py
backend/src/cognitive_platform/config.py
backend/src/cognitive_platform/db.py
backend/src/cognitive_platform/logging_config.py
backend/src/cognitive_platform/main.py
backend/tests/integration/test_mysql_connection.py
backend/tests/unit/test_health.py
docs/03-architecture/03_baseline_revision_guide_v0.3.md
docs/development/BE-00_backend_baseline_inspection.md
docs/development/BE-01_backend_engineering_foundation.md
docs/development/reports/BE-00_backend_baseline_report_20261119.md
docs/development/reports/BE-01_diagnostic_report_20261119.md
```

| 本次文件 | 变化 |
|---|---|
| `backend/src/cognitive_platform/main.py` | 在原有工作区文件中加入路由导入和显式装配，移出原内联路由 |
| `backend/src/cognitive_platform/api/__init__.py` | 新增实际用于路由接入的 HTTP 包入口 |
| `backend/src/cognitive_platform/api/health.py` | 新增 APIRouter，复用原路径、方法及返回值 |
| `docs/development/BE-01_backend_engineering_conventions.md` | 新增工程约定 |
| `docs/development/reports/BE-01_backend_engineering_report_20261119.md` | 新增本报告 |

分支及 HEAD 前后相同，暂存差异均为空。已有已跟踪差异仍为原四项。本任务改动均位于 Git 未跟踪文件中，故通过 `git --no-optional-locks status --short --branch --untracked-files=all` 和前后项目文件快照核查。快照比较路径、长度、写入时间和内容 SHA-256，排除 .git、.venv、.tmp 和秘密目录，真实 .env 仅比较文件元数据。除表中授权文件外，快照一致。

## 3. 诊断关口与实施

原受限环境在收集 1 项后停于请求，30.02 秒超时，包装器诊断码 124。独立探针定位到 Windows asyncio 初始化的本机套接字 accept。11:16:25 获批的正常本地 PowerShell 对照复测得到 1 passed、退出 0，pytest 0.44 秒，包装器 1.00 秒。项目负责人随后确认关口放行并授权实施。受限环境中具体权限机制仍为 NOT_VERIFIED。

实施前确认原单测仅通过进程内 TestClient 请求固定响应的健康路由。引入独立路由后，`main.py` 继续使用原应用名称和日志初始化，显式装配单个健康路由并导出原 app。原单测原样运行。工程约定覆盖轻量四层、模块数据权威、公开调用、契约和 G1 安全边界。当前落点仅为装配层及健康路由，A—G 业务实现、业务 Port 与安全上下文由相应后续任务承接。

## 4. 验证与命令

从仓库根目录执行以下 pytest 子命令。包装器用项目解释器和 `subprocess.run(..., timeout=30, capture_output=True)` 限制子进程。子进程设置 `PYTHON_DOTENV_DISABLED=1`、`PYTHONDONTWRITEBYTECODE=1`、`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`、`PYTHONPATH=<仓库根>\backend\src`，移除继承的 PYTEST_* 和 MYSQL_*。已安装 dotenv 代码在查找文件前响应禁用开关。

```powershell
.\.venv\Scripts\python.exe -B -m pytest backend/tests/unit/test_health.py -v -p no:cacheprovider --noconftest --confcutdir=. --rootdir=. -c NUL -o addopts= -o log_file=
.\.venv\Scripts\python.exe -B -m pip check
```

| 验证 | 状态与实际证据 |
|---|---|
| 健康路由回归 | PASSED。获批本地 PowerShell，11:25:57.801 开始。收集 1，完成 1，1 通过、0 失败、0 跳过。pytest 0.38 秒，包装器 0.95 秒，均退出 0。原断言验证 HTTP 200 与 `{"status":"ok"}` |
| 应用导入与路由装配 | PASSED。以项目 `python.exe -B -c` 在 dotenv 禁用、`PYTHONPATH` 指向后端的 30 秒子进程中导入 app，通过当前 FastAPI 的 `iter_route_contexts(app.routes)` 核对恰好一个 `/health`，方法集合为 `{'GET'}`，处理函数为 `api.health.health`。退出 0 |
| 语法 | PASSED。项目 `python.exe -B -` 以 `ast.parse(path.read_bytes(), filename=str(path))` 检查本次三个 Python 文件，均输出 AST OK，退出 0 |
| 依赖一致性 | PASSED。`pip check` 退出 0，输出 `No broken requirements found.` |
| 全量、契约、MySQL 集成、Docker、真实组件 PoC、G1 运行验证 | NOT_RUN |

回归输出一条 Starlette 关于 TestClient 使用 httpx 的弃用警告。Python 3.13.8 和现有 FastAPI 为本任务沿用环境。正式 FastAPI CANDIDATE 状态和版本相关 OPEN 仍按原基线处理。

## 5. BE-02 交接与遗留事项

BE-02 可复用显式路由装配和工程约定，按已确认边界定义实际公开 Port/Contract、统一错误、可信双身份、默认拒绝、实际数据访问范围及版本机制，并用契约和权限测试覆盖。BE-03/04/05 可据约定渐进接入真实模块。未冻结字段、身份协议和版本算法仍走正式确认流程。原受限环境的具体权限原因及依赖弃用警告单独保留，BE-02 等待项目负责人审查本任务后另行启动。

## 6. 逐项验收自检

| 任务书 §9 项目 | 核查 |
|---|---|
| AGENTS、正式设计、BE-00 | 完成，§1 |
| 初始 Git 与原有工作 | 完成，§2 |
| 静态副作用核查、隔离 .env | 完成，§3–4 |
| 有界诊断与阻塞处理 | 完成，原阻塞阶段停止并提交诊断报告，获批对照通过，§3 |
| 暂停关口执行 | 完成，获负责人确认后实施，§3 |
| app 导入路径 | PASSED，§4 |
| GET /health 的实际 HTTP 和 JSON | PASSED，§4 |
| 最小装配及无重复路由 | PASSED，§4 |
| 无空模板、假业务 Port、ORM、假测试或 Adapter 中心 | 文件范围核对满足，§2 |
| 工程约定与实际一致 | 完成，见工程约定和 §3 |
| 实施后单测退出 0 | PASSED，§4 |
| 语法验证及缓存控制 | PASSED，§2、§4 |
| 禁止修改范围保持 | 文件及 Git 起止核对满足，§2 |
| Git 写入、安装、数据库、组件操作 | 未执行，§2、§4 |
| 工程报告及 BE-02 交接 | 完成，本报告及 §5 |
