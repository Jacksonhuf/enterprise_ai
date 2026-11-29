# R21 异步轮询配置 fail-fast 测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮修复`DE_FG_ASYNC_POLL_MS`非法时静默回退200ms的问题，改为配置校验和启动期
fail-fast。

依据：

- R21要求配置校验，错误配置不能静默运行。
- R14异步任务返回的recommended_poll_interval_ms必须是可信配置值。

## 2. 实现

- 未设置或空值继续默认200ms。
- 合法值必须是大于等于50的整数。
- 非整数、小数、0、负数和小于50的值抛出明确ValueError。
- fg_api启动在任何运行锁/worker启动前验证该配置；非法配置直接阻止启动。
- 任务提交时仍执行同一校验，不产生不一致的轮询建议。

## 3. 验证

新增3个unittest，异步配置/任务/smoke健康关联8项通过：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_async_poll_config tests.test_fg_async_tasks tests.test_fg_de_smoke_health_gate
```

完整非pytest回归：

```text
71个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- 轮询建议是客户端提示，不保证调用方按该间隔轮询。
- 真实异步worker生产调度、MySQL多实例和SLO仍未验收。
- 启动时自动调用store.init的显式初始化OPEN问题不在本批修改。
- R14/R21继续保持开发中或部分交付。
