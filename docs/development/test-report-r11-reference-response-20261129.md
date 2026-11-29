# R11 FGX-17 引用验证正式响应测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮收口FGX-17
`POST /internal/v1/references/validate`的请求ID、成功Schema及正式错误信封，
不改变固定资产/服务引用检查、当前资源授权或PASS/BLOCKED判定。

依据：

- `contracts/api/fg-ae-v0.3.json`的ReferenceValidationRequest/Response。
- 发布前引用检查不得把Schema通过当作授权、预约或永久有效性。

## 2. 实现

- 路由强制合法X-Request-ID。
- PASS/BLOCKED成功响应通过ReferenceValidationResponse Schema及PASS全VALID约束。
- DeError返回固定ErrorEnvelope，只含code/message/retryable。
- 普通Exception返回500安全INTERNAL_ERROR，不泄露异常文本。
- 非法请求仍在资源授权与引用检查前400。
- 合法请求仍按当前权限逐项检查；PASS不构成发布或执行授权。

## 3. 验证

引用验证契约专项5项通过：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_reference_validation_contract
```

覆盖非法字段/类型/数量、未知服务版本BLOCKED、成功Schema、缺请求ID和意外异常。

当前完整非pytest回归：

```text
66个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- 当前引用目录来自本地资产/服务夹具，不证明真实A目录、版本图或发布锁。
- 未执行真实Go/MySQL/多实例或联合UAT；本机无pytest。
- R11整体继续保持开发中。
