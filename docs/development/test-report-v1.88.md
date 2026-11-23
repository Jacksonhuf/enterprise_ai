# 测试报告 v1.88 · F/G outbox 种子 · FGX-10/12 · integrated smoke

日期：2026-11-23（UTC）

## 范围

- `applications/outbox.go` + `chat.go` 轮次与审计/outbox 同事务（JSON store）
- `TestTurnPersistCreatesAuditOutboxInSameCommit`
- `validate-fg-de-contract-coverage.py` ingress + `COGNARA_REQUIRE_FG_DE_EXTENDED=1`
- `fg_de_smoke.py`：`FG_DE_SMOKE_INTEGRATED=1`

## 本地

```bash
make check-de
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 -run 'TestFGDE|TestTurnPersist' ./internal/platform/api
```

## 结论

FGX-10/12 在真实 D/E 链可 capture；F/G 关系化 outbox 与 flush 仍待 v1.89。