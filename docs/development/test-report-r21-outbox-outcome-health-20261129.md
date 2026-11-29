# R21 Outbox审计结果积压指标专项（2026-11-29）

## 目标

健康/运维视图已有outbox总量、待投递、等待重试和耗尽数，但无法直接看出积压审计事件属于
success、partial还是failed。新增结果维度必须保持只读、无事件正文，也不能把usage事件中
同名私有字段误计为审计结果。

## 实现

`outbox_delivery_snapshot`新增固定形状：

- `outbox_pending_audit_outcomes`
- `outbox_exhausted_audit_outcomes`

两项均包含冻结审计枚举success、accepted、denied、failed、partial、canceled。仅匹配
`kind=audit-events`且outcome属于枚举的记录：

- READY/WAITING计入pending；
- EXHAUSTED计入exhausted；
- usage事件不参与审计结果计数。

健康接口通过既有展开原样返回，不新增写操作、网络投递或敏感字段。

## 验证

```powershell
$env:PYTHONUTF8='1'
..\.venv-integration\Scripts\python.exe -W error::ResourceWarning `
  -m pytest -q tests/test_fg_outbox_metrics.py tests/test_fg_outbox_inspect.py
```

结果：50项通过。新增测试验证partial/failed/success分流、usage排除、固定六枚举形状、
总量仍等于pending+exhausted，且健康响应不含私有事件字段。

完整discovery：

```text
Ran 392 tests in 97.509s
OK (skipped=3)
```

`compileall`、`pip check`和`git diff --check`通过。

## 边界

- 指标属于本地outbox当前积压，不是完整递增计数器、历史趋势或已消费证明。
- 未接入生产Prometheus告警、MySQL outbox或多实例聚合。
- R13/R21保持开发中或部分交付。
