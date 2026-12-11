# Issue #432：剥离 WeKnora 宿主（独立 Cognara 生产进程）

## 状态

- Issue：https://github.com/Jacksonhuf/enterprise_ai/issues/432
- PR：https://github.com/Jacksonhuf/enterprise_ai/pull/434
- 宿主依赖清单：`docs/development/issue-432-weknora-host-dependency-inventory.md`

## Phase 1 — 独立入口（已交付）

| 项 | 说明 |
|---|---|
| 入口 | `backend/platform/cmd/cognara-server` |
| 装配 | `api.NewStandaloneRuntime` / `NewStandaloneRuntimeFromEnv` |
| 身份 | 强制 AuthKit；拒绝 demo；拒绝 WeKnora host principal 回退 |
| 监听 | `COGNARA_LISTEN_ADDR`（默认 `127.0.0.1:8080`）或 `-listen` |
| 构建 | `make build-cognara-server`（`nomsgpack,cognara_standalone`） |

## Phase 2 — Session 自持

| 项 | 说明 |
|---|---|
| HTTP 装配 | `assembleFormalHTTPRuntime`：独立路径不再经 `host.ApplicationSessions` 包装 |
| 路由自持 | standalone Handler 直接提供 `/api/v1/sessions*`、`agent-chat`、`continue-stream`、`messages` |
| 门禁 | `cmd/cognara-server/independence_test.go` 禁止 import dig/host/handler/router |
| 部署样例 | `deployment/preprod/cognara-server.service.example` |

过渡期：水合 WeKnora `cmd/server` + `patches/weknora` 仍可运行；**新生产目标入口为 `cognara-server`**。切流前勿禁用现网 unit。

### 切流检查清单（预生产）

1. AuthKit env 与现网一致（`deployment/preprod/authkit.env.example`）
2. `COGNARA_FORMAL_*`、store、D/E `COGNARA_COGNITIVE_URL` 指向同一后端
3. `make build-cognara-server` 产出二进制
4. 并行拉起 `cognara-server` 于备用端口，验证 `auth-mode`、登录、会话列表、提问
5. Tunnel / 反代 `/api` 切到新监听；保留旧 unit 回滚
6. 确认不再依赖 WeKnora 原生 Session 路由补丁

### 启动（示例）

```bash
export COGNARA_FORMAL_ENABLED=true
export COGNARA_STORE_DRIVER=sqlite
export COGNARA_STORE_PATH=/data/cognara.sqlite
export COGNARA_COGNITIVE_URL=http://127.0.0.1:8033
export COGNARA_SERVICE_TOKEN=...
export COGNARA_SIGNING_KEY=...   # ≥16 bytes
export COGNARA_AUTHKIT_ENABLED=true
export COGNARA_AUTHKIT_ISSUER_URL=https://idp.example/realms/cognara
export COGNARA_AUTHKIT_CLIENT_ID=cognara
export COGNARA_AUTHKIT_REDIRECT_URL=https://app.example/api/v1/authkit/oidc/callback
export COGNARA_AUTHKIT_JWT_KEY=...
export COGNARA_AUTHKIT_STATE_KEY=...
export COGNARA_AUTHKIT_STORE_PATH=/data/authkit-state.json
export COGNARA_LISTEN_ADDR=127.0.0.1:18080

cd backend/platform
go run -tags=nomsgpack,cognara_standalone ./cmd/cognara-server
```

与 `cognara-dev --demo`：本入口禁止演示身份。  
与 WeKnora `cmd/server`：本入口不注册 dig，不加载 `adapters/host` Session 分流。

## Phase 3 — AgentEngine 编译边界（已交付）

| 项 | 说明 |
|---|---|
| 构建标签 | `cognara_standalone`：独立进程不 import / 不链接 `internal/agent` |
| 默认宿主 | 无该标签时仍链接 WeKnora `AgentEngine`（`cmd/server`、`cognara-dev`、默认平台测试） |
| 门禁 | `TestCognaraStandaloneOmitsAgentEngineDeps`（`go list -deps`） |

## Phase 3b — 原生 AgentRunner（已交付）

| 项 | 说明 |
|---|---|
| 实现 | `native_loop.go`：Cognara 自持模型↔受控工具循环（ChatStream + tool registry） |
| 入口 | `engine_standalone.go` 的 `Run` / `ContinueRun` 走原生 loop；工具仍为 `serviceTool`/`assetTool`/… |
| 能力 | 独立进程可恢复模型工具循环；不含 WeKnora MCP/compaction/RAG/event bus |
| Tool call id | `WithToolCallID` / `ToolCallIDFrom`（不再依赖 `agent/tools` 上下文） |
| 验证 | `go test -tags=nomsgpack,cognara_standalone ./internal/platform/adapters/runtime`（含 `TestReusedEngine*`） |

## Phase 4 — A/B/C 与前端洁净（进行中）

| 项 | 状态 | 说明 |
|---|---|---|
| 前端默认壳 | 已交付 | `frontend/src/main.ts` → Cognara；上游 UI 仍保留作过渡 |
| Cognara 文案 | 本轮 | 去掉 Cognara 壳内「WeKnora」用户可见文案（模型/知识库） |
| `weknora_preprod_host.py` | **不可删** | 仍是 A/B/C 预生产 `weknora-local` 受信宿主；已标注相对 F/G 的弃用边界 |
| Go module 去品牌化 | DEFERRED | 可选后续 |
| 预生产切流 | 未做 | 只读探活见 `issue-432-preprod-cutover-probe-20261211.md`；切流需变更窗口 |

### Phase 4 后续（需单独授权）

1. A/B/C：实现 JWKS/AuthKit 受信宿主后，再从预生产移除 `weknora-local` / `weknora_preprod_host`
2. 前端：可选归档 `upstream-main` / 上游路由，默认构建已不进入
3. 运维：按切流清单并行验证 `cognara-server` 后改反代
