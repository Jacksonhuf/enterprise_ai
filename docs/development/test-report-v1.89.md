# 测试报告 v1.89 · outbox flush · FGX-14 lookup

日期：2026-11-23（UTC）

## 范围

- F/G：`FlushOutboxEntries`、`POST /api/v1/cognitive/governance/outbox/flush`、治理 `outbox` 列表
- D/E：`fg_idempotency.py`、`POST /internal/v1/execution-requests/lookup`、service-executions 幂等
- Go：`TestOutboxFlushMarksMirrorDelivered`、`TestFGDEExecutionLookupAfterService`

## 本地

```bash
make check-de
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 -run 'TestFGDE|TestOutbox|TestTurnPersist' ./internal/platform/api
```

## 结论

R14 恢复门面种子可用；MySQL outbox 表与远端取消仍待 v1.90。