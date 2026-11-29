# 完整Go平台竞态门禁（2026-11-30）

## 命令

```bash
go test -tags=nomsgpack -p 1 -race \
  ./internal/platform/... \
  ./cmd/cognara-dev \
  ./cmd/cognara-migrate-applications
```

环境：

- portable Go 1.27.4，Windows/Linux包均通过官方SHA-256校验；
- WSL gcc，`CGO_ENABLED=1`；
- Go module download cache复制到WSL本地文件系统；
- `GOPROXY=off`，证明执行不依赖临时下载；
- `GOGC=30`、`GOMAXPROCS=2`。

## 通过包

```text
internal/platform/adapters/runtime
internal/platform/api
internal/platform/applications
internal/platform/connectors/abc
internal/platform/connectors/cognitive
internal/platform/governance
internal/platform/mockae
internal/platform/testsupport (no test files)
cmd/cognara-dev
cmd/cognara-migrate-applications
```

该门禁覆盖：

- 多工具执行号投影与续跑检查点；
- 完整F/G API和远端取消恢复分类；
- Applications状态、CAS和恢复；
- ABC/Cognitive连接器；
- mock-AE协议；
- 治理、outbox和运维状态；
- 开发服务与迁移命令启动路径。

## 环境修正

直接使用WSL读取Windows DrvFs上的Go module cache时，`go test`长时间停留在模块加载阶段。
本轮将download cache复制到WSL本地文件系统，设置`GOPROXY=off`后重新执行原完整命令。
测试集合未缩减。

## 边界

- 本机SQLite和协议夹具；
- 未配置真实MySQL/PITR、真实商业模型、真实A/B/C或生产身份；
- 未执行多实例SLO、生产停机/恢复或联合UAT；
- 不据此关闭R20–R22或R12/R14的生产验收项。
