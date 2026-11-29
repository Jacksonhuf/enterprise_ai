# R21 MySQL 全量备份与 binlog PITR 演练（2026-11-30）

## 目的

补足 R21 此前只有应用级逻辑快照、没有 MySQL 全量备份和 binlog 时间点恢复
证据的缺口。本轮在隔离 MySQL 8.4 上验证：

- 事务一致性全量备份；
- 备份点之后的 binlog 追加；
- 原库丢失后从全量备份恢复；
- 按起止坐标回放 binlog；
- 截止坐标后的写入不被恢复。

## 实现

新增：

```text
scripts/rehearse-mysql-pitr.py
make rehearse-mysql-pitr
```

流程：

1. 启动带 `--log-bin`、ROW 格式的唯一 MySQL 8.4 容器；
2. 创建事务表并写 `before_backup`；
3. 使用 `mysqldump --single-transaction --source-data=2` 生成全量备份；
4. 从 dump 元数据读取 binlog 文件与起始坐标；
5. 写 `after_backup` 并记录停止坐标；
6. 再写 `after_cutoff`，验证该写入必须被恢复窗口排除；
7. 删除并重建原库，恢复全量备份；
8. 用 mysqlbinlog 按坐标生成 BINLOG 回放流并通过 stdin 执行；
9. 校验恢复后仅包含备份点和截止坐标前的记录；
10. 无论成功或失败，仅停止本脚本创建且镜像为 `mysql:8.4` 的唯一容器。

脚本对命令错误统一脱敏，不输出数据库密码。

## 验证结果

隔离 MySQL 8.4.13 连续三次通过：

```text
status=PASS
backup_format=mysqldump_single_transaction
start_position=158
stop_position=467
restored_rows=2
excluded_after_cutoff=true
duration=16.0–21.7s
```

可复现入口：

```bash
make rehearse-mysql-pitr
```

附加检查：

```text
python3 -m py_compile scripts/rehearse-mysql-pitr.py  PASS
git diff --check                                      PASS
```

## 边界

- 证明隔离单实例 MySQL 的 mysqldump 全量备份与 binlog PITR 机制；
- 不证明生产备份窗口、对象存储、加密、保留策略、跨主机恢复、故障切换或备份告警；
- RPO/RTO 目标仍需团队确认后，在目标生产环境实测；
- 当前使用 WSL 宿主 MySQL 8.0.46 `mysqlbinlog` 读取 MySQL 8.4 binlog，
  并校验 BINLOG 回放流可执行；生产工具版本应与目标服务端统一；
- R21 继续保持部分交付。
