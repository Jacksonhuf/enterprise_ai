# R11/R21主CI脚本UTF-8读取收口专项（2026-11-29）

## 问题

以下CI主入口依赖进程默认文件编码：

- `scripts/validate-contract-capture.py`：读取冻结契约与capture JSONL。
- `scripts/validate-fg-de-contract-coverage.py`：读取capture JSONL。
- `scripts/collect-runbook-smoke-summary.py`：读取Go烟测日志并写JSON摘要。
- `scripts/validate-r21-alerting-dry-run.py`、`render-r21-alerting-staging-prometheus.py`：
  读取规则JSON并写Prometheus渲染文件。
- `scripts/validate-r21-staging-alert-render.py`、`validate-staging-import-ticket.py`：
  读取渲染产物与工单JSON。
- `scripts/collect-tier-probe-summary.py`、`render-openmetrics-from-tier-summary.py`、
  `validate-openmetrics-tier-linkage.py`：读取分层探针日志、写摘要与OpenMetrics值并复核。
- Runbook/mixed-read指标渲染与联动校验、六指标全快照校验脚本也统一显式UTF-8。
- mixed-read日志收集器、OpenMetrics exporter草稿校验和loopback mock统一UTF-8。

跨平台运行、日志包含中文/Emoji或容器locale变化时，可能出现非确定性解码失败。

## 实现

- 十八个CI主脚本的输入统一显式`encoding="utf-8"`。
- Runbook摘要、Tier摘要和Prometheus/OpenMetrics渲染输出同样显式UTF-8。
- 告警规则要求最多100条、名称唯一；alert/metric/source标识必须为单行合法字符集。
- threshold/pilot必须为真正的正有限数值，排除bool、NaN、Infinity、负数和零。
- 不改变契约Schema、路径覆盖、烟测匹配、摘要字段或退出码。
- 主脚本仍要求真实date-time格式检查器；测试环境缺少可选
  `jsonschema[format-nongpl]`时，仅由测试子进程注入本地检查器，避免把环境缺口
  伪装成UTF-8通过。

## 验证

新增8项unittest，在子进程设置`PYTHONUTF8=0`：

- capture请求含中文和Emoji时，正式契约校验仍通过。
- D/E覆盖JSONL含Unicode marker时，required path覆盖仍通过。
- Runbook日志含Unicode时，读取、PASS识别、耗时提取与UTF-8 JSON写出均通过。
- 告警规则校验→6条Prometheus渲染→渲染文件校验的端到端流水线通过。
- Staging工单含中文和Emoji notes时，PENDING和CLOSED_SHAPE_ONLY夹具仍通过。
- 告警门禁拒绝bool/NaN/Infinity/负数阈值、重复名称及换行可注入标识。
- Tier探针Unicode日志→摘要JSON→4档OpenMetrics指标渲染→联动校验通过。
- tier→runbook→mixed-read→全快照链路最终恰好6个指标，关键值与各摘要一致。
- mixed-read日志生成摘要并进入完整快照；exporter草稿在无PyYAML时使用受限单行
  `expr`回退校验，仍要求六指标集合一致。
- 测试源码静态门禁要求所有`read_text/write_text`调用显式声明编码，并兼容UTF-8 BOM。

专项结果：

```text
Ran 9 tests in 3.808s
OK
```

完整非pytest基线：

```text
90个测试模块
370/370通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮墙钟分别为47.789秒、45.343秒、45.897秒；`unittest`报告测试耗时分别为
44.987秒、42.634秒、43.326秒。五项契约/元数据门禁、R21告警及六指标联动门禁、
`compileall`、`pip check`和`git diff --check`通过；260个改动/未跟踪文件秘密
模式扫描0命中。

## 边界

- 本批覆盖当前十八个相关CI入口，不代表`scripts/`下所有历史辅助脚本均已完成
  显式编码审计。
- 未执行GitHub Actions真实运行、前端/Go工具链、真实MySQL、多实例或联合UAT。
