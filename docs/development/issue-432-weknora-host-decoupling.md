# Issue #432：剥离 WeKnora 宿主（独立 Cognara 生产进程）

## 状态

- Issue：https://github.com/Jacksonhuf/enterprise_ai/issues/432
- Phase 1 启动：`cmd/cognara-server` + `api.NewStandaloneRuntime*`

## Phase 1 已交付

| 项 | 说明 |
|---|---|
| 入口 | `backend/platform/cmd/cognara-server` |
| 装配 | `api.NewStandaloneRuntime` / `NewStandaloneRuntimeFromEnv` |
| 身份 | 强制 AuthKit；拒绝 demo；拒绝 WeKnora host principal 回退 |
| 监听 | `COGNARA_LISTEN_ADDR`（默认 `127.0.0.1:8080`）或 `-listen` |
| 非目标 | 不删除水合 WeKnora 树；不切预生产流量 |

### 启动（示例）

```bash
export COGNARA_FORMAL_ENABLED=true
export COGNARA_STORE_DRIVER=sqlite
export COGNARA_STORE_PATH=/data/cognara.sqlite
export COGNARA_COGNITIVE_URL=http://127.0.0.1:8033
export COGNARA_SERVICE_TOKEN=...
export COGNARA_SIGNING_KEY=...   # ≥16 bytes
# AuthKit（必填）
export COGNARA_AUTHKIT_ENABLED=true
export COGNARA_AUTHKIT_ISSUER_URL=https://idp.example/realms/cognara
export COGNARA_AUTHKIT_CLIENT_ID=cognara
export COGNARA_AUTHKIT_REDIRECT_URL=https://app.example/api/v1/authkit/oidc/callback
export COGNARA_AUTHKIT_JWT_KEY=...
export COGNARA_AUTHKIT_STATE_KEY=...
export COGNARA_AUTHKIT_STORE_PATH=/data/authkit-state.json
export COGNARA_LISTEN_ADDR=127.0.0.1:18080

cd backend/platform
go run -tags=nomsgpack ./cmd/cognara-server
```

与 `cognara-dev --demo` 的差异：本入口禁止演示身份，且不依赖 WeKnora `cmd/server` / dig。

## 后续阶段

见 Issue #432 正文 Phase 2–4（Session 混挂、runtime 引擎、A/B/C 与前端洁净）。
