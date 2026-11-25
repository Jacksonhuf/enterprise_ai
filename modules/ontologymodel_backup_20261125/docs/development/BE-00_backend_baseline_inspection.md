# BE-00｜后端仓库基线检查 — Codex 执行说明书

> **项目**：企业认知与认知服务平台  
> **任务编号**：BE-00  
> **文档版本**：V1.0  
> **文档状态**：READY_FOR_EXECUTION（待在目标仓库中执行）  
> **任务类型**：只读仓库审查 + 基线报告生成  
> **建议存放路径**：`docs/development/BE-00_backend_baseline_inspection.md`  
> **报告输出路径**：`docs/development/reports/BE-00_backend_baseline_report_YYYYMMDD.md`  
> **编制日期**：2026-11-19

---

## 1. 任务目的

在开展 BE-01 后端工程结构与分层规范建设之前，对目标仓库进行一次有证据的现状检查，回答：

1. 当前仓库实际有哪些目录、代码、配置、测试和工程文档？
2. 已有后端基础设施实际实现到什么程度？
3. `AGENTS.md` 和正式技术架构中描述的工程基线，与当前代码是否一致？
4. 当前 Python、依赖、MySQL 及专业组件的可观察状态是什么？
5. 哪些能力已经存在、部分存在、尚未发现或无法验证？
6. BE-01 应复用、补齐或谨慎调整哪些内容？

本任务的核心产出是**可追溯的后端工程基线报告**，供 BE-01、BE-02 及后续 A/B/C 后端任务共同引用。

## 2. 任务边界与授权

### 2.1 允许做的事

- 阅读项目文档、源代码、测试、配置模板和依赖清单。
- 检查 Git 分支、提交标识和工作区状态。
- 列出目录和文件，检查代码结构及模块边界。
- 检查 Python 解释器、已安装依赖版本和 `pip check` 结果。
- 阅读测试代码，判断测试是否有外部副作用。
- 在确认安全的前提下运行不修改业务数据的单元测试。
- 生成一份新的 BE-00 基线报告，写入本说明书指定的报告目录。

### 2.2 唯一允许的文件写入

本任务只允许新增以下一份报告文件：

`docs/development/reports/BE-00_backend_baseline_report_YYYYMMDD.md`

其中 `YYYYMMDD` 使用**实际执行日期**替换。

如果报告目录不存在，可以仅为保存报告而创建必要的目录。不得借此创建后端业务代码、重构目录或修改其他文档。

如果目标报告文件已存在：
- 不得覆盖；
- 改用带时间或序号的全新文件名；
- 在报告中说明实际文件名。

### 2.3 明确禁止

未经用户另行授权，不得：

1. 修改、删除、移动或格式化任何现有源代码、测试、配置或项目文档。
2. 修改 `requirements.txt`、安装/升级/卸载依赖或执行网络下载。
3. 修改 `.env`、`.env.example` 或其他环境配置。
4. 读取、打印、复制或记录 `.env` 中的密码、Token、私钥、连接串等秘密。
5. 启动、停止、重建 Docker 容器或 MySQL、Neo4j、Ontop 等服务。
6. 执行数据库创建、初始化、迁移、写入、删除、清空或批量更新。
7. 执行 Git commit、push、reset、clean、checkout、switch、rebase、stash 或其他改变工作区/分支状态的操作。
8. 擅自创建 A—G 业务模块代码、API、ORM、数据库表或迁移文件。
9. 将目标架构、依赖声明、Mock 测试或历史文档描述当作已实现、已集成或已通过验证的证据。
10. 将本任务扩展为 BE-01 工程改造或任何业务功能实现。

**原则：源代码、配置、依赖、数据库和 Git 状态保持不变；唯一允许的写入是新增 BE-00 报告。**

## 3. 必须遵循的项目规则

执行时必须遵循仓库根目录 `AGENTS.md`。至少落实以下约束：

- Python 模块化单体；A—G 是逻辑业务模块，不是七个微服务。
- 前后端独立；本任务只检查后端，`frontend/` 只读。
- 模块拥有自身数据写入权威。
- 跨模块通过公开 Application Service、Port 或 Contract 协作。
- 禁止跨模块直接访问其他模块的 Repository、ORM 和数据库表。
- 禁止循环依赖；不建设全局通用 Adapter 注册中心；不把业务领域模型放入 `shared`。
- 不擅自引入 SQLAlchemy、Alembic 或其他数据库框架。
- 不得把 Semantica、Neo4j、Ontop 等依赖声明视为真实组件集成验证。
- 不得因检查任务而改变正式业务、产品或技术设计。
- `CONFIRMED` 与技术验证状态相互独立；没有真实证据不得标记 `PASSED`。

