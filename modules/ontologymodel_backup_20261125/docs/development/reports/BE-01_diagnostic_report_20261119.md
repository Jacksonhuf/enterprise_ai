# BE-01 后端工程基础诊断报告

## 1. 执行摘要

2026-11-19（北京时间），仓库 `C:\enterprise-cognitive-platform`，分支 `master`，HEAD `3d27ff3`。**BE-01 状态 BLOCKED。** 健康单测收集 1 项并进入执行，达到 30 秒上限。应用导入和 TestClient 构造成功，首次请求停在 Windows asyncio 事件循环初始化的本机套接字接收。诊断关口未放行，唯一交付为本文件。

任务书指定的 `docs/development/BE-01_backend_engineering_foundation.md` 未找到。实际工作区文件为 `docs/development/01_backend_engineering_foundation.md`，正文确认为 BE-01 V1.0.1、EXECUTION_BRIEF_APPROVED，与本次用户指令一致，按实际路径只读采用。

已读取根目录 `AGENTS.md`、当前基线索引、BE-00 说明书和报告、BE-01 V1.0.1。按索引核对三份业务 V1.2、产品 V1.1、总体架构 V0.3 和工程参考及技术交接 V0.3，工程依据重点为总体架构 §8.2–8.5 和工程参考 ENG/ENG-INT。另检查 README、requirements、gitignore，环境模板只提取变量名。

BE-00 所记缺失的 `docs/03-architecture/03_baseline_revision_guide_v0.3.md` 本次已存在，SHA-256 为 `a7990d5dfb24a0dc275fa29a20ac9e4aa91a0207fd7756783e8d62472d869264`，前 16 位匹配任务书。第 0 章及当前有效第 8 章所示为 23 项 APPLIED、3 项 PARTIALLY_APPLIED（005、011、024）、0 项完全 PENDING。旧 PENDING 是历史快照。APPLIED 是文档回写记录，组件验证仍以实际运行证据为准。

## 2. Git 起止与文件差异

起始与结束分支均为 `master`，HEAD 均为 `3d27ff3`。起止暂存差异为空。以下为**起始已有**文件，报告新增前的 Git 状态完全一致：

```text
 M .env.example
 M AGENTS.md
 M README.md
 M requirements.txt
?? backend/src/cognitive_platform/__init__.py
?? backend/src/cognitive_platform/config.py
?? backend/src/cognitive_platform/db.py
?? backend/src/cognitive_platform/logging_config.py
?? backend/src/cognitive_platform/main.py
?? backend/tests/integration/test_mysql_connection.py
?? backend/tests/unit/test_health.py
?? docs/03-architecture/03_baseline_revision_guide_v0.3.md
?? docs/development/01_backend_engineering_foundation.md
?? docs/development/BE-00_backend_baseline_inspection.md
?? docs/development/reports/BE-00_backend_baseline_report_20261119.md
```

`git --no-optional-locks diff --stat` 仅包含原有 4 个已跟踪文件，+379/-164。`git --no-optional-locks status --short --branch --untracked-files=all` 最终预期差异为新增本报告，见报告写入后核对。测试前后比对 41 个现有项目文件路径、长度、修改时间及 SHA-256，一致。比较范围排除 .git、.venv、.tmp 及秘密目录，真实 .env 单独对比文件元数据，未读取内容。

## 3. 诊断过程

### 静态安全核查

- `backend/tests/unit/test_health.py:5–10` 直接构造 TestClient 并在进程内请求 GET /health，断言状态码和 JSON。该测试未进入 Client 上下文管理器，也无显式外部请求或文件写入。
- `backend/src/cognitive_platform/main.py:1–16` 导入配置和日志，创建 app、输出初始化日志、注册固定返回的路由。无启动/停止钩子或数据库导入。日志采用标准 logging，无文件输出配置。
- `config.py:4` 导入时调用 `load_dotenv()`。已安装的 `.venv/Lib/site-packages/dotenv/main.py:22–29,418–425` 明确在查找文件前检查 `PYTHON_DOTENV_DISABLED=1` 并返回。运行期间设置该开关且移除子进程继承的 MYSQL_* 变量。
- 仓库范围未发现项目 pytest 配置或 conftest。执行时移除继承的 PYTEST_*，关闭插件自动加载、pytest 缓存、字节码和文件日志。使用 NUL 作为空配置。项目 .venv 解释器实测 Python 3.13.8。安装元数据显示 FastAPI 0.161.1、Starlette 1.10.0、httpx 0.28.1、AnyIO 4.15.1、pytest 9.1.1、python-dotenv 1.2.4。

