# R21 Prometheus 告警实际触发演练（2026-11-30）

## 目的

在已有真实 Prometheus target discovery/scrape 基础上，进一步验证 dry-run 规则能在
Prometheus 内实际评估并进入 firing，而不是只检查规则文本或渲染片段。

## 实现

扩展现有 `scripts/rehearse-prometheus-scrape.py`：

- 读取 `r21-alerting-dry-run.rules.json` 第一条工程门规则；
- 阈值保持为 4.0 秒；
- 为隔离 exporter 生成 5.0 秒的只读验证指标；
- Prometheus 配置 1 秒 scrape 和 evaluation；
- 加载同名告警 `fg_runbook_smoke_read_phase_high`，`for: 1s`；
- 等待 `/api/v1/alerts` 中告警状态变为 `firing`；
- 校验 `severity=warning`、`rehearsal=true` 标签；
- 同时查询指标值 5.0 和 target health `up`；
- 结束后清理 exporter 与 Prometheus。

## 结果

```text
status=PASS
prometheus_version=3.16.0
target_health=up
metric=cognara_fg_runbook_smoke_read_seconds
value=5.0
alert=fg_runbook_smoke_read_phase_high
alert_state=firing
duration=8.39–8.41s
```

可复现入口：

```bash
make rehearse-prometheus-scrape
```

## 边界

- 证明 Prometheus 规则加载、表达式评估和 firing 状态；
- exporter、阈值来源和运行环境均为隔离验证；
- 未连接 Alertmanager、生产告警路由、值班系统或通知恢复流程；
- 未证明生产 SLO、告警延迟、抑制规则或静默策略；
- R21 继续保持部分交付。
