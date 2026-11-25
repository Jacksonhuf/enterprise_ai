# BE-01｜后端最小工程基础与分层接入 — Codex 执行说明书

> **项目**：企业认知与认知服务平台  
> **任务编号**：BE-01  
> **文档版本**：V1.0.1（修订登记文件的仓库路径及阅读要求澄清；无执行权限或实施范围变更）  
> **文档状态**：EXECUTION_BRIEF_APPROVED（范围与三项执行选择已由项目负责人确认；实际代码尚未实施或验收）  
> **任务类型**：受控后端工程实施，**先诊断、后实施、再验证**  
> **建议仓库路径**：`docs/development/BE-01_backend_engineering_foundation.md`  
> **编制日期**：2026-11-19  
> **相关任务**：BE-00 → **BE-01** → BE-02；后续 BE-03/04/05 仅引用本任务工程成果，不由本任务实现  
> **执行环境预期**：用户的本地 Git 仓库 `C:\enterprise-cognitive-platform`（执行时应重新确认，不把历史快照当作当前事实）

---

## 0. 已确认决策与执行规则

项目负责人已明确确认以下 **BE-01 专项执行选择**：

| 选择项 | 已确认选择 | 执行约束 |
|---|---|---|
| 建设范围 | **最小必要建设** | 复用现有代码；只形成有实际行为且可测试的工程入口；不复制七套空模板 |
| 健康单测挂起 | **先诊断，再实施结构建设** | 必须先以有超时界限、隔离真实 `.env` 的方式定位；诊断受阻时暂停结构修改，不伪造通过 |
| FastAPI / Python | **沿用当前环境** | 继续使用仓库已有 FastAPI 与 `.venv` 中的 Python 3.13.8；不变更依赖或宣布正式技术选型/强制版本政策 |

本确认只授权本说明书内的最小工程工作，**不等于**确认其他 `OPEN`、`CANDIDATE`、`PROPOSED` 或 `DEFERRED` 事项，也不等于批准全部 A/B/C 功能或全局研发排期。

**V1.0.1 变更说明**：仅补充修订登记文件在仓库的推荐路径和阅读方式；未改变 BE-01 已确认的三项选择、文件级写入授权、诊断关口、测试要求或验收标准。

**执行总原则**：先检查工作区与源文件 → 独立诊断挂起测试 → 满足关口才实施最小接入 → 运行验证 → 生成报告 → 项目负责人审查。任一阻塞关口触发时必须停止该阶段，输出证据和待确认方案。**实施前先在 Codex 对话中陈述诊断结论、拟修改文件清单与最小实施计划**；如果计划严格处于本文件已确认范围内且诊断关口放行，可以继续实施；否则等待项目负责人确认。

## 1. 正式依据与输入

### 1.1 权威设计文件（按当前仓库索引及 AGENTS.md 顺序读取）

1. `AGENTS.md`（必须首先读取项目级工作纪律）。
2. `docs/00_current_project_baseline_index.md`。
3. `docs/01-business-design/01_platform_blueprint_v1.2.md`。
4. `docs/01-business-design/01_capability_catalog_v1.2.md`。
5. `docs/01-business-design/01_decision_log_v1.2.md`。
6. `docs/02-product-design/02_platform_product_design_v1.1.md`。
7. `docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md`，尤其第 8.2—8.5 节。
8. `docs/05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md`，尤其 ENG-01—10、ENG-INT、工程目录参考与相关 OPEN 状态。
9. `docs/03-architecture/03_baseline_revision_guide_v0.3.md`（当前有效修订登记；先读第0章、再读第8章；历史章节的 PENDING 不作为当前状态）。
10. `docs/06-handoffs/03_technical_architecture_handoff_v0.3.md`。
11. `README.md`、`requirements.txt`、`.gitignore`；`.env.example` 仅检查非秘密变量**名称**。

**当前工程证据**（作为输入，不作为新的设计权威）：

- `docs/development/BE-00_backend_baseline_inspection.md`。
- `docs/development/reports/BE-00_backend_baseline_report_20261119.md`。
- 当前 Git 工作区内真实存在的源代码和测试文件。

