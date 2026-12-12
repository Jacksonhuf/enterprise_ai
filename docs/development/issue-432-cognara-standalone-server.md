# #432 · 剥离 WeKnora 宿主混挂（Phase 1+2）

状态：已在本分支落地独立生产入口与宿主去混挂。  
范围：`cmd/cognara-server`、WeKnora `cmd/server` 拒绝 formal 混挂、Session/cognitive 路由恢复为原生-only。

## 决策

- Cognara F/G **生产进程** = `backend/platform/cmd/cognara-server`。
- 需要 WeKnora 能力时继续使用本仓已移植源码（`backend/platform`），但**不以** WeKnora `cmd/server` dig 容器托管 Cognara。
- `cognara-dev --demo` 仅开发验证；生产禁止演示身份。

## 行为变化

| 入口 | 变化 |
|------|------|
| `cmd/cognara-server` | 新：`COGNARA_FORMAL_ENABLED=true` + AuthKit 强制；监听 `COGNARA_LISTEN_ADDR`；提供 `/api/v1/cognitive/*` 与 `/api/v1/authkit/*` |
| `cmd/server` | `COGNARA_FORMAL_ENABLED=true` 时启动失败，提示改用 `cognara-server` |
| `routes_chat.go` | 去掉 `ApplicationSessions.Dispatch/Serve` 与 `/cognitive/*` 混挂；保留 `RequireNativeSession*` 拒绝 Cognara session ID |

## 配置

见 `deployment/preprod/authkit.env.example`。最小集合：

- `COGNARA_FORMAL_ENABLED=true`
- `COGNARA_LISTEN_ADDR=127.0.0.1:8080`
- `COGNARA_STORE_DRIVER` / path 或 DSN
- `COGNARA_COGNITIVE_URL`、`COGNARA_SERVICE_TOKEN`、`COGNARA_SIGNING_KEY`
- 完整 `COGNARA_AUTHKIT_*`（`COGNARA_AUTHKIT_ENABLED=true`）

SQL 撤销表仍须显式 `cognara-migrate-revocations --apply`，普通启动不跑 DDL。

## 验证

```bash
cd backend/platform
go test -tags=nomsgpack -count=1 ./cmd/cognara-server ./internal/platform/api -run 'RefuseWeKnora|BuildStandalone|CognaraServer'
make check-cognara-server
```

`make check-host-formal-live` 仅验证未混挂的 WeKnora `cmd/server` 默认模式；不再在 WeKnora 宿主上跑 formal-env Cognara 联调。

## 非目标（后续）

- Phase 3：解耦 `adapters/runtime` 对 WeKnora AgentEngine 的编译依赖。
- Phase 4：废弃 `weknora_preprod_host.py`、前端仅 Cognara 壳。
- 预生产切流窗口与 systemd 单元替换（需运维变更审批）。部署剧本见 `deployment/preprod/CD.md` 与 workflow `F-G preprod deploy`。
