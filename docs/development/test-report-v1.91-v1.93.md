# test-report v1.91–v1.93

基线：main `905009c`（v1.90）。

## v1.91 — schema9 outbox apply

- `migrations/008_outbox.sql`、`PlanMySQLOutbox`（`apply_supported=true` + 彩排）、`ApplyMySQLOutbox`、`readMySQLApplicationV9`
- `cognara-migrate-outbox --check` / `--apply`
- 运行时：`OpenMySQL` schema9、`updateMySQLV3RootTx` outbox 关系 append

```bash
go test -C backend/platform -count=1 -run 'OutboxLayout|ApplyMySQLOutbox' ./internal/platform/applications/
# MySQL 门控：
COGNARA_REQUIRE_MYSQL_TESTS=1 go test -C backend/platform -count=1 -run Outbox ./internal/platform/applications/
```

## v1.92 — ActiveTurnID

- `Session.active_turn_id`：轮次开始写入、完成/停止清除；并发闸门与内存 `running` 叠加
- `TestChatRejectsPersistedActiveTurn`、`TestChatClearsActiveTurnAfterTurn`

## v1.93 — D/E correlation

- `service_correlation_request_id`：`correlation.request_id` = `Idempotency-Key`
- `ontoexec/tests/test_fg_service_correlation.py`；`make check-de`

## F/G 烟测

```bash
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 -run 'TestFGDE|TestChatRejects|TestTurnPersist' ./internal/platform/api/
```