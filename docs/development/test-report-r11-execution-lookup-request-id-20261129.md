# R11 FGX-14 恢复 lookup 请求ID fail-fast 测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮收口FGX-14
`POST /internal/v1/execution-requests/lookup`的`X-Request-ID`差异，不改变恢复记录
归属、当前权限、摘要冲突、异步任务归属或取消意图增强规则。

依据：

- `docs/development/fg-ae-contracts.md`第3.1节规定每个HTTP请求必须携带
  `X-Request-ID`。
- `contracts/api/fg-ae-v0.3.json`的FGX_14参数已将该头声明为`required: true`。
- 合法请求ID仅允许1—128位`[A-Za-z0-9_-]`，用于追踪，不作为身份或授权依据。

## 2. 实现

- FGX-14完成服务身份与委托认证后，在请求体校验、恢复或异步任务查询前校验
  `X-Request-ID`。
- 缺失、超长或含非法字符返回400 `INVALID_REQUEST`固定错误信封。
- 非法调用方值不回显；响应中的安全`request_`加32位hex仅用于本次错误关联。
- 合法请求ID原样写入响应体和响应头，既有UNKNOWN/COMPLETED、错误信封和
  安全500语义不变。
- 同步Python恢复、异步、取消关联、直接执行和订单测试调用方。
- Go公共`cognitive.Client.Do`原本已统一生成该请求头，本批无需修改Go请求契约。

## 3. 验证

FGX-14契约测试4项通过：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_execution_lookup_contract
```

新增请求ID门禁覆盖缺失、含空格/标点及129字符三种非法值，验证返回400、
不回显非法值，且不进入资源授权或恢复执行。

恢复、异步、取消关联、直接执行、R19、订单核心相关专项37项通过。

完整非pytest回归：

```text
75个测试文件
281/281通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时28.025秒、26.181秒、27.694秒。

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
- 本地JSON完成缓存仍不证明生产多实例原子lookup或数据库持久化。
- 正式`ExecutionRequest`的preconditions/rule_ref/profile差异继续OPEN；
  R11整体保持开发中。
