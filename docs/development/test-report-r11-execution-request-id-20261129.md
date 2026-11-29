# R11 FGX-06/07 请求ID fail-fast 测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮收口FGX-06直接执行与FGX-07服务执行的`X-Request-ID`通用协议差异，不改变
执行请求体兼容Profile、资源授权、幂等键、执行派发或正式成功/错误响应。

依据：

- `contracts/api/fg-ae-v0.3.json`的FGX_06和FGX_07参数均将
  `X-Request-ID`声明为`required: true`。
- `docs/development/fg-ae-contracts.md`第3.1节规定每个HTTP请求必须携带该头。
- 合法请求ID仅允许1—128位`[A-Za-z0-9_-]`，用于追踪，不作为身份或授权依据。

## 2. 实现

- 两路由完成服务身份和委托认证后，在请求体、Idempotency-Key和业务处理前校验
  `X-Request-ID`。
- 缺失、超长或含非法字符返回400 `INVALID_REQUEST`固定错误信封。
- 非法请求不进入资源授权、执行日志、幂等记录或业务派发。
- 非法调用方值不回显；响应中的安全`request_`加32位hex仅用于本次错误关联。
- 合法请求ID原样写入响应体和响应头；既有成功、业务错误和安全500语义不变。
- Go公共`cognitive.Client.Do`原本已统一生成该请求头，无需修改Go请求契约。
- Python直接执行、服务执行、R19 HTTP矩阵和订单核心调用方已同步。

## 3. 验证

直接执行与服务执行契约21项通过：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_direct_execution_contract tests.test_fg_service_execution_contract
```

新增两个请求ID门禁测试，分别覆盖缺失、含空格/标点及129字符三种非法值，验证：

- 返回400固定错误信封。
- 非法值不回显。
- 不调用资源授权。
- 不调用D执行或E服务执行门面。

完整非pytest回归：

```text
75个测试文件
286/286通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时28.132秒、28.236秒、27.402秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 本批只证明请求头格式与失败顺序，不证明真实Go ingress capture。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行Go编译、真实MySQL/多实例、真实G1、联合UAT或生产部署。
- 正式`ExecutionRequest`的preconditions/rule_ref/profile差异继续OPEN；
  异步任务管理端点与R11整体继续开发中。
