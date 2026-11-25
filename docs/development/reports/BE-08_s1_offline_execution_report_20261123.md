# BE-08｜S1 离线执行报告

2026-11-23（北京时间）。项目负责人在 S0 报告后批准执行级 G1，范围为经确认的 BE-08 自有六文件白名单与离线验证。依据为正式业务 V1.2、产品 V1.1、技术 V0.3、DEC-037 及 BE08-D01—D06。S1 代码和离线验证已执行，待项目负责人阶段验收。

## 交付与权威边界

| 文件 | 差异与验收覆盖 |
|---|---|
| [`be08_integration.py`](../../../backend/src/cognitive_platform/be08_integration.py) | 新增内部固定查询协调。经 A1/A6 读取稳定资产和当前事件，经 A5 派生入口复核 B1、C1 与结构，经 A6 正式消费入口复核 B1 专业审核和兼容性。AC-01—08。 |
| [`test_be08_integration.py`](../../../backend/tests/unit/test_be08_integration.py) | 新增 42 项单元用例，覆盖快照、证明错配、前后漂移、停用、权限变化、配置故障、返回验证与证据写入失败。AC-03—08。 |
| [`test_be08_integration_contract.py`](../../../backend/tests/contract/test_be08_integration_contract.py) | 新增 18 项契约用例，复用实际 A1、A6、B1、A5、C1 与 BE-02 应用接口，使用合成仓储、明确的策略/审核/C2 替身和 DDL 静态检查。AC-01—08。 |
| [`BE-08_abc_integration_version_consumption_contract.md`](../../../contracts/BE-08_abc_integration_version_consumption_contract.md) | 新增调用侧合同、外部提供方要求、最小证据与 A4/D/E/F 引用语义。AC-01—08、12。 |
| [`001_create_be08_runtime_evidence.sql`](../../../scripts/migrations/be08/001_create_be08_runtime_evidence.sql) | 新增手工 DDL 草案。单张 BE-08 自有 InnoDB 表，唯一 `call_id`，独立记录版本、引用、状态和成功结果摘要。草案未执行。AC-08；AC-09 待专项。 |
| `BE-08_s1_offline_execution_report_20261123.md` | 新增实际执行结果、状态与后续交接。AC-12。 |

用规范化依赖指纹映射 A6 的单个 `ConsumerDependency` 令牌。`ExactCompatibility` 可同时装配到 BE-08 和现有 A6 Port，通过可信组合查找绑定完整快照和 `AssetVersion` 的证明。受控查询只执行一次。执行前和返回前重验当前版本、审核、兼容与授权；必须收到证据追加确认才返回成功。证据只投影已核对的引用、固定错误与结果摘要。确认失败时底层写入可能已提交，调用方收到 `EVIDENCE_UNAVAILABLE` 和查询用的调用 ID。各权威独立读取，仍存在跨域观察窗口。

复用并保留 A1/A6/B1/A5/C1、BE-02/shared、应用装配、既有契约与手工 DDL、TTL 和 BE-05 PoC。C1 资源可用状态、运行时授权与实际范围、C2 操作设计为 BE-08 调用方窄 Port。合成提供方仅放在测试文件，真实提供方及证据持久化装配待各自专项。正式设计文档无需改动。

## 实际验证

在仓库根用现有项目 `.venv` 的 Python 3.13.8 执行。每次生成独立临时目录，禁用 dotenv、pytest 外部插件及真实 MySQL 开关。原 `test_mysql_connection.py` 直接连接 MySQL，排除在本次回归外。测试未连接 MySQL、Ontop、Neo4j 或外部 G1。

