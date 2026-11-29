# R21 Native API FastAPI lifespan 迁移（2026-11-30）

## 目的

D/E 原生 `app.api` 仍使用已弃用的 `@app.on_event("startup")`。本轮迁移到 FastAPI
标准 lifespan 上下文，不改变启动校验、显式 schema 初始化或失败关闭语义。

## 实现

- `_startup()` 保留为可直接测试的同步启动校验入口；
- 新增 `lifespan` 上下文，在 yield 前调用一次 `_startup()`；
- `FastAPI(...)` 显式绑定 lifespan；
- 新增 2 项回归：
  - TestClient 生命周期只执行一次启动校验；
  - 启动校验异常从 lifespan 原样传播，不能伪装启动成功。

## 验证

```text
lifespan + explicit startup + admin guard tests   13 passed
ontoexec full pytest                              731 collected, PASS
```

全量测试只剩 Starlette TestClient/httpx 弃用告警；FastAPI `on_event` 告警已消失。

## 边界

这是本地 API 生命周期兼容迁移。未改变 D/E 业务、F/G 路由、生产数据库启动流程或
部署配置；生产 schema 初始化和联合 UAT 仍需独立验收。
