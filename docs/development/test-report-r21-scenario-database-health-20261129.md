# R21 集成业务数据库健康测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮将集成模式实际业务SQL纳入`/healthz`和D/E烟测，修改限
`ontoexec/app/scenario.py`、`ontoexec/app/fg_api.py`、烟测、测试及开发文档。

依据：

- R21健康/就绪、配置与可观测性要求。
- 场景层“UPSTREAM DB优先，否则local CSV”的现有数据源规则。
- `customer_orders`为订单业务链基础表。

## 2. 修复问题

集成模式执行订单和服务依赖业务SQL，但健康接口此前只检查平台库和JSON状态。
业务库缺失、损坏或缺少customer_orders表时仍可能返回UP。

## 3. 实现

- 新增`scenario.database_status()`：
  - UPSTREAM DB存在时优先检查它，否则检查local CSV DB。
  - 使用`mode=ro`和有界`SELECT 1 FROM customer_orders LIMIT 1`。
  - 缺失、损坏、不可读或缺表为`UNAVAILABLE`，且不创建或迁移数据库。
  - 正常schema为`AVAILABLE`。
- `/healthz`新增`scenario_database_status`：
  - rules-only模式为`NOT_REQUIRED`。
  - integrated模式要求`AVAILABLE`，否则整体503 DEGRADED。
- D/E烟测在integrated模式要求AVAILABLE，rules-only模式接受NOT_REQUIRED或
  AVAILABLE。

## 4. 验证

专项及受影响组合：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_scenario_database_health tests.test_fg_health_outbox_unittest tests.test_fg_de_smoke_health_gate tests.test_fg_integrated_orders_core
```

结果：20项通过。新增4个业务库探针测试，覆盖缺失不创建、local CSV可用、
UPSTREAM优先、损坏或缺表不可用；健康接口覆盖integrated AVAILABLE/UNAVAILABLE，
烟测覆盖规则和集成模式要求。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批验证本地SQLite业务库，不替代真实MySQL、生产C2数据源、多实例或备份恢复。
- `customer_orders`探针证明库可读且基础表存在，不证明全部业务表数据一致。
- 真实双进程D/E烟测未在本机运行，CI仍须按同一head执行。
- pytest风格矩阵未执行；本机无Go工具链。
- R21整体继续保持部分交付。
