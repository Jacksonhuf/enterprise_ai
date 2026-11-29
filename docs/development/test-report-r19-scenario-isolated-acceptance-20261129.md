# R19 场景服务隔离验收与回归修复（2026-11-29）

## 问题

场景验收脚本此前在完整discovery中要求显式夹具而跳过，长期没有自动运行入口。新增隔离
运行器后立即发现最新场景提交引入多项回归：

- `scenario.transaction`、只读`database_status`和sample limit门禁被移除；
- `scenario.build(force=True)`重新变成先删旧库、原地重建；
- 场景定义升级保存后把`PUBLISHED`重置为`REGISTERED`；
- 场景`output_schema`把所有映射值错误限制为object，导致部分场景输出被拒绝；
- 同提交还移除了E服务输出Schema校验、UTC时间、默认拒绝管理员/开发接口、有限JSON、
  上游路径脱敏和共享严格JSON读取。

## 实现

- 新增`check_scenario_acceptance.py`，在临时数据目录复制受控CSV与上游SQL，执行
  `bootstrap.ensure()`后串行运行指标/规则、四场景服务、控制台和对话演示验收；
- 临时目录结束即清理，不接触现有业务库；
- 恢复场景只读健康、事务、sample上限和临时库原子重建；
- 场景升级使用`get_service_record`读取原状态，保存后恢复
  PUBLISHED/DEPRECATED/RETIRED；
- 场景输出Schema只要求映射键存在，值类型由实际映射结果决定；
- 恢复E输出Schema校验、UTC时间、完整request ID和步骤execution_id；
- 恢复管理员/开发接口默认拒绝、显式启动初始化、有限JSON、逻辑库名脱敏、严格共享
  JSON读取及`EXECUTION_TIMEOUT=504`；
- CI新增隔离场景验收步骤。

## 验证

隔离场景验收：

```text
指标/规则：PASS 64 / ALL GREEN
四场景服务：PASS 37 / ALL GREEN
控制台：PASS 30 / ALL GREEN
对话演示：PASS 13 / ALL GREEN
Scenario acceptance passed with isolated temporary data.
```

受影响安全/契约专项44项通过；真实订单SQL核心链通过。

完整discovery：

```text
Ran 400 tests in 94.273s
OK (skipped=3)
```

`compileall`、`pip check`和`git diff --check`通过。

## 边界

- 场景数据来自仓库内受控SQL/CSV，不是生产A/B/C或真实MySQL。
- 控制台/对话检查验证页面结构和脚本入口，不替代Figma逐页像素、真实屏幕阅读器或外部模型验收。
- 临时SQLite与单进程环境不证明多实例并发、生产C2/G1或联合UAT。
- R19/R12保持开发中。
