# R13 真实 MySQL outbox 修复与矩阵（2026-11-30）

## 环境

- Docker Desktop 29.0.1；
- `mysql:8.4.13`；
- WSL Linux Go 1.27.4，CGO 启用、`-tags=nomsgpack`；
- 每个测试独立随机数据库；
- 未连接生产 MySQL，也未使用系统现有 MySQL 服务。

## 发现并修复

真实 MySQL schema9 矩阵暴露出三个产品级问题：

### 1. outbox plan 演练泄漏目标表

`PlanMySQLOutbox` 的演练 DDL 无法被事务回滚，创建 `cognara_fg_outbox` 后未清理。
随后 `PrepareSchema9IntegrationDB` 或第二次 plan 会报：

```text
MySQL outbox plan target table already present
```

修复：

- 演练无论成功、失败或父 context 取消，都使用独立的 10 秒 context
  `DROP TABLE IF EXISTS cognara_fg_outbox`；
- 清理失败会使 plan 失败关闭；
- plan 测试增加第二次执行断言，验证重复 plan 可行。

### 2. worker 使用不含审计的 operational 快照规划

MySQL relational operational read 不加载审计历史，worker 的 `planOutboxFlush`
因此无法按 `ref_event_id` 找到事件，任务数为 0、attempts 仍为 0。

修复：

- worker 规划改用完整受控 State 快照；
- validation-mode flush 需要审计行，改用完整 `UpdateContext`；
- HTTP worker 提交路径仍使用 operational update，保持窄写边界。

### 3. delivery patch 未更新 raw payload

`patchMySQLOutboxDelivery` 更新了状态列和 metadata，但 `raw_payload` 仍是
PENDING；重新加载后实际状态又读回 PENDING。peer 已收到事件，发送端却继续重试。

修复：

- delivery patch 同步写入状态列、metadata 和完整 `raw_payload`；
- 状态 UPDATE 使用 outbox identity 精确定位单行。

### 4. 双主机测试夹具不符合 audit 合同

seed 事件缺少 `resource.id`，且 `client_id` 为空字符串；peer 按冻结合同返回
HTTP 400，这是正确的 fail-closed。测试夹具补上合法 application resource 和
`client_id=web`。

## 真实 MySQL 验证

API 包：

```text
TestMySQLDualHostOutboxWorkerLeaseSoak                PASS 20.05s
TestMySQLOutboxWorkerLeaseSkipsSecondFlushWhileHeld   PASS 17.15s
TestTurnPersistCreatesAuditOutboxMySQLSchema9         PASS 26.09s
TestMySQLTurnCoCommitOutboxWorkerE2E                  PASS 34.04s
TestMySQLTurnCoCommitOutboxWorkerReconcileE2E         PASS 35.91s
TestOutboxFlushMarksMirrorDeliveredMySQLSchema9       PASS 23.61s
package result                                         PASS 158.078s
```

Applications 包：

```text
TestApplyMySQLOutboxCommitsSchema9                    PASS 17.20s
TestOutboxMigrationPlanOnSchema8                      PASS 14.25s
TestSessionWriterCoCommitsOutboxOnSchema9             PASS 17.80s
package result                                         PASS 49.286s
```

无 MySQL outbox 标准回归：

```text
internal/platform/api          PASS 2.505s
internal/platform/applications PASS 0.014s
```

## 边界

- 已覆盖真实 MySQL schema8→9 plan/apply、同事务 turn/outbox、validation flush、
  HTTP peer delivery、delivery receipt reconcile、双 Store lease 竞争；
- peer 是本地 httptest/JSON Store，不是真实 Go G2 或生产消息总线；
- 未验证生产 MySQL 多进程/多机、网络分区、TLS、生产回执或 SLO；
- R13 保持开发中。
