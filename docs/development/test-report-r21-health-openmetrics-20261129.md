# R21 D/E健康OpenMetrics端点专项（2026-11-29）

## 目标

将已完成事件outcome积压、outbox重试状态和关键存储可用性以固定OpenMetrics文本暴露，
供本地Prometheus抓取和后续告警规则联调，同时不输出事件正文、路径、凭据或任意健康文本。

## 接口

```text
GET /healthz?format=prometheus
```

不带`format`时继续返回原JSON健康响应。

输出固定指标：

- `cognara_de_health_up`
- `cognara_de_outbox_total`
- `cognara_de_outbox_pending`
- `cognara_de_outbox_retry_ready`
- `cognara_de_outbox_retry_waiting`
- `cognara_de_outbox_exhausted`
- `cognara_de_outbox_audit_pending{outcome=...}`
- `cognara_de_outbox_audit_exhausted{outcome=...}`
- `cognara_de_completion_event_recovery_pending`
- `cognara_de_store_up{store=...}`

outcome标签固定为success/accepted/denied/failed/partial/canceled；存储标签固定为九个
已知逻辑名。仅输出非负整数，不复制私有状态字符串、异常或事件内容。

## 故障语义

- 健康JSON为DEGRADED时，OpenMetrics仍输出可验证文本但HTTP为503；
- outbox不可读时返回503，只输出`cognara_de_health_up 0`等固定状态，不回显路径或异常；
- usage事件不参与审计outcome积压；
- 指标来自当前本地队列快照，不是历史递增计数器。

## 验证

```powershell
$env:PYTHONUTF8='1'
..\.venv-integration\Scripts\python.exe -W error::ResourceWarning `
  -m pytest -q tests/test_fg_outbox_metrics.py tests/test_fg_health_outbox_unittest.py
```

结果：45项通过。新增测试验证OpenMetrics Content-Type、六outcome固定标签、
pending/exhausted分流、存储gauge、私有字段排除和outbox故障503脱敏。

完整discovery：

```text
Ran 392 tests in 86.588s
OK (skipped=3)
```

`compileall`、`pip check`和`git diff --check`通过。

## 边界

- 未实际启动Prometheus、配置抓取目标、导入告警规则或验证生产网络/TLS。
- 本地JSON单实例指标不能代替MySQL多实例聚合、SLO和联合运维验收。
- R21保持部分交付。

## 真实uvicorn HTTP补充

新增本机uvicorn子进程烟测：使用临时`DE_DATA_DIR`、显式bootstrap、当前服务令牌和合法
F/G基础URL启动真实HTTP服务，再请求`/healthz?format=prometheus`。验证：

- 进程实际进入lifespan并通过启动配置门禁；
- HTTP 200及OpenMetrics Content-Type；
- health、outbox、failed outcome和platform database固定指标存在；
- 响应不含临时数据目录路径；
- 子进程退出后连接与资源关闭。

专项通过，完整discovery更新为`404`项`OK (skipped=3)`。该证据仍是本机loopback，
不替代生产Prometheus抓取、TLS、多实例或SLO。