若仓库中的 `AGENTS.md`、基线索引或目录结构与本说明书引用的路径不同，以仓库当前有效文件为准，并在报告中记录差异；不得擅自修订权威文档。

## 4. 必读资料

先读取 `AGENTS.md`，再按项目当前有效索引定位和读取以下文件。路径应以仓库实际情况为准：

1. `docs/00_current_project_baseline_index.md`
2. `docs/01-business-design/01_platform_blueprint_v1.2.md`
3. `docs/01-business-design/01_capability_catalog_v1.2.md`
4. `docs/01-business-design/01_decision_log_v1.2.md`
5. `docs/02-product-design/02_platform_product_design_v1.1.md`
6. `docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md`
7. `docs/05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md`
8. `docs/06-handoffs/03_technical_architecture_handoff_v0.3.md`
9. 根目录 `README.md`
10. 根目录 `requirements.txt`
11. 根目录 `.env.example`（只检查变量名称及非敏感默认值，不读取真实 `.env`）
12. 任务涉及的 `backend/` 代码和测试。

如某文件不存在、路径不符或当前仓库没有提供，应记录为“未找到/未提供”，不得自行补造内容，也不得用旧版本或模型推测替代。

## 5. 检查范围与执行步骤

### Step 0｜确认仓库位置及 Git 初始状态

确认当前工作目录是项目根目录。记录：

- 仓库根目录；
- 当前分支；
- 当前 HEAD commit（短 SHA 即可）；
- 工作区是否干净；
- 已有未提交修改涉及的文件名；
- 已暂存修改涉及的文件名。

建议 PowerShell 命令：

```powershell
Get-Location
git rev-parse --show-toplevel
git branch --show-current
git rev-parse --short HEAD
git status --short --branch
git diff --stat
git diff --cached --stat
```

要求：

- 不得输出完整 diff 内容，避免无意展示敏感信息或用户未提交内容。
- 不得清理、暂存、恢复或覆盖已有修改。
- 如果存在未提交修改，继续只读检查，但在报告中显著记录；不要把它们归因于本任务。
- 如果当前目录不是 Git 仓库或无法确定项目根目录，停止仓库级检查并报告阻塞原因。

### Step 1｜检查项目目录和文档结构

检查根目录一级结构，以及以下目录是否存在：

- `backend/`
- `frontend/`
- `contracts/`
- `scripts/`
- `docs/`
- `deployment/`

进一步只读检查：

- `backend/src/cognitive_platform/`
- `backend/tests/`
- `docs/development/`（如存在）
- `contracts/`（如存在）

排除 `.git/`、`.venv/`、`__pycache__/`、`.pytest_cache/`、`node_modules/`、`dist/`、`build/` 等生成或依赖目录，避免输出无关的大量文件。

记录：
- 目录是否存在；
- 关键文件是否存在；
- 实际结构与 README、AGENTS、技术架构目标结构的差异；
- 空目录、预留目录和真实代码目录必须区分。

不得因目标结构尚未建立而自动创建或迁移目录。

### Step 2｜检查当前后端最小工程基线

逐项检查以下文件是否存在，并阅读其实际内容：

| 预期文件 | 需核实内容 |
|---|---|
| `backend/src/cognitive_platform/main.py` | FastAPI 应用入口、路由注册、`/health` |
| `backend/src/cognitive_platform/config.py` | 环境变量读取、配置对象、默认值及秘密处理 |
| `backend/src/cognitive_platform/db.py` | MySQL 连接实现、连接关闭、异常处理 |
| `backend/src/cognitive_platform/logging_config.py` | 统一日志配置、敏感信息保护 |
| `backend/tests/unit/test_health.py` | 健康检查单元测试 |
| `backend/tests/integration/test_mysql_connection.py` | MySQL 集成测试及其真实副作用 |

