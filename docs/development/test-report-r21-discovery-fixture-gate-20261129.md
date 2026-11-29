# R21 Python完整回归场景夹具门禁专项（2026-11-29）

## 问题

`unittest discover`会导入全部`test_*.py`。三个场景验收脚本此前在模块导入时直接访问
默认场景库：

- `test_capabilities.py`访问不存在的operations表；
- `test_scenario_services.py`要求预先注册四个场景服务；
- `test_fg_integrated_orders.py`在未启用独立订单夹具时没有抛出unittest可识别的跳过。

因此完整回归在无场景数据环境中产生装载错误，不能作为稳定门禁，也不能用局部测试
通过冒充完整回归。

## 实现

- 场景指标和场景服务脚本要求显式`FG_SCENARIO_TESTS=1`；
- 独立订单测试要求显式`FG_INTEGRATED_ORDERS_TEST=1`，正常路径继续由
  `check_fg_integrated_orders.py`创建隔离存储；
- 未启用夹具时抛出`unittest.SkipTest`，pytest和unittest均可识别为跳过；
- 门禁位于导入应用适配器/默认场景库之前，无夹具时不读取或创建业务库；
- GitHub Actions在既有D/E专项后新增完整unittest discovery，
  `ResourceWarning`提升为错误。

## 验证

本地从仓库根目录执行：

```powershell
$env:PYTHONUTF8='1'
.\.venv-integration\Scripts\python.exe -W error::ResourceWarning `
  -m unittest discover -s ontoexec/tests -p 'test_*.py'
```

结果：

```text
Ran 387 tests in 41.579s
OK (skipped=3)
```

之前3个模块装载错误已消失；3项跳过均要求显式场景夹具，不是静默通过。Python
`compileall`、`pip check`和`git diff --check`通过。

## 边界

- 无场景数据的跳过不代表场景指标、四场景服务或独立订单夹具已经通过。
- 有夹具时需要设置相应开关并单独执行，仍不能由完整回归中的跳过推断业务验收。
- 真实MySQL、多实例、生产SLO和联合UAT未执行。
- R21保持部分交付。
