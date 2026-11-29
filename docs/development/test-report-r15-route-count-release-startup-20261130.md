# R15 release 路由计数与正式宿主启动（2026-11-30）

## 问题

固定 WeKnora 正式宿主在 `GIN_MODE=release` 启动时实际已挂载 Session 路由，
但日志显示：

```text
[gin] registered 0 routes
```

根因是原实现通过 `gin.DebugPrintRouteFunc` 计数，而 Gin 只在 debug 模式调用该
钩子。该错误日志会让运维误判正式 Session/消息路由没有装配。

## 修复

- 不再从 debug 回调累计路由数；
- `LogGinRouteCount` 改为读取已完成 `gin.Engine.Routes()` 路由表；
- 新增 release 模式单元测试，覆盖 GET/POST Session 路由及 nil Router；
- `cmd/server` 在 HTTP 服务启动前传入已构建的正式 Router。

由于 `backend/platform/internal/runtime` 等固定上游源码不进入产品 Git，
修复保存在 `patches/weknora/cbdcebab-r15-route-count.patch`。`import-source.py`
在源码水合或已存在时都会幂等应用补丁；已应用时通过反向检查跳过，避免重复修改。

## 验证

```text
internal/runtime: PASS (0.852s)
cmd/server compile: PASS
upstream patch forward apply: PASS
upstream patch already-applied detection: PASS
```

使用临时 SQLite 数据库启动正式 `cmd/server`：

```text
GIN_MODE=release
DB_DRIVER=sqlite
SERVER_PORT=18092

/health              → 200 {"status":"ok"}
GET /api/v1/sessions → 401 missing authentication
启动日志              → registered 546 routes
SIGTERM 清理          → normal
```

Session 路由返回 401 而不是 404，证明正式 Session handler 已挂载且认证中间件先于
业务处理执行。路由计数从错误的 0 修正为真实 546。

## 边界

- 使用临时 SQLite 和本地演示配置，不是生产 MySQL/PostgreSQL；
- 未完成真实登录、共享身份、模型、真实 A/B/C 或联合 UAT；
- 未宣称生产 Container 配置、TLS、多实例或 SLO 已验收；
- R15 保持开发中。
