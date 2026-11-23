# BE-07 A6 生命周期后端离线执行报告

2026-11-23（北京时间）。项目负责人确认执行级 G1 后，完成 S1 和 S3 离线验收。A6 通用核心、B1 首期适配与暂定安全契约可提交阶段评审。真实 G1 联调、审核时授权证明、隔离 MySQL 与 BE-08 端到端仍待专项验证。

## 实施和差异

依据 BE-07 V1.1、CAP-006、DEC-037、产品 V1.1 §12、技术架构 V0.3 §4.3 及 BE07-D01—D03/R01—R03。当前快照由 A6 单张追加事件表的最新修订导出。生效、停用和再次生效分别写事件。停用保留原生效版本证据，阻止新默认消费。通用模型与存储使用 A1 专业绑定和确切版本引用，首期 B1 适配通过公开服务读包及专业审核。C1/A5 适配后置。

BE-02 实际签名为 `AccessControl.authorize(self, evidence: object, request: AccessRequest) -> AccessRequest`。A1 实际入口为 `AssetService.get_asset(self, evidence, asset_id)`，B1 为 `B1Service.read_package(self, evidence, key)`。生效和消费同时核验 A6 的资产和确切包范围、A1 公开读取、B1 独立读取。直接调用核验 User，委托调用分别核验 User 和 Application/Agent。缺少可信提供方时拒绝操作，Owner 权责不授予 A6 权限。

B1 当前审核公开投影包含修订、结论、时间和来源标签。调用方暂定 `ReviewerAuthorizationVerifier.verify(ReviewClaim)` 由可信装配提供。声明绑定确切包、摘要、审核修订和时点，接受完全匹配且有稳定证明引用的 `ALLOW`。当前审批者权限和 B1 来源标签无法证明审核发生时的权限。真实 G1/B1 联调需把上述声明关联到权威审核主体及当时的 `b1.review` 授权、专业范围和撤销规则，并确认时间语义。缺失、拒绝、未知、不可用和错配均关闭生效或消费路径。

兼容判断由可信提供方对已授权的依赖快照完成。A6 比对 `CompatibilityProof` 的确切依赖与完整 `AssetVersion`，复读当前 A6 事件后才返回版本。包或审核证据变化、不兼容、缺证明和并发停用均拒绝新消费，生效历史保留。A6 事务只保护本域 CAS，跨域证据各有观察时点。BE-08 接收稳定 `asset_id`、确切包键、摘要、审核证明引用与审核修订、A6 生效修订，负责固定单次执行依赖、真实验证兼容性与运行结果并记录实际版本。详见 [内部契约](../../../contracts/BE-07_a6_b1_lifecycle_contract.md)。

Git 分支 `master`，HEAD `3d27ff31fd0a236871c61c8bdc65f1e69a3e46cb`，暂存区为空。八个原候选均为既有未跟踪文件，原地修订其中七个。核对 113 个纳入清单的白名单外文件，修改前后 SHA-256 一致，包含 B1 TTL 夹具、既有迁移和 BE-05 PoC。跟踪文件差异仍为 `.env.example`、`AGENTS.md`、`README.md`、`requirements.txt`。历史报告原件摘要一致，历史 22 项专项通过、246 项通过及 5 项跳过沿用其原有记载。

| 路径 | 处理 | 差异 |
|---|---|---|
| `backend/src/cognitive_platform/domains/a_assets/a6_model.py` | `ADAPT` | 通用版本引用、事件修订与生效修订、旧状态、请求关联、确切依赖及兼容证明。 |
| `backend/src/cognitive_platform/domains/a_assets/a6_service.py` | `ADAPT` | 复用授权和状态流转，隔离 B1 适配，增补暂定审核证明 Port、消费证据检查及源错误脱敏。 |
| `backend/src/cognitive_platform/domains/a_assets/a6_mysql.py` | `ADAPT` | 保留参数化 SQL 和事务，映射通用事件字段，提交结果不明时返回固定错误并尝试回滚。 |
| `backend/tests/unit/test_be07_a6_service.py` | `ADAPT` | 通用引用、证据错配、撤销与不可用、依赖证明校验、停用与再生效竞态。 |
| `backend/tests/contract/test_be07_a6_contract.py` | `ADAPT` | 真实 A1/B1 应用服务及 BE-02 接口配合合成仓储，测试 Owner、策略变化、版本交接、模拟 Connector 回滚和 DDL。 |
| `contracts/BE-07_a6_b1_lifecycle_contract.md` | `ADAPT` | 更新动作、权限、事件、审核与兼容证据、错误及 BE-08 交接。 |
| `scripts/migrations/a6/001_create_a6_lifecycle.sql` | `ADAPT` | 保留同库 A1 外键和复合主键，更新事件列和生效修订约束。手工 DDL 草案。 |
| `docs/development/reports/BE-07_a6_b1_backend_report_20261121.md` | `KEEP` | 历史原件保留。 |
| `docs/development/reports/BE-07_s1_offline_execution_report.md` | 新增 | 本报告。 |

正式业务、产品与技术基线继续适用。S0 指出的候选偏差已在上述文件修订，专业审核证明的真实供应和跨域兼容算法仍待联调或后续专项。

## 实际验证

在仓库根目录使用现有 `.venv` 的 Python 3.13.8。下列环境设置在每次测试前应用，临时目录每次重新生成。

