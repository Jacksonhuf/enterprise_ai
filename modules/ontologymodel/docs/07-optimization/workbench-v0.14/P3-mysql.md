# P3 术语真实持久化与审核验证

2026-12-25 · [P3 实施记录](P3.md) · [术语提供方契约](../../../contracts/B21_workbench_provider.md) · [F/G 交接](interfaces.md#p3-2-术语工作台交接)

**PASSED**　本机 MySQL 8.4.11、真实工作稿和 B2 专业库表、审核首次写入与撤销、A1 登记、A6 切换与停用。六个独立 Python 进程分别通过 ABC 装配和 FastAPI TestClient 验证。使用现有 B1 生效模型和受保护审核证明，只读引用 Inventory 类。

**NOT_RUN**　真实 Go、Vue、G 身份策略及审计落库、预发布环境、A4 索引刷新和大规模性能。测试限定本机已认证的开发操作员及测试应用，使用 G1 AccessControl 和进程内验证策略。正式环境需由 G 提供可信授权与历史有效性核验。开发策略不得装配到线上。

## 备份与迁移

- 目标为回环端口 3306 上实例摘要 `6b9d0cbbf615` 的 `cognitive_platform_metadata`。原库 31 张表、16 项资产及 16 项当前有效记录。B2 有 5 个指标、5 条规则、0 个术语。工作稿表内有 2 条 P1 记录。
- 单事务备份位置为 `%LOCALAPPDATA%\T04Backups\P3-terms-20261225-091941-faf9a0\`，含 SQL 及 manifest.json。SQL 共 1,908,712 字节，SHA-256 为 `8A8F8E8F6FD960FC97DCE587E8C900B5433E9858B4A17C3E10F111D59E345EF5`。核验导出结束标记、31 张表及备份前后校验值，未做恢复演练。备份不进仓库。
- 经确认手动执行 [002_create_term_review_event.sql](../../../scripts/migrations/b2/002_create_term_review_event.sql)，文件 SHA-256 为 `D8D970CBB8E845C40B4BDDB4CA1E0F915C9C72C39FAFF7C6F29AF4B5589E7F00`。建表后共 32 张，原表校验值全部一致。此库不可重复执行迁移，普通启动不建表。
- 现有 t04r1_b2 在 b2_object 增加 INSERT、UPDATE，在 b2_version 增加 INSERT，在 b2_term_guard 取得 SELECT、UPDATE 用于锁定，在 b2_term_review_event 取得 SELECT、INSERT。现有 t04r1_a6 增加 a6_asset_lifecycle_event 的 INSERT。A1–A3、B1 和工作稿沿用既有权限。未授予 DELETE。验证写入按专业账号隔离，管理员仅用于备份、建表、授权及核对。
- 原 LOCAL-01 及部分 LOCAL-02 脚本按固定表数、数据量或旧权限集验收，且存在临时授权和回收步骤。仅适用于原初始化基线，勿在当前库直接重跑。回退先关闭术语写入口和保留审核证据，撤权或恢复须另行确认。

## 六进程验证

[实测入口](../../../backend/tests/integration/p3_terms_mysql.py)显式调用 `exercise(connect, operator, verifier, subject, tenant, phase)`，不由普通 pytest 自动执行。每次复验新建一个 p3-test- 加 16 位小写十六进制的标识，兼作测试租户和业务域。宿主为各进程重新提供本机受保护连接工厂、已认证操作员、B1 审核验证器和精确 CLASS 引用。连接工厂按 b1、b2、a123、a6 分发。保留同一个测试标识依序运行以下阶段。

本次标识为 `p3-test-ea5a01023c3f4ebf`，首稿 `43270e43619c4d9098aa9339cb42941c`，A1 资产 `414c06acd87c43758aca79584641a22c`。

| 阶段 | PID | 实际结果 |
|---|---:|---|
| save | 20232 | 新域无稿无生效术语，从 B1 候选选名，定义留空，保存修订 1 |
| publish | 13272 | 重开回读原别名及空定义。拒绝审核时返回 403，未进入正式检索。恢复权限后复用首版，重复发布回执一致 |
| edit | 21144 | 原别名检索成功。编辑待生效时旧版仍可查，同一资产切换到 B2 修订 2 和 A6 代次 2 |
| withdraw | 29980 | 新别名和定义命中、旧别名不再命中，历史一旧一新。无权撤销被拒，授权撤销后正式检索为 0 |
| stop | 3252 | 跨进程核对撤销生效，调用 A6 停用，历史两版均为 INACTIVE |
| verify | 4300 | 重启后无有效审核、无待生效稿、无可检索测试术语，两版历史可追溯 |

**最终对账**　保留一个停用测试资产、两份专业修订、两个已发布稿、四条成功操作、三条审核事件和三条 A6 事件。审核事件为第一版批准、第二版批准及第二版撤销。A6 为生效、生效、停用。平台当前有效资产仍为 16。22 张原表校验值未变，另外 9 张表按测试租户、术语对象或资产 ID 排除新增行后，比对原备份 INSERT 内容全部一致。未写供应链初始化、业务事实库、源库或 Neo4j。种子与实库差异见 [SCU-20](supply-chain-issues.md#业务术语)。

**回归**　沿用 P3-2 联合回归集合，追加 test_p3_review_ledger.py，共 687 passed，1 条 Starlette TestClient 弃用告警。下方专项命令覆盖其中 33 项。

## 审核接入边界

[MySQLTermReviews](../../../backend/src/cognitive_platform/domains/b_cognition/term_reviews.py)沿用 B2 自有仓储。每一专业版本由唯一键约束首次决定，授权撤销只追加第二条记录，沿用 REJECTED 表示撤回。撤销后不能对同一版本再次签发首次批准。授权变更不自动写 A6 事件，停用仍走 A6。专业审批和业务三态分别管理。

[审核专项回归](../../../backend/tests/contract/test_p3_review_ledger.py)另覆盖授权到期、错误身份与摘要、重复撤销、提交回执丢失、损坏记录和非术语委托。模块根目录执行以下命令仅使用隔离夹具。

```powershell
python -B -m pytest -p no:cacheprovider -q --tb=short backend/tests/contract/test_p3_term_workbench.py backend/tests/contract/test_p32_terms.py backend/tests/contract/test_p3_review_ledger.py
```
