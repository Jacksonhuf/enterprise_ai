# R10 真实登录 / 用户 / 组 / 角色接入测试报告（2026-12-01）

## 1. 任务目标与范围

本轮针对台账 **R10（P0，真实登录/用户/组/角色接入）** 补齐前后端共享身份源、租户用户/组/角色目录、实时组变更授权生效、无演示列表泄漏及退出服务端撤销与本地清理闭环。

对应验收条目逐项覆盖：
1. **使用共享身份源**：新增 `governance.IdentityDirectory` 接口、`MemoryIdentityDirectory` 与 `HTTPIdentityDirectory`（默认强制 HTTPS、1 MiB 响应上限、租户校验、`X-Tenant-ID` 与 Bearer 鉴权、异常 fail-closed）；新增公开 `GET /api/v1/cognitive/auth-mode` 告知前端当前处于 `shared_sso`、`demo` 还是 `unconfigured`。
2. **过期 / 错 `aud` / 跨租户 / 撤销拒绝**：`JWTBrowserIdentityResolver` 解析 `groups` 与 `jti`，并在配置 `Directory` 时实时核验用户归属租户与启用状态；缺失、停用、跨租户或目录故障一律 fail-closed（`401` / `503`）。
3. **组变化影响授权**：`Server.canUse` / `canUseContext` 经 `effectiveGroups` 实时查询 `IdentityDirectory`（或 principal 的 `Groups`），移除了隐式 `"all-users"` 回退；成员加组、移组或用户组停用立即影响应用列表可见性与会话创建，无需等待 JWT 过期或重签。
4. **UI 不把演示固定列表当真实身份**：
   - `Login.vue` 启动时查询 `/api/v1/cognitive/auth-mode`，在 `shared_sso` 模式下只渲染共享身份/SSO 登录并隐藏演示账户选择器；在 `unconfigured` 或探测失败时 fail-closed；仅在服务端明确返回 `demo` 时渲染本地验证账户。
   - `Governance.vue` 动态拉取 `/governance/users` 与 `/governance/groups` 构建授权主体选项及名称映射，移除硬编码的 `demo-user`、`demo-engineer`、`demo-admin`、`all-users`。
   - `App.vue` 仅在 `demo` 模式显示“演示企业”，在 `shared_sso` 模式显示 `企业 #<tenant_id>`。
5. **退出清理**：新增 `POST /api/v1/cognitive/logout`（通过 `governance.TokenRevoker` 撤销当前 `jti` 及主体退出时间前的令牌并写入 `identity.logout` 审计）；前端退出调用 `auth.signOut()` 向后端申请撤销，并立即清空 `sessionStorage` 令牌、`localStorage` 演示标识、最近访问应用缓存及侧栏会话状态。

## 2. 变更清单

### 后端 (`backend/platform/internal/platform/`)
- `governance/identity.go`：`Principal` 新增 `Groups`、`TokenID`，新增 `HasGroup`；租户 42 演示账户显式声明 `Groups: []string{"all-users"}`。
- `governance/directory.go`（新增）：`DirectoryUser` / `DirectoryGroup` / `DirectoryRole`、`IdentityDirectory`、`MemoryIdentityDirectory`、`HTTPIdentityDirectory`。
- `governance/jwt_identity.go`：新增 `TokenRevoker`、`JWTConfig.GroupsClaim` / `Directory`、`optionalStringSliceClaim` 与实时目录同步。
- `api/auth.go`（新增）：`GET /api/v1/cognitive/auth-mode` 与 `POST /api/v1/cognitive/logout`。
- `api/server.go`：`Server` 接入 `IdentityDirectory`、`AuthProviderName`、`AuthLoginURL`、`Now`；`browserPrincipal` 实时核验目录启用态；`canUse` / `canUseContext` 使用 `effectiveGroups` 并移除隐式 `"all-users"`。
- `api/governance.go`：`governanceList`（`users`/`groups`/`roles`）与 `createGrant`（`USER`/`GROUP`）接入 `IdentityDirectory`，在 `shared_sso` 且无目录时 fail-closed 且零演示数据泄漏。
- `api/formal_session_handler_test.go`：更新宿主主体验证夹具显式携带 `Groups: []string{"all-users"}`。
- 新增测试：`governance/directory_test.go`、`api/r10_shared_identity_test.go`。

### 前端 (`frontend/src/cognara/`)
- `types.ts`、`api.ts`、`recentApplications.ts`、`stores/auth.ts`：新增认证模式类型、会话级令牌存储（`sessionStorage`）、`fetchAuthMode` / `logoutRemote` / `clearCredentials` / `clearRecentApplications`、`loadAuthMode` / `loginWithToken` / `signOut`。
- `governanceSubjects.ts`（新增）：目录主体过滤、下拉选项构建与显示标签解析。
- `views/Login.vue`、`views/Governance.vue`、`App.vue`：按服务端认证模式切换登录界面、动态目录主体授权抽屉、退出清理与租户展示。
- 新增测试：`authModeAndLogout.test.ts`、`governanceSubjects.test.ts`。

## 3. 测试执行与结果

| 检查项 | 命令 | 结果 |
|---|---|---|
| Go governance / connectors 竞态测试 | `go test -race ./internal/platform/governance/... ./internal/platform/connectors/...` | 通过 |
| Go R09/R10 专项 3 轮确定性竞态测试 | `go test -v -race -count=3 ./internal/platform/api/... -run "TestR(09\|10)"` | 3/3 通过 |
| Go 身份/治理/会话/设置回归 | `go test -race -run "^Test(R09\|R10\|HostBrowserIdentity\|DemoIdentity\|FormalSession\|Governance\|SettingsScope\|Auth)" ./internal/platform/api/...` | 通过 |
| R02 验收矩阵校验 | `python3 scripts/validate-r02-page-api-acceptance-matrix.py docs/development/fixtures/r02-page-api-acceptance-matrix-v1.45.json` | 通过（17 设计条目、50 R18 slug、24 唯一 API） |
| 前端静态门禁 + 单元测试 | `npm run test:cognara` | 通过（13 项静态门禁 + 172/172 单元测试） |
| 前端 TypeScript 类型检查 | `npm run type-check` | 通过 |
| 前端生产构建 + 包体积预算 | `npm run build && npm run check:cognara-bundle` | 通过 |
| 真实 Chromium R10 端到端验证 | 对 `vite preview` 生产构建执行 Playwright Chromium 验证，覆盖 `shared_sso`（拒绝无效令牌、有效令牌登录仅存 `sessionStorage`、租户标签无演示字样、治理新增授权仅含目录主体、退出触发 `/logout` 撤销并清空全部本地缓存、已撤销令牌重用被拒）、`unconfigured` fail-closed、`demo` 本地验证流 | 通过（`R10_BROWSER_E2E_OK`） |

## 4. 边界说明与仍待外部项

- 本轮已完成平台侧共享身份源适配、目录实时授权、前端模式切换与退出撤销清理，全部本地单元、Go `-race`、生产构建与 Chromium E2E 门禁均已通过。
- 真实企业生产 IdP/SSO/目录服务对接、真实商业模型及联合 UAT 仍需外部环境配合完成后方可登记生产验收关闭。