```powershell
$env:PYTHONPATH = 'backend/src'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$env:PYTEST_ADDOPTS = ''
$env:PYTEST_PLUGINS = ''
$env:BE07_MYSQL_L2 = '0'
$env:BE06_MYSQL_L2 = '0'
$env:A5_MYSQL_L2 = '0'
$env:B1_MYSQL_L2 = '0'
$env:C1_MYSQL_L2 = '0'
$be07Temp = Join-Path (Resolve-Path .venv) ('be07-offline-' + [guid]::NewGuid().ToString('N'))
```

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $be07Temp backend/tests/unit/test_be07_a6_service.py backend/tests/contract/test_be07_a6_contract.py
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $be07Temp backend/tests/unit/test_access_control.py backend/tests/unit/test_security_context.py backend/tests/contract/test_security_contract.py
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $be07Temp backend/tests/unit backend/tests/contract backend/tests/integration/test_be06_a123_mysql.py backend/tests/integration/test_a5_mysql.py backend/tests/integration/test_b1_mysql.py backend/tests/integration/test_c1_mysql.py scripts/data_prep/be04/tests
```

| 验证 | 退出码 | 通过 | 失败 | 跳过 | 证据边界 |
|---|---:|---:|---:|---:|---|
| BE-07 专项 | 0 | 37 | 0 | 0 | 0.54 秒。包含内存竞争、已存在的公开应用服务、合成数据、审核／兼容替身、模拟 Connector 和 DDL 静态检查。 |
| BE-02 最小安全契约 | 0 | 69 | 0 | 0 | 0.17 秒。实际 `AccessControl` 和 `SecurityContext` 配合身份与策略替身。 |
| BE-01—07 受影响离线回归 | 0 | 261 | 0 | 5 | 24.39 秒。跳过 BE-06、A5、C1 各 1 项和 B1 2 项真实 MySQL。保留 1 项现有 Starlette TestClient 弃用告警。 |

基础真实 MySQL 冒烟测试未纳入，没有访问真实 `.env` 或连接外部组件。跟踪差异及暂存区 `git diff --check` 无空白错误。针对修改的未跟踪文件另行检查行尾空白，并与开工前候选文件摘要对照。

| 验收 | 本次证据 |
|---|---|
| AC-01—03 | 通用引用通过测试适配保存，B1 是唯一实际专业适配。公开 A1/B1 服务配合合成数据验证确切绑定、版本权限、校验及最新专业审核。 |
| AC-04 | BE-02 公开安全实现和 A6 暂定审核证明替身分别验证。覆盖两主体范围、Owner、伪造上下文、审核时间和证据错配。 |
| AC-05—07 | 显式生效、停用、重新生效、单当前版本、缺授权依赖、证据漂移、兼容未知或伪造均有用例。 |
| AC-08—09 | 内存并发单赢家、消费期停用／重新生效、模拟 Connector 回滚和提交结果不明。A6 已生效与指定依赖被拒绝有独立断言。 |
| AC-10 | `NOT_RUN`，待隔离 MySQL 专项批准。 |
| AC-11—12 | 离线回归与范围对照完成。合同测试断言 BE-08 所需的确切版本证据。 |

## 分项验收状态

| 项目 | 状态 | 证据 |
|---|---|---|
| `A6_CORE` | `PASSED` | 离线单元和模拟事务。 |
| `A6_B1_ADAPTER_OFFLINE` | `PASSED` | A1/B1 公开服务，合成仓储和审核证据。 |
| `BE02_G1_BASE_CONTRACT` | `PASSED` | 仓库内既有 BE-02 实现，身份／策略替身。 |
| `A6_G1_ASSUMED_PORT_CONTRACT` | `PASSED` | A6 调用方暂定合同及测试替身。 |
| `G1_EXTERNAL_DELIVERY` | `NOT_RECEIVED` | 新安全模块及正式接口未交付。 |
| `G1_TEAM_INTEGRATION` | `BLOCKED / NOT_RUN` | 待交付真实身份、策略、动作和范围契约及双方联调。 |
| `REVIEWER_AUTH_REAL_PROOF` | `BLOCKED / NOT_RUN` | 待可核验的审核时主体及授权证明。 |
| `B1_REVIEW_EVIDENCE_INTEGRATION` | `BLOCKED / NOT_RUN` | 待 B1 与 G1 共同确认审核记录和证明的绑定及撤销规则。 |
| `A6_COMPATIBILITY_CONTRACT` | `PASSED` | 依赖和版本绑定的离线契约及替身。 |
| `A6_MYSQL_REAL` | `NOT_RUN` | 待单独 G2-DB 授权。 |
| `BE01_07_REGRESSION` | `PASSED` | 安全离线回归，真实 MySQL 用例按门禁跳过。 |
| `BE08_HANDOFF_CONTRACT` | `PASSED` | 交接字段及离线合同。 |
| `META_DB_DEPLOYMENT` | `NOT_RUN` | 正式元数据库部署单独授权。 |
| `C1_A5_C2_INTEGRATION` | `BLOCKED / NOT_RUN` | 待 BE-08 完成真实跨域链路。 |

## G2-DB 专项申请补充

手工 A6 DDL 草案的 SHA-256 为 `AB29F995164BA99023D83E1DD457C396D2BA6545DC467D248199D08D5EDC37F8`。建议新隔离库 `ecp_a6_be07_test`，实例地址、版本、`server_uuid`、空库证据、专用账号和恢复动作待专项确认。先准备同库 A1 父表及合成资产，随后手工应用已批准 A6 DDL。迁移账号仅限目标表创建及所需父表 `REFERENCES`，A6 应用限 A6 表 `SELECT/INSERT`，独立核验账号限指定表读。预检身份、库与摘要不符即停止。实测外键、跨连接读回、两连接 CAS、停用及再次生效、故障回滚、提交结果读回和权限隔离。DDL 部分成功时记录对象和账号残留，按获批方案恢复。BE-06 环境及其账号的历史许可继续限定于 BE-06。
