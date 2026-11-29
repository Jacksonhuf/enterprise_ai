# R21 Alertmanager resolved 通知闭环（2026-11-30）

## 目的

上一轮只验证了 firing 通知。本轮让隔离指标从阈值以上降回 0，确认同一告警通过
Alertmanager 发送 resolved 通知，完成本地告警恢复链。

## 实现

- OpenMetrics mock 增加可选逐请求重载，默认行为保持静态；
- Alertmanager webhook 开启 `send_resolved: true`；
- 指标初始为 5.0，超过 4.0 阈值；
- webhook 收到 firing 后，将指标文件更新为 0；
- 等待 Prometheus 规则恢复 inactive；
- 等待同一 Alertmanager webhook 收到 resolved；
- 校验 firing/resolved 的 alertname 一致。

## 结果

```text
status=PASS
alert=fg_runbook_smoke_read_phase_high
webhook_status=firing->resolved
resolved_notifications=1
prometheus_version=3.16.0
alertmanager_version=0.35.1
duration=9.32-9.90s
```

可复现入口：

```bash
make rehearse-alertmanager-notification
```

Python 编译通过，所有进程自动清理。

## 边界

- 证明本地 firing 和 resolved 通知链；
- 不覆盖生产 Alertmanager HA、长网络延迟、重试退避、抑制、静默、值班系统、
  长期存储或人工确认；
- 未证明生产 SLO 或事故恢复流程；
- R21 继续保持部分交付。
