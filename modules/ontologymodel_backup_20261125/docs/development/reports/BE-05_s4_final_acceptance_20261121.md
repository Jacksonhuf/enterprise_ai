# BE-05｜S4 最终执行与验收报告

日期：2026-11-21（北京时间）。依据：BE05-D15、《BE-05 执行说明书》和负责人对 S2、独立 G2-ONTOP、S4 的授权。**本期 A5 核心与 Ontop 组件 PoC 完成阶段验收；不宣称平台端到端通过或生产就绪。**

## 1. 验收状态

| 项目 | 状态 | 验收依据与边界 |
|---|---|---|
| `A5_CORE` | **PASSED** | A5 候选及不可变修订、静态校验、受限表达、G1 约束、普通关联及属性图预留；S2 MySQL 8.4.11 真实用例 1/1、退出 `0`：跨连接读取、历史不变、CAS 并发冲突及故障回滚。隔离库保留 1 个合成 Mapping、2 条修订。G1 专业服务使用测试身份验证，不代表生产身份接入。 |
| `ONTOP_POC_A` | **PASSED** | Ontop 5.5.0，以 A 组专用账号执行只读准入、真实 JDBC、`validate` / `query`（均退出 `0`）和后验；55 项 SQL 检查，4 表合计 28 行，订单→工单 4、工单→工序 12、正向依赖 8、反向 0；其余固定字段也与预期一致。 |
| `ONTOP_POC_B` | **PASSED** | 同版本，以 B 组专用账号独立执行；CLI 两命令均退出 `0`，52 项 SQL 检查和后验通过。7 表合计 85 行；库存及完整四维数量模型各 9，ATP 2、在途 2、采购匹配 2，班次和维护各 0（符合预期）。 |
| `C1_A5_C2_INTEGRATION` | **BLOCKED / NOT_RUN** | 11 张真实表尚未通过 C1 建立经授权的可持久引用链；B1/C1/A5 的隔离持久化与 Ontop 组件实测分别已有证据，但尚无同一套已授权的 B1 包、C1 资源与 A5 修订贯通到 C2。组件 PoC 使用明确标记的非生产临时来源和内存候选，不等于正式登记或隔离持久化闭环。 |
| `BE05_S4` | **PASSED（阶段性验收）** | 安全离线回归、S0–S3 证据复核、范围/凭据检查、遗留项与交接完成；上行阻塞保留，不由 S4 状态覆盖。 |

## 2. 执行证据索引

| 阶段 | 证据与结论 |
|---|---|
| S0 / S1 | [范围、实现与离线证据](BE-05_s0_s1_and_g2_db_request_20261120.md)：迁移、A5 服务/契约、C2 派生工具和初始离线回归。文中当时的门禁状态不追改。 |
| S2 | [隔离库与账号准备](BE-05_s2_mysql_gate_20261120.md)；[真实持久化验收](BE-05_s2_real_mysql_persistence_20261120.md)。核对 `.venv/be05-s2-integration-1795189320418.status` 中退出 `0`、`[0,0] → [1,2]`、当前修订 2 与末态。 |
| S3 准备 | [前置门禁](BE-05_s3_preflight_gate_20261120.md)、[现场结构](BE-05_s3_live_schema_readiness_20261120.md)、[PoC 优先决策与申请](BE-05_s3_poc_first_delta_20261121.md)。结构快照覆盖 11 表 107 列，未包含业务行或现场 COMMENT。 |
| S3 实跑 | [启动及账号门禁](BE-05_s3_ontop_account_gate_20261121.md)；[最终组件实跑](BE-05_s3_ontop_component_result_20261121.md)。核对 `.venv/be05-g2-ontop-a-reset-1795192025878.A.json`、`.venv/be05-g2-ontop-retry-1795191757283.B.json` 及对应状态记录：模式为 `COMPONENT_POC / NO_FORMAL_C1_REGISTRATION`，结果、准入/后验及两份当前查询文件的摘要匹配。早期路径错误和 A 组登录失败保留原记录；修正后的真实通过不覆盖历史失败。 |
| BE-03 / BE-04 | [B1 交付](BE-03_b1_business_semantic_assets_report_20261120.md)、[C1/MySQL/Neo4j 交付](BE-04_execution_report_20261120.md)、[Neo4j 真实回执](BE-04_neo4j_real_run_20261120.json)。现有真实数据库/图验收以这些历史证据为准；S4 不重新连接或写入。 |

## 3. 离线回归与保护检查

```powershell
$env:PYTHONPATH = 'backend/src'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:A5_MYSQL_L2 = '0'
$env:B1_MYSQL_L2 = '0'
$env:C1_MYSQL_L2 = '0'
$env:PYTEST_ADDOPTS = ''
$base = Join-Path (Resolve-Path .venv) ('be05-s4-pytest-' + [guid]::NewGuid().ToString('N'))
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $base backend/tests/unit backend/tests/contract backend/tests/integration/test_a5_mysql.py backend/tests/integration/test_b1_mysql.py backend/tests/integration/test_c1_mysql.py scripts/data_prep/be04/tests
```

