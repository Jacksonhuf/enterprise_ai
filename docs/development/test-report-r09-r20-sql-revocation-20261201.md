# R09 + R10 + R15 + R20 共享 SQL 跨实例令牌撤销与重启持久化联调报告（2026-12-01）

## 1. 背景与解决缺口

此前 `RegisterFormalPlatform` 默认注入的 `governance.NewRevocationList()` 为单进程内存映射：
- 多实例部署下，用户在实例 A 调用 `POST /api/v1/cognitive/logout` 后，实例 B 仍会接受已退出主体的未过期 JWT 或委托令牌；
- 单实例重启后，内存吊销状态丢失，已退出但尚未过期的令牌在重启后重新生效；
- 原 `TokenRevoker` 接口无错误返回，数据库故障时无法让退出接口 fail-closed。

## 2. 本轮变更内容

1. **共享 SQL 令牌撤销存储与显式迁移分离**（`backend/platform/internal/platform/governance/sql_revocation.go`、`backend/platform/cmd/cognara-migrate-revocations/main.go`）：
   - 新增 `PersistentTokenRevoker`（`RevokeTokenContext` / `RevokeSubjectBeforeContext`）与 `SQLRevocationStore`（同时实现 `RevocationChecker`、`PersistentTokenRevoker`、`TokenRevoker`）。
   - 支持 SQLite、MySQL（`InnoDB` + `utf8mb4_bin`）、PostgreSQL 三种方言的正交表 `cognara_fg_revocations`（三列复合主键 `(kind, tenant_id, revocation_key)`，避免 `\x00` 字符与租户键拼接冲突，不改动既有 `cognara_fg_state` 或 schema3–9 业务表）。
   - **严格遵循显式迁移纪律（无启动期自动 DDL）**：DDL 仅由显式函数 `MigrateSQLRevocationSchema` 与独立运维 CLI `cmd/cognara-migrate-revocations`（支持 `--driver=sqlite|mysql|postgres`、`--check` 只读校验、`--apply` 幂等建表并复核）执行；普通应用启动路径 `NewSQLRevocationStore` 仅执行只读 `ValidateSQLRevocationSchema`（校验表存在、MySQL `InnoDB` 引擎与 5 个必需列），未迁移时 fail-closed 拒绝启动且不自动建表。
   - 原子 upsert 保证：主体退出截断时间单调递增（并发或乱序写入永不回退）；永久 JTI 撤销（`cutoff_unix_ns = 0`）永不被有限过期时间弱化；`PruneExpiredContext` 仅清理已过期的有限 JTI，保留永久 JTI 与全部主体截断位点。
   - 读写双向 fail-closed：数据库错误时 `IsRevoked` 返回 error 触发 401/inactive，写入错误向上返回。
2. **Store 句柄暴露、退出接口 fail-closed 与正式宿主接线**：
   - `backend/platform/internal/platform/applications/model.go` 新增 `Store.SQLDB() (*sql.DB, string)`（兼容 SQLite 空方言归一化为 `"sqlite"`）。
   - `backend/platform/internal/platform/api/auth.go` 更新 `Server.logout`：当 `RevocationChecker` 实现 `PersistentTokenRevoker` 且持久化失败时，记录 `identity.logout` 失败审计并返回 `503 CAPABILITY_UNAVAILABLE`，不再伪报 `revoked: true`。
   - `backend/platform/internal/platform/api/formal_host_wiring.go` 在 `RegisterFormalPlatform` 中通过 `openFormalRevocationChecker` 为 SQL 后端装配 `SQLRevocationStore`（未执行显式迁移时在启动阶段即 fail-closed 报错并提示运行 `cognara-migrate-revocations`；非 SQL 后端回退 `RevocationList`）。
