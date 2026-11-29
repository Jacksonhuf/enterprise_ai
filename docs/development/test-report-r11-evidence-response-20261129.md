# R11 FGX-08 证据响应契约测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮验证并收口FGX-08
`GET /internal/v1/executions/{id}/evidence`的成功Schema、请求ID与错误信封，
不改变证据来源、执行归属判断、掩码规则或内容裁剪。

依据：

- `contracts/api/fg-ae-v0.3.json`的EvidenceResponse与ErrorEnvelope。
- R21要求证据/错误输出不泄露内部异常、路径或秘密。
- R11逐操作契约与HTTP捕获验证。

## 2. 实现

- 证据读取响应通过冻结EvidenceResponse的Draft 2020-12 Schema。
- 强制合法X-Request-ID；缺失/非法返回400 INVALID_REQUEST。
- DeError返回固定ErrorEnvelope，error只含code/message/retryable，不返回
  stage/detail/trace或原始异常。
- 成功响应只含execution_id、status、actual_dependencies、
  source_references、calculation_basis、redactions。
- 既有evidence.read授权及执行owner匹配保持不变；不把证据读取扩权。

## 3. 验证

新增2个unittest：

- 成功证据投影通过EvidenceResponse Schema及实际资产版本检查；
- 撤权403与缺失请求ID 400均使用正式错误信封。

专项命令：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_evidence_contract tests.test_fg_internal_routes
```

结果：7项通过。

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

- 证据数据本身来自本地平台SQLite夹具，不证明真实MySQL、G2审计回传或多实例。
- 成功Schema通过不证明敏感字段发现能力完整；字段名脱敏规则仍按既有专项验收。
- 未执行真实Go客户端、双进程、生产UAT；本机无pytest。
- R11整体继续保持开发中。
