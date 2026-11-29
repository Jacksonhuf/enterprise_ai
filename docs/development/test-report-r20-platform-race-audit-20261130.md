# R20 平台 Go race 全量回归（2026-11-30）

## 目的

在 R19 连续收紧 D/E obligation 合并后，对最新 main 的固定上游平台 Go 代码执行
完整 race 回归，确认 Python 侧变更前后的跨模块仓状态没有引入 Go 竞态或构建失败。

## 命令

```text
go test -tags=nomsgpack -p 1 -race \
  ./internal/platform/... \
  ./cmd/cognara-dev \
  ./cmd/cognara-migrate-applications
```

环境为 WSL Go 1.27.4、固定上游依赖、`GOGC=30`、`GOMAXPROCS=2`。MySQL/PostgreSQL
等外部 DSN 专项按仓库门禁在未配置时跳过，不计为真实数据库通过。

## 结果

```text
internal/platform/adapters/runtime                PASS  4.863s
internal/platform/api                            PASS 67.946s
internal/platform/applications                   PASS  2.492s
internal/platform/connectors/abc                 PASS  1.045s
internal/platform/connectors/cognitive           PASS  1.039s
internal/platform/governance                     PASS  1.021s
internal/platform/mockae                         PASS  2.105s
cmd/cognara-dev                                  PASS  5.386s
cmd/cognara-migrate-applications                 PASS  1.017s
```

## 边界

该结果证明本地单机 Go race 门禁通过，不代替真实 MySQL/PostgreSQL、双机网络、
生产 SSE 中断、TLS、正式压力/SLO 或联合 UAT。工程上仍不能用单一百分比替代
R20 的阶段验收结论。
