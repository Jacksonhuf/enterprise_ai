# R20 真实 MySQL 8.4 schema8 矩阵（2026-11-30）

## 环境

- Docker Desktop 29.0.1；
- `mysql:8.4`，实测服务端 8.4.13；
- WSL Linux Go 1.27.4，`CGO_ENABLED=1`、`-tags=nomsgpack`；
- 测试通过宿主 TCP 端口进入隔离 MySQL 容器；
- DSN 使用 `tls=skip-verify` 仅用于隔离测试；
- `testsupport.MySQLDSN` 为每个测试创建独立随机数据库并在结束后删除。

未使用系统现有 MySQL 服务，也未连接生产数据库。

## 执行

默认烟雾：

```bash
COGNARA_REQUIRE_MYSQL_TESTS=1 \
COGNARA_TEST_MYSQL_DSN='<isolated-mysql-dsn>' \
go test -tags=nomsgpack -count=1 \
  -run TestR20Schema8RunbookDefaultSmoke \
  ./internal/platform/api -timeout 10m
```

结果：

```text
ok github.com/Tencent/WeKnora/internal/platform/api 28.018s
```

完整 R20 schema8 顶层矩阵：

```bash
COGNARA_REQUIRE_MYSQL_TESTS=1 \
COGNARA_TEST_MYSQL_DSN='<isolated-mysql-dsn>' \
go test -tags=nomsgpack -count=1 \
  -run R20Schema8 ./internal/platform/api -timeout 30m
```

## 结果

共执行 40 个顶层 `R20Schema8` 测试，39 个通过。唯一失败：

```text
TestR20Schema8TieredMessageLoadLoad
message load tier workers=32 elapsed=16.98351381s
tier workers=32 exceeded wall limit 15s
```

完整矩阵墙钟：887.374 秒。

该测试单独复跑仍失败：

```text
message load tier workers=32 elapsed=17.352846902s
```

说明当前 Docker Desktop + WSL + 宿主端口链路的本地测量稳定超过既定 15 秒门禁，
不是偶发抖动。没有修改阈值、没有跳过测试，也没有把本次测量登记为正式 SLO 通过。

## 已覆盖

- 双主机 Session rename/create/list、SSE replay 与进行中 turn。
- grants/settings/exceptions/application draft 双主机 CAS 和冲突。
- release check/publish、模板复制、授权撤销竞态。
- agent-chat 持久化、取消、上游超时和消息重放。
- 治理 usage/grants/exceptions/audit 并行读取。
- 32→64 阶梯消息和 usage 负载中的正确性检查。
- settings/public 写后读与混合烟雾。
- `/ready` 双主机和 SSE 提前断开恢复。

## 结论与边界

- 真实 MySQL 8.4 功能矩阵大部分通过；
- `TieredMessageLoadLoad` 的正式 15 秒容量门禁未通过，R20 继续保持开发中；
- 当前环境是 Docker Desktop 单容器，不是生产 MySQL 双实例、生产网络或容量集群；
- 不能据此宣称 R20 的正式 SLO、连接池、依赖故障和生产多实例验收完成；
- 需要团队确认测量环境和目标后重新定标/复测，不能单边放宽测试阈值。