**修订登记文件补齐说明**：BE-00 报告称当时仓库未找到 `03_baseline_revision_guide_v0.3.md`。项目负责人计划在本任务启动前，将项目资料中的原版文件复制至 `docs/03-architecture/03_baseline_revision_guide_v0.3.md`。该文件对应当前基线索引中的 `CURRENT_REVISION_REGISTER`，且原件 SHA-256 前16位为 `a7990d5dfb24a0dc`。Codex 应检查仓库实际路径和文件内容，读取第0章与第8章，并将其作为只读正式设计材料；**不得擅自复制、重建、覆盖、修改或给 ARCH-CR 改状态**。如文件仍缺失或校验不符，只记录资料缺口和可能影响；此问题本身不阻塞 BE-01 的最小工程实施，除非实际决策依赖无法核实的修订状态。复制文件属于项目负责人在 BE-01 启动之前的文档准备，不得记为 BE-01 代码改动。

### 1.2 BE-00 报告中的事实前提（执行时必须重新核对）

- FastAPI 最小入口 `backend/src/cognitive_platform/main.py`，已有 GET `/health`，预期 JSON 为 `{"status":"ok"}`。
- `config.py`、`db.py`、`logging_config.py`、`backend/tests/unit/test_health.py`、`backend/tests/integration/test_mysql_connection.py` 均已有代码。
- `backend/src/cognitive_platform/api/`、`domains/a_assets` 至 `domains/g_governance` 及 `shared/` 在检查时为空；**不因目录存在认定功能实现**。
- `contracts/` 空，暂无已冻结的跨模块业务 API/Schema。
- `.venv` 中 Python 3.13.8；依赖核对一致、`pip check` 当时通过，但这不证明运行与第三方引擎就绪。
- BE-00 单元测试收集到 1 项，停留在 `test_health`，经人工中断，结果 `BLOCKED`；**不是断言失败，也不是 PASSED**。
- MySQL 集成测试、真实组件 PoC 为 `NOT_RUN`。
- BE-00 初始 Git 工作区已有未提交/未跟踪文件：`.env.example`、`AGENTS.md`、`README.md`、`requirements.txt`、`backend/src/`、`backend/tests/`、`docs/development/`。这些均是**用户原有工作**，不能清理、覆盖或归因于 BE-01。
- `backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl`、`scripts/data_setup/mysql/create-database.sql` 为实物资产，但不构成 B1/C1 业务实现，也不得在 BE-01 运行数据准备 SQL。

如果实时工作区与以上不同，**以检查得到的事实为准**。一旦差异使本任务需要扩大目录或改变目标，先停下报告，不得自行扩展。

## 2. 任务目标、模块归属与明确不做事项

### 2.1 任务目标

交付一个可复用、最小、可验证的 Python 后端工程接入基础，确保下一任务可以在现有项目包路径下新增 A/B/C 的真实模块逻辑，而不必重建应用入口或重复讨论层间调用纪律。

本任务应完成：

1. 对健康检查单元测试挂起进行**有界、可归因、无真实数据库副作用**的诊断；确定是通过、断言失败、运行环境阻塞还是仍未知。
2. 在测试诊断关口放行后，保留 FastAPI `app` 及 `/health` 公开行为，按最小改动建立 **API 路由接入/应用装配位置**；使后续业务路由可受控接入，而不是持续把所有路由堆在 `main.py`。
3. 明确轻量 API Interface → Application Service → Domain → Infrastructure 的职责与依赖方向，并说明何时按业务需要建立层次；**不强制为无实现模块建空层次**。
4. 形成一份与真实代码一致、便于 BE-02/03/04/05 引用的工程约定文件。
5. 通过实际单测证明现有 `/health` 接口的状态码和响应 JSON 未变，并提交可核验的代码差异与测试证据。

### 2.2 模块与上下游

- **所属模块**：全局后端工程基础/装配层，不属于 A—G 任一专业业务域，不取得业务数据写入权威。
- **上游**：正式业务、产品、技术基线；`AGENTS.md`；BE-00 真实仓库报告；现有 FastAPI 最小应用。
- **下游**：BE-02（公开模块 Port/Contract、错误与安全上下文）、BE-03 B1、BE-04 C1、BE-05 A1/A2/A3。
- **输入**：上述文件、Git 状态、源代码、单测源码及环境元数据。
- **输出**：诊断证据、最小 API 装配代码（有条件）、适配测试（有条件）、工程约定文档、BE-01 工程报告。
- **业务数据写入**：无。**数据库/专业引擎调用**：无。**跨模块业务接口契约**：本任务不新增正式业务 Contract。

