# R11 请求验证错误正式信封测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮收口F/G FastAPI层`RequestValidationError`响应与原冻结ErrorEnvelope不一致的
问题。范围只包括缺失请求体、畸形JSON和顶层形状不符合FastAPI声明；不改变原生
D/E接口的422业务分类，也不改变各路由内部的请求Schema校验。

依据：

- `contracts/api/fg-ae-v0.3.json`的ErrorEnvelope。
- `docs/development/fg-ae-contracts.md`要求FastAPI层错误统一为400
  `INVALID_REQUEST`，不返回Pydantic 422结构、异常文本或输入回显。
- 合法`X-Request-ID`原样回显，不以请求ID作为身份或授权依据。

## 2. 实现

- `RequestValidationError`统一调用固定400错误响应生成器。
- `error`只含`code/message/retryable`，移除`stage/detail`。
- 合法请求ID同步写入响应体和响应头。
- 缺失或非法请求ID生成安全`request_`加32位hex，不回显调用方非法值。
- 不返回Pydantic validation errors、异常文本、字段输入或私有内容。
- 仅作用于F/G app，原生D/E接口既有422语义不变。

## 3. 验证

请求体协议、有限JSON、恢复和取消关联15项通过：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_request_validation_errors tests.test_fg_json_request_integrity tests.test_fg_execution_lookup_contract tests.test_fg_cancel_request_contract
```

测试覆盖缺失body、未闭合JSON、顶层数组、合法请求ID和非法请求ID，并使用正式
ErrorEnvelope JSON Schema验证每个响应。注入的私有字段、异常文本及`stage/detail`
均不出现在响应中。

完整非pytest回归：

```text
76个测试文件
293/293通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时30.457秒、29.676秒、27.865秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 本批不证明真实代理/网关是否改写响应，也不证明Go ingress capture。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行真实MySQL/多实例、联合UAT或生产部署。
- 业务Schema和兼容Profile的既有OPEN差异不变；R11整体保持开发中。
