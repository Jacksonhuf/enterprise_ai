# F/G–D/E 测试报告 v1.94–v1.95

日期：2026-11-23（UTC）

## v1.94 MySQL schema9 轮次与 outbox 同事务

- `mutateMySQLSessionsV5` 支持 schema 9：会话变更与 `cognara_fg_audit`、`cognara_fg_outbox` 追加同一 Serializable 事务。
- `chat`：schema 9 下轮次持久化与 JSON store 一致，同提交 `application.turn` 审计及 `audit.mirror` outbox；schema 8 仍走独立 `AppendMySQLAudit`。
- `PrepareSchema9IntegrationDB` 供集成夹具一键升到 schema 9。

### 命令与结果

```bash
make check-de
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 \
  -run 'TestFGDE|TestOutbox|TestTurnPersist|TestChat|TestStop' ./internal/platform/api
```

- JSON store：`TestTurnPersistCreatesAuditOutboxInSameCommit` 通过。
- D/E 联调：`TestStopClearsActiveTurnAndReportsRemoteCancel` 通过（见 v1.95）。
- MySQL（`COGNARA_REQUIRE_MYSQL_TESTS=1`）：`TestSessionWriterCoCommitsOutboxOnSchema9`、`TestTurnPersistCreatesAuditOutboxMySQLSchema9`。

## v1.95 R14 停止接收与远端取消 Stub 联动

- `POST /api/v1/sessions/{session_id}/stop`：在清理 `active_turn_id` 与本地 SSE 取消后，若助手消息含 `execution_id`，以 `execution_cancel` purpose 调用 D/E `POST /internal/v1/executions/{id}/cancel`。
- 响应增加 `remote_cancel_status`（`NOT_SUPPORTED` / `UNREACHABLE` / `ACCEPTED`）与 `execution_id`，不将 stub 宣称为已完成远端取消。

## v1.96 MySQL schema9 outbox flush 持久化

- `applyMySQLOutboxAppendDelta` 允许投递字段（status/attempts/next_attempt_at）补丁更新。
- 治理 `outbox/flush` 在 schema9 MySQL 上可将 `audit.mirror` 标为 `DELIVERED`；`TestOutboxFlushMarksMirrorDeliveredMySQLSchema9`（MySQL 门禁）。

## v1.97–v1.98 outbox HTTP 与取消语义

- 配置 `Server.PlatformURL` 后，治理 flush 以 FGX-10（producer `G`）POST `/internal/v1/audit-events`，写入 ingress 回执。
- `TestFGDEContractCaptureCoverage` 在 SO1002 链后 flush outbox，补齐 fg-callback audit-events capture。
- D/E cancel：幂等库中已完成的 `execution_id` 返回 `NO_OP_ALREADY_COMPLETED`。

## v1.99–v1.101 双实例、进行中取消与 worker

- 共享存储双 HTTP 实例：`PlatformURL` 指向 peer 完成 audit mirror 投递与回执。
- D/E：`CANCEL_RECEIVED`（in-flight）、cancel 幂等键重放；`make check-de` 增 `test_fg_execution_cancel_inflight` / `test_fg_cancel_idempotent`。
- `cognara-dev`：可选 `COGNARA_PLATFORM_URL` + `COGNARA_OUTBOX_FLUSH_INTERVAL_SEC` 后台 flush。

## v1.103–v1.105 对账、阈值与取消意图

- 独立 peer store 投递 + `governance/outbox/reconcile` 探针 `delivery-receipts`。
- `COGNARA_OUTBOX_PENDING_MAX` 触发 `/ready` 降级；lookup 回传 `cancel_intent_recorded`。

## v1.106–v1.108 自动对账与取消窗口

- Worker/flush 后写入 `delivery_reconcile`；治理 outbox 与 `/ready` 展示 `missing`/`unreachable`。
- `COGNARA_OUTBOX_RECONCILE_FAIL_READY=1`：peer 回执异常时 `/ready` DEGRADED。
- D/E：`optional_validate_delay` + in-flight 优先于 completed 的 cancel 判定。