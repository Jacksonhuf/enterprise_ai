# R11 max_rows 执行限制语义测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮修复直接执行正式字段`execution_options.max_rows`未生效的问题，修改限
`ontoexec/app/fg_api.py`、直接执行测试及开发文档。

依据：

- `ExecutionRequest.execution_options.max_rows`正式Schema。
- D1现有`limit`执行约束与task envelope。
- R11输出Schema/执行选项必须实际参与执行的要求。

## 2. 修复问题

Profile已允许max_rows，但D1只读取limit，因此调用方请求max_rows=1时D仍使用默认
100。max_rows与limit同时出现也没有明确冲突语义。

## 3. 实现

- 请求body与幂等摘要保持不变。
- 仅提供max_rows时复制execution_options并将其规范化为limit，删除max_rows。
- 同时提供max_rows和limit时返回400 INVALID_REQUEST，发生在资源授权和D派发前。
- max_rows类型和1—1000范围继续由兼容Profile校验。
- 既有Go limit调用保持不变。

## 4. 验证

专项：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_direct_execution_contract tests.test_fg_integrated_orders_core
```

结果：9项通过。max_rows=1实际进入D为`{"limit":1}`；max_rows+limit不调用D。

当前完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`184/184` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批只修复直接执行max_rows到D1 limit的语义映射，不改变D1默认limit或超限错误。
- `timeout_ms`、Go Runtime、真实C2/双进程和生产执行未重新验收。
- pytest风格事故矩阵未执行；本机无Go工具链。
- R11整体继续保持开发中。