### 实际命令与结果

工作目录为仓库根。所有子进程由项目解释器通过 `subprocess.run(cmd, env=env, capture_output=True, timeout=30)` 执行。环境从当前进程复制，移除 PYTEST_*、MYSQL_*，设置 `PYTHON_DOTENV_DISABLED=1`、`PYTHONDONTWRITEBYTECODE=1`、`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`、`PYTHONPATH=C:\enterprise-cognitive-platform\backend\src`。每个子进程明确限时 30 秒。Python 包装器在超时终止该次子进程并报告 124。

```powershell
.\.venv\Scripts\python.exe -B -m pytest backend/tests/unit/test_health.py -v -p no:cacheprovider --noconftest --confcutdir=. --rootdir=. -c NUL -o addopts= -o log_file=
```

11:02:57.587 开始，30.02 秒后达到超时。pytest 报告 `collected 1 item`，最后一行为 `backend/tests/unit/test_health.py::test_health`。观察到完成 0 项，通过/断言失败/跳过各 0 项结果，pytest 没有最终汇总或正常退出码。**包装器诊断码 124，外层 PowerShell 工具退出码 1。** 状态 BLOCKED。

11:03:37.939–11:03:37.943 启动三个独立诊断子进程。引号内为传给 Python 的代码：

```text
.\.venv\Scripts\python.exe -B -c 'from cognitive_platform.main import app; print(type(app).__name__, flush=True)'
.\.venv\Scripts\python.exe -B -c 'from fastapi.testclient import TestClient; from cognitive_platform.main import app; client = TestClient(app); print(type(client).__name__, flush=True); client.close()'
.\.venv\Scripts\python.exe -B -c 'import faulthandler; faulthandler.dump_traceback_later(5); from fastapi.testclient import TestClient; from cognitive_platform.main import app; client = TestClient(app); print("request start", flush=True); response = client.get("/health"); print(response.status_code, response.json(), flush=True); client.close(); faulthandler.cancel_dump_traceback_later()'
```

| 探针 | 结果 | 边界 |
|---|---|---|
| 应用导入 | 退出 0，0.71 秒，输出 FastAPI 与初始化日志 | PASSED，仅导入 |
| TestClient 构造及关闭 | 退出 0，0.86 秒，输出 TestClient | PASSED，仅构造/关闭 |
| 首次请求 | 输出 request start，5 秒转储栈，30.03 秒达到超时，诊断码 124 | BLOCKED，无 HTTP 状态码或响应 |

线程栈显示请求线程在 Starlette `testclient.py:406,490` 进入 AnyIO portal，并在 `anyio/from_thread.py:554` 等待其就绪。工作线程依次停在 Python `asyncio/proactor_events.py:786` 的 `_make_self_pipe`、`socket.py:627` 的 `_fallback_socketpair` 及 `socket.py:295` 的 `accept`。查看 Starlette 源码确认 portal 初始化发生在启动 ASGI 应用任务之前。本机连接为何未被接收仍为 NOT_VERIFIED，尚无相同命令在其他权限环境的对照。Starlette 同时输出 httpx 用法弃用警告，构造探针带同样警告仍正常退出，当前证据不足以归因于该警告。

## 4. 最小实施方案与实际变化

实际仅新增本诊断报告。关口放行后，候选实现为在 `api/health.py` 放置原健康路由的 APIRouter，在 `main.py` 显式装配，按实际包导入需要添加 `api/__init__.py`。保留 app 导出、配置、日志及现有测试。目标行为为 `cognitive_platform.main:app` 及 GET /health 返回 HTTP 200 和 `{"status":"ok"}`。当前源码明确返回该字典，HTTP 实测因请求挂起未取得结果。未生成工程约定、装配文件或工程验收报告。

