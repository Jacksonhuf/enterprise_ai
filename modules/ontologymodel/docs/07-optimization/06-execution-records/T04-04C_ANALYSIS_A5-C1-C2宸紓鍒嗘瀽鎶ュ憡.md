# T04-04C-ANALYSIS A5 / C1 / C2 差异分析执行报告

执行日 2026-12-10，阶段 ANALYSIS。工作树 `C:/enterprise-cognitive-platform`，模块 `modules/ontologymodel`，分支 `codex/t04-abc`，HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`。Git 管理目录 `C:/team-project/.git/worktrees/team-project6`，common directory `C:/team-project/.git`。

## 1. 核查对象和证据

| 实际读取/核查 | 路径及本轮用法 |
| --- | --- |
| 本轮指令与基线 | [附件](../05-codex-tasks/T04-04C-ANALYSIS_A5-C1-C2真实数据访问与证据契约差异分析.md)、根/模块 `AGENTS.md`、根/模块 `docs/00_current_project_baseline_index.md`。依据根 Index 查阅 `docs/01-business-design/` 蓝图、能力目录和决策记录、`docs/02-product-design/02_platform_product_design_v1.1.md`、`docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md`、`docs/05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md`、`docs/06-handoffs/03_technical_architecture_handoff_v0.3.md` 的相关部分，核对 Mapping 权威、C1/C2 访问和 D/G 版本权限。 |
| 模块目标与前序基点 | [A/B 目标索引](../target-design/target-design-index.md) 及所列 A 专题 §2.8/§5、B 专题 §3/§7/§8.1/§10，[04-03 差异及台账](../02-impact-analysis/T04-03_ABC详细设计与代码差异分析.md)、[接口台账](../02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)、[04A](T04-04A_供应链离线验收基准执行报告.md)、[04A-R1](T04-04A-R1_环境恢复与离线验收报告.md)、[04B](T04-04B_B2.2指标定义与结果获取优化执行报告.md) 与 [04B 任务](../05-codex-tasks/T04-04B_B2.2指标定义与结果获取优化实施任务.md)。按模块 Index 核查 BE-06/07/09/10/11、BE-04 图加载、INT-02 等相关依据。 |
| A/B/C 和预生产桥 | 模块后端 `domains/a_assets/a5_model.py`、`a5_service.py`、`a5_validation.py`、`a5_mysql.py`；`domains/c_resources/c1_model.py`、`c1_service.py`、`c1_mysql.py`、`c2_dependencies.py`、`c2_model.py`、`c2_service.py`、`c2_query.py`、`c2_http.py`、`c2_ontop.py`、`c2_obda.py`、`c2_mysql.py`；`domains/b_cognition/b2_model.py`、`b2_service.py`、`b2_validation.py`；`abc_provider.py`、`trusted_host.py`、`preprod_c2.py`、`weknora_preprod_host.py`、`access_control.py`。行号和发现见 [差异分析](../02-impact-analysis/T04-04C_A5-C1-C2真实数据访问与证据契约差异分析.md) §2–6。 |
| D/G 消费 | `ontoexec/app/` 下的 `d1.py`、`d2.py`、`d3.py`、`adapters.py`、`adapters_http.py`、`c2_inproc.py`、`asset_resolver.py`、`fg_api.py`、`fg_events.py`；`backend/platform/internal/platform/api/a4_selector.go`；[历史预生产 #367](../../../../../deployment/preprod/ISSUE-367-ACCEPTANCE.md) 对比旧链路受控表达、双身份和回执。读取入口实现和历史记录。 |
| 事实与运行材料 | [统一供应链场景](../../../scripts/seeds/data/t04_supply_scenarios_v1.json#L115)、[MySQL 建表脚本](../../../scripts/data_setup/mysql/create-database.sql#L287)、`scripts/data_prep/be04/neo4j_load.py`、`verify_neo4j.py`、`scripts/poc/be10/README.md`、`run.py`、`isolated_run.py`，以及环境与 Ontop 属性模板中的键名。仓库数据用于固定预期与列差距，现场实例的库、表和数据待核实。 |

核查从 A5 正式版本、C1 修订和 B1/A6 绑定追至 C2 派生、验证、激活、受控 Ontop 调用、回收结果与前后授权，随后对比 04B 内部计划、D3 元数据和 G2 回执。确认已存在较窄的关系型读链路。真实指标来源装配、全部实际贡献范围、A06 事实共同观察和新 D 消费仍有缺口。A06 的离线固定对照为 140 可用、20 缺口，错误联接为 360。

## 2. 实际命令及验证结果

| 命令或检查 | 实际结果 |
| --- | --- |
| `git branch --show-current`、`git rev-parse`（HEAD、顶层、Git 目录和 common directory）、`git -c core.quotePath=false status --short --untracked-files=all`、`git diff --stat` | 核对分支和工作树，登记开工路径及已有差异。 |
| `rg --files`、`rg -n`、`Get-Content -Encoding UTF8 -LiteralPath`、`Get-FileHash -Algorithm SHA256`、`Test-Path -LiteralPath` | 定位本轮读取的源代码和证据行，取得已有工作区文件的 SHA-256，核对四个交付目标原先均不存在。组合 glob 的初次查询含 PowerShell/Windows 路径解析错误，重新以显式路径定位。 |
| 模块 `.venv` 版本、PowerShell `Test-Path`、文件版本和 `Get-Command java` | Python 3.13.8。根/模块/ontoexec 的 `.env` 路径均未找到，仅验存在性。MySQL Server 文件版本 8.4.11.0。当地有 Ontop 5.5.0 名称的 CLI JAR 和启动器，以及 Java 命令路径。 |
| `Get-Service`、`sc.exe query MySQL84`、`sc.exe query Neo4j`、`sc.exe query com.docker.service`、`Get-NetTCPConnection` 可用性、`netstat -ano -p tcp` | 通用服务枚举和 MySQL 服务查询权限受限。按名查询 Neo4j 和 Docker 服务返回 1060。当前会话无 `Get-NetTCPConnection`，`netstat` 未给出可供引用的监听行。 |
| .NET `TcpClient.ConnectAsync` 探测 127.0.0.1，400 ms 上限 | 3306 可达，7687、8080、18730、28710 在该时限内未连通。TCP 握手后立即关闭，未发应用协议请求，运行实例版本、服务状态和 Ontop 已装载配置未核实。 |
| `git diff --check`、对四个新增文件逐一 `git diff --no-index --check -- /dev/null <路径>`、前后 SHA-256 和完整状态比较 | 结束复核采用跟踪文件及新增文件两类检查。初始文件保留，新增文件为下节所列四份 Markdown。 |

离线测试从模块根执行，使用既有虚拟环境，禁用 Python 字节码、pytest 缓存与自动加载插件。运行命令如下。

```powershell
$env:PYTHONPATH=(Resolve-Path ./backend/src).Path
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTEST_ADDOPTS=''
& ./.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -v --tb=short backend/tests/contract/test_a5_contract.py backend/tests/contract/test_c1_contract.py backend/tests/contract/test_be10_c2_contract.py backend/tests/unit/test_be10_c2_runtime.py backend/tests/contract/test_int02_abc_provider.py backend/tests/contract/test_t04_metric_contract.py backend/tests/unit/test_t04_supply_facts.py
```

| 文件（相对 `backend/tests/`） | 通过 |
| --- | ---: |
| `contract/test_a5_contract.py` | 7 |
| `contract/test_c1_contract.py` | 12 |
| `contract/test_be10_c2_contract.py` | 24 |
| `unit/test_be10_c2_runtime.py` | 31 |
| `contract/test_int02_abc_provider.py` | 27 |
| `contract/test_t04_metric_contract.py` | 49 |
| `unit/test_t04_supply_facts.py` | 52 |
| 合计 | 202 |

退出码 0，耗时 4.57 秒，0 失败、0 跳过。观察到一项 Starlette TestClient 的 httpx 弃用警告。测试证据来自现有离线契约、单元及受控 HTTP 测试替身。没有可用的已确认只读凭据，未进行 SQL、SPARQL、Neo4j 连接或真实业务调用。库表、业务数据、治理授权、运行配置与产出证明为 `NOT_VERIFIED`。真实组件 PoC、真实 D/G 消费、旧路径的当前环境 E2E、新路径 E2E 和 GATE2 均为 `NOT_RUN`。

## 3. 交付与待确认

- [差异分析](../02-impact-analysis/T04-04C_A5-C1-C2真实数据访问与证据契约差异分析.md)
- [贡献范围与事实完整性候选契约](../02-impact-analysis/T04-04C_A5-C1-C2贡献范围与事实完整性候选契约.md)
- [独立审批的最小实施任务包](../05-codex-tasks/T04-04C_A5-C1-C2受控事实访问与证据实施任务_候选.md)
- [本执行报告](T04-04C_ANALYSIS_A5-C1-C2差异分析报告.md)

O-B03 正式定义、O-B04 D 兼容、O-B05 来源与失败策略、O-B06 贡献与共同观察证据均为 OPEN。接口候选和不改 D/E/F/G 的联调方案待用户审批。后续正式设计和接口修订由责任方签认后再更新。本轮 Git 无暂存和提交，源码、既有文档、配置、Schema、数据、依赖、权限与服务未执行修改。

## 4. 工作区快照

### 开工 `git status --short --untracked-files=all`

```text
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_model.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_service.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_validation.py
 M modules/ontologymodel/docs/00_current_project_baseline_index.md
