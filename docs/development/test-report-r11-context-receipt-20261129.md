# R11 BASIC_METRIC 上下文回执绑定测试报告

日期：2026-11-29（北京时间）

> 后续更新：context_receipt已由进程内存迁移为本地原子文件持久验证库，见
> [test-report-r11-context-receipt-persistence-20261129.md](test-report-r11-context-receipt-persistence-20261129.md)。
> 本文保留初次可信绑定切片当时的状态。

## 1. 范围与依据

本轮将直接BASIC_METRIC的`preconditions.context_receipt`从仅格式校验升级为可信
绑定校验，修改限`ontoexec/app/fg_support.py`、`ontoexec/app/fg_api.py`、相关测试
夹具及开发文档。

依据：

- `docs/development/fg-ae-contracts.md`的V0.3直接执行preconditions要求。
- FGX-04签发context_receipt与FGX-06直接执行关系。
- 现行Go Runtime先读取EXECUTION_CONTEXT再执行BASIC_METRIC的调用顺序。

## 2. 修复问题

直接metric路径此前只确认context_receipt为非空字符串；无法阻止：

- 主体/应用/用户与当前委托不一致的receipt。
- 不覆盖目标asset_id的receipt。
- STANDARD/SUMMARY级别receipt被用于执行。
- 过期receipt继续使用。

## 3. 实现

- 新增强制BASIC_METRIC receipt校验：
  - 必须存在且未过期。
  - tenant_id、actor_user_id、application_id与当前委托完全一致。
  - 目标asset_id必须包含在receipt版本集合中。
  - level必须为EXECUTION_CONTEXT。
- 缺失/未知/过期/目标或级别错误返回400 INVALID_REQUEST；主体不匹配返回403
  AUTHORIZATION_DENIED。
- 签发和校验时清理过期内存receipt，避免无界累积。
- BASIC_RULE保持兼容，不强制receipt；已明确未接通的chip-gap-metric仍先返回
  既定503。
- 同步更新metric直接执行测试夹具，签发与当前主体/目标绑定的测试receipt。

## 4. 验证

专项及受影响回归：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_context_receipt_preconditions tests.test_fg_direct_execution_contract tests.test_fg_validation_fixtures tests.test_fg_integrated_orders_core
```

结果：29项通过。新增2个receipt单元测试及1个HTTP metric测试，覆盖成功绑定、
缺失、未知、过期、目标不符、级别错误和主体不匹配；缺receipt不进入D派发。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本报告所示切片当时存储于单进程内存；后续已改为本地持久验证存储，但仍不等同
  生产MySQL多实例共享回执、持久授权或撤销列表。
- 本批只强制BASIC_METRIC；BASIC_RULE正式Schema差异仍OPEN。
- 真实Go Runtime、C2 adapter和商业指标执行未在本机运行，CI仍需按同一head验证。
- pytest风格事故矩阵未执行；本机无Go工具链。
- R11整体继续保持开发中。
