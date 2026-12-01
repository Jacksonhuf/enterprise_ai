# R20/R13 隔离 MySQL 8.4 全量回归与双主机 Soak 竞态修复（2026-12-01）

## 目标

在本机隔离 MySQL 8.4.13 上重跑 MySQL 依赖的 Go 门禁，确认 R05–R08 应用域、R13 outbox 同事务、R20 API 域以及整个 `internal/platform` 竞态套件在真实 MySQL 下通过，并修复执行中暴露的一项测试竞态。

## 环境

- Ubuntu 24.04，无 Docker，无 systemd；MySQL 8.4.13 由官方 `mysql-server_8.4.13-1ubuntu24.04_amd64.deb-bundle` 安装，以前台 `mysqld` 运行在 `127.0.0.1:3306`；
- 测试账号使用 `caching_sha2_password`，经 TLS 连接；密码仅存在于本机测试环境变量中，不写入仓库；
- Go 1.26.0，CGO 启用；
- 与 CI 相同的 `COGNARA_REQUIRE_MYSQL_TESTS=1`，未设置跳过；
- 按 `.github/workflows/fg-validation.yml` 构建 12 个 `cognara-*` 测试二进制并通过 `COGNARA_TEST_*_BINARY` 传入。

## 执行与结果

```text
scripts/outbox-mysql-co-commit-worker-harness.sh
  TestMySQLTurnCoCommitOutboxWorkerE2E
  TestMySQLTurnCoCommitOutboxWorkerReconcileE2E
  TestTurnPersistCreatesAuditOutboxMySQLSchema9
  ok internal/platform/api                                  8.735s
  outbox mysql co-commit worker harness OK

go test -race ./internal/platform/applications/           ok  108.677s

go test -race ./internal/platform/api/   (修复前)          FAIL  217.497s
  TestMySQLDualHostOutboxWorkerLeaseSoak: race detected during execution of test
go test -race -count=3 -run TestMySQLDualHostOutboxWorkerLeaseSoak   ok  11.068s
go test -race ./internal/platform/api/   (修复后)          ok  213.381s

go test -race ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
  10 个包全部 ok，退出码 0，耗时约 330s
```

## 竞态发现与修复

`TestMySQLDualHostOutboxWorkerLeaseSoak` 的轮询循环直接读取 `hostA.workerState.skippedTicks`、`lastDelivered` 等字段，而 worker 协程在 `noteOutboxWorkerSkip`/`noteOutboxWorkerTick` 中以 `workerState.mu` 写入同一字段。生产写入路径已加锁，竞态只出现在测试读取端。

修复：测试改用既有的带锁只读快照 `outboxWorkerSnapshot()` 读取 `skipped_ticks` 与 `last_tick_delivered`。未修改生产代码，也未改变断言语义。

## 边界

- 证据来自单机隔离 MySQL 8.4，不是生产 MySQL、跨主机或多实例环境；
- 未覆盖 D/E 远端生产回执、真实网络故障、SLO 或联合 UAT；
- R13、R20 仍保持开发中，本报告不把本地通过等同于生产验收；
- `F-G validation` 在 `main` 上的既有失败（D/E `ontoexec` fixture）未在本次范围内处理。