### 2.3 明确不包含

- 不开发 A1—A6、B1—B3、C1/C2 或 D/E/F/G 业务能力，不建任何业务读写 API。
- 不实现 G1 认证授权/用户与 Application-Agent 双身份 Schema、G2 审计、统一业务错误 Schema、A5 Mapping、C2/Ontop、B1 TTL 导入、C1 资源登记、Neo4j/图加载、RAG 或 WeKnora。
- 不创建平台元数据表、ORM、Repository、数据库迁移/初始化、SQL 执行、连接池或通用数据访问框架。
- 不引入 SQLAlchemy、Alembic、复杂 DDD 框架、依赖注入容器、全局 Adapter 注册中心、消息总线或七个微服务。
- 不执行 Docker 操作，不启动真实外部服务，不运行 MySQL 集成测试或全量测试中的未知副作用项。
- 不重写目录结构，不为七个空模块生成 `__init__.py`、Application/Domain/Infrastructure 模板或虚假的契约测试。
- 不修改前端、正式业务/产品/技术基线、依赖版本、环境模板、真实 `.env`、TTL/SQL 文件。
- 不将 FastAPI 从 CANDIDATE 擅自升格为正式冻结选型；不将 Python 3.13.8 宣布为全平台强制版本。

## 3. 允许修改的文件及权限边界

### 3.1 明确授权（仅在第 5 章诊断关口放行后）

| 路径 | 授权范围 | 说明 |
|---|---|---|
| `backend/src/cognitive_platform/main.py` | **允许最小修改** | 仅为将原有 `/health` 注册改为实际 API router 装配；保留 `app` 导出、原有配置/日志调用和 `/health` 对外行为 |
| `backend/src/cognitive_platform/api/__init__.py` | 允许新增 | 当实际使用 `api/` 包接入 router 时才创建 |
| `backend/src/cognitive_platform/api/health.py` | 允许新增 | 承载已有 `/health` 的等价 HTTP 路由，禁止添加业务端点 |
| `backend/tests/unit/test_health.py` | 原则上不修改；**有限修改须遵守第 5.4 节关口** | 不得通过删断言、Mock 路由、跳过测试或改变预期返回来制造通过结果 |
| `backend/tests/unit/test_api_wiring.py` | 可按需新增 | 仅在能验证与 `test_health` **不重复**的实际装配规则时创建；不得仅断言目录存在 |
| `docs/development/BE-01_backend_engineering_conventions.md` | 允许新增 | 记录本任务已经实施的最小工程规范、后续分层规则和边界；不得冻结尚为 OPEN 的业务 Schema |
| `docs/development/reports/BE-01_backend_engineering_report_YYYYMMDD.md` | 允许新增 | 任务执行/验收报告；日期用实际执行日；已存在则新文件名，禁止覆盖 |
| `docs/development/reports/BE-01_diagnostic_report_YYYYMMDD.md` | 有阻塞时允许新增 | 如诊断关口未通过，则仅生成诊断报告并停止代码实施；同名冲突时使用序号 |

这些路径是**文件级上限，不是必须全部改动**。Codex 应选择最小实际差异；例如已有合适的路由装配入口时优先复用，并报告因此减少的改动。不得在未授权目录新增“便利工具”或新层次文件。

### 3.2 禁止修改（只读范围）

- `backend/src/cognitive_platform/config.py`、`db.py`、`logging_config.py`：本任务**默认只读**；如诊断证明必须改动，提出问题和建议后**暂停等待专项确认**。
- `backend/tests/integration/`、`backend/resources/ontology/`、`scripts/`、`deployment/`、`frontend/`、`contracts/`、`shared/` 及 A—G 现有目录：本任务只读。
- 根目录 `AGENTS.md`、`README.md`、`requirements.txt`、`.env.example`、`.gitignore`；`docs/00...` 和所有正式设计文件：本任务只读。
- `.env`：不得读取内容、打印其值、移动、修改或提交。
- `.git/`：不得通过 Git 写操作修改索引、分支或历史。

若需超出表内授权，**先停止并向用户列明具体文件、原因、最小修改方案、风险和测试方式**；不要自行扩大权限。