还应检查是否已经存在：
- A—G 模块目录或模块占位；
- API、Application、Domain、Infrastructure 分层；
- 数据访问层和 Repository；
- 共享 Contract / Port；
- 数据库 Schema、迁移或初始化脚本；
- 模块依赖约束测试；
- 统一错误结构、身份上下文或审计基础。

只报告实际观察到的实现。不得因为文件存在就认定功能完整。

### Step 3｜检查配置、依赖和环境（不泄露秘密）

检查：

- `requirements.txt` 中声明的依赖及版本；
- 当前 Python 解释器路径和版本；
- 当前环境已安装的相关包版本；
- `python -m pip check`；
- `.env.example` 是否存在、是否只含变量名和非敏感示例值；
- `.env` 是否存在、是否被 Git 跟踪/忽略（只检查文件存在性和 Git 元数据，不读取内容）。

建议命令：

```powershell
python --version
python -c "import sys; print(sys.executable)"
python -m pip --version
python -m pip check
python -m pip show fastapi uvicorn pydantic mysql-connector-python neo4j rdflib semantica pytest python-dotenv
git ls-files .env .env.example
git check-ignore -v .env
```

注意：

- `git check-ignore` 没有匹配结果时，记录结果，不要自行修改 `.gitignore`。
- `pip show` 只记录包名和版本；不要输出不必要的环境信息。
- 不执行 `pip install`、`pip download` 或依赖升级。
- 不读取 `.env` 内容，不打印环境变量值。
- 如果 Python 命令不可用，记录阻塞，不要自行安装 Python。

### Step 4｜检查测试与验证证据

先阅读所有现有测试，特别确认测试是否会：

- 写入或删除数据库数据；
- 启动/停止服务；
- 修改文件或环境；
- 调用外部网络；
- 依赖真实凭据。

建议检查：
- `backend/tests/unit/`
- `backend/tests/integration/`
- 根目录或后端目录的 `pytest.ini`、`pyproject.toml`、`conftest.py`（如存在）。

**单元测试执行规则：**

