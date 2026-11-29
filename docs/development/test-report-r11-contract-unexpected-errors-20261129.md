# R11 正式路由意外异常信封测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮为已正式化的FGX-06/07/08/09路由补充普通`Exception`边界，避免意外异常落入
框架默认500响应而无法满足ErrorEnvelope。

依据：

- 冻结ErrorEnvelope要求安全request_id及code/message/retryable。
- 异常裁剪不能改变底层执行UNCERTAIN、证据权限或业务记账。

## 2. 实现

- FGX-06直接执行、FGX-07服务POST、FGX-08证据GET、FGX-09服务执行GET各自在路由包装层
  捕获未预期Exception。
- 返回500且固定INTERNAL_ERROR/retryable=true，仅含安全错误信封。
- 不返回异常类型、消息、堆栈、stage/detail或路径。
- DeError仍按原受控状态映射。
- 直接执行在资源异常传播前已由执行日志标记UNCERTAIN，路由包装不清除该记录。
- 其他尚未正式化的兼容路由不改动。

## 3. 验证

新增4个unittest，正式路由合同/查询/证据专项30项通过：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_direct_execution_contract tests.test_fg_service_execution_contract tests.test_fg_service_execution_lookup tests.test_fg_evidence_contract
```

当前完整非pytest回归：

```text
65个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- 捕获不等于底层故障恢复；UNCERTAIN仍需原键lookup和人工/受控恢复。
- 未执行真实Go、MySQL/多实例或联合UAT；本机无pytest。
- 其他兼容路由仍待逐项决定错误信封迁移策略，R11保持开发中。