### 3.3 Git 工作区纪律

- 首先记录当前 branch、HEAD、`git status --short --untracked-files=all`、`git diff --stat` 和 `git diff --cached --stat`。
- 分清**原有修改/未跟踪文件**与**本次新增/修改**，不能用整个 `git diff` 冒充 BE-01 改动清单。
- 尊重已有代码与未提交工作。禁止 `git add/commit/push/reset/clean/checkout/switch/rebase/stash`、覆盖或清理。
- 新建文件前验证不存在；已存在则先检查是否是用户已有工作，不得盲目覆盖。若存在命名冲突，暂停并提出替代路径，而非擅自重命名架构约定。
- 最终用文件清单、差异摘要和状态对比证明未修改授权范围外文件。

## 4. 目标工程形态与最小实现方案

### 4.1 建设后可验证的最小形态

以当前仓库确实仍采用 `main.py` 内定义 `/health` 为前提，推荐将健康路由转为独立的**真实 API router**，并在 `main.py` 显式装配；**不得改变用户可见语义**：

```text
backend/src/cognitive_platform/
├── main.py                    # 保留现有 FastAPI app 暴露；最小路由装配
├── config.py                  # 原样保留（只读）
├── db.py                      # 原样保留（只读）
├── logging_config.py          # 原样保留（只读）
├── api/
│   ├── __init__.py            # 真实包接入需要时创建
│   └── health.py              # GET /health 的实际实现
├── domains/                   # A—G 目前只保留已有目录，不造空壳
└── shared/                    # 暂无真实共用技术类型时保持空
```

核心约束：

1. `cognitive_platform.main:app` 仍可导入，README 中的 ASGI 启动路径不变。
2. GET `/health` 继续返回 HTTP `200` 和 `{"status":"ok"}`；不增加数据库、专业服务或真实身份依赖。
3. 应用入口只做必要的日志配置、创建/暴露 app 和路由装配；避免跨模块业务逻辑、自动迁移或组件连接。
4. `api/health.py` 只处理 HTTP 层；不引入不存在的 Application Service 或 Domain 业务模型。
5. 不因演示四层分离而为 A—G 添加占位类、抽象 Port、Repository 或空文件。
6. 如现有测试挂起源于其他问题，不得通过重构 API 入口掩盖；必须先完成第 5 章诊断关口。

**本形态是授权范围内的默认最小实现建议，不是要求无条件按示例重写。** 若最新源码已有等价 Router，不做重复迁移；记录已满足条件的证据。

### 4.2 工程约定文档应明确的边界

新建 `docs/development/BE-01_backend_engineering_conventions.md`，至少包含：

- `main.py` 与 `api/` 的职责：对外入口、HTTP 校验/响应、路由注册，不能直接持有其他模块的数据写入权威。
- 各模块内部的**轻量** Application Service / Domain / Infrastructure 角色：按实际业务需要建立，简单模块可合并，不强制形式化目录对齐。
- 跨模块调用只依赖公开 Application Service、Port 或 Contract；同进程调用，不用 HTTP 回环；禁止依赖其他模块私有 Repository/ORM/表和循环依赖。
- `shared/` 限通用技术类型/错误/工具，不存放 A/B/C 等业务模型或跨域业务服务；第三方 Adapter 属于实际使用模块。
- 各模块业务数据写入权威独立；平台元数据与模拟事实逻辑隔离；启动时不得做数据库初始化或迁移。
- `contracts/` 承载明确批准的跨模块及前后端契约；BE-02 才细化实际业务 Port、错误、身份上下文、安全与版本机制。
- G1 对任何真实受保护业务接口的真实身份、默认拒绝和数据范围要求**不能因 BE-01 尚未实现 G1 而豁免**；BE-01 不新增业务接口。
- 单测/契约/集成/真实 PoC 的分层及真实证据规则；示例不能冒充已验证实现。
- 现有 Python/FastAPI 为**本次沿用环境**，不更改正式 CANDIDATE 或版本策略。
- 仅记录**已经有代码落点**的规则与以后必须遵守的约束；不编造业务 API 路径、Schema、角色矩阵、Mapping 字段或版本算法。

## 5. 阶段一：诊断健康检查单测挂起（必须先执行）

