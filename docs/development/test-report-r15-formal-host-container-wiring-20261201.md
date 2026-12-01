# R15 上游 Go 主宿主正式容器装配与路由隔离测试报告（2026-12-01）

## 1. 范围与变更摘要

本次变更在固定上游 WeKnora 宿主版本（`cbdcebabf48c5ee2d6868b370326aa8341703f62`）上补齐正式 DI 容器装配、全量 `/api/v1/cognitive/*` 路由挂载与原生 Session/消息防泄漏守卫，不复制第二套 Runtime，也不修改受 `.gitignore` 忽略的上游源码直接入库：

1. **正式容器与身份桥接**（`backend/platform/internal/platform/api/formal_host_wiring.go`、`formal_host_wiring_test.go`）
   - `HostBrowserIdentityResolver(defaultScope)`：仅接受上游认证中间件注入的 `types.PrincipalWebUser` 及非零 `TenantID`；拒绝缺失主体、API Key / IM / Embed 主体；按 `IsSystemAdmin || TenantRoleOwner || TenantRoleAdmin -> admin`、`TenantRoleContributor -> engineer`、`TenantRoleViewer / 缺省 -> user` 失败关闭映射。
   - `FormalPlatformConfigFromEnv()` / `FormalPlatformConfig.Validate()`：`COGNARA_FORMAL_ENABLED` 未设置或为 `false/0` 时保持无副作用默认行为；启用时强制校验 `COGNARA_STORE_DRIVER`（`sqlite`/`json`/`mysql`/`postgres`）及对应路径/DSN、`COGNARA_COGNITIVE_URL`（有效 `http`/`https`）、`COGNARA_SERVICE_TOKEN` 非空、`COGNARA_SIGNING_KEY` 长度 ≥ 16 字节，并强制 `AllowDemoIdentities = false`。
   - `RegisterFormalPlatformFromEnv(container)`：通过 `dig.Container` 提供 `*host.ApplicationSessions`，将存储关闭、Outbox Worker 停止与可选独立内部回调服务（`COGNARA_INTERNAL_LISTEN_ADDR`，承载 `/internal/v1/*`）优雅停机统一注册至 `interfaces.ResourceCleaner`。
2. **原生 Session/消息防泄漏守卫与全量 `/api/v1/cognitive/*` 路由**（`backend/platform/internal/platform/adapters/host/session.go`、`session_test.go`、`patches/weknora/cbdcebab-r15-z-formal-platform-wiring.patch`、`scripts/import-source.py`）
   - 新增 `IsCognitiveSessionID` 与 `RequireNativeSessionParam(param)`。
   - 为 `DELETE /messages/:session_id/:id`、`GET/PUT /sessions/:id/host-approval-mode`、`DELETE /sessions/:id`、`DELETE /sessions/:id/messages`、`POST /sessions/:session_id/generate_title`、`POST /sessions/:session_id/fork`、`POST /sessions/:session_id/rewind`、`POST /sessions/:session_id/pin`、`DELETE /sessions/:id/pin` 全部增加 `session_<24hex>` 拒绝守卫（HTTP 503，错误码 `1008`，不进入原生处理器）。
   - 将原仅挂载单条 `POST /cognitive/apps/:app_id/sessions` 的路由扩展为 `/api/v1/cognitive/*path`（`GET`/`POST`/`PUT`/`DELETE`），统一接入 `g.apiKeyGroup(r.Group("/cognitive", g.Viewer()), apiKeyChat(apiKeyFullAccess()))`，未配置时全量失败关闭为 503。
   - 在 `cmd/server/main.go` 容器构造后调用 `platformapi.RegisterFormalPlatformFromEnv(c)`，并在 `scripts/import-source.py` 中补充 `cbdcebab-r15-session-routing.patch` 与 `cbdcebab-r15-z-formal-platform-wiring.patch` 的幂等后置条件。
3. **真实 `cmd/server` 二进制端到端冒烟门禁**（`scripts/check-weknora-host-session.py`、`Makefile` 新增 `check-host-formal-live`）
   - 覆盖真实生产二进制在默认未配置模式与 `COGNARA_FORMAL_ENABLED=true` 正式装配模式下的启动、鉴权、路由隔离、跨租户隔离、独立内部回调鉴权及 SQLite 重启持久化。

## 2. 执行命令与结果

| 检查项 | 命令 | 结果 |
| --- | --- | --- |
| 补丁反向/正向应用与幂等性 | `git apply --reverse ... cbdcebab-r15-z-formal-platform-wiring.patch && python3 scripts/import-source.py && python3 scripts/import-source.py` | **PASS**（首次应用成功，二次执行后置条件全部成立） |
| Host 适配器与正式容器单测（`-race`） | `cd backend/platform && go test -race -count=1 ./internal/platform/adapters/host/... && go test -race -count=1 -run 'Test(FormalSessionHandler\|HostBrowserIdentityResolver\|ParseFormalPlatformConfig\|RegisterFormalPlatform\|FormalPlatformInternalCallbackListener)' ./internal/platform/api/...` | **PASS** |
| 上游 Router RBAC 策略自检与 Session 回归 | `cd backend/platform && go test -tags=nomsgpack -count=1 ./internal/router/... ./internal/handler/session` | **PASS**（`internal/router` 1.35s、`internal/handler/session` 3.34s） |
| 宿主编译与 Service 回归门禁 | `make check-host-compile && make check-host-session` | **PASS** |
| 真实 `cmd/server` 生产二进制联调门禁（默认 fail-closed + `COGNARA_FORMAL_ENABLED=true`） | `make check-host-formal-live` | **PASS**（含无效 `COGNARA_SIGNING_KEY` 启动即拒、`/cognitive/me` 角色映射、`governance/audit`、`apps` 跨租户隔离、原生变更路由拒绝 `session_<24hex>`、独立 `/internal/v1/outbox-metrics` 401/200 鉴权与 SQLite 重启恢复） |
| F/G 注入宿主 SSE + 重启持久化门禁 | `make check-host-session-live-fg` | **PASS**（新增 `/cognitive/me`、`/cognitive/apps`、未知 `session_<24hex>` 404 不降级原生与全部原生变更路由 503 验证） |
| 平台全量 Go `-race` 回归 | `cd backend/platform && GOGC=30 GOMAXPROCS=2 go test -tags=nomsgpack -p 1 -race ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications` | 除主干已知未合入的 R20 `TestMySQLDualHostOutboxWorkerLeaseSoak`（已在 [PR #355](https://github.com/Jacksonhuf/enterprise_ai/pull/355) 修复）外，其余全部包与用例 **PASS** |
| 实现状态元数据校验 | `make validate-fg-ae-status` | **PASS**（13 local routes, 5 non-local operations） |

## 3. 边界与未完成说明

- 本轮已在临时 SQLite 环境下完成真实 `cmd/server` 二进制的正式 DI 装配、路由、身份映射、跨租户隔离、独立内部回调监听与重启持久化验证。
- 真实外部 A/B/C 服务、生产 MySQL 集群、TLS 与多实例高可用联合验收仍属于 R22 联合 UAT 范围，本报告不将其宣称为已生产验收。
