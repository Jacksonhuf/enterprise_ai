# R11 异步服务任务请求契约测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮补齐D/E异步任务提交入口对服务执行请求的契约复用，改动限
`ontoexec/app/fg_async_tasks.py`、专项测试、既有异步测试夹具及开发文档。

依据：

- `contracts/api/fg-ae-v0.3.json` 的 `ServiceExecutionRequest`。
- `docs/development/fg-ae-contracts.md` 的FGX-07及异步任务语义。
- 开发台账R11/R14：入口严格校验、非法请求不创建任务、不启动worker。

## 2. 修复问题

修复前 `/internal/v1/async-tasks` 只校验operation和部分service_ref：

- `channel`、`arguments`、完整`correlation_context`未按同步执行契约校验。
- 错误类型、超长ID、额外字段可能在服务授权或任务写入后才发现。
- 非对象直接调用可能产生未受控异常。

## 3. 实现

- 异步提交先确认请求为对象，再验证幂等键及可选operation。
- operation省略时默认`SERVICE_EXECUTION`，显式值只允许该操作。
- 剥离operation外层后，复用同步执行冻结Schema校验
  `service_ref/channel/arguments/correlation_context`及所有类型、长度和额外字段。
- 校验发生在任务所有者解析、服务授权、幂等摘要任务写入、租约获取和worker启动前。
- 合法异步请求仍原样传入worker；幂等键范围、任务ID、摘要、轮询、取消和恢复
  语义均不变。

## 4. 验证

专项及受影响回归：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_async_execution_contract tests.test_fg_async_tasks tests.test_fg_async_tasks_e2e tests.test_fg_async_task_lookup tests.test_fg_async_task_lookup_failed tests.test_fg_async_tasks_idempotent tests.test_fg_async_task_idempotency_lookup tests.test_fg_service_execution_contract tests.test_fg_r19_http_matrix
```

结果：22项通过。新增2个测试方法覆盖11类非法请求及合法worker透传；非法请求
不会创建任务文件、调用服务授权或启动worker，合法真实规则执行异步e2e仍成功。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 直接 `/internal/v1/executions` 仍存在冻结 `ExecutionRequest` 与现行Go调用的
  `preconditions`/`rule_ref`差异，需联合确认兼容方案。
- pytest风格事故注入未执行，当前环境未安装pytest。
- 本机无Go工具链，未执行Go编译、竞态和真实F/G双进程矩阵。
- 本批不改变异步执行控制、取消、恢复、幂等或响应结构，R11/R14整体仍为
  “开发中”。
