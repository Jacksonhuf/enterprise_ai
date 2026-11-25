# BE-08｜S2-DB 隔离 MySQL 执行报告

2026-11-23（北京时间）。项目负责人在只读预检后明确批准 G2-DB 正式执行。执行终态 `FINAL_PASSED`，退出码 `0`。`BE08_RUNTIME_EVIDENCE_MYSQL` 和 `BE08_MYSQL_REAL` 在本次隔离 MySQL 验收范围内均为 `PASSED`，待项目负责人专项签收。 [脱敏机器回执](BE-08_s2_db_readback_20261123.json)

## 环境、批准范围与实际操作

- MySQL 8.4.11，TCP `127.0.0.1:3306`，`server_uuid=f81673cb-c2d0-11f1-a7b7-2ceafc278d1d`。管理连接认证为 `root@localhost`，各专用账号限定 `@127.0.0.1`。执行前核对实例 UUID、实际认证主体、选库、无活动角色、严格 SQL 模式。验证连接设置 UTC 会话时区。专项执行前两候选库及 10 个候选账号均不存在。
- 只在新库 `ecp_be08_test` 和 `ecp_be08_facts_test` 建立清单对象。手工应用经摘要核验的 B1、A1/A2/A3、A6、C1、A5、BE-08 DDL 各一份，再在事实隔离库建 `be08_orders`。共 19 张 InnoDB 表，建表后均为零行。核对同库外键、证据主键 `call_id`、两条启用的 CHECK 约束及无触发器。
- DBA 创建 10 个专用账号并授予精确白名单。迁移账号限 19 张目标表的 `CREATE` 及审批指定父表的 `REFERENCES`。专业应用账号按域分离。B1 `label`、`graph_metadata` 及 A5 `current_revision` 为批准的列级更新权限。证据写入仅获目标表 `INSERT`，独立读回仅获同表 `SELECT`。事实种子及只读账号分别只获 `be08_orders` 的 `INSERT` 与 `SELECT`。逐一核验实际授权，无继承角色或额外范围。[账号、授予对象与锁定回执](BE-08_s2_db_readback_20261123.json)

| 手工 DDL | 核验的 SHA-256 |
|---|---|
| [B1](../../../scripts/migrations/b1/001_create_b1_semantic_assets.sql) | `776fbbeee7c26dafdda888d677ffceb68d5b8b94865236b23b405a7c57cfaf74` |
| [A1/A2/A3](../../../scripts/migrations/a1_a2_a3/001_create_a123_assets.sql) | `217f995fa4bbc17751a0a7bda5c618f0cfdca6bc8f08da8d1608b53e95da4d86` |
| [A6](../../../scripts/migrations/a6/001_create_a6_lifecycle.sql) | `ab29f995164ba99023d83e1dd457c396d2ba6545dc467d248199d08d5edc37f8` |
| [C1](../../../scripts/migrations/c1/001_create_c1_metadata.sql) | `3aad28b469a3f8083f0faffa3453234c19e433b4c2489e1ec97ee04e14afefcc` |
| [A5](../../../scripts/migrations/a5/001_create_a5_mapping.sql) | `206bf2fb9902a9864ee6e250de5d3b883b4349955725c724819ecd6ff42615c2` |
| [BE-08 证据表](../../../scripts/migrations/be08/001_create_be08_runtime_evidence.sql) | `7dc84799ff1962dcc19051d6f55c59e880a2ca5b0bfd4d3b91046e8597577ecb` |
| 已批准的 `ecp_be08_facts_test.be08_orders` 内联 DDL | `9440f897fb5d1f12c838928dd4a777c8509c6cd1c186d804eab6dbfac066bb64` |

## 验证入口与证据

从仓库根使用项目 Python 3.13.8、Connector/Python 26.7.0，执行 `.\.venv\Scripts\python.exe -I -B -`。一次性装配从标准输入运行，源码负载 SHA-256 为 `3ac2742ea270f5089fd4963d208e28f5a0eb922b8e33e139532fb7c1384a0e9f`。连接通过实际 mysql-connector-python，固定实例和账密注入工厂。管理员口令经本机遮蔽输入，验证账号由 MySQL 生成随机口令并在进程内传递。首次本机窗口启动未进入连接，随后正式启动因一次性装配的连接函数与 Connector 模块同名在连接前退出 `2`，该次数据库变更为零。更正并复核 DDL、Connector 绑定和 B1 合成 TTL 后，首次进入数据库的执行完成，退出 `0`。本轮未重跑 S1 回归。

真实隔离引用链通过 B1、A1、A6、C1、A5 的公开应用服务建立与重读。B1 模型域 `be08-db-fixture`、模型 `be08-orders`、包 `v1`、专业审核修订 `1`，包摘要 `cbfce48e2de1f4fe2ae9323345ca6ee4068a873ebb69317c9449f25c55fd58dd`。A1 资产 ID `164c0976822f4fcea12b44303fda8913`。C1 正式隔离资源 `be08-orders-resource` 和来源 `be08-mysql-source` 均为修订 `1`，定位到实存的合成事实表。以独立事实只读账号验明列结构并实读 `COUNT(*) = 4`。A5 `be08-orders-mapping` 从修订 `1` 前进至 `2`，旧修订仍可正确读回。A6 历史为 `1/EFFECTIVE → 2/INACTIVE`。

