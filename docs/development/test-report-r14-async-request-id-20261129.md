# R14 异步任务扩展请求ID与安全异常测试报告

日期：2026-11-29（北京时间）

> 后续更新：三入口DeError HTTP响应已进一步统一为正式三字段信封，见
> [test-report-r14-async-controlled-errors-20261129.md](test-report-r14-async-controlled-errors-20261129.md)。

## 1. 范围与依据

本轮收口异步任务扩展的三个HTTP入口：

- `POST /internal/v1/async-tasks`
- `GET /internal/v1/async-tasks/{id}`
- `POST /internal/v1/async-tasks/{id}/cancel`

不改变任务归属、service.invoke判权、请求摘要、幂等、取消意图或协作中止语义。

依据：

- `docs/development/fg-ae-contracts.md`第3.1节规定每个HTTP请求必须携带
  `X-Request-ID`。
- `ontoexec/contracts/fg_async_tasks.md`的任务隔离与取消契约。
- 合法请求ID仅允许1—128位`[A-Za-z0-9_-]`，只用于追踪，不作为授权或幂等依据。

## 2. 实现

- 三入口在服务身份与委托认证后立即校验`X-Request-ID`。
- 缺失、超长或含非法字符返回400 `INVALID_REQUEST`固定错误信封。
- 非法请求不进入当前`service.invoke`授权、任务读取、任务创建或取消状态写入。
- 非法调用方值不回显；安全`request_`加32位hex仅用于本次错误关联。
- 合法请求ID原样进入请求关联；既有异步提交、轮询、取消和恢复行为不变。
- 所有Python异步任务测试调用方已同步请求头；Go公共认知客户端原本已统一发送。
- 三入口的未预期异常统一返回固定安全500，只含
  `request_id/code/message/retryable`，不返回异常类型、文本、堆栈或存储细节。

## 3. 验证

新增异步请求ID专项通过：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_async_request_id
```

请求ID测试覆盖三入口各自的缺失、含空格/标点及129字符请求ID，共9个HTTP场景。
每个场景均验证返回400、固定错误信封，并确认任务提交、任务读取和取消函数未被调用。
安全异常测试分别令提交、轮询、取消处理抛出含私有文本的`RuntimeError`，验证三个
入口均返回固定500信封且不回显异常文本。

完整非pytest回归：

```text
76个测试文件
288/288通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时29.642秒、27.988秒、29.840秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行Go编译/capture、真实MySQL/多实例、联合UAT或生产部署。
- 安全500不代表后台worker已停止或任务已恢复；异步任务JSON存储和单进程锁仍不
  证明生产跨进程原子队列。
- Go Turn重启、远端强制中止及R11/R14整体仍保持开发中。
