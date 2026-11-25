# BE-07｜A6 B1 生命周期后端执行报告

2026-11-21（北京时间）。负责人确认 BE-07 首期仅做 B1。内部服务及安全离线验证已完成，真实 MySQL 验证为 `NOT_RUN`，阶段验收待签收。

## 范围与实现

依据 CAP-006、DEC-037、产品 V1.1 §12、技术架构 V0.3 §4.3 和 BE-06 接手记录。复用 G1 的用户与 Application/Agent 双身份核验、A1 的 `get_asset` 和 B1 的 `read_package`。A6 独立保存通用状态、确切包关联和变更历史，B1 继续维护 TTL、技术校验和审核记录。

1. 生效输入为稳定 `asset_id`、确切 B1 包键、A6 预期修订和原因。校验绑定归属、B1 技术校验、最新 G1 专业审核。返回含包摘要及审核修订的生效事件。
2. A6 以一张追加式表保存事件。最新修订表示当前治理状态，复合主键保护 CAS。停用后重新消费须再次明确生效并复核证据。A6 保存操作者摘要及时间供追溯。
3. 消费返回确切包键、摘要、审核修订和 A6 修订。消费时复核 B1 审核和摘要，并要求可信装配对确切依赖证明兼容，随后重新确认 A6 当前事件。未知兼容、专业证据变化和停用均阻止消费。生产兼容性实现、实际审核或权限来源仍待专项接入。

当前实现选择每次显式生效都追加事件，包括同一包在审批更新后再次生效。跨域读取依据各公开服务当次可见证据。A6 不保证跨域原子切换或持续持锁，实际运行版本仍由下游记录。详细行为见 [BE-07 内部契约](../../../contracts/BE-07_a6_b1_lifecycle_contract.md)。

## 实际验证

从仓库根目录运行。项目 `.venv` Python 3.13.8，导入前禁用 dotenv、外部 pytest 插件及真实 MySQL 门禁。基础 MySQL 冒烟未纳入。

```powershell
$env:PYTHONPATH='backend/src'
$env:PYTHON_DOTENV_DISABLED='1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTEST_ADDOPTS=''
$env:PYTEST_PLUGINS=''
$env:BE06_MYSQL_L2='0'
$env:A5_MYSQL_L2='0'
$env:B1_MYSQL_L2='0'
$env:C1_MYSQL_L2='0'

$base=Join-Path (Resolve-Path .venv) ('be07-target-' + [guid]::NewGuid().ToString('N'))
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $base backend/tests/unit/test_be07_a6_service.py backend/tests/contract/test_be07_a6_contract.py

$base=Join-Path (Resolve-Path .venv) ('be07-regression-' + [guid]::NewGuid().ToString('N'))
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $base backend/tests/unit backend/tests/contract backend/tests/integration/test_be06_a123_mysql.py backend/tests/integration/test_a5_mysql.py backend/tests/integration/test_b1_mysql.py backend/tests/integration/test_c1_mysql.py scripts/data_prep/be04/tests
```

| 验证 | 退出码 | 通过 | 失败 | 跳过 | 边界 |
|---|---:|---:|---:|---:|---|
| BE-07 专项 | 0 | 22 | 0 | 0 | 0.39 秒。内存仓储、实际 A1/B1 公开服务配合合成数据、模拟 Connector、SQL 静态检查。 |
| BE-01—07 离线回归 | 0 | 246 | 0 | 5 | 9.59 秒。跳过为 BE-06/A5/C1 各 1、B1 2。保留既有 Starlette TestClient 弃用告警。 |
| A6 真实 MySQL | — | — | — | — | `NOT_RUN`。一表迁移草案未执行。 |

专项覆盖显式生效/停用/再次生效、未授权与双身份范围不足、技术校验/缺审核/最近审核拒绝、不同模型或非 B1 绑定、版本证据变化、兼容性未知、停用后不可消费、消费期间状态变化、竞争单赢家、SQL 参数、回滚及错误脱敏。并发单赢家和回滚已做替身验证，MySQL 实际锁行为待隔离验证。

## 差异与交接

Git `master`、HEAD `3d27ff3`。本轮新增八个文件，保留既有未提交改动。

| 路径 | 内容 |
|---|---|
| `backend/src/cognitive_platform/domains/a_assets/a6_model.py` | A6 管理事件和版本引用。 |
| `backend/src/cognitive_platform/domains/a_assets/a6_service.py` | 授权、生效、停用、管理查询、兼容性门禁。 |
| `backend/src/cognitive_platform/domains/a_assets/a6_mysql.py` | 参数化 SQL、追加事务和 CAS 冲突处理。 |
| `backend/tests/unit/test_be07_a6_service.py` | 状态流转、证据变化、授权和并发。 |
| `backend/tests/contract/test_be07_a6_contract.py` | A1/B1 公开入口、存储及迁移契约。 |
| `contracts/BE-07_a6_b1_lifecycle_contract.md` | BE-07 内部调用契约。 |
| `scripts/migrations/a6/001_create_a6_lifecycle.sql` | 需同库存在 BE-06 `a1_asset` 的手工 DDL 草案。 |
| `docs/development/reports/BE-07_a6_b1_backend_report_20261121.md` | 本报告。 |

正式设计无需回写。真实 MySQL 验证需单独批准隔离库和账号，验证迁移、跨连接读回、复合主键并发冲突及权限隔离。BE-08 可消费稳定 `asset_id`、`AssetVersion.key`、摘要和 A6 修订作为 B1 侧确切证据，C1/A5 生效证据和 C2 运行验证仍由 BE-08 专项处理。BE-05 的 `C1_A5_C2_INTEGRATION` 保持 `BLOCKED / NOT_RUN`。
