# R11 FGX-04 资产上下文正式响应测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮收口FGX-04
`POST /internal/v1/assets/context`的请求ID、成功Schema和正式错误信封，不改变
资产上下文内容、执行就绪状态、授权判断或回执签发语义。

依据：

- `contracts/api/fg-ae-v0.3.json`的AssetContextRequest/Response与ErrorEnvelope。
- R11逐操作契约，以及R21安全错误输出要求。

## 2. 实现

- 路由强制合法X-Request-ID，缺失/非法返回400 INVALID_REQUEST。
- 成功响应通过冻结AssetContextResponse Schema。
- DeError返回固定ErrorEnvelope，只含code/message/retryable。
- 普通Exception返回500安全INTERNAL_ERROR，不泄露异常文本。
- 无权限、未知资产及回执失败均不创建context receipt。
- `chip-gap-metric`继续为NOT_READY，不因Schema通过而放开执行。

## 3. 验证

新增3个unittest：

- chip-gap-metric成功响应通过AssetContextResponse Schema并签发回执；
- 撤权403、未知资产404、缺失请求ID 400均返回正式错误信封；
- 回执签发意外异常返回安全500且不留下回执。

专项命令：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_asset_context_formal tests.test_fg_internal_routes
```

结果：8项通过。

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

- 本地资产桥接不代表真实A目录服务、版本解析或范围裁剪已完成。
- 未执行真实Go客户端、真实MySQL/多实例或联合UAT；本机无pytest。
- 其他发现/引用路由仍待逐项正式错误迁移，R11保持开发中。
