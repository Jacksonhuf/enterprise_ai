# R11 PARTIAL原因与fail-closed测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮收紧直接执行和服务执行`PARTIAL`响应的原因不变量，不决定PARTIAL/EMPTY业务
输出是否套用服务`output_schema`，也不改变EMPTY/SUCCESS/FAILED的既有Schema。

依据：

- `docs/development/fg-ae-contracts.md`：PARTIAL必须带原因，HTTP 200不等于完整成功。
- 已冻结ExecutionResponse/ServiceExecutionResponse要求PARTIAL提供
  `partial_reason`，并严格限制error的code/message/retryable。
- D截断结果具有可信`data.truncated=true`；其他缺少原因的部分成功没有足够证据。

## 2. 修复问题

直接执行与服务执行projector在PARTIAL缺少error时会自行生成
“Execution completed partially”或“Service execution completed partially”文本，
使上游缺失原因仍呈现为看似合规的成功。这违反了“不编造状态原因”和fail-closed原则。

## 3. 实现

- 服务执行PARTIAL必须有合法受控error，使用其message作为`partial_reason`。
- 直接执行PARTIAL优先使用受控error.message。
- 直接执行无error但可信`data.truncated=true`时，明确返回
  `Result truncated by execution limit.`。
- 其他无error的PARTIAL返回REFERENCE_NOT_READY，不输出伪造原因或成功元数据。
- 保持既有error code白名单、retryable类型和message长度限制。
- 本批不改变PARTIAL/EMPTY业务输出Schema策略，该策略继续OPEN。

## 4. 验证

PARTIAL/服务查询/直接执行/验证夹具关联47项通过：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_partial_reason tests.test_fg_service_execution_lookup tests.test_fg_direct_execution_contract tests.test_fg_validation_fixtures
```

新增4项覆盖：

- 直接截断使用明确截断原因。
- 直接PARTIAL无error且无可信截断信号时失败关闭。
- 服务PARTIAL无error原因时失败关闭。
- 服务PARTIAL的合法受控错误原因被原样投影。

完整非pytest回归：

```text
78个测试文件
300/300通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时31.075秒、32.055秒、27.171秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 5. 边界与后续

- 本批不证明Go/D/E真实双进程或HTTP capture中的PARTIAL原因一致性。
- PARTIAL/EMPTY业务输出Schema仍待联合冻结，不能把原因合法等同于输出完整。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行真实MySQL/多实例、联合UAT或生产部署。
- R11整体继续保持开发中。
