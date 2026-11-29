# R21 真实 MySQL schema2–8 快照矩阵（2026-11-30）

## 环境

- Docker Desktop 29.0.1；
- `mysql:8.4`，实测 8.4.13；
- WSL Linux Go 1.27.4，CGO 启用、`-tags=nomsgpack`；
- 独立随机 MySQL 测试库；
- 构建固定版本 `cmd/cognara-state-import` 作为编译态恢复入口；
- 未连接生产数据库或系统现有 MySQL 服务。

## 执行

runbook schema8 恢复：

```text
TestR20Schema8RunbookSnapshotImportDrill → PASS 13.61s
```

schema2–8 版本化快照矩阵：

```text
TestMySQLV3PublishConsumesCheckAtomicallyAndKeepsSnapshot → PASS 8.06s
TestMySQLV2SnapshotCompiledRestoreAndUnknownFields        → PASS 1.07s
TestMySQLV2SnapshotConsistentDuringWrites                 → PASS 0.70s
TestMySQLV3SnapshotRoundTripPreservesRawLayout            → PASS 4.84s
TestMySQLV4SnapshotRoundTripPreservesGrantRows            → PASS 5.30s
TestMySQLV5SnapshotRoundTripPreservesSessionRows          → PASS 8.06s
TestMySQLV6SnapshotRoundTripPreservesSettingsRows         → PASS 10.26s
TestMySQLV7SnapshotRoundTripPreservesExceptionRows        → PASS 12.46s
TestMySQLV8SnapshotRoundTripPreservesUsageRows            → PASS 15.26s

package result: PASS 66.024s
```

## 覆盖

- V2 旧格式编译态导入、未知字段拒绝和一致性导出；
- V3 原文布局；
- V4 grants；
- V5 sessions/messages；
- V6 settings；
- V7 exceptions；
- V8 usage；
- schema8 runbook 导出到空目标、校验 SHA-256、导入及再核对；
- 导入后重新打开 Store 并读取恢复状态。

## 边界

- 这是 Cognara F/G 应用级逻辑快照，不是 MySQL `mysqldump` 物理备份；
- 未验证 binlog、时间点恢复、跨存储原子恢复、生产 RPO/RTO 或故障切换；
- 测试库、容器和临时二进制均在验证后停止/清理；
- R21 仍保持部分交付，PITR、生产告警、备份窗口和联合签收待完成。
