# 测试报告 v1.83 · R12-β D/E 真实全链

日期：2026-11-23（UTC）

## 范围

- ontoexec：`replenishment-gap@v1.1` 服务种子、`rule.fg.so1002_replenishment` 与 mockae 对齐的 SO1002 表
- F/G：`fg_de_integration_test.go` 在真实 `fg_api` 进程下验收发布检查、会话、validation-only 聊天、证据 GET
- CI：`COGNARA_REQUIRE_FG_DE_TESTS=1`；沿用 v1.82 的 D/E 单测与 `fg_de_smoke`

## 本地执行

```bash
make check-de
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 -run TestFGDE ./internal/platform/api
export COGNARA_SERVICE_TOKEN=$(openssl rand -hex 16) && make fg-de-smoke
```

## 结论

R12-β 代码路径已闭环；R11-β capture 扩展与 R12-γ 故障矩阵仍开放。不代表生产 SSO 或 integrated 下游验收完成。