# R19/R13 UTC运行时间协议测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮统一D、D3、E和FG验证服务初始化的运行态时间格式为UTC RFC3339。不批量改写
历史存储中的带偏移时间，也不改变业务时点或数据快照日期含义。

依据：

- 正式线协议要求时间采用UTC RFC3339。
- 完成AuditEvent/UsageEvent必须使用同一发生时间。
- 证据留存截止时间不能随服务器本地时区变化。

## 2. 实现

- `d._now`、`d3._now`、`e._now`固定`datetime.now(timezone.utc)`。
- FG验证服务注册/发布初始化时间固定UTC。
- D3证据留存截止时间使用UTC当前时间减留存天数。
- 输出保持RFC3339带偏移格式，当前运行值为`+00:00`。
- 异步任务原有的Z后缀UTC格式保持不变。
- 历史数据不自动迁移；带其他合法偏移的时间仍按绝对时刻解析。

## 3. 验证

新增时间专项，解析D/D3/E当前时间输出并断言UTC偏移为零：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_timestamp_contract tests.test_fg_integrated_orders_core
```

完整非pytest回归：

```text
82个测试文件
322/322通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时35.331秒、32.248秒、30.457秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 本批不批量迁移历史库中其他时区偏移时间。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行真实MySQL/多实例、时钟同步、SLO或联合UAT。
- 时间格式统一不等于业务数据as_of或数据快照时点一致；相关语义仍依各契约。