- **201 通过、4 跳过、0 失败，6.26 秒，退出 `0`。** 跳过为 A5 1、B1 2、C1 1 项真实 MySQL；未纳入依赖真实 MySQL 的基础连接冒烟。已有一条 Starlette TestClient 弃用警告，未扩大范围修复。B1/C1/G1 契约、健康服务和 BE-04 MySQL/Neo4j 工具均覆盖在离线用例中。
- **原件与既有成果：** B1 TTL 仍为 `1.1.0`、1315 三元组，SHA-256 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`，与 S0–S3 及 BE-04 一致；Git 中该文件无差异。BE-04 图映射 SHA-256 `f72c4017bd08fe0557e707aea60140b5b9ebea585b9a8d3be318f65a5352514c`，同历史。现场结构原始快照 SHA-256 `c027cccc84c1743d62c0f4fc1a28ab5b2c79d0f751b8e94f6b31596a375406d8`，同采集记录。指纹、回执和预期对照脚本均退出 `0`。本轮未改 BE-03/04 文件、未访问或改变业务库和 Neo4j；不把离线检查称作实时全量数据复验。
- **凭据：** 仓库可见的 JDBC 模板仅有空用户名/密码占位；`.env` 和 `.venv` 证据被 Git 忽略，未读真实密码。只核验 A 组仓库外凭据文件的存在与 ACL：目录关闭继承，文件访问规则仅当前 Windows 用户。已检查的 5 个 PoC 运行目录无临时 `.properties` 文件。本轮没有删除凭据、产物或历史回执。
- **Git：** `master`；S4 仅新增本报告，并更新执行说明书的阶段签收和 PoC README 交接链接。原有受跟踪差异（`AGENTS.md`、根 `README.md`、`requirements.txt`、`.env.example`）及 BE-01–05 的未跟踪成果保留。`git diff --check` 退出 `0`；既有 LF/CRLF 提示不构成改动。无提交、推送、重置或清理。未改正式设计、任务范围或代码。

## 4. 阶段成果、遗留事项与非生产联调

| 可进入后续非生产集成或演示 | 仍缺验证或明确后置 |
|---|---|
| A5 在隔离环境管理候选、查询历史、静态诊断、拒绝越权和演示修订冲突；可复用独立 S2 证据及合成数据，不写源库。 | 真实 C1 登记、受信的 B1 确切包读回、C1 修订与结构快照绑定、A5 持久修订到 C2 的真实隔离闭环均待单独授权；真实 11 表、COMMENT 与来源引用不由测试 ID 替代。 |
| 以已取证的固定 A/B 聚合、错误与零行结果演示组件能力；需要新 JDBC 查询时另行审批和运行，不复用管理员账号。 | Studio/产品 API、生产 G1 与 A6 生效、完整属性图编辑、C2 运行治理（启用、回退等）、跨库联邦和完整 OWL 推理未验收或不在本期。当前布尔查询通过不等于所有 OWL 2 QL 约束均受支持。 |
| B1/C1 授权读取、A5 派生输入均从公开内部应用服务或契约消费。 | 采购表和逐日日历表仅为依赖；维护端点未确认；不推断在途库存归属、不扩展复杂 JSON 映射、不假定 DATETIME 时区。 |

- **前端联调建议（不实施）：** 可先在非生产环境用静态样例和脱敏聚合回执联调两种视图：A5 候选/版本/诊断，及 A/B 组件验证状态。明确区分 `CANDIDATE`、静态校验、组件实跑、授权失败和正式生效；错误展示不回显内部路径、连接信息或密码。不直连 MySQL、不开通生产 REST、不把演示数据当正式资源。若后续要接真实 UI，再审批传输契约和受信服务装配。
- **其他模块对接建议（不实施）：** 下一增量先为隔离 B1/C1/A5 确定授权操作者和最小账号，复核 B1 包键、C1 资源 ID/修订及 Schema/COMMENT，再经公开服务绑定 A5 候选并给 C2 读取确切修订。生产 C2、D/E/F 依赖、G1/G2 治理与 A6 生效由后续任务分别确认；不在前端或下游维护第二份正式 Mapping。

## 5. 后续架构与部署建议

**建议方案 A：`PROPOSED / FUTURE_DEPLOYMENT_OPTION`。** 未来企业统一部署时，可复用企业现有 MySQL 实例，在同实例建立独立逻辑数据库 `cognitive_platform_meta`，不强制新增数据库服务器。本期仅记录建议，不新建或迁移；若需修改正式设计，由统一资产管理总窗口另行决策。

| 管理信息 | 建议用途 |
|---|---|
| C1 | 数据源、资源身份、来源追踪和必要快照。 |
| B1 | 本体模型包及其版本。 |
| A5 | Mapping 配置及其版本。 |
| 后续模块 | 按实际需要扩展平台管理信息，不预建用途不明的表。 |

企业业务库保留原表、字段、Schema 与 COMMENT；Schema 和 COMMENT 继续分别作为物理结构与业务描述的主要输入，不要求把全部业务元数据复制到平台管理库。C1、B1、A5 继续分别拥有各自的数据写入权威，跨模块只通过公开服务/契约隔离协作，不跨域直接访问表。当前研发、模块联调和功能演示继续使用非生产环境，正式库建设不是强制前置条件。