仅当确认相关单元测试不连接外部系统、不修改持久数据且不会造成其他副作用时，才可执行：

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
python -m pytest .\backend\tests\unit -v -p no:cacheprovider
```

执行前记录命令；执行后记录退出码、通过/失败/跳过数量和关键错误摘要。不要把未运行写成通过。

**MySQL 集成测试规则：**

默认只阅读测试代码，不自动运行。

只有同时满足以下条件，才可以考虑运行：
1. 已确认测试只进行安全的只读连接检查，不执行任何写操作；
2. 测试目标数据库和 `.env` 配置由用户此前明确准备；
3. 不需要打印或复制任何凭据；
4. 执行不会初始化、迁移、清空或修改数据库。

任一条件无法确认，就跳过，并将原因记为 `NOT_RUN`。不得为了通过测试而创建数据库、修改 `.env` 或启动 MySQL。

**其他检查：**

- 可检查已有测试配置和脚本。
- 不默认运行全量测试。
- 不运行会生成或覆盖大量构建产物的命令。
- 不执行数据库迁移、初始化 SQL 或组件 PoC。

### Step 5｜检查专业组件状态（只检查，不启动）

检查依赖声明和当前环境可观察状态：

- MySQL：只记录项目配置方式及是否有可观察的连接测试证据；不得读取密码或写入数据库。
- Neo4j：检查依赖声明、适配代码和测试是否存在；不启动服务。
- Ontop：检查配置、调用接口或部署文件是否存在；不启动服务。
- RDFLib / Semantica / PySHACL：检查依赖声明、导入使用和验证代码；不因包已安装就认定集成完成。
- Docker / Docker Compose：可检查配置文件是否存在及 CLI 版本；不启动、停止或重建容器。
- 文档 RAG / WeKnora：尊重当前 `DEFERRED` 状态，不得作为本任务缺失项要求补建。

对每项分别记录：
- 设计目标；
- 依赖声明；
- 代码接入；
- 测试证据；
- 真实组件验证证据；
- 当前状态和缺口。

推荐状态枚举：
- `OBSERVED`：有直接代码/配置/运行证据；
- `PARTIAL`：存在部分实现，但不足以证明完整能力；
- `NOT_FOUND`：在检查范围内未发现；
- `NOT_VERIFIED`：有声明或线索，但缺乏验证证据；
- `NOT_RUN`：本次没有执行；
- `BLOCKED`：因环境、权限或缺少输入无法检查。

不要只用“已完成/未完成”二元状态。

### Step 6｜对照目标架构形成差异分析

至少从以下方面比较实际状态与正式设计：

1. Python 模块化单体及 A—G 逻辑边界；
2. API / Application / Domain / Infrastructure 分层（允许简单模块合并，不强制空目录）；
3. 模块数据写入权威与跨模块访问规则；
4. MySQL 平台元数据与模拟业务事实的逻辑隔离；
5. B1 原始 TTL 模型包权威；
6. C1 平台持有型与外部引用型资源边界；
7. A5 Mapping 权威、C2 派生运行配置边界；
8. Neo4j 选择性持久化和离线图加载边界；
9. G1 双身份、默认拒绝和实际数据范围约束；
10. 凭据引用、环境注入和秘密不落日志；
11. 前后端及 `contracts/` 协作边界；
12. 测试、PoC 和验证状态的真实性。

只把本次任务范围内观察到的差异写入报告。不要将未建设的后续模块或明确后置事项描述为当前缺陷。

## 6. 报告必须包含的内容

报告文件必须至少包含以下章节：

### 6.1 执行摘要
- 检查日期和仓库路径；
- 当前分支、HEAD commit；
- 工作区初始状态；
- 总体工程成熟度的定性判断；
- 影响 BE-01 启动的关键问题。

### 6.2 仓库结构清单
- 关键目录和文件存在情况；
- 实际后端目录树（控制在必要范围）；
- 缺失、预留、空目录的区分。

### 6.3 现有后端能力核查表
至少覆盖本说明书 Step 2 所列文件和能力，列出：
- 检查对象；
- 观察到的实现；
- 证据路径；
- 状态（OBSERVED/PARTIAL/NOT_FOUND/NOT_VERIFIED/NOT_RUN/BLOCKED）；
- 备注。

### 6.4 环境和依赖核查
- Python 版本及解释器路径；
- requirements 声明；
- 相关包实际安装版本；
- `pip check` 实际结果；
- `.env`/`.env.example` 安全检查结论（不包含任何秘密值）。

### 6.5 测试与验证记录
- 检查/执行的命令；
- 是否执行；
- 退出码；
- 通过、失败、跳过数量；
- 未执行原因；
- 测试是否依赖真实 MySQL 或专业组件。

### 6.6 专业组件集成状态
分别列出 MySQL、Neo4j、Ontop、RDFLib、Semantica、PySHACL、Docker 等的声明、代码、测试及真实验证证据。

### 6.7 与正式架构的差异
逐项说明：
- 已符合；
- 部分符合；
- 尚未实现但属于后续模块任务；
- 存在冲突或需要澄清；
- 当前证据不足。

### 6.8 风险和待确认事项
每项写明事实、影响、建议及是否阻塞 BE-01。不得擅自关闭 OPEN 或改变正式设计。

### 6.9 BE-01 输入建议
给出具体建议：
- 应复用的已有文件和代码；
- 必须补齐的工程基础；
- 不应重构的部分；
- 需要先澄清的架构问题；
- 建议的最小实施顺序。

### 6.10 后续任务衔接
说明本报告对 BE-01、BE-02、BE-03、BE-04、BE-05 的输入价值和限制。

### 6.11 本任务文件变更记录
必须明确说明：
- 本任务新增的报告文件路径；
- 除报告外是否有任何文件被修改（预期为“无”）；
- Git 初始状态与结束状态是否一致；
- 若出现意外生成文件或状态变化，必须如实说明，不得擅自清理。

## 7. 状态和结论表达规则

1. 文档中的 `CONFIRMED` 表示设计方向已确认，不代表代码已实现。
2. 包已安装不代表真实组件集成已完成。
3. 测试文件存在不代表测试已执行。
4. Mock 测试通过不代表真实组件 PoC 通过。
5. `NOT_RUN`、`NOT_STARTED` 不得写成 `PASSED`。
6. 因环境或权限限制未执行的检查，应明确列为 `NOT_RUN` 或 `BLOCKED`。
7. 不得把本次检查范围之外的功能缺失列为 BE-00 缺陷。
8. 不得自行批准全局 MVP 排期或改变 A/B/C 开发顺序。
9. 对设计冲突只记录事实、影响和建议，等待用户确认。

## 8. 验收标准

BE-00 只有同时满足以下条件才可提交验收：

- [ ] 已读取 `AGENTS.md` 和当前有效项目基线索引。
- [ ] 已核查仓库根目录、Git 初始状态和后端关键目录。
- [ ] 已核查当前最小后端基础代码及测试。
- [ ] 已检查 Python、依赖声明和实际安装状态。
- [ ] 未读取或泄露 `.env` 秘密值。
- [ ] 已检查测试副作用，未擅自执行数据库或组件操作。
- [ ] 已对照正式技术架构形成差异分析。
- [ ] 已形成 BE-01 的证据化输入建议。
- [ ] 已生成指定位置的基线报告。
- [ ] 除新增报告及其必要父目录外，没有修改其他项目文件。
- [ ] 报告中的每项结论均能追溯到文件、命令或明确的未验证原因。

如有任一项因权限或环境无法完成，不得伪装通过；应在报告中标记 `BLOCKED` / `NOT_RUN` 并说明原因。

## 9. 与后续任务的关系

BE-00 本身**不实现功能**，也不替代正式架构文件。它提供的是一次有时间戳、有代码证据、有环境证据的工程现状快照。

后续使用方式：

| 后续任务 | 如何使用 BE-00 报告 |
|---|---|
| BE-01 工程结构与分层 | 以报告为输入，决定复用、补齐或调整哪些工程基础；避免重复建设 |
| BE-02 模块契约与安全上下文 | 了解已有公共接口、错误结构、配置和安全基础，识别真实缺口 |
| BE-03 B1 | 确认 RDFLib、Semantica、PySHACL 的实际依赖和代码接入状态；未验证项另行 PoC |
| BE-04 C1 | 确认 MySQL 连接、配置、凭据处理和资源登记基础；不把数据库连接等同于 C1 |
| BE-05 A1/A2/A3 | 确认现有模块结构、持久化约定和测试方式；不得把未实现的 A 模块假定为已存在 |

**报告是工程现状证据，不是新的业务/技术权威。** 如果报告发现与正式设计冲突，应回到正式基线及用户确认流程处理，不能让一次仓库检查反向修改业务设计。

## 10. Codex 执行启动提示词

将本说明书保存到仓库建议路径后，在 Codex 项目会话中发送以下提示词：

```text
请先完整阅读根目录 AGENTS.md、当前有效项目基线索引，以及
docs/development/BE-00_backend_baseline_inspection.md。

