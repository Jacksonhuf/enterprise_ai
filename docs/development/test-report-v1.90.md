# 测试报告 v1.90 · cancel 契约 · outbox 观测 · schema9 计划

日期：2026-11-23（UTC）

## 范围

- D/E：`executions/*/cancel` 返回 `NOT_SUPPORTED`；`healthz.outbox_pending`
- F/G：治理 outbox `pending_count`；MySQL `PlanMySQLOutbox`；`cognara-migrate-outbox --check`
- 测试：`TestFGDEExecutionCancelReturnsNotSupported`、`TestFGGovernanceOutboxShowsCounts`、`TestOutboxMigrationPlanOnSchema8`

## 本地

```bash
make check-de
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 -run 'TestFGDE|TestOutbox|TestFGGovernance|TestTurnPersist' ./internal/platform/api
```

## 结论

schema9 outbox 仅计划门禁；apply 与远端取消实现仍待后续。