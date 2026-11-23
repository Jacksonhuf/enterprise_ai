# FGX 操作差距表（D/E fg_api ↔ F/G）· v1.88

| FGX | 路径 | D/E | F/G ingress | 验收 / 测试 |
|:---:|---|:---:|:---:|---|
| 01 | assets/discover | ✓ | n/a | 选择器；capture 豁免 |
| 02 | assets/context | ✓ | n/a | R12-β |
| 03 | references/validate | ✓ | n/a | R12-β |
| 04 | services/discover | ✓ | n/a | R12-δ |
| 05 | executions | ✓ | n/a | R12-δ |
| 06 | service-executions | ✓ | n/a | R12-β + input_schema |
| 07 | executions/…/evidence | ✓ | n/a | R12-β |
| 08–09 | config projection | — | 部分 | R17；未冒充完成 |
| **10** | **audit-events** | **发** | **收** | `TestFGDEServiceExecutionDeliversUsageToFG`；capture `fg-callback` |
| **11** | receipts | ✓ | ✓ | `Receipts` 去重；无独立路由 |
| **12** | **usage-events** | **发** | **收** | 同上 |
| **14** | **execution-requests/lookup** | **✓** | n/a | `TestFGDEExecutionLookupAfterService`；idempotency 持久化 |
| cancel | executions/*/cancel | **NOT_SUPPORTED** | — | R14 契约桩；非宣称已中止 |
| 13–18 | outbox | 部分 | R13 | schema9 计划；F/G flush；D/E healthz pending |

门禁：`COGNARA_REQUIRE_FG_DE_EXTENDED=1` 时 `validate-fg-de-contract-coverage.py` 要求 ingress capture。