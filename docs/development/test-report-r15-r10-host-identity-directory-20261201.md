# R15 + R10 + R09 正式宿主真实租户目录、轮换密钥与退出撤销联调报告（2026-12-01）

## 1. 背景与解决缺口

在 R15 正式 DI 容器装配（`RegisterFormalPlatformFromEnv`）中，此前 `Server.IdentityDirectory`、`Server.RevocationChecker` 与 `Server.PreviousSigningKeys` 均未注入，导致真实 `cmd/server` 二进制在 `COGNARA_FORMAL_ENABLED=true` 启动时：
- `/api/v1/cognitive/governance/users` 与 `/groups` 返回空列表，无法对真实 WeKnora 租户成员与角色组执行授权；
- 无法响应成员角色即时变更或账号停用（fail-closed）；
- `POST /api/v1/cognitive/logout` 返回 `revoked: false`，无法吊销已有委托令牌；
- 缺少 `COGNARA_PREVIOUS_SIGNING_KEYS`（R09 委托签名密钥轮换）与 `COGNARA_IDENTITY_DIR_URL`（R10 外部企业目录 HTTP 接入）的环境配置与启动期 fail-closed 校验。

## 2. 本轮变更内容

1. **WeKnora 租户身份目录适配器**（`backend/platform/internal/platform/api/host_identity_directory.go`）：
   - 实现 `governance.IdentityDirectory` 接口（`HostIdentityDirectory`），由 WeKnora DI 容器直接注入 `interfaces.TenantMemberRepository` 与 `interfaces.UserRepository`。
   - 严格按正整数 `tenantID` 隔离，跨租户查询直接拒绝；任一仓储返回错误时 fail-closed 返回 error（触发 503，绝不降级为空列表或演示目录）。
   - 用户停用（`!user.IsActive`）或成员非激活（`member.Status != active`）时即时返回 `DISABLED` 且清空组集合；角色实时映射为 4 个租户内组（`tenant-members`、`tenant-admins`、`tenant-builders`、`tenant-viewers`），显式拒绝演示组 `"all-users"`。
2. **正式宿主 DI 装配与环境校验增强**（`backend/platform/internal/platform/api/formal_host_wiring.go`）：
   - `parseFormalPlatformConfig` / `Validate` 新增并 fail-closed 校验：
     - `COGNARA_PREVIOUS_SIGNING_KEYS`（逗号分隔、禁止空段、每把密钥至少 16 字节）→ `Server.PreviousSigningKeys`；
     - `COGNARA_IDENTITY_DIR_URL` / `COGNARA_IDENTITY_DIR_TOKEN` / `COGNARA_IDENTITY_DIR_ALLOW_INSECURE_HTTP`（默认强制 HTTPS）→ `governance.NewHTTPIdentityDirectory`；
     - `COGNARA_AUTH_PROVIDER_NAME`、`COGNARA_SSO_LOGIN_URL`（仅允许 `http`/`https`）。
   - `RegisterFormalPlatform` 自动优先使用外部 HTTP 目录，未配置外部 URL 时自动装配 WeKnora `HostIdentityDirectory`；同时注入 `governance.NewRevocationList()` 作为 `Server.RevocationChecker`。
3. **专项单测与真实 `cmd/server` 端到端门禁**：
   - 新增 `backend/platform/internal/platform/api/host_identity_directory_test.go`（5 组测试：租户隔离/角色组映射/实时停用、仓储错误 fail-closed、环境校验矩阵、DI 装配实时提权授权+停用 401+轮换密钥 `introspect`+退出撤销、外部 HTTP 目录优先级覆盖）。
   - 扩展 `scripts/check-weknora-host-session.py`（`--formal-env`）：验证真实 `cmd/server` 二进制对不安全 `COGNARA_IDENTITY_DIR_URL` 的 fail-closed 拒绝启动、`/api/v1/cognitive/auth-mode`（`shared_sso` / `demo_identities_enabled=false`）、租户隔离的 `/governance/users` 与 `/governance/groups`、拒绝 `"all-users"` 授权（400）与接受真实 `"tenant-members"` 组授权（200）、以及 `POST /api/v1/cognitive/logout` 返回 `logged_out=true, revoked=true`。

## 3. 实测验证结果

| 验证项 | 命令 | 结果 |
|---|---|---|
| 新增目录与正式宿主装配竞态测试 | `cd backend/platform && go test -tags=nomsgpack -race -count=1 -v -run '^Test(HostIdentityDirectory\|FormalPlatformConfigEnvDirectory\|RegisterFormalPlatform\|FormalPlatform\|HostBrowserIdentityResolver)' ./internal/platform/api` | 9/9 PASS（1.665s） |
| 平台 Go 全量竞态回归（API / Governance / Adapters / Router） | `cd backend/platform && go test -tags=nomsgpack -race -count=1 ./internal/platform/api ./internal/platform/governance ./internal/platform/adapters/... ./internal/router` | 全包 PASS（API 210.068s / Gov 1.349s / Host 1.014s / Runtime 4.094s / Router 3.288s） |
| 真实 `cmd/server` 正式环境实跑门禁 | `make check-host-formal-live` | PASS（含 fail-closed 启动拒绝、auth-mode、users/groups 隔离、真实组授权、退出撤销、SQLite 重启持久化） |
| 正式宿主编译、Session 与 F/G 夹具回归 | `make check-host-compile && make check-host-session && make check-host-session-live-fg` | 全通过 |

## 4. 仍未关闭的边界

- 当前 `RevocationChecker` 为单进程内存实现（`governance.NewRevocationList()`）；多实例生产部署需接入共享存储（MySQL/Redis）同步吊销位点。
- 真实企业 IdP/OIDC JWKS、多实例共享 MySQL + TLS 与联合 UAT 仍待外部环境与 R22 联合验收。
