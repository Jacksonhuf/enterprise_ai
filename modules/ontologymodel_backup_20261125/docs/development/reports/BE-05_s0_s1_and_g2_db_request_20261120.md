# BE-05｜S0/S1 交付与 G2-DB 授权申请

日期：2026-11-20。执行口径：BE05-D15 及 BE-05 V1.0 执行说明书。**停在 S2 之前；本报告不是 S4 总验收。**

## S0：启动复核

| 项目 | 实际结论 |
|---|---|
| Git / 范围 | `master`；开始时 `.env.example`、`AGENTS.md`、`README.md`、`requirements.txt` 有既有差异；后端、契约、BE-03/04 迁移和数据工具等有既有未跟踪文件。未覆盖、暂存、提交或清理。BE-02 交接中用于 A1/A2/A3 的旧 BE-05 编号保留；本期按 D15，后续为该旧任务另行编号。 |
| 正式设计 | 蓝图、能力/决策目录及产品 A5/C1/C2，技术架构、工程参考和交接明确 A5 写配置、B1 写语义、C1 写资源、C2 派生，Schema 未冻结。不触及生产 G1、A1/A6、D 和前端。 |
| 实际服务 | 复用 B1 `read_package`/`browse`、C1 `get_resource`/`get_source`、G1 `AccessControl`；不直接访问 B1 或 C1 Repository。C1 返回定位、注释、修订和授权投影，无列类型快照。A5 新建独立只读输入 Port，不改跨模块契约；正式结构数据与资源登记仍为前置条件。 |
| TTL | 启动和验收 SHA-256 均为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`；现场 RDFLib 解析 1315 三元组、版本 `1.1.0`。没有 B1 1.2.0 补丁。仓库内未定位到独立命名的 D09 原报告或《供应链本体模型设计详细说明》；只使用执行说明书转录的 D09 基准、现有 BE-04 报告、仓库 DDL/清单及 TTL 原件，不重做 11 表现场核验。 |
| 工具 | `.venv` 可导入 RDFLib `7.6.0`、mysql-connector-python `26.7.0`、pytest `9.1.1`。`C:\ontop\ontop.bat` 与 `C:\ontop\jdbc\mysql-connector-j-26.10.0.jar` 存在。沙箱内 `help validate` 与 `help query` 启动失败（访问拒绝/CLI 主类未找到；批次末退出 1）；没有启动 JDBC。5.5.0、Java 17.0.20.1 和 JDBC 26.10.0 为说明书环境锚点，不作为本次真实验证版本证据。 |

## S1：新增文件和 Git 差异

全部为白名单新文件；没有修改已有项目文件。

- `backend/src/cognitive_platform/domains/a_assets/`：`a5_model.py`（结构化候选、不可变快照和图导入元数据）、`a5_validation.py`（类型、术语、键、IRI 模板、同源 JOIN、结构指纹）、`a5_service.py`（受权生命周期和依赖校验）、`a5_mysql.py`（MySQL 事务、修订 CAS）。
- `backend/tests/unit/`：`test_a5_mapping.py`、`test_a5_ontop_poc.py`；`backend/tests/contract/test_a5_contract.py`；`backend/tests/integration/test_a5_mysql.py`（门禁关闭）。
- `contracts/BE-05_a5_mapping_contract.md`；`scripts/migrations/a5/001_create_a5_mapping.sql`（两个私有表，无跨域表访问或自动迁移）。
- `scripts/poc/be05/`：`candidates.py`、`derive.py`、`run.py`、`A.rq`、`B.rq`、`A.properties.example`、`B.properties.example`、`README.md`。独立 A/B 配置，只从授权 A5 修订派生；无源码内密码或业务 REST。
- 本报告。`git diff --check` 退出 0；仅提示已有受跟踪文件的 LF/CRLF，新增文件以未跟踪状态清单核对。TTL 重新计算摘要并解析。未发起数据库或 Neo4j 操作，不在 S1 冒称重新核验了业务库或图实例。

## 验证证据

```powershell
$env:PYTHONPATH = 'backend/src'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:A5_MYSQL_L2 = '0'
$env:C1_MYSQL_L2 = '0'
$env:B1_MYSQL_L2 = '0'
$base = Join-Path (Resolve-Path .venv) ('be05-pytest-' + [guid]::NewGuid().ToString('N'))
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --tb=short --basetemp $base backend/tests/unit backend/tests/contract backend/tests/integration/test_a5_mysql.py scripts/data_prep/be04/tests
git diff --check
```

| 项目 | 状态及证据 |
|---|---|
| S1 离线 / 合约 / 安全回归 | **PASSED**：pytest 退出 `0`，200 通过、1 跳过、1 条既有 Starlette TestClient 弃用警告。跳过专属 A5 真实 MySQL；未选择 BE-01/03/04 真实集成用例。现有 G1 控制代码使用测试身份和授权提供方；覆盖委托身份、资源拒绝与列表过滤、静态错误定位、引用/结构变化、候选修订、CAS/回滚模拟、独立 A/B 派生、固定查询语法、SQLite 投影和模拟故障。 |
| 调试过程 | 测试 fixture 的 DDL 提取边界及 B1 适配参数修正；模拟事务异常链脱敏。系统 pytest 默认临时目录不可用，改用仓库内忽略的 `.venv` 下新建隔离测试目录后通过。 |
| `A5_CORE` | **PARTIAL**：已验证候选功能和事务契约；**S2 MySQL NOT_RUN**，服务器及实测版本未取证。 |
| `C1_REAL_REFERENCE_INTEGRATION` | **BLOCKED**：两库 11 张表尚无本次确认的真实 C1 引用/列类型快照、正式元数据库及生产 G1 装配；本次只使用 `TEST_FIXTURE`。 |
| `ONTOP_POC_A` / `ONTOP_POC_B` | **NOT_RUN**：未连接 JDBC、未实跑真实 SQL/SPARQL、未启动 Endpoint。5.5.0 的实际解析、布尔标志、日期时间词法、IRI 编码、账户有效 Grant 与查询结果都需独立授权实测。CLI 帮助失败不等于真实 Ontop 查询 FAILED。 |
| S4 / 范围外 | S4 总验收 **NOT_RUN**；生产 C2 运行、A6 生效、完整图编辑 **不在本期**。语义缺口和 IRI 兼容风险见 PoC README；无需改正式设计文件。 |

## 申请 G2-DB：仅 A5 隔离持久化验证

请单独批准或指定替代隔离库；未授权前不执行下面任何数据库步骤。拟用 `127.0.0.1:3306/ecp_a5_be05_test`，它不是正式平台元数据库。

1. **环境与 DDL**：用现有经批准的管理/迁移账号，只读核验目标实例版本、目标库及两表归属/结构。若库不存在，批准建立该专属库（`utf8mb4`），显式应用 `scripts/migrations/a5/001_create_a5_mapping.sql`，仅创建 `a5_mapping` 与 `a5_mapping_revision`。若同名对象存在且归属/结构不符，停止，不覆写。授权 DDL 账号仅本隔离目标所需 `CREATE`、父表 `REFERENCES`；账号创建/授权由管理员单独处理，不在本申请中执行 `CREATE USER`/`GRANT`。
2. **测试账号与数据**：请管理员预置仅本机可用的 A5 测试账号，权限为两表 `SELECT`/`INSERT`，另仅 `a5_mapping.current_revision` 列 `UPDATE`。不授予 `DELETE`、业务库或 B1/C1 表权限。由操作员安全注入 `A5_MYSQL_USER`、`A5_MYSQL_PASSWORD`（禁止发到对话、日志、代码或 Git）。一个 `test-be05-<UUID>` 独立配置、两个合成修订；不导入真实业务事实。验证跨连接读取、历史不可变、重复主键、并发恰一写成功、故意重复记录触发事务回滚并保持指针。
3. **测试与回退边界**：核验目标库、脱敏记录 Grant、DDL 前后及表级影响，再设 `A5_MYSQL_L2=1`，保留 `PYTHONPATH` 和禁用 dotenv 的设置，从仓库根运行 `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --tb=short backend/tests/integration/test_a5_mysql.py`。DDL 有隐式提交；失败先记录已创建对象并停止，不自动清库或删行。InnoDB 回滚 DML；保留测试记录，清理另审批。
4. **明确排除**：不登记真实 11 表，不改或读取业务事实，不动 Neo4j / BE-04、B1 TTL、G1 或部署，不运行 Ontop。正式 C1 登记另需核准元数据库、登记者、11 表定位/结构快照和安全 `credential_ref` 后，仅走 C1 公开服务。S3 另交 G2-ONTOP 申请，范围含 A/B 只读账号、预检 `SELECT` 与 `SHOW GRANTS`、外置凭据和 `validate/query` 单独调用；模板、预期和命令已列于 PoC README。