严格按 BE-00 说明书执行后端仓库基线检查。
本任务是只读审查：只允许新增说明书指定的 BE-00 基线报告；
不得修改现有代码、测试、配置、依赖、数据库或 Git 状态；
不得读取或输出 .env 秘密，不得启动/停止服务，不得执行迁移、
初始化、写库、清理或 Git commit/push 等操作。

先检查 Git 初始状态并保留用户已有修改。测试必须先检查副作用；
无法确认安全的测试一律跳过并记录 NOT_RUN。所有结论必须有证据，
严格区分 OBSERVED、PARTIAL、NOT_FOUND、NOT_VERIFIED、NOT_RUN、
BLOCKED，不得把未验证写成 PASSED。

完成后按说明书生成报告，汇报报告路径、检查结果、测试命令及结果、
未解决问题和 BE-01 建议。若遇到需要扩大权限或可能产生副作用的操作，
立即停止该操作并报告，不要自行处理。
```

如果 Codex 无法自动读取该文件，可直接把本说明书内容粘贴到 Codex 对话中执行；但优先使用仓库文件路径，便于后续任务复用。

---

## 11. 任务完成后的人工审核

Codex 生成报告后，项目负责人应重点审核：

1. 是否真实读取了当前仓库，而不是照抄 `AGENTS.md` 的历史状态。
2. 是否保留了 Git 原有未提交修改。
3. 是否有证据支持“已实现”“已通过”等结论。
4. 是否把未运行的 MySQL 集成测试或专业组件 PoC 如实标记为未验证。
5. 是否把正式架构 OPEN、PROPOSED、DEFERRED 事项保持原状态。
6. BE-01 建议是否只针对真实工程缺口，没有借机扩大重构范围。

审核通过后，BE-00 报告成为后续开发任务的工程基线输入；不通过则要求 Codex仅修订报告，不得借修订报告擅自修改业务代码。
