# R11 FGX-14 恢复 lookup 正式响应测试报告

日期：2026-11-29（北京时间）

> 后续更新：FGX-14的X-Request-ID缺口已由同日
> [test-report-r11-execution-lookup-request-id-20261129.md](test-report-r11-execution-lookup-request-id-20261129.md)
> 收口；本文第2、3节保留该切片当时的状态与测试数量。

## 1. 范围与依据

本轮收口FGX-14
`POST /internal/v1/execution-requests/lookup`的UNKNOWN成功Schema、正式错误信封和
意外异常边界，不改变恢复核验、资源权限或结果选择。

依据：

- `contracts/api/fg-ae-v0.3.json`的ExecutionLookupRequest/Response与ErrorEnvelope。
- NOT_FOUND/UNKNOWN不能证明业务未执行；safe_to_resubmit必须保守为false。

## 2. 实现

- 非法核心字段/兼容提示继续在恢复和资源查询前返回400。
- UNKNOWN成功响应通过ExecutionLookupResponse Schema。
- DeError返回固定ErrorEnvelope，只含code/message/retryable。
- 普通Exception返回安全INTERNAL_ERROR，不泄露异常文本。
- 既有owner、异步任务归属、当前权限、digest和cancel-intent enrichment保持不变。
- 本批当时为兼容现有异步/恢复调用暂未强制X-Request-ID，后续切片已收紧。

## 3. 验证

lookup契约专项3项通过：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_execution_lookup_contract
```

覆盖17类非法请求、兼容提示、UNKNOWN Schema、正式错误信封及意外异常安全500。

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

- 本报告所示切片当时未强制X-Request-ID；后续已完成调用方同步和强制校验。
- 本地JSON完成缓存不证明生产多实例原子lookup或MySQL持久化。
- 未执行真实Go/MySQL/多实例或联合UAT；本机无pytest。
- R11整体继续保持开发中。