### 5.1 先静态确认安全

只读检查：

- `backend/tests/unit/test_health.py`：断言、Client 生命周期、测试导入行为。
- `main.py`、`config.py`、`logging_config.py` 的导入链和启动/停止事件；确认测试路径不访问数据库/外部组件、不写本地持久文件。
- 项目与 pytest 配置；已安装的 TestClient/httpx/Starlette/AnyIO 版本和必要的本地环境信息。
- 运行命令是否确实使用根目录 `.venv\Scripts\python.exe`，`PYTHONPATH` 是否指向 `backend/src`。

**不得**为诊断读取真实 `.env` 的值；不得启动 MySQL/Docker 或安装依赖。不能排除副作用时，记录 `BLOCKED` 并停止运行测试。

### 5.2 先做有界单测复现

在**仓库根目录 PowerShell** 中，可使用下列有界、尽量不落文件的包装器。先确认当前环境中的 `PYTHON_DOTENV_DISABLED=1` 确实阻止 `python-dotenv` 读取真实 `.env`；如不能确认，跳过并报告。超时默认 30 秒，可根据已有证据小范围调整，但必须保持**明确有限上限**。

```powershell
@'
import os
import pathlib
import subprocess
import sys

root = pathlib.Path.cwd()
python = root / ".venv" / "Scripts" / "python.exe"
env = os.environ.copy()
env.update({
    "PYTHON_DOTENV_DISABLED": "1",
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    "PYTHONPATH": str(root / "backend" / "src"),
})
cmd = [
    str(python), "-B", "-m", "pytest",
    str(root / "backend" / "tests" / "unit" / "test_health.py"),
    "-v", "-p", "no:cacheprovider", "--noconftest",
    "--confcutdir=.", "--rootdir=.", "-c", "NUL",
    "-o", "addopts=", "-o", "log_file=",
]
try:
    p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=30)
    print(p.stdout)
    print(p.stderr)
    print("BE01_TEST_EXIT_CODE=", p.returncode)
    sys.exit(p.returncode)
except subprocess.TimeoutExpired as e:
    print("BE01_TEST_TIMEOUT_SECONDS=30")
    if e.stdout:
        print(e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else e.stdout)
    if e.stderr:
        print(e.stderr.decode(errors="replace") if isinstance(e.stderr, bytes) else e.stderr)
    sys.exit(124)
'@ | .\.venv\Scripts\python.exe -B -
```

包装器使用当前解释器创建受限子进程；超时时 `subprocess.run` 结束被启动的测试子进程并报告 124，**不要手动杀死其他进程**。若发现测试会创建孙进程或无法受控终止，须停止使用该方式并报告。检查命令运行前后 Git 状态和文件变更，不能假定所有第三方插件无副作用。

应记录：开始时刻、完整命令、解释器、退出码、耗时/超时、collected 数量、completed/pass/fail/skip 数量、错误摘要与**真实证据状态**。输出含秘密时先脱敏，不将原文保存到报告。

### 5.3 未通过时的最小定位

如出现超时或异常，只能在不扩大权限的前提下做最少量的**独立有界只读探针**，用不同子进程分别隔离：

1. `from cognitive_platform.main import app` 是否能够在 30 秒内完成；
2. `TestClient(app)` 的构造是否能够完成；
3. `client.get("/health")` 是否完成；
4. 必要时利用 Python 标准库 `faulthandler` 在受控子进程内定时打印线程栈（不得输出局部变量或环境秘密值）。

每个探针须沿用与 5.2 相同的 `.env` 禁用、`-B`、`PYTHONPATH` 和**超时**边界。不要直接在 Codex 交互会话里运行可能无限挂起的代码。只报告能被证据支持的根因，不臆断 TestClient/httpx/AnyIO 或权限就是问题。

### 5.4 诊断与实施的**强制关口**

| 诊断结果 | Codex 必须采取的动作 |
|---|---|
| `PASSED`：健康单测实际完成、退出码 0、断言已运行 | **允许进入第 6 章最小工程接入**，继续复测回归 |
| `FAILED`：出现可复现的断言失败/明确异常 | 记录根因及证据；若修复需改现有配置、日志、测试语义或其他非路由文件，**停止并提交最小修复方案等待确认**；不得删断言或改期望值 |
| `BLOCKED`：仍超时、环境限制或无完整结果 | **暂停 BE-01 代码实施**，只生成诊断报告并提出具体下一步授权请求；不得报称通过 |
| 环境/源码与 BE-00 明显不符 | 说明差异、影响及建议；若影响授权范围则**停止等待确认** |

