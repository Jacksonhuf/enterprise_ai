# R13 无子执行 ID 完成事件报告（2026-12-01）

## 结论

修复了服务执行在 PARTIAL/FAILED 且没有 D 子执行 ID 时完全不生成审计/用量
事件的问题。完成事件现在仍以稳定的 `service_execution_id` 生成：

- `audit-{service_execution_id}`
- `usage-{service_execution_id}`

不存在 `execution_id` 时：

- AuditEvent 的 `correlation.execution_id` 和 `evidence_ref` 省略；
- UsageEvent 的 `execution_id` 省略；
- 不生成空字符串 ID、不伪造证据ID；
- 状态仍由真实 PARTIAL/FAILED 映射为 `partial`/`failed`。

## 身份门禁

事件构造新增 fail-closed 校验：

- `tenant_id` 必须为规范 uint64 十进制且不超过 2^64-1；
- `actor_user_id`、`application_id`、`service_id`、`service_execution_id`、
  `execution_id`和`turn_id`必须为非空有界ID；
- 缺少稳定 `service_execution_id` 不允许生成完成事件。

## 验证

```text
python -m pytest -q \
  ontoexec/tests/test_fg_completion_event_identity.py \
  ontoexec/tests/test_fg_completion_event_recovery.py \
  ontoexec/tests/test_fg_validation_fixtures.py \
  ontoexec/tests/test_fg_direct_completion_events.py

38 passed
```

覆盖无子执行结果仍产生两类稳定事件、正式 AuditEvent/UsageEvent Schema、
事件与完成缓存同时暂存、投递失败恢复、同event_id重放和非法主体/ID拒绝。

## 未关闭

生产多机回执、生产SLO、真实远端消费和联合UAT仍未完成。R13继续保持开发中。
