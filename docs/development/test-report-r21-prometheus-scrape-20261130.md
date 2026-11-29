# R21 真实 Prometheus 抓取演练（2026-11-30）

## 目的

补齐 R21 只有 OpenMetrics 文本和 mock 校验、没有实际 Prometheus target/scrape
证据的缺口。本轮仍使用只读验证 exporter，不连接生产指标源。

## 实现

新增：

```text
scripts/rehearse-prometheus-scrape.py
make rehearse-prometheus-scrape
```

流程：

1. 固定 Prometheus `v3.16.0`；
2. 下载官方 linux-amd64 包和 `sha256sums.txt`；
3. 校验官方 SHA-256 后再解压；
4. 启动现有 `serve-openmetrics-exporter-mock.py`；
5. 生成只含本演练 job 的临时 scrape 配置；
6. 启动 Prometheus，等待 `cognara-fg-ci-exporter` target 变为 `up`；
7. 查询 `cognara_fg_runbook_smoke_read_seconds` 并校验值为 `2.2`；
8. 无论成功或失败都停止 Prometheus 和 exporter。

## 结果

```text
status=PASS
prometheus_version=3.16.0
job=cognara-fg-ci-exporter
target_health=up
metric=cognara_fg_runbook_smoke_read_seconds
value=2.2
duration=5.35–6.36s
```

可复现入口：

```bash
make rehearse-prometheus-scrape
```

附加检查：

```text
python3 -m py_compile scripts/rehearse-prometheus-scrape.py  PASS
```

## 边界

- 证明固定版本 Prometheus 能真实发现并抓取本仓库 OpenMetrics mock；
- exporter 仍是只读验证夹具，不是生产应用 exporter；
- 未连接生产 Prometheus、Alertmanager、长期存储或真实告警路由；
- 未验证抓取延迟、告警恢复、值班通知、保留策略或生产 SLO；
- R21 继续保持部分交付。