## 5. 分层、数据与契约边界

API 负责 HTTP 校验、响应及路由接入。Application Service 组织用例与公开模块调用。Domain 持有业务规则与业务模型。Infrastructure 负责持久化和外部技术适配，适配器归实际使用模块。按真实需求建立分层，简单模块可合并。内部在同进程通过公开 Application Service、Port 或 Contract 协作，禁止 HTTP 回环替代直接调用、跨模块访问私有 Repository/ORM/表、循环依赖。shared 只承载通用技术类型、错误和工具。

各模块保持独立数据写入权威，平台元数据与模拟事实逻辑隔离，迁移单独显式执行。contracts 承载经批准的跨模块或前后端契约。当前 API/shared/A—G 为预留目录，业务契约和 G1 安全上下文尚未实现。受保护业务接口依然必须落实可信双身份、默认拒绝以及实际数据访问范围约束。

## 6. 验证状态

| 验证项 | 状态 | 证据 |
|---|---|---|
| 项目解释器、依赖元数据检查 | 已核对 | §3，实际导入和测试分别见下项 |
| 原应用导入与 Client 构造 | PASSED | §3，两次进程退出 0 |
| 原健康单测和独立 GET 探针 | BLOCKED | §3，分别超时，均无 HTTP 响应 |
| 新装配、回归、改动文件语法验证 | NOT_RUN | 诊断关口未放行，无源码改动 |
| pip check | NOT_RUN | 本轮仅查包元数据 |
| 全量、契约、MySQL 集成、服务/组件 PoC、安全执行 | NOT_RUN | 不属于本次授权验证 |

## 7. 待确认的最小下一步

请项目负责人确认一次**仅针对原健康单测**的权限环境对照。候选方案为在正常本地 PowerShell 或明确批准的执行环境复跑 §3 同一包装器、同一解释器和同一测试，保留 30 秒上限、真实 .env 隔离、缓存禁用。所需源码、测试及配置变更为零。该测试会使用 Windows asyncio 内部本机套接字，审批范围仅限这次对照。验收以 pytest 实际汇总 1 passed 且退出 0 为准。如果仍超时，继续报告 BLOCKED 并另行确认系统级诊断范围。FastAPI 保持正式参考中的 CANDIDATE，Python 3.13.8 是本项目当前沿用环境，其他 OPEN 保留原状。

## 8. BE-02 及后续交接

BE-01 需先通过诊断、实现和人工审查。BE-02 可依据既有分层规则提出公开 Port/Contract、错误、可信双身份与数据范围契约，按正式流程明确版本与拒绝行为。BE-03/04/05 可参考当前项目包、配置与日志基础，未来复用经验证的路由装配。当前不存在已验收的新增装配、业务 Port 或数据隔离实现。

## 9. 按任务书逐项自检

| §9 验收项 | 状态与证据 |
|---|---|
| 读取 AGENTS、正式设计、BE-00 | 完成，§1 |
| 记录 Git 状态并区分原有工作 | 完成，§2 |
| 静态副作用审查、隔离真实 .env | 完成，§3 |
| 有界诊断、阻塞时停止并报告 | 完成，§3 与本文件 |
| 正确触发暂停关口 | 完成，§4 |
| app 导入路径有效 | 诊断通过，实施后验证 NOT_RUN |
| GET /health 真实 200 与指定 JSON | 未完成，原请求 BLOCKED |
| 最小装配且路由无重复 | NOT_RUN，未实施 |
| 无空模板、假业务 Port、ORM 等 | 范围核对满足，§2、§4 |
| 工程约定与实际代码一致 | 未生成，关口未放行 |
| 实施后健康单测通过且退出 0 | NOT_RUN |
| 改动文件语法验证、无缓存产物 | 语法验证 NOT_RUN，无改动 Python 文件，现有缓存和项目文件快照一致 |
| 禁止文件、数据库和服务未改动 | 范围核对满足，§2–3 |
| 无 Git 写操作、安装、迁移和组件操作 | 范围核对满足，§2–3 |
| 有证据的报告及 BE-02 交接 | 完成阻塞分支交付，§8。工程验收待放行 |