BE-08 协调层调用真实域服务和经过真实事务提交的证据写入器。查询结果、实际范围引用、兼容注册和审核时权限采用明确标注的测试提供方。C2 测试提供方固定返回 `(4,)`，事实表的独立计数只验证对象和合成数据。执行证明不包含真实 Ontop 查询、业务 G1 接入或真实业务数据范围下推。

| 用例 | 调用 ID | 实际读回或运行结果 |
|---|---|---|
| 固定结果成功 | `774701d4709147698073428f26487314` | `SUCCEEDED`，跨连接核对依赖、引用、顺序和结果摘要。 |
| 委托方资源权限不足 | `82daded493f04035a35ba216fda34acc` | `DENIED / AUTHORIZATION_DENIED`，查询替身未调用。 |
| 固定结果错配 | `b24777ecdabf46c48d5e2a22f1437cf4` | `FAILED / EXECUTION_MISMATCH`，无结果摘要。 |
| 数据库 CHECK 拒绝 | `2c187eb3e41c4e28afdfc5b5a15b13c2` | MySQL 错误 `3819`，协调层返回 `EVIDENCE_UNAVAILABLE`，独立读回无行。 |
| 插入后、提交前模拟中止 | `86d910a946b84b019735f71017abde9f` | 实际事务回滚，独立读回无行，协调层返回 `EVIDENCE_UNAVAILABLE`。 |
| 实际提交后模拟确认丢失 | `5899303f096d4bd7b904b888394c1091` | 协调层返回 `EVIDENCE_UNAVAILABLE`，独立读回已提交的 `SUCCEEDED`，未重发查询。 |
| 执行期间 A5 修订变化 | `becac8c9b4dd47eb9dd8c08341444379` | `DENIED / CONFIGURATION_UNAVAILABLE`，实际升到 A5 修订 `2`，旧 C2 替身配置被拒绝。 |
| 执行期间并发停用 A6 | `242b8b2e6a3e4f67b4314fbcc6abcd1a` | `DENIED / ASSET_UNAVAILABLE`，两个真实连接争用相同 A6 前置修订，一方成功、一方 `WRITE_CONFLICT`。 |
| 相同证据主键竞争 | `b411b63d3cbb4391b4f6380ff42f7f75` | 两个真实写入连接争用同一键，一方成功、一方 MySQL 错误 `1062`。独立读回仅一条。 |

## 终态、保护与后续验收

保留两座隔离库及 19 张表。事实表终态 4 行合成数据，运行证据终态 7 行，分别为 `SUCCEEDED=2`、`DENIED=4`、`FAILED=1`。A6 与 A5 各有 2 条修订记录。其余逐表计数可查机器回执。10 个本批新建账号已执行 `ACCOUNT LOCK`，再次读取系统账号元数据确认全部为 `Y`。未操作既有应用账号或历史库，未执行删除、截断或清理。后续解锁、复用或清理需另行批准。

Git 分支 `master`，HEAD `3d27ff31fd0a236871c61c8bdc65f1e69a3e46cb`。本次只交付本报告及机器回执，未修改项目源码、既有迁移、依赖或部署，未执行 Git 写操作。

| 验收项 | 当前状态 |
|---|---|
| `BE08_RUNTIME_EVIDENCE_MYSQL` | `PASSED`。真实数据库追加、按 ID 独立读回、唯一竞争、回滚和写入失败关闭。 |
| `BE08_MYSQL_REAL` | `PASSED`。仅限批准的隔离 MySQL 子项，真实公开服务、隔离引用链、合成数据及最小权限。 |
| `BE08_ONTOP_REAL`、`C1_A5_C2_TECH_INTEGRATION`、`C1_A5_C2_INTEGRATION` | `BLOCKED / NOT_RUN`。待独立 G3-Ontop 许可、符合契约的 C2 入口及对应正式引用。 |
| `G1_EXTERNAL_DELIVERY` | `NOT_RECEIVED`。 |
| `BE08_G1_REAL_INTEGRATION`、`REVIEWER_AUTH_REAL_PROOF`、`B1_REVIEW_EVIDENCE_INTEGRATION` | `BLOCKED / NOT_RUN`。业务 G1 与专业审核时证明仍待正式交付。 |
| `META_DB_DEPLOYMENT`、`ABC_BACKEND_E2E` | `NOT_RUN`，各自独立授权与验收。 |

本阶段 A6 实库事件是 BE-08 合成引用链的验证证据。BE-07 的独立 A6 真库专项仍按其原有状态单列。S1 离线验收沿用最新报告。 [S1 执行报告](BE-08_s1_offline_execution_report_20261123.md)
