# R21 Prometheus → Alertmanager → Webhook 演练（2026-11-30）

## 目的

上一轮已证明 Prometheus 告警可进入 firing，本轮补齐本地通知链：
Prometheus firing → Alertmanager → webhook，确认告警真的被路由和投递。

## 实现

新增：

```text
scripts/rehearse-alertmanager-notification.py
make rehearse-alertmanager-notification
```

流程：

1. 固定 Prometheus 3.16.0 和 Alertmanager 0.35.1；
2. 下载官方 linux-amd64 包及 SHA-256 清单并校验；
3. 启动只读 OpenMetrics exporter，指标值设为阈值以上；
4. 启动临时 Alertmanager，路由到本地 webhook；
5. Prometheus 加载 `fg_runbook_smoke_read_phase_high` 并连接 Alertmanager；
6. 等待 webhook 收到 `status=firing`；
7. 校验 `alertname=fg_runbook_smoke_read_phase_high`、`severity=warning`；
8. 清理 Prometheus、Alertmanager、exporter 和 webhook。

## 结果

```text
status=PASS
prometheus_version=3.16.0
alertmanager_version=0.35.1
alert=fg_runbook_smoke_read_phase_high
webhook_status=firing
duration=8.13–15.99s
```

可复现入口：

```bash
make rehearse-alertmanager-notification
```

## 边界

- 证明本地真实 Alertmanager 路由和 webhook 通知；
- 使用隔离指标值和本地 webhook，不是生产监控；
- 未覆盖生产 Alertmanager 集群、HA、路由抑制、静默、值班轮换、通知恢复、长期存储或 SLO；
- R21 继续保持部分交付。
