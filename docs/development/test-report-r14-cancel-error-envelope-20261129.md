# R14 FGX-15/16 取消错误信封测试报告

日期：2026-11-29（北京时间）

> 后续更新：FGX-15/16正式CancelResponse成功枚举与X-Request-ID已由同日
> [test-report-r11-cancel-response-formal-20261129.md](test-report-r11-cancel-response-formal-20261129.md)
> 收口；本文保留错误信封切片当时的状态。

## 1. 范围与依据

本轮只收口直接执行与服务执行取消路由的错误响应，保留现有成功状态值和Go兼容载荷。

依据：

- 冻结ErrorEnvelope/ErrorDetail只允许request_id及code/message/retryable。
- 原键恢复状态应由lookup表达，不能依赖非正式error.detail。
- 本批未变更CancelResponse成功枚举兼容差异；后续切片已按冻结Schema收口。

## 2. 实现

- FGX-15/16的DeError统一返回固定ErrorEnvelope。
- 普通Exception返回安全500 INTERNAL_ERROR。
- 错误不返回stage/detail/trace或原始异常。
- 取消请求原因、Go trace pair、幂等键、目标归属及当前权限校验保持不变。
- 本批成功CANCEL_RECEIVED/CANCEL_ACCEPTED/NO_OP_ALREADY_COMPLETED等兼容值不变；
  后续已投影为正式枚举。
- 未强制X-Request-ID，避免影响现有Go取消调用；该差异保持OPEN。

## 3. 验证

新增1个取消意外异常unittest并强化非法请求/未知目标错误字段断言。取消请求、
幂等、意图和in-flight关联非pytest专项通过。

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_cancel_request_contract tests.test_fg_cancel_idempotent tests.test_fg_cancel_intent_lookup tests.test_fg_execution_cancel tests.test_fg_execution_cancel_completed tests.test_fg_execution_cancel_inflight
```

结果：8项通过。

当前完整非pytest回归：

```text
69个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- 本报告所示切片当时仍有CancelResponse成功状态枚举差异；后续已收口。
- 请求ID收紧、真实远端强制中止、MySQL多实例原子取消和UAT仍未验收。
- 本机无pytest；相关pytest安全矩阵未执行。
- R14/R11整体继续保持开发中。
