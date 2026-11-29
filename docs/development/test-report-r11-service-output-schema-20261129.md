# R11 成功服务输出 Schema 测试报告

日期：2026-11-29（北京时间）

> 后续更新：PARTIAL的响应原因不变量已单独收口，见
> [test-report-r11-partial-reason-20261129.md](test-report-r11-partial-reason-20261129.md)。
> PARTIAL/EMPTY业务输出是否套用output_schema仍保持OPEN。

## 1. 范围与依据

本轮为E成功服务输出增加output_schema校验，修改限
`ontoexec/app/e.py`、bootstrap场景服务定义、专项测试及开发文档。

依据：

- 服务定义output_schema必须参与实际返回，而不只是目录展示字段。
- D/E结果Schema和F/G证据不得接受不合约定的成功数据。
- 既有SO1002/SO1003真实业务链。

## 2. 修复问题

E成功路径此前只生成output_mapping，不校验output_schema。同时bootstrap种子服务
把真实字符串/数字/布尔输出统一误声明为object，说明定义与实际结果长期不一致。
服务定义的Schema本身也只检查类型为对象，非法Schema会拖到运行期。

## 3. 实现

- 非空SUCCESS data在返回前使用Draft7验证output_schema。
- 不匹配返回EXECUTION_ERROR，detail.path最多256字符。
- 错误不回显输出值或原始Schema错误文本。
- E define在落库前check_schema校验input_schema/output_schema。
- bootstrap场景定义改为声明输出字段为开放属性Schema，不虚构统一object类型。
- 合法成功输出与真实订单链保持原行为。

## 4. 验证

专项：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_service_output_schema tests.test_fg_integrated_orders_core tests.test_fg_validation_fixtures
```

结果：4项通过。输出string要求但实际为number时返回EXECUTION_ERROR且不回显123；
合法string输出通过；非法input/output Schema均在落库前400；SO1002/SO1003真实
SQL链成功。

当前完整非pytest回归：

60个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`198/198` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批只校验非空SUCCESS输出；PARTIAL/EMPTY的Schema策略未定义，保持现状。
- 不把本批当作商业模型/真实C2/Go双进程输出质量验收。
- 运行中已完成但尚未存证的输出若违反Schema，会以受控错误返回，不进入成功缓存。
- pytest风格矩阵未执行；本机无Go工具链。
- R11整体继续保持开发中。
