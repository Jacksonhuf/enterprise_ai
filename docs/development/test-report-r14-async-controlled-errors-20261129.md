# R14 异步任务受控错误正式信封测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮统一异步任务提交、轮询、取消三个入口的受控DeError HTTP响应。错误码和HTTP
分类保持不变，只移除`stage/detail`兼容字段；任务成功响应中的业务失败明细不变。

依据：

- `contracts/api/fg-ae-v0.3.json`的ErrorEnvelope只允许
  `code/message/retryable`。
- `ontoexec/contracts/fg_async_tasks.md`的任务隔离与错误处理约束。
- 意外异常已在上一轮统一为固定安全INTERNAL_ERROR。

## 2. 实现

- 三个入口捕获DeError后通过正式固定错误响应生成器返回。
- HTTP状态仍按原错误码分类，不把授权拒绝或冲突改成通用500。
- `error`只保留`code/message/retryable`；`stage/detail`不进入HTTP错误信封。
- 请求ID、归属、当前授权、幂等和取消副作用顺序保持上一轮语义。
- 后台任务记录内的业务`error.detail`不回写或删除，继续作为受权任务视图的一部分。
- 原生D/E接口和其他兼容FGX路由不在本切片范围。

## 3. 验证

异步请求ID、任务契约、取消意图等8项相关专项通过：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_async_request_id tests.test_fg_async_execution_contract tests.test_fg_async_cancel_intent
```

新增测试分别令提交、轮询、取消抛出带私有detail受控DeError，验证：

- 响应保留原错误码。
- 错误对象严格只有`code/message/retryable`。
- `stage/detail/trace_id`及私有detail不出现。
- 受控HTTP错误不会落入意外异常通用500路径。

完整非pytest回归：

```text
76个测试文件
294/294通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时29.282秒、28.770秒、27.515秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 本批不统一原生D/E接口或其他兼容FGX路由的旧错误详情。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行Go编译/capture、真实MySQL/多实例、联合UAT或生产部署。
- 后台任务成功/失败记录、跨进程恢复和远端取消语义不变；R11/R14仍开发中。
