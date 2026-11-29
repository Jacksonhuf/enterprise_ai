# R21 本机SQLite与关键JSON状态恢复演练报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮在临时目录中对D/E平台SQLite库和关键JSON状态执行真实备份与恢复演练，不接触
生产数据库、现有数据目录或外部系统。目标是为R21提供本地可重复补充证据，不替代
MySQL/RPO/RTO生产验收。

依据：

- R21要求数据库备份、恢复和升级失败演练证据。
- 备份必须保存已提交的一致数据，并能发现损坏副本。
- SQLite夹具只证明当前开发存储机制。

## 2. 演练行为

- 初始化临时平台库并写入任务、执行与证据记录。
- 使用SQLite在线backup API生成独立备份，计算SHA-256。
- 对备份执行`PRAGMA integrity_check`，结果为ok。
- 修改源库任务状态并删除证据，模拟源库后续变化/故障。
- 从备份恢复到新临时库，重启读路径后恢复原任务SUCCESS状态和证据摘要。
- 平台库与集成业务SQLite分别备份；删除平台任务和业务订单后，可分别恢复到新库，
  并同时验证任务状态与SO1003业务订单存在。
- 损坏备份在恢复前被integrity_check拒绝，源库保持可用。
- 对完成缓存、context receipt和event outbox生成带SHA-256 manifest的本地快照；
  删除原文件后从快照恢复，并验证完成结果、回执和事件身份。
- JSON恢复先校验manifest中全部文件哈希，全部通过后才复制；损坏快照不会部分覆盖
  目标状态。
- 所有连接显式关闭，临时目录在Windows上可清理。

## 3. 验证

新增5个unittest：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_r21_platform_db_backup_restore tests.test_fg_platform_database_health
```

SQLite/关键JSON恢复、平台库健康与业务库健康专项9项通过。

完整非pytest回归：

```text
82个测试文件
323/323通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时34.580秒、35.684秒、33.652秒。

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- 本演练只覆盖本地SQLite与JSON文件快照，不证明MySQL物理/逻辑备份、binlog/PITR、
  主从或云备份。
- JSON快照包含主体/事件等本地运行状态，实际运维备份必须按敏感数据权限保护。
- 恢复按顺序复制SQLite和JSON快照，不是跨存储原子恢复；崩溃中断仍可能导致版本不一致。
- 未定标RPO/RTO，不做恢复时长达标结论。
- 未执行生产升级失败回退、TLS/代理、多实例或联合UAT。
- R21继续保持部分交付。
