# #432 WeKnora 宿主依赖清单（全面审视）

- 审计基线：`origin/main` @ `335b90e` + 分支 `cursor/decouple-weknora-host-d21b`（含 Phase 1–4）
- 审计时间：2026-12-11 22:45 Asia/Shanghai（22:50 校正：standalone **仍链接** dig 包）
- 范围：生产进程 / 编译链接 / A/B/C 受信宿主 / 前端 / 部署与水合；**不是**每一个含 “WeKnora” 字符串的文件

## 分层结论

| 层 | 对 F/G 独立进程 (`cognara-server` + `cognara_standalone`) | 说明 |
|---|---|---|
| WeKnora `cmd/server` 进程 / dig **启动** | **运行时不依赖** | 不调用 `RegisterFormalPlatformFromEnv`；不 bootstrap dig |
| dig / `adapters/host` / gin / `internal/mcp` | **仍编译链接** | 同属 `package api` 的 formal wiring 把它们链进二进制（死代码路径） |
| Session 路由补丁 / `ApplicationSessions` 分流 | **运行时不依赖** | 编译仍见 `adapters/host` |
| WeKnora `AgentEngine` | **不链接** | 原生 `native_loop`；`internal/agent` 已排除 |
| WeKnora 模型/类型库（`models/*`、`types`） | **仍链接** | 当作库用，非宿主进程 |
| A/B/C `weknora_preprod_host` | **无关 F/G** | A/B/C 预生产仍依赖 |
| 源码水合 `import-source.py` | **开发/CI 依赖** | 拉取上游树 + patches |
| 预生产切流 | **运维未完成** | 探活显示 AuthKit/SSO 已就绪 |

```mermaid
flowchart TB
  subgraph cutover["切流目标"]
    CS[cognara-server + cognara_standalone]
  end
  subgraph gone["运行时已去掉"]
    CMDSRV[cmd/server 进程]
    AE[internal/agent AgentEngine]
    PATCH[Session 补丁分流]
  end
  subgraph remain["编译仍残留 / 库依赖"]
    DIGPKG[go.uber.org/dig 包]
    HOSTPKG[adapters/host + gin]
    MCP[internal/mcp]
    MODELS[models/chat + types]
    MODPATH["go.mod = Tencent/WeKnora"]
  end
  subgraph other["非 F/G 进程"]
    ABC[weknora_preprod_host]
    HYDRATE[import-source + patches]
    UPUI[frontend upstream UI]
  end
  CS --> DIGPKG
  CS --> HOSTPKG
  CS --> MCP
  CS --> MODELS
  CS --> MODPATH
  CS -.->|不启动| CMDSRV
  CS -.->|不链接| AE
  CS -.->|不经过| PATCH
  ABC -.->|JWT/DB| HYDRATE
```

## 1. F/G 生产进程（宿主本体）

| 依赖 | 路径 | 严重度 | 独立路径现状 |
|---|---|---|---|
| 水合 `cmd/server` | `backend/platform/cmd/server`（`import-source` 拉取） | **BLOCKING_CUTOVER**（若现网仍跑它） | 目标改为 `cmd/cognara-server` |
| dig 注册 F/G | `api/formal_host_wiring.go` → `RegisterFormalPlatformFromEnv` | TRANSITIONAL | standalone **不调用**；文件仍在 api 包 |
| Session 混挂 | `adapters/host`、`patches/weknora/*session*`、`router/routes_chat` | TRANSITIONAL | standalone 用 `Server.Handler` 直出 |
| 启动接线补丁 | `patches/weknora/cbdcebab-r15-z-formal-platform-wiring.patch` | TRANSITIONAL | 仅水合宿主需要 |
| AuthKit 公共路由补丁 | `patches/weknora/cbdcebab-z-authkit-public-routes.patch` | TRANSITIONAL | standalone 自持 AuthKit 路由 |
| Makefile 宿主检查 | `check-host-*`、`scripts/check-weknora-host-session.py` | TRANSITIONAL | 回归水合路径；切流后可降级 |

## 2. 编译 / 链接（即使已切到 cognara-server）

对 `go list -tags=nomsgpack,cognara_standalone -deps ./cmd/cognara-server`：

| 包 | 严重度 | 说明 |
|---|---|---|
| `internal/agent` | — | **已排除**（门禁 `TestCognaraStandaloneOmitsAgentEngineDeps`） |
| `internal/container` / `handler` / `router` | — | **未进入** standalone deps |
| `go.uber.org/dig` | TRANSITIONAL | `formal_host_wiring.go` / `formal_session_handler.go` 同包链接；**运行时未 bootstrap** |
| `platform/adapters/host` + `gin` | TRANSITIONAL | 同上；并拉入 gin |
| `internal/mcp` | TRANSITIONAL | `host_mcp.go` / formal wiring 可选 Host MCP |
| `models/*`、`types`、`types/interfaces` | BRANDING / 库依赖 | 聊天客户端、ToolResult、流式协议仍来自上游模块 |
| `go.mod` `module github.com/Tencent/WeKnora` | BRANDING_ONLY | 去品牌化 DEFERRED |

