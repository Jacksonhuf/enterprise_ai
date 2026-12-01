# FGX 操作差距表（D/E fg_api ↔ F/G）· v1.88

| FGX | 路径 | D/E | F/G ingress | 验收 / 测试 |
|:---:|---|:---:|:---:|---|
| **01** | **assets/discover** | **✓** | n/a | 选择器；正式分页Schema/错误信封；capture豁免 |
| **02** | **assets/context** | **✓** | n/a | R12-β；AssetContextResponse与正式错误信封 |
| **03** | **references/validate** | **✓** | n/a | R12-β；正式响应/错误信封 |
| **04** | **services/discover** | **✓** | n/a | R12-δ；正式分页Schema/错误信封 |
| **05** | **executions** | **✓** | n/a | 正式成功响应投影；X-Request-ID已强制；lookup/cancel/status已纳入同一capture门禁；正式/兼容请求差异已由漂移门禁固定，联合冻结仍OPEN；R12-δ |
| **06** | **service-executions** | **✓** | n/a | R12-β + input_schema；POST正式响应；X-Request-ID已强制 |
| 07 | executions/…/evidence | ✓ | n/a | R12-β |
| **08** | **executions/…/evidence** | **✓** | n/a | R12-β；EvidenceResponse与正式错误信封 |
| **09** | **service-executions/{id}** | **✓** | n/a | `test_fg_service_execution_lookup.py`；正式响应投影 |
| **10** | **audit-events** | **发** | **收** | `TestFGDEServiceExecutionDeliversUsageToFG`；capture `fg-callback` |
| **11** | **operations/status** | **✓** | n/a | `test_fg_operations_status.py`；ServiceAuth；正式错误信封；Go capture待 |
| **12** | **usage-events** | **发** | **收** | 同上 |
| **14** | **execution-requests/lookup** | **✓** | n/a | `TestFGDEExecutionLookupAfterService`；正式响应/错误信封；X-Request-ID已强制 |
| cancel | executions/*/cancel | **部分** | — | 意图/幂等/协作信号、正式CancelResponse与请求ID已本地验证；远端强制中止未验收 |
| 13–18 | outbox | 部分 | R13 | schema9 计划；F/G flush；D/E healthz pending |

门禁：`COGNARA_REQUIRE_FG_DE_EXTENDED=1` 时 `validate-fg-de-contract-coverage.py` 要求 ingress capture。

契约元数据门禁：`scripts/validate-fg-ae-implementation-status.py` 仅把固定Python
路由及所列本地测试证明的13个操作标为本地实现；Go上游未实现项保持独立状态，
FGX-18有界资源投影已本地实现。该状态不升级真实Go、MySQL、部署或UAT验收。

## 运行时兼容冻结 v1

`contracts/api/fg-ae-runtime-compat-v1.json` 现已登记表中18个正式FGX及3个
异步任务扩展。`scripts/validate-fg-contract-freeze.py` 同时校验契约哈希、
请求/成功/错误Schema、请求ID、幂等要求、实现归属、路由和证据。

FGX-06的正式`ExecutionRequest`与D/E兼容Profile差异仍是唯一业务契约OPEN项；
机器门禁固定其范围，不能据此宣称联合冻结已完成。