即使确定故障根因，也不能因为“可能修好”而擅自修改 `config.py`、`db.py`、`logging_config.py`、依赖或真实环境。**任何需要改写 `test_health.py` 既有断言/测试逻辑的修复**，必须先提出对比方案并获项目负责人明确批准。未实际跑通测试时不得以 `pip check`、静态源码检查、Mock 响应或历史报告替代。

> 若失败仅因用户原有配置或系统权限，本任务不替用户改系统环境；提交阻塞诊断报告。若测试运行直接 PASSED 或能在不修改现有测试语义的安全执行方式下 PASSED，可继续实施。

## 6. 阶段二：最小工程代码实施（诊断关口放行后）

按**最小差异优先**操作：

1. 重新读取实际 `main.py` 及相关测试，确认当前 health path/method/status/JSON 和 `app` 导出行为。
2. 若 `api/` 仍为空，将已有健康路由的定义转入 `api/health.py` 的 FastAPI `APIRouter`；根据包导入实际需求添加 `api/__init__.py`。
3. 在 `main.py` 以 `app.include_router(...)` 显式装配，保留 `cognitive_platform.main:app` 和现有日志初始化行为。
4. 确保 `GET /health` 仍为无需数据库、外部服务、认证和迁移的最小存活接口；响应 JSON 与 README 相同。
5. 若现有实现已有等价接入方式，优先复用并以测试证据证明，而不制造无意义的文件变更。
6. 不添加第二个示例业务路由、不新增全局 Service Registry/Dependency Container/ORM、不为七个模块创建假入口。
7. 只补充能验证新装配行为且不与既有健康测试重复的单测；无需“七个空模块存在”的断言。
8. 形成第 4.2 节的工程约定文档，并使文档与**实际**代码保持一致。

**重要**：若实现过程中发现需要调用 A—G 业务服务、定义正式请求响应 Schema、触及 G1 可信身份或接入 MySQL，说明任务越界，停止并转为待确认事项，不要“顺手完成”。

## 7. 阶段三：验证与证据

### 7.1 最小验证集合

必须实际执行并记录：

- **应用导入**：在关闭真实 dotenv 读取的受控进程中，`from cognitive_platform.main import app` 成功；导入期间不打开数据库连接、不启动专业引擎。
- **健康路由回归**：以第 5.2 节的安全、有限时长测试方式运行健康单测；实际结果为 `200` 和 `{"status":"ok"}`；记录完整退出码与 pytest 汇总。
- **新增装配验证**：如果新增了 `api/health.py`，核查 `main.py` 实际装配且路由没有重复注册（可通过实际路由集合或独立有意义的测试）。
- **语法验证**：用 `ast.parse` 遍历本任务实际修改的 `.py` 文件，或等效的无持久写入语法检查；**不要默认运行会写 `__pycache__` 的 `compileall`**。
- **依赖状态**：可运行 `python -B -m pip check`，但只能证明依赖检查通过，不代表业务集成就绪。
- **Git差异**：检查修改文件和全部未跟踪文件，确认没有触碰禁止目录及既有用户工作。

### 7.2 不自动执行的验证

- MySQL 集成测试、全量测试、数据库连接/数据脚本、Docker/Compose 操作、Ontop/Neo4j/Semantica PoC：均**不属于 BE-01 默认授权**。
- 不调用需要真实用户/Agent身份或数据范围的业务端点；本任务不能据此声称 G1 安全已经通过。

### 7.3 验证状态

分别使用 `PASSED`、`FAILED`、`NOT_RUN`、`BLOCKED`、`NOT_VERIFIED`；与设计状态独立。任何未运行、超时中断、仅静态检查的结果都不得写成 `PASSED`。

## 8. 交付文件与报告模板

**A. 诊断关口通过并完成工程实施时**：

- 实际工程源码改动（仅第 3.1 节允许且有需要的路径）。
- `docs/development/BE-01_backend_engineering_conventions.md`。
- `docs/development/reports/BE-01_backend_engineering_report_YYYYMMDD.md`。

