# R21 MySQL 升级失败保留源状态演练（2026-11-30）

## 目的

验证 schema8→9 outbox 迁移在版本切换阶段失败时：

- 源 schema8 body 与版本不被部分修改；
- schema8 outbox 业务状态仍可读取；
- 独立提交的 DDL 残留被显式识别，而不是错误宣称事务回滚；
- 成功迁移路径不回归。

## 故障注入

测试在隔离 MySQL 8.4 的 `cognara_fg_state` 上安装临时 trigger：

```sql
BEFORE UPDATE
IF NEW.schema_version = 9 THEN SIGNAL SQLSTATE '45000'
```

随后执行真实 `ApplyMySQLOutbox`。迁移已完成 plan、校验和目标表 DDL，
但在 schema version UPDATE 时失败。

## 验证

真实 MySQL 8.4.13：

```text
TestApplyMySQLOutboxCommitsSchema9                    PASS 11.57s
TestApplyMySQLOutboxVersionSwitchFailurePreservesSchema8 PASS 12.31s
package result                                        PASS 23.895s
```

失败路径确认：

- `schema_version` 仍为 8；
- root body 与执行前字节一致；
- root 中的 outbox 数据仍可读取；
- `cognara_fg_outbox` 目标表存在，符合 MySQL DDL 独立提交语义；
- 重新打开 runtime 仍能读取 schema8 状态。

无 MySQL 与 race：

```text
internal/platform/applications          PASS 0.911s
internal/platform/applications -race    PASS 2.515s
```

## 边界

- 该演练证明源数据/版本在事务阶段失败时保持 schema8；
- 不提供自动删除 DDL 残留或自动反向迁移；
- 生产升级必须按 runbook 显式检查残留、备份和回退版本；
- 未执行生产环境停机窗口、跨主机迁移、binlog 回退、告警或联合 UAT；
- R21 继续保持部分交付。