```powershell
$env:PYTHONPATH = 'backend/src'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$env:PYTEST_ADDOPTS = ''
$env:PYTEST_PLUGINS = ''
$env:BE08_MYSQL_L2 = '0'
$env:BE07_MYSQL_L2 = '0'
$env:BE06_MYSQL_L2 = '0'
$env:A5_MYSQL_L2 = '0'
$env:B1_MYSQL_L2 = '0'
$env:C1_MYSQL_L2 = '0'
$be08Temp = Join-Path (Resolve-Path .venv) ('be08-offline-' + [guid]::NewGuid().ToString('N'))
```

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $be08Temp backend/tests/unit/test_be08_integration.py backend/tests/contract/test_be08_integration_contract.py
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $be08Temp backend/tests/unit/test_access_control.py backend/tests/unit/test_security_context.py backend/tests/contract/test_security_contract.py
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $be08Temp backend/tests/unit backend/tests/contract backend/tests/integration/test_be06_a123_mysql.py backend/tests/integration/test_a5_mysql.py backend/tests/integration/test_b1_mysql.py backend/tests/integration/test_c1_mysql.py scripts/data_prep/be04/tests
```

| 执行 | 退出 | 结果 |
|---|---:|---|
| BE-08 首轮 | 1 | 40 通过、16 项契约测试初始化错误。B1 合成仓储的 `version` 函数漏接 `lock`，仅修正测试夹具。 |
| BE-08 修正后复测 | 0 | 56 通过、0 失败、0 跳过。 |
| BE-08 最终专项 | 0 | **60 通过、0 失败、0 跳过**，0.56 秒。 |
| BE-02 最小安全复测 | 0 | **69 通过、0 失败、0 跳过**，0.17 秒。 |
| BE-01—08 受影响离线回归 | 0 | **321 通过、0 失败、5 跳过**，10.14 秒。保留 1 项 Starlette TestClient 弃用警告。 |

跳过为 BE-06、A5、C1 各 1 项和 B1 2 项真实 MySQL。此前 BE-07 最新报告为 37 项专项、69 项安全、261 通过及 5 跳过，11-21 的 22/246/5 属候选历史。BE-05 历史 A5 与 A/B 组件 PoC 阶段通过，BE-06 历史隔离 MySQL 通过；本次引用这些历史记录时保留其原验收范围。

## 分项状态与后续交接

| 项目 | 状态 | 证据与前置条件 |
|---|---|---|
| `BE08_PUBLIC_CONTRACT` | `PASSED` | 离线。真实公开服务、合成仓储与拒绝用例。 |
| `BE08_DEPENDENCY_RESOLUTION` | `PASSED` | 离线。A1/A6/B1/A5/C1 现有服务，C2 与资源停用采用合成状态。 |
| `BE08_COMPATIBILITY` | `PASSED` | 离线。已预置的确切组合、未知、错误版本和撤销。真实组合待专业验证。 |
| `BE08_CONSUMPTION_GUARD` | `PASSED` | 离线。实际 A6 停用和 BE-02 委托范围拒绝，以及替身配置漂移、故障和回执错配。 |
| `BE08_RUNTIME_EVIDENCE_OFFLINE` | `PASSED` | 离线。记录投影、失败关闭、不重复执行与草案静态检查。 |
| `BE08_RUNTIME_EVIDENCE_MYSQL`、`BE08_MYSQL_REAL` | `NOT_RUN` | 待 G2-DB 批准、真实隔离装配和持久化读回。 |
| `BE08_ONTOP_REAL`、`C1_A5_C2_TECH_INTEGRATION` | `BLOCKED / NOT_RUN` | 待 C1 持久引用、A5 精确修订和 C2 受控入口，及相应独立组件与 MySQL 专项。 |
| `C1_A5_C2_INTEGRATION` | `BLOCKED / NOT_RUN` | BE-10 运行配置治理、正式 C1 可用状态和真实 G1 数据范围待接入。 |
| `BE08_G1_ASSUMED_PORT_OFFLINE` | `PASSED` | 离线。现有 BE-02 权限执行配合策略替身，复用 BE-07 审核 Port。 |
| `G1_EXTERNAL_DELIVERY` | `NOT_RECEIVED` | 待外部团队交付正式身份、授权及历史证明合同。 |
| `BE08_G1_REAL_INTEGRATION`、`REVIEWER_AUTH_REAL_PROOF`、`B1_REVIEW_EVIDENCE_INTEGRATION` | `BLOCKED / NOT_RUN` | 联合确认审核主体、时点、范围及撤销，再验实际访问层权限。 |
| `A6_MYSQL_REAL`、`META_DB_DEPLOYMENT` | `NOT_RUN` | 分属独立真实数据库专项。 |
| `BE08_REGRESSION` | `PASSED` | 离线。321 通过，5 项真实 MySQL 按门禁跳过。 |
| `ABC_BACKEND_E2E` | `NOT_RUN` | BE-10、G1 和各组件真实路径就绪后独立授权与验收。 |

G2-DB 申请仍需提交隔离实例 `server_uuid`、库、账号、允许 SQL、恢复和残留方案。证据 DDL 草案 SHA-256 为 `7dc84799ff1962dcc19051d6f55c59e880a2ca5b0bfd4d3b91046e8597577ecb`。G3-Ontop 候选沿用 `scripts/poc/be05/B.rq` 的已取证固定聚合。BE-10 需提供已激活配置的 ID、修订、摘要、验证与撤销证据，以及受实际范围约束的固定查询。Neo4j 本期未测试。证据 ID 和稳定资产、单次依赖、失败关闭约定已写入调用方合同，供 A4、D/E/F、D3 和 G2 后续引用。

## Git 差异与保护

起止为 `master`，HEAD `3d27ff31fd0a236871c61c8bdc65f1e69a3e46cb`，暂存区为空。6 个新增文件均在批准白名单内，共 970 行。既有 124 个未跟踪文件及 `.env.example`、`AGENTS.md`、`README.md`、`requirements.txt` 的跟踪差异均保留。138 个允许读取内容的既有文件前后 SHA-256 一致，环境模板以 Git 状态与差异统计核对。`git diff --check` 和新增文件行尾空白检查均通过。Git 保留跟踪文件既有行尾转换提示。未进行 Git 写操作、依赖安装、部署或迁移。
