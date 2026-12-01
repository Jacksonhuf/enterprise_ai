# R13 隔离 MySQL Outbox 端到端门禁（2026-12-01）

## 环境

- MySQL 8.4.13 隔离容器；
- Go 1.26.0；
- `COGNARA_REQUIRE_MYSQL_TESTS=1`；
- schema9 临时测试库由测试创建并清理。

## 执行

执行仓库正式 harness：

```text
bash scripts/outbox-mysql-co-commit-worker-harness.sh
```

Windows 工作树中的脚本为 CRLF，WSL 执行时仅在 `/tmp` 生成 LF 副本，并将相对
工作目录替换为当前仓库绝对路径；不修改仓库脚本或产品代码。

覆盖：

- Turn 持久化与 audit/outbox 同事务；
- outbox worker 投递；
- peer mirror/reconcile；
- schema9 真实 MySQL 事务与幂等重试。

## 结果

```text
go test ./internal/platform/api
  TestMySQLTurnCoCommitOutboxWorkerE2E
  TestMySQLTurnCoCommitOutboxWorkerReconcileE2E
  TestTurnPersistCreatesAuditOutboxMySQLSchema9

ok  github.com/Tencent/WeKnora/internal/platform/api  73.335s
outbox mysql co-commit worker harness OK
```

## 边界

本结果证明单机隔离 MySQL 上的 schema9 co-commit、worker 与 reconcile 路径通过。
没有执行 D/E 远端生产回执、跨主机 worker 租约、生产网络故障、SLO 或联合 UAT；
R13 继续保持开发中，不把本地入库等同于远端已消费。
