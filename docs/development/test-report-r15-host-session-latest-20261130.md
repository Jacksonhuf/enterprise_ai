# R15 正式宿主 Session 回归（2026-11-30）

## 目标

在最新 `main` 的固定 WeKnora 源码上重跑正式 Session 宿主测试，确认 FGX-18
合入后没有破坏上游 Session handler 与 SessionService 依赖闭包。

## 环境

- WSL Linux Go 1.27.4；
- `CGO_ENABLED=1`、`-tags=nomsgpack`；
- `GOTOOLCHAIN=local`；
- 依赖版本由仓库 `go.mod/go.sum` 锁定；
- 首次使用 `GOPROXY=off` 因测试依赖缓存不完整而失败，随后通过版本锁定镜像补齐
  测试模块，不修改依赖清单。

## 执行与结果

```bash
go test -tags=nomsgpack -count=1 ./internal/handler/session
go test -tags=nomsgpack -count=1 -run Session ./internal/application/service
```

```text
internal/handler/session: PASS (4.638s)
internal/application/service -run Session: PASS (20.287s)
```

## 边界

- 未启动正式 Container 或生产服务器；
- 未完成正式 SessionService、消息和路由装配；
- 未连接生产身份、真实 A/B/C 或 MySQL 多实例；
- R15 继续保持开发中，本结果只证明固定上游宿主的 Session 测试门禁通过。
