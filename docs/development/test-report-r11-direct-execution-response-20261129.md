# R11 FGX-06 直接执行正式响应测试报告

日期：2026-11-29（北京时间）

> 后续更新：FGX-06的X-Request-ID门禁已由同日
> [test-report-r11-execution-request-id-20261129.md](test-report-r11-execution-request-id-20261129.md)
> 收口；本文保留成功响应投影切片当时的状态。

## 1. 范围与依据

本轮将D/E直接执行成功结果从内部D结构投影为冻结
`ExecutionResponse`，修改限响应投影、FGX-06成功路径、缓存重放兼容、专项测试与
开发说明。请求兼容Profile及已登记OPEN差异不在本轮单边改变。

依据：

- `contracts/api/fg-ae-v0.3.json`的ExecutionResponse。
- 现行Go资产适配器读取`execution_id`、`status`与`result`。
- 幂等重放必须返回同一正式结果，不能因缓存保存旧形状而回退。

## 2. 实现

- 内部D结果的`data`投影为正式`result`，不再向调用方返回`task_id/meta/data`。
- 从D结果的meta资产ID/版本生成实际ASSET依赖；没有可信版本时不伪造依赖。
- 字符串evidence ID投影为正式`{"execution_id": ...}`；保留合法对象形式。
- SUCCESS/EMPTY强制error=null；FAILED要求受控错误；PARTIAL生成partial_reason。
- 错误只保留code/message/retryable，不返回stage/detail/trace。
- 新成功完成结果以正式形状写入幂等完成缓存。
- 旧缓存命中时在返回前投影为正式形状，且不重新派发D；缓存字节不被就地迁移。
- 缓存中的实际依赖逐项校验类型、ID和版本；证据引用执行ID必须与结果一致，
  损坏或跨执行关联返回409 REFERENCE_NOT_READY。
- 非成功HTTP错误路径及UNCERTAIN保护保持原语义。

## 3. 验证

新增3个unittest：

- 成功结果通过ExecutionResponse Schema、字段正确，且同键重放不重新派发；
- 手工保存的旧D形状缓存可无派发投影为正式结果。
- 损坏依赖或跨执行证据引用的缓存不会被当作成功结果返回。

关联专项：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_direct_execution_contract tests.test_fg_r19_http_matrix tests.test_fg_operations_status tests.test_fg_integrated_orders_core tests.test_fg_validation_fixtures
```

结果：47项通过。另有一个pytest模块因本机未安装pytest，未计入通过证据。

当前完整非pytest回归：

```text
64个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- 正式ExecutionRequest的preconditions、rule_ref及兼容字段差异仍OPEN，本批只处理
  成功响应。
- 实际依赖只包含D结果可证明的资产；映射、运行配置等若无可信ID不臆造。
- 非成功HTTP响应仍沿用现有受控错误兼容路径，不宣称全部错误信封已冻结。
- 未执行真实Go客户端、真实MySQL/多实例或生产UAT；R11保持开发中。