**B. 诊断未通过或触及确认关口时**：

- 不修改业务/基础源码；保留用户工作。
- `docs/development/reports/BE-01_diagnostic_report_YYYYMMDD.md`。
- Codex 会话明确列出需要项目负责人确认的事项，不把 BE-01 标为完成。

报告至少有以下章节，且每项结论有路径/代码行/命令/运行输出证据：

1. **执行摘要**：时间、仓库、分支、HEAD、是否从 BE-00 状态发生变化、当前状态（`COMPLETED` / `BLOCKED` / `PENDING_APPROVAL`）。
2. **Git 起止基线**：原有未提交文件清单、BE-01 实际修改文件、新增文件、暂存状态和差异摘要；不得覆盖已有工作。
3. **诊断过程**：静态安全检查、每次有界命令、退出码、超时、pytest 收集/完成/通过/失败/跳过统计、栈或错误摘要、根因证据及未验证部分。
4. **最小实现方案及实际变更**：为什么需要每个文件、有没有沿用现状、路由装配前后行为对照。
5. **分层及契约边界**：API、Application、Domain、Infrastructure 的规则；当前**哪些尚未建设**；BE-02 需落实的安全/契约。
6. **验证结果表**：逐条记录 `PASSED` / `FAILED` / `NOT_RUN` / `BLOCKED`，不得笼统写“测试全部通过”。
7. **未解决/待确认事项**：特别列出与设计状态、FastAPI 候选状态、单测阻塞相关问题；不擅自关闭 OPEN。
8. **下一任务交接**：BE-02 如何接入 Port/Contract/G1 最小上下文；BE-03/04/05 可以复用什么，不能假定哪些已有。
9. **验收自检**：下列第 9 章所有验收项逐项标注完成、未完成及证据。

保存报告前确认路径不存在；不要覆盖过去报告。**报告不是设计基线索引**，不修改 `docs/00_current_project_baseline_index.md`。

## 9. BE-01 验收标准（可检查清单）

**诊断与控制**

- [ ] 已读取 `AGENTS.md`、当前正式设计和 BE-00 报告。
- [ ] 已记录当前 Git 状态并正确区分用户原有未提交工作。
- [ ] 已完成健康单测静态副作用核查，不读取真实 `.env`。
- [ ] 已用明确超时的受控命令完成单测诊断；若仍 `BLOCKED` 则已停止代码实施并生成诊断报告。
- [ ] 对所有 `FAILED`/`BLOCKED`/需越界变更情形正确触发暂停关口，不存在擅自修复。

**实施验收（仅诊断关口放行时适用）**

- [ ] `cognitive_platform.main:app` 导入路径保持有效。
- [ ] GET `/health` 真实返回 `200` 和 `{"status":"ok"}`，无数据库或外部服务依赖。
- [ ] 有最小、可理解的 API 路由装配，且不重复注册健康路由。
- [ ] 没有七套空模块模板、假业务 Port、Repository、ORM、假测试或全局 Adapter 中心。
- [ ] `docs/development/BE-01_backend_engineering_conventions.md` 与实际工程和正式约束一致。
- [ ] 健康单测在实施后**实际完成并通过**，退出码为 0；否则 BE-01 不得标 `COMPLETED`。
- [ ] 语法检查有实际记录，未生成不必要的缓存/构建产物。
- [ ] 没有改动 `requirements.txt`、`.env*`、正式设计、`frontend/`、`contracts/`、数据/部署脚本、数据库或专业服务。
- [ ] 无 Git commit/push/reset/clean、依赖安装、DB 迁移/初始化或外部组件操作。
- [ ] 已生成有证据的 BE-01 工程报告及 BE-02 交接说明，状态真实。

## 10. 停止与升级条件

遇到以下任一情形，立即停止**受影响的下一步实施**，汇报原因、最小候选方案、修改范围、影响和需要的明确授权：

