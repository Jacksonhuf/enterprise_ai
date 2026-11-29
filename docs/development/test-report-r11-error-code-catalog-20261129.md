# R11 正式错误码目录完整性测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮校验F/G正式ErrorDetail枚举与Python DeError注册/HTTP映射的一致性。
不修改各业务路由的错误优先级、CancelResponse成功语义或原生D/E旧错误目录。

依据：

- `contracts/api/fg-ae-v0.3.json`的ErrorDetail code枚举。
- 身份失效401、无权403、冲突409、超时504等正式错误表。
- 未注册或未映射错误码不得静默落入默认502。

## 2. 实现

- 注册`AUTHENTICATION_REQUIRED`和`CANCELLATION_NOT_SUPPORTED`。
- 认证失败显式映射401。
- 取消不支持显式映射409，retryable=false。
- 其他正式错误码继续按既有400/403/404/409/429/500/502/503/504映射。
- `CANCELLATION_NOT_SUPPORTED`错误码与取消路由成功响应中的`NOT_SUPPORTED`业务状态
  保持区分，不互相替代。

## 3. 验证

新增目录完整性unittest，遍历全部正式ErrorDetail code，验证：

- 每个code可构造`DeError`。
- 每个code有显式预期HTTP状态。
- retryable与正式错误类别一致。
- 正式错误码集合与GF API目录完全一致。

错误目录/请求验证/认证/取消关联13项通过：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_error_code_catalog tests.test_fg_request_validation_errors tests.test_fg_authentication_required tests.test_fg_cancel_request_contract
```

完整非pytest回归：

```text
80个测试文件
319/319通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时34.395秒、30.987秒、30.744秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 本批证明目录一致，不证明真实Go ingress、代理或下游服务会按同状态执行。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行真实MySQL/多实例、SLO或联合UAT。
- 正式ExecutionRequest和PARTIAL/EMPTY输出策略等R11差异继续OPEN。
