# BE-05｜S2 真实 MySQL 持久化测试报告

执行日期：2026-11-20，北京时间。依据：项目负责人追加批准 A5 隔离库内的合成数据写入并保留结果。仅连接 MySQL `127.0.0.1:3306/ecp_a5_be05_test`，使用 `a5_be05_test@127.0.0.1`。此前迁移、账号创建和最小授权记录见 [S2 环境门禁报告](BE-05_s2_mysql_gate_20261120.md)；本轮未重做。

## 执行与结果

**`A5_CORE = PASSED`（S1 与 S2）：真实 MySQL 集成测试 1 项全过，pytest 退出码 `0`，耗时 0.47 秒，无失败或跳过。** 不代表真实 C1 引用闭环、生产 G1 或真实 Ontop 已验收。

| 验证 | 时间（北京时间） | 证据 |
|---|---|---|
| 只读前置检查 | 23:42:58 | MySQL 8.4.11；确认目标数据库、账号、无继承角色，授权与白名单一致。两张可见表为 InnoDB；列定义、主键、索引和外键与迁移相符。两表均为 0 行。 |
| 真实集成用例 | 23:42:58–23:42:59 | `test_real_append_read_race_and_rollback` PASSED。新建候选后跨连接读取；重复 ID 返回预期 `ALREADY_EXISTS`；并发在预期修订 1 上写入，恰一方成功到修订 2，另一方返回预期 `WRITE_CONFLICT`；修订 1 保持不变。事务内更新指针后尝试插入重复修订，失败回滚，重新读取的当前修订仍为 2。 |
| 独立只读后置检查 | 23:42:59 | 权限和结构复核通过。一个 `test-be05-` 前缀的合成 Mapping，只有两个同 ID 的快照（修订 1、2），当前指针为 2。保留记录。 |

| 表 | 测试前 | 测试后 |
|---|---:|---:|
| `a5_mapping` | 0 | 1 |
| `a5_mapping_revision` | 0 | 2 |

本轮未出现非预期权限、事务或并发问题。负例中的重复键和写冲突是通过条件，不是测试失败。合成候选使用标记为 `TEST_FIXTURE` 的 B1/C1 和策略输入，不写 B1/C1 表或实际业务事实。

## 真实命令和证据位置

在仓库根执行。助手用本地隐藏输入取得测试密码，只注入 pytest 子进程环境；不持久化凭据、不在命令行或报告中显示。子进程环境：`PYTHONPATH=backend/src`（实际解析为绝对路径）、`PYTHON_DOTENV_DISABLED=1`、`A5_MYSQL_L2=1`、`B1_MYSQL_L2=0`、`C1_MYSQL_L2=0`、`A5_MYSQL_USER=a5_be05_test`，清空 `PYTEST_ADDOPTS`。

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --tb=short backend/tests/integration/test_a5_mysql.py
```

脱敏状态：`.venv/be05-s2-integration-1795189320418.status`，助手末态 `FINAL PASSED`。未执行 DDL、账号变更、`DROP`、`TRUNCATE`、`DELETE` 或清理。未连接其他业务库、Neo4j 或 Ontop；未更改 BE-03/BE-04 源码、清单、数据或图。测试前后 B1 TTL 1.1.0 SHA-256 均为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`。本轮只新增此报告，无 Git 提交、推送或清理。

## 下一阶段门槛

- **C1 真实资源登记：BLOCKED。** 确认正式平台元数据库、C1 迁移状态、可信登记身份与权限、安全 `credential_ref` 和两组 11 表的定位/列类型快照；另批后只走 C1 公共服务登记，获取真实 `resource_id`，并形成可授权读取的 A5 修订。不使用隔离测试 ID 或 BE-04 离线 ID 替代。
- **Ontop A/B：NOT_RUN。** 独立 G2-ONTOP 授权前不启动。需要已授权的两套 A5 候选修订、B1 TTL 1.1.0、C1 来源快照、两套仅对指定表有 `SELECT` 权限的本机 JDBC 账号、仓库外受保护的配置，并在获准执行环境确认 Ontop 5.5.0 / Java / JDBC 驱动与 `validate/query`（S0 沙箱内 CLI 帮助启动失败）。如改为只做独立组件 PoC 而非正式 C1 闭环，替代来源须另批并单独标记。

**S2 已完成，停在 S3 前，等待验收和进一步授权。**