3. **专项测试与真实 `cmd/server` 重启门禁**：
   - 新增 `backend/platform/cmd/cognara-migrate-revocations/main_test.go`：覆盖 SQLite 与真实隔离 MySQL 8.4 的未迁移 `--check` 失败（零建表）→ `--apply` 幂等建表 → 复核 `--check` 通过。
   - 新增 `backend/platform/internal/platform/governance/sql_revocation_test.go`：SQLite/MySQL 未迁移启动 fail-closed（零建表）+ 显式迁移后生命周期/双句柄/重启/并发竞态/过期清理/闭库 fail-closed + 真实隔离 MySQL 8.4 双连接单调截断与清理。
   - 新增 `backend/platform/internal/platform/api/sql_revocation_integration_test.go` 与 `TestFormalPlatformFailsClosedWithoutExplicitRevocationMigration`：未迁移 fail-closed（零建表）+ 双 HTTP 实例共享 SQLite 及双 HTTP 实例共享真实隔离 MySQL 8.4（实例 A 退出 → 实例 B 立即拒绝 JWT `/me`、`/internal/v1/identity/introspect` 与 `/internal/v1/authorization/check` → 退出后新签 JWT 双实例通过 → 重启实例 C 仍拒绝旧令牌 → 闭库后 `logout` 返回 `503` 且 `introspect`/`/me` fail-closed）。
   - 扩展 `Makefile`（`check-host-formal-live`、`check`、`check-postgres`）与 `scripts/check-weknora-host-session.py`（`--formal-env`）：真实 `cmd/server` 首先验证未迁移 SQLite 启动拒绝且不自动建表，再显式执行 `cognara-migrate-revocations --apply` 与 `--check`，随后验证 `COGNARA_PREVIOUS_SIGNING_KEYS` 签发委托在退出前 `active=true`、退出后 `active=false`，并在停止重启 `server-2` 后依然保持 `active=false`。

## 3. 实测验证结果

| 验证项 | 命令 | 结果 |
|---|---|---|
| 显式迁移 CLI 单测（SQLite + 真实隔离 MySQL 8.4） | `cd backend/platform && go test -tags=nomsgpack -race -count=1 -v ./cmd/cognara-migrate-revocations` | 2/2 PASS（含实时隔离 MySQL 8.4） |
| 共享 SQL 撤销单测（SQLite + 真实隔离 MySQL 8.4） | `cd backend/platform && go test -tags=nomsgpack -race -count=1 -v -run 'TestSQLRevocation' ./internal/platform/governance` | 2/2 PASS（含未迁移 fail-closed 与实时隔离 MySQL 8.4） |
| 双实例 HTTP 撤销联调（SQLite + 真实隔离 MySQL 8.4）与 R09/R10/R15 回归 | `cd backend/platform && go test -tags=nomsgpack -race -count=1 -v -run '^Test(DualInstanceSQLRevocation\|HostIdentityDirectory\|RegisterFormalPlatform\|FormalPlatform\|R09\|R10)' ./internal/platform/api` | 16/16 PASS（2.200s） |
| 平台全量 `-race` 回归 | `cd backend/platform && GOGC=30 GOMAXPROCS=2 go test -tags=nomsgpack -p 1 -race ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications ./cmd/cognara-migrate-revocations` | 全通过 |
| 真实 `cmd/server` 未迁移拒启 + 显式迁移 + 重启持久化撤销门禁 | `make check-host-formal-live` | PASS（含未迁移 fail-closed 零建表、显式迁移及轮换密钥委托跨重启持续吊销） |
| 正式宿主编译、Session 与 F/G 夹具门禁 | `make check-host-compile && make check-host-session && make check-host-session-live-fg` | 全通过 |

## 4. 仍未关闭的边界

- 定时后台清理已过期 JTI（`PruneExpiredContext`）尚未挂入周期任务调度，可按生产流量决定挂入后台 worker 或运维定时任务。
- 真实企业 IdP/OIDC JWKS、跨主机生产网络/TLS 与联合 UAT 仍待外部环境与 R22 联合验收。