1. 健康单测再次无界挂起或在有界诊断后仍 `BLOCKED`。
2. 修复需修改 `config.py`、`db.py`、`logging_config.py`、`test_health.py` 的实际测试语义，或需改变已有 FastAPI 外部行为。
3. 新依赖、Python/FastAPI 版本更换、ORM/迁移工具、数据库或 Docker 服务操作。
4. 需要访问 `.env` 真实秘密、运行 MySQL 集成测试或访问任何真实业务数据。
5. 需要变更 `AGENTS.md`、README、正式技术/产品/业务文件、TTL 或 SQL 脚本。
6. 需要新增真实业务 API、G1 身份认证 Schema、A/B/C 业务 Port/表或跨模块正式 Contract。
7. Git 工作区变化无法与本任务预期变更区分，或者目标文件已有用户编辑，无法安全合并。

**不允许的“通过办法”**：跳过或删除现有断言、强行退出即标 PASSED、改 `/health` 响应以适配测试、Mock 掉待验证的核心路径、从历史文档复制“2 项通过”结果、自动提权/启动组件/修改凭据。

## 11. Codex 启动提示词（完整任务书放到仓库后使用）

将本文件保存到项目根目录下的 `docs/development/BE-01_backend_engineering_foundation.md`，在以项目根目录为工作区的 Codex 会话中输入：

```text
请先读取仓库根目录 AGENTS.md、当前有效项目基线索引、
docs/development/BE-00_backend_baseline_inspection.md、
docs/development/reports/BE-00_backend_baseline_report_20261119.md，以及

docs/development/BE-01_backend_engineering_foundation.md。

确认以下只读正式修订登记文件已放入仓库，并读取其第0章与第8章：
docs/03-architecture/03_baseline_revision_guide_v0.3.md。

请严格按 BE-01 V1.0.1 执行。用户已确认：
1）最小必要工程建设，不生成七套空模块模板；
2）必须先诊断健康检查单元测试挂起，再做结构建设；
3）沿用当前 FastAPI 和项目 .venv 的 Python 3.13.8，
   不升级或冻结正式技术选型。

先读取现有代码并记录 Git 原有未提交状态。对健康单测只运行已审查、
隔离真实 .env、禁用写缓存且有明确超时的进程。只有诊断关口通过
才允许按任务文件执行最小 API router/装配修改。

若测试仍 BLOCKED，或需要修改未授权文件、测试断言语义、配置、
依赖、环境或任何数据库/服务，立即停止代码改动，形成诊断报告，
提交证据和最小方案等待用户确认，不能将未运行或超时标为 PASSED。

实施时保留 cognitive_platform.main:app 和 GET /health 的 200 及
{"status":"ok"}；不要创建业务 API、A—G 业务代码、ORM、数据库表，
不要修改 README/AGENTS/requirements/.env/正式设计或前端。
不得 Git add/commit/push/reset/clean，不得安装依赖或运行数据库脚本。

最后交付 BE-01 约定文件与工程报告（或阻塞时的诊断报告），提供
实际修改文件清单、运行命令/退出码、测试证据、未解决问题和
BE-02 交接建议，并按说明书逐项自检验收。
```

## 12. 人工审查与 BE-02 交接

BE-01 完成后，**先由项目负责人审查实际差异、测试证据和约定文件**，通过后再准备 BE-02。不得由 Codex 自行宣称正式设计验收通过，或在完成 BE-01 后自动开始 BE-02。

人工重点检查：

1. 健康单测确实完成，是否记录了真实退出码与测试结果，而不是超时后给出“修好”结论。
2. `main.py` 仍是原有应用入口，`/health` 未改变语义，没有新增业务或权限绕过接口。
3. 修改范围是否仅限任务授权，未损害 BE-00 前已存在的未提交工作。
4. 是否使用最小 router 接入，而非新增整套框架/包和虚假模块实现。
5. 工程约定是否保持 A—G 模块数据权威、公开调用、禁止跨库和 `shared` 不放业务模型等架构纪律。
6. BE-02 仍须设计并落实 G1 双身份、默认拒绝与实际数据范围，BE-01 没有将其默认为已完成。
7. 所有 `OPEN`、`CANDIDATE`、`PROPOSED`、`DEFERRED`、`NOT_RUN` 状态均未被不当升级。

> **文档性质声明**：本说明书由已确认的 BE-01 三项执行选择、BE-00 报告和有效工程架构约束形成；其文件级实现方案只授权最小工程变更，不代表正式业务 API/Schema 或系统级技术选型已冻结。当前提供的是任务说明书，**没有在用户本地 Git 仓库执行或修改代码**。