**下一步（可选工程债）：** 把 dig/`ApplicationSessions`/MCP wiring 拆到 `package apihost` 或 `//go:build !cognara_standalone`，使 standalone 二进制不再链接 dig、gin、`adapters/host`、`internal/mcp`。

## 3. 运行时能力耦合（可选 Host 服务）

| 依赖 | 路径 | 严重度 | 说明 |
|---|---|---|---|
| Host 模型目录 | `api/host_models.go`（ID 前缀 `weknora:`） | TRANSITIONAL | standalone 传入 `hostModels=nil` → 宿主模型关闭；Cognara 自有 Registry 仍可用 |
| Host Auth 登出 | `Server.HostAuth` | TRANSITIONAL | standalone `nil`；AuthKit cookie/JWT 自持 |
| Host MCP | `api/host_mcp.go` | TRANSITIONAL | standalone 无 Host MCP |
| `ResolveHostModel` | `adapters/runtime` + chat | TRANSITIONAL | 仅当发布配置使用 `weknora:` 模型 ID |

## 4. A/B/C（非 F/G 进程）

| 依赖 | 路径 | 严重度 |
|---|---|---|
| `weknora_preprod_host:build_bindings` | `modules/ontologymodel/.../weknora_preprod_host.py` | **ABC_NOT_FG**（预生产 A4 仍 BLOCKING） |
| `TRUSTED_HOST_IDENTITY_MODE=weknora-local` | `trusted_host.py` | ABC_NOT_FG |
| `WEKNORA_ENV_FILE` / `WEKNORA_DB_PATH` | 预生产凭据与 token DB | ABC_NOT_FG |
| 验收脚本签发 WeKnora JWT | `deployment/preprod/accept_*.py` | ABC_NOT_FG / 测试 |

**不得**在切 F/G 时下线该适配器，除非已有 JWKS/AuthKit A/B/C 受信宿主。

## 5. 前端

| 依赖 | 路径 | 严重度 | 说明 |
|---|---|---|---|
| 默认壳 | `frontend/src/main.ts` → Cognara | — | **已独立** |
| 上游 UI 树 | `upstream-main.ts`、`App.vue`、大量组件 | TRANSITIONAL | 水合保留；默认构建不进入 |
| Embed widget | `frontend/public/weknora-widget.js` | TRANSITIONAL / 产品可选 |
| Host 模型 ID | `cognara/views/Settings.vue` 的 `weknora:` 前缀 | TRANSITIONAL | 与 `host_models.go` 协议一致 |
| 文案 | Cognara 壳内用户可见 “WeKnora” | — | Phase 4 已清理模型/知识库文案 |

## 6. 源码水合与仓库形态

| 依赖 | 路径 | 严重度 |
|---|---|---|
| 从 `Jacksonhuf/WeKnora` 固定 revision 水合 | `scripts/import-source.py` | TRANSITIONAL（开发/bootstrap） |
| 必选上游文件/目录 | `cmd/server`、`internal/agent`、`frontend/src/upstream-main.ts` 等 | TRANSITIONAL |
| `make bootstrap` / `build-cognara-server` 先跑 import | `Makefile` | TRANSITIONAL；补丁脏时可阻断 Make 目标（直接 `go build` 仍可） |

## 7. 预生产（运维）

| 项 | 状态 |
|---|---|
| AuthKit + Cognara UI + SSO URL | 2026-12-11 探活：**就绪**（见 `issue-432-preprod-cutover-probe-20261211.md`） |
| 现网二进制是否已是 `cognara-server` | **未从主机确认**（需变更窗口） |
| unit 名 `cognara-weknora` / stage `weknora-server.*` | 部署样例与历史 stage 仍指向水合宿主 |

## 建议优先级

1. **运维确认**现网 F/G 进程命令行（`cognara-server` vs 水合 `cmd/server`），再开切流窗口。  
2. **工程债**：拆分 `package api` 中的 dig/host wiring，去掉 standalone 对 gin/`adapters/host` 的链接。  
3. **A/B/C**：JWKS/AuthKit 受信宿主替换 `weknora-local` 后，再废弃 `weknora_preprod_host`。  
4. **品牌化**：`go.mod` 模块路径与上游 UI 归档（DEFERRED）。