?? docs/07-optimization/06-execution-records/T04-01_当前Worktree与本地运行环境只读盘点报告.md
?? modules/ontologymodel/backend/tests/contract/test_t04_metric_contract.py
?? modules/ontologymodel/backend/tests/unit/test_t04_supply_facts.py
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_ABC详细设计与代码差异分析.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/04-04A-R1_环境恢复与离线验收续执行.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-02_AB目标设计基线归档_v1.1.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-03_ABC详细设计差异分析与开发任务拆分.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04A_供应链离线验收基准实施任务_v1.1.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04B_B2.2指标定义与结果获取优化实施任务.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-ANALYSIS_A5-C1-C2真实数据访问与证据契约差异分析.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04_开发环境与测试数据持续授权规则_v1.0.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-01_当前Worktree与本地运行环境只读盘点报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-02_AB专题目标设计归档与模块基线索引更新报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-02_AB目标设计基线归档报告_v1.1.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-03_ABC详细设计与任务拆分报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04A-R1_环境恢复与离线验收报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04A_供应链离线验收基准执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04B_B2.2指标定义与结果获取优化执行报告.md
?? modules/ontologymodel/docs/07-optimization/target-design/A模块讨论收敛与T04交接文档_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/B模块整体需求收口与认知网络设计_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/target-design-index.md
?? modules/ontologymodel/scripts/seeds/data/t04_supply_scenarios_v1.json
```

### 结束 `git status --short --untracked-files=all`

```text
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_model.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_service.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_validation.py
 M modules/ontologymodel/docs/00_current_project_baseline_index.md
