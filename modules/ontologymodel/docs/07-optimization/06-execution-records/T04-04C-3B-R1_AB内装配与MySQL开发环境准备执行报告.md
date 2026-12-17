# T04-04C-3B-R1 A/B/C 内部 FactPorts 装配与 MySQL 开发环境准备执行报告

2026-12-10，A/B/C 内部实施和离线验收已完成。本地 MySQL 开发环境准备部分阻塞。工作树 `C:/enterprise-cognitive-platform`，分支 `codex/t04-abc`，HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`，Git common directory `C:/team-project/.git`，工作树管理目录 `C:/team-project/.git/worktrees/team-project6`。

| 验证层级 | 本轮结论 |
| --- | --- |
| `INTERNAL_IMPLEMENTED` | 已完成内部适配、显式装配选项和契约测试。现有受信宿主仍默认关闭。 |
| `REAL_COMPONENT_VERIFIED` | `NOT_RUN`。本机 MySQL 握手可读，实例归属、授权登录和目标库未确认，真实 Ontop 及 FactPorts 的所有者依赖未满足。 |
| `CROSS_MODULE_CONSUMER_VERIFIED` | `NOT_RUN`。D/E/F/G、真实回执和端到端未验证，本轮保留内部协作记录。 |

## 内部装配与真实来源

| 改动 | 作用 |
| --- | --- |
| [c2_fact_ports.py](../../../backend/src/cognitive_platform/domains/c_resources/c2_fact_ports.py#L17) | 实现 C2 `FactPorts` 内部桥接。解析拥有方的 `ReviewedFactPlan`，调用既有 `B2Service.plan_metric_acquisition`，比对精确计划、切片、审核有效期和集合资源/键/语义，再向 C2 交付拥有方的 `FactApproval`。读取和记录分别委托受控读取与原子持久回执接口。 |
| [abc_provider.py](../../../backend/src/cognitive_platform/abc_provider.py#L293) | 新增内部可选 `fact_providers` 和 B2 获取来源读口。四项依赖齐备且宿主显式传入才提供 `c2_facts` callable。现有 `weknora_preprod_host.py::build_bindings` 没有传入新依赖，启动与生产默认保持关闭，旧 `c2_query` 和状态读取保持兼容。 |
| [test_t04_c2_fact_ports.py](../../../backend/tests/contract/test_t04_c2_fact_ports.py) | 35 项契约，覆盖实际 ABC 工厂和 B2/C2 服务、离线拥有方端口、A06 和异构键样例、缺依赖拒绝、来源/授权/配置漂移与回执失败。实际调用中不开放数据连接。 |
| [内部接缝与阻塞台账](../02-impact-analysis/T04-04C-3B-R1_FactPorts接缝与本地MySQL阻塞台账.md) | 记录 B2 来源、A5/C1 版本、独立观察清单、实际专业读取、G 授权和持久整包回执的最小所需接口。 |

`resolve` 的已接专业入口是 B2 精确审核规划。真实 B2 获取来源审批及计划所有者映射未装配，标记 `BLOCKED_OWNER_INTERFACE`，真实同源批次/覆盖证明标记 `BLOCKED_SOURCE_EVIDENCE`。现有 `PublicDependencies` 与 C2 服务继续复核 A5 正式发布代/摘要、B1/A6、C1 资源、ACTIVE 配置、Ontop 绑定和 G 双身份；适配器不另开连接。当前可无损对接 B2 的完整日期窗口和文本或日期维度，未签认的转换留在专业服务边界。

`read` 的注入端口仅允许按已获准部署和预算读取，没有真实分集合、固定批次及有界证明的新 Ontop 提供者，标记 `BLOCKED_OWNER_INTERFACE` 和 `BLOCKED_ENV`。`record` 委托持久记录权威，旧运行事件审计尚无新整包原子回执，标记 `BLOCKED_G_EVIDENCE`。C2 已有调用前、读后、记录后复核继续生效。任何一项缺失不启用、不回退到旧 COUNT/LIST，也不披露部分事实。O-B03/O-B04/O-B05/O-B06 保持 OPEN。涉及 G 或 D/F 的确认点留在内部台账。

## 本地 MySQL

| 核查 | 实际结果 |
| --- | --- |
| 实例与用途 | 本机 `127.0.0.1:3306` 和 `[::1]:3306` TCP 均可达。IPv4 无认证握手为协议 10，服务报 8.4.11。Windows `sc.exe query MySQL84` 返回 5。未取得项目专用或隔离用途及实例标识证据，`BLOCKED_DB_OWNERSHIP`。 |
| 管理员与只读账户 | 检查当前工作树、模块、ontoexec、backend、部署配置的已知路径及相关会话变量名。未找到可确认本项目用途的现用登录。已有本机 MySQL 加密登录配置文件，原生遮蔽元数据查看退出 3221225477（`0xC0000005`）。Credential Manager 枚举的脱敏匹配未见项目标记。现有管理员身份、事实账号、有效 grants 与角色均未核验，`BLOCKED_DB_ADMIN`、`BLOCKED_PERMISSION`。 |
| 数据库与创建条件 | 仓库样板声明 `Ontology_Demo_Database`，尚无法核实实际库存在与否、是否承载项目数据及能否复用。样板含 1 条 `CREATE DATABASE IF NOT EXISTS`、25 条 `CREATE TABLE`（均无 `IF NOT EXISTS`）、21 条 `INSERT INTO`。限定扫描未匹配 DROP/TRUNCATE/DELETE/REPLACE/GRANT/CREATE USER/USE。脚本不能安全重复执行，且创建前置未满足。17 个版本化 SQL 迁移仅盘点，未执行 SQL、建库、建账号、授权、导入或权限拒绝写探针。 [事实样板](../../../scripts/data_setup/mysql/create-database.sql) |
| 本地配置 | `git check-ignore` 确认本项目模块 `.env` 和 `.venv` 在忽略范围。现有装配使用 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_PASSWORD`。本机已见加密登录存储的存在性，未获得可复用的项目连接引用。本轮未创建新配置、未存储秘密，未改模板。 [配置装配](../../../backend/src/cognitive_platform/config.py#L1) |
| 事实与运行权限分离 | 已核对设计，事实读取原则上只获目标 schema 或视图 SELECT；C2 运行槽 UPSERT/锁、审计与回执需独立运行身份和获准存储。当前缺账号/授权及运行入口，实际分离 `NOT_RUN`。 [运行槽代码](../../../backend/src/cognitive_platform/domains/c_resources/c2_mysql.py#L13) |
| Ontop 及其他阶段组件 | 5.5.0 安装工件可见。本次 IPv4/IPv6 的 18710、18730、28710 与 A/B/C 18082 探测超时，没有已装载部署、实际只读权限或来源侧证据。真实 G、Ontop、D/F、E2E 和 GATE2 均 `NOT_RUN`。 |

后续最小条件是确认本地隔离/项目用途和实例标识，提供已存在的安全登录引用供授权读回，先核实实际库和有效账号权限再决定复用或创建。需要创建时先核对指定库为空且无覆盖风险，业务账号只限批准视图或库 SELECT，读回有效 grants 及角色并核对独立运行身份。创建时间、本地用户名和授权摘要等留待确有操作时记录。

## 执行命令与结果

- 开工、收尾用 `git rev-parse HEAD --show-toplevel --git-dir --git-common-dir`、`git -c core.quotePath=false status --short --branch --untracked-files=all`、`git diff --stat`、`git diff --check`、`git diff --cached --name-status`，对原有条目计算 SHA-256，以 no-index 复核新增文件空白。
- 用 `Get-Content`、`rg`、`Test-Path`、`Get-ChildItem`、`git check-ignore` 查阅指令、现有代码、模板命名、初始化及迁移。用模块现有 Python `-B -` 和 `socket.create_connection` 探测回环，读取 IPv4 MySQL greeting 的协议和 NUL 结束版本字段。第一次只识别协议，复核读取到 8.4.11。此步骤没有发送认证数据或 SQL。用 `sc.exe query MySQL84` 核查服务，`mysql_config_editor.exe print --all` 只作遮蔽元数据检查，`cmdkey.exe /list` 仅汇总项目标记匹配数，未记录原始内容。
- Python 使用现有模块 `.venv`，未调整依赖。三轮测试均禁写字节码、禁 pytest cache 和自动加载插件；定向与最终轮额外关闭 dotenv 自动加载。执行路径从模块根起，JUnit 文件纳入 `.venv` 忽略范围。

```powershell
$env:PYTHONPATH=(Resolve-Path ./backend/src).Path
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTEST_ADDOPTS=''
$baseline=@(
  'backend/tests/contract/test_a5_contract.py'
  'backend/tests/contract/test_c1_contract.py'
  'backend/tests/contract/test_be10_c2_contract.py'
  'backend/tests/unit/test_be10_c2_runtime.py'
  'backend/tests/contract/test_int02_abc_provider.py'
  'backend/tests/contract/test_t04_metric_contract.py'
  'backend/tests/unit/test_t04_supply_facts.py'
  'backend/tests/contract/test_be11_contract.py'
  'backend/tests/contract/test_a4_consumer_bundle.py'
  'backend/tests/contract/test_t04_c2_result_evidence.py'
  'backend/tests/unit/test_t04_c2_fact_evidence.py'
  'backend/tests/contract/test_t04_c2_verified_facts.py'
)
& ./.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q --junitxml=.venv/t04-04c3br1-baseline.xml @baseline
$env:PYTHON_DOTENV_DISABLED='1'
& ./.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q --junitxml=.venv/t04-04c3br1-focused.xml backend/tests/contract/test_t04_c2_fact_ports.py
& ./.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q --junitxml=.venv/t04-04c3br1-final.xml @baseline backend/tests/contract/test_t04_c2_fact_ports.py
```

| 运行 | 收集 / 通过 | 失败 / 跳过 / 错误 | 退出 |
| --- | ---: | --- | ---: |
| 开工指定基线 | 352 / 352 | 0 / 0 / 0 | 0 |
| 新装配契约 | 35 / 35 | 0 / 0 / 0 | 0 |
| 最终指定回归 | 387 / 387 | 0 / 0 / 0 | 0 |

基线和最终轮各有一项既有 Starlette/httpx TestClient 弃用提示。最终运行包含 C-1 53 项、C-2 70 项、A5/C1/C2、B2.2、BE-11、INT-02、A4 与共享供应链用例。新增契约通过实际 ABC、B2、C2 和 G1 判定代码，提供者使用替身，未将回执替身记为真实持久证据。

## Git 核验

原有工作区条目均按开工 SHA-256 保留，`git diff --check` 和新文件 no-index 空白检查通过。仅在授权范围内修改 A/B/C 装配、增加适配与测试，以及追加台账和报告。既有 D/E/F/G、正式配置、共享权限和业务事实保持原状态。未暂存、提交或推送。

### 开工完整 `git status --short --untracked-files=all`

```text
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_model.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_service.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_validation.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_model.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_service.py
 M modules/ontologymodel/docs/00_current_project_baseline_index.md
?? docs/07-optimization/06-execution-records/T04-01_当前Worktree与本地运行环境只读盘点报告.md
?? modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_fact_evidence.py
?? modules/ontologymodel/backend/tests/contract/test_t04_c2_result_evidence.py
?? modules/ontologymodel/backend/tests/contract/test_t04_c2_verified_facts.py
?? modules/ontologymodel/backend/tests/contract/test_t04_metric_contract.py
?? modules/ontologymodel/backend/tests/unit/test_t04_c2_fact_evidence.py
?? modules/ontologymodel/backend/tests/unit/test_t04_supply_facts.py
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_ABC详细设计与代码差异分析.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3_真实环境与跨模块链路验证差异报告.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3_真实组件验证结果与阻塞台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C_A5-C1-C2真实数据访问与证据契约差异分析.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C_A5-C1-C2贡献范围与事实完整性候选契约.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/04-04A-R1_环境恢复与离线验收续执行.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-02_AB目标设计基线归档_v1.1.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-03_ABC详细设计差异分析与开发任务拆分.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04A_供应链离线验收基准实施任务_v1.1.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04B_B2.2指标定义与结果获取优化实施任务.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-1_C2通用结果直读与贡献证据核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-2_C2多事实集合完整性与共同观察核验实施任务.md
?? "modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3B-R1-ABC 内部 FactPorts 装配与本地 MySQL 开发环境就绪.md"
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3B_真实FactPorts装配与端到端验证任务_候选.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3_真实组件与旧DF链路验证任务.md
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
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-1_C2通用结果直读与贡献证据核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-2_C2多事实集合完整性与共同观察核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-3_真实组件与旧DF链路验证执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C_ANALYSIS_A5-C1-C2差异分析报告.md
?? modules/ontologymodel/docs/07-optimization/target-design/A模块讨论收敛与T04交接文档_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/B模块整体需求收口与认知网络设计_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/target-design-index.md
?? modules/ontologymodel/scripts/seeds/data/t04_supply_scenarios_v1.json
```

### 结束完整 `git status --short --untracked-files=all`

```text
 M modules/ontologymodel/backend/src/cognitive_platform/abc_provider.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_model.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_service.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/b_cognition/b2_validation.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_model.py
 M modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_service.py
 M modules/ontologymodel/docs/00_current_project_baseline_index.md
?? docs/07-optimization/06-execution-records/T04-01_当前Worktree与本地运行环境只读盘点报告.md
?? modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_fact_evidence.py
?? modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_fact_ports.py
?? modules/ontologymodel/backend/tests/contract/test_t04_c2_fact_ports.py
?? modules/ontologymodel/backend/tests/contract/test_t04_c2_result_evidence.py
?? modules/ontologymodel/backend/tests/contract/test_t04_c2_verified_facts.py
?? modules/ontologymodel/backend/tests/contract/test_t04_metric_contract.py
?? modules/ontologymodel/backend/tests/unit/test_t04_c2_fact_evidence.py
?? modules/ontologymodel/backend/tests/unit/test_t04_supply_facts.py
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_ABC详细设计与代码差异分析.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3B-R1_FactPorts接缝与本地MySQL阻塞台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3_真实环境与跨模块链路验证差异报告.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C-3_真实组件验证结果与阻塞台账.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C_A5-C1-C2真实数据访问与证据契约差异分析.md
?? modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-04C_A5-C1-C2贡献范围与事实完整性候选契约.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/04-04A-R1_环境恢复与离线验收续执行.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-02_AB目标设计基线归档_v1.1.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-03_ABC详细设计差异分析与开发任务拆分.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04A_供应链离线验收基准实施任务_v1.1.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04B_B2.2指标定义与结果获取优化实施任务.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-1_C2通用结果直读与贡献证据核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-2_C2多事实集合完整性与共同观察核验实施任务.md
?? "modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3B-R1-ABC 内部 FactPorts 装配与本地 MySQL 开发环境就绪.md"
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3B_真实FactPorts装配与端到端验证任务_候选.md
?? modules/ontologymodel/docs/07-optimization/05-codex-tasks/T04-04C-3_真实组件与旧DF链路验证任务.md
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
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-1_C2通用结果直读与贡献证据核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-2_C2多事实集合完整性与共同观察核验执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-3B-R1_AB内装配与MySQL开发环境准备执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C-3_真实组件与旧DF链路验证执行报告.md
?? modules/ontologymodel/docs/07-optimization/06-execution-records/T04-04C_ANALYSIS_A5-C1-C2差异分析报告.md
?? modules/ontologymodel/docs/07-optimization/target-design/A模块讨论收敛与T04交接文档_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/B模块整体需求收口与认知网络设计_v1.0.md
?? modules/ontologymodel/docs/07-optimization/target-design/target-design-index.md
?? modules/ontologymodel/scripts/seeds/data/t04_supply_scenarios_v1.json
```

### 结束 `git diff --stat`

```text
 .../backend/src/cognitive_platform/abc_provider.py |  25 +-
 .../domains/b_cognition/b2_model.py                | 102 +++++++-
 .../domains/b_cognition/b2_service.py              |  98 +++++++-
 .../domains/b_cognition/b2_validation.py           |  71 +++++-
 .../domains/c_resources/c2_model.py                | 140 ++++++++++-
 .../domains/c_resources/c2_service.py              | 275 ++++++++++++++++++++-
 .../docs/00_current_project_baseline_index.md      |   8 +-
 7 files changed, 703 insertions(+), 16 deletions(-)
```

跟踪统计同时包含此前已经存在的 B2、C2 和模块 Index 改动。本轮的新适配、测试、台账和执行报告列于结束状态。