?? docs/07-optimization/06-execution-records/T04-01_当前Worktree与本地运行环境只读盘点报告.md
?? modules/ontologymodel/backend/tests/contract/test_t04_metric_contract.py
?? modules/ontologymodel/backend/tests/unit/test_t04_supply_facts.py
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_ABC详细设计与代码差异分析.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C_A5-C1-C2真实数据访问与证据契约差异分析.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C_A5-C1-C2贡献范围与事实完整性候选契约.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/04-04A-R1_环境恢复与离线验收续执行.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-02_AB目标设计基线归档_v1.1.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-03_ABC详细设计差异分析与开发任务拆分.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04A_供应链离线验收基准实施任务_v1.1.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04B_B2.2指标定义与结果获取优化实施任务.md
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
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C_ANALYSIS_A5-C1-C2差异分析报告.md
?? modules/ontologymodel/docs/07-optimization/target-design/A模块讨论收敛与T04交接文档_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/B模块整体需求收口与认知网络设计_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/target-design-index.md
?? modules/ontologymodel/scripts/seeds/data/t04_supply_scenarios_v1.json
```

### `git diff --stat`（开工与结束相同）

```text
 .../domains/b_cognition/b2_model.py                | 102 ++++++++++++++++++++-
 .../domains/b_cognition/b2_service.py              |  98 +++++++++++++++++++-
 .../domains/b_cognition/b2_validation.py           |  71 +++++++++++++-
 .../docs/00_current_project_baseline_index.md      |   8 +-
 4 files changed, 272 insertions(+), 7 deletions(-)
```

上述 `--stat` 所列为进入本任务时即存在的四处已跟踪文件差异。四件本轮文件处于未跟踪状态，详见结束清单。
