# D/E（fg_api）Contract Capture 台账 · R11-β

与 `contracts/api/fg-ae-v0.3.json` 对齐；`cognitive.Client.Do` 在 `COGNARA_CONTRACT_CAPTURE` 下写入 `provider: de-fg-api` 行。

## SO1002 链（R12-β）已捕获路径

| 方向 | 方法 | 路径 | 触发点 |
|---|---|---|---|
| F/G→D/E | POST | `/internal/v1/references/validate` | 发布检查 |
| F/G→D/E | POST | `/internal/v1/service-executions` | validation-only 聊天 |
| F/G→D/E | GET | `/internal/v1/executions/{id}/evidence` | 证据面板 |
| D/E→F/G | POST | `/internal/v1/identity/introspect` | 每次业务调用 |
| D/E→F/G | POST | `/internal/v1/authorization/check` | 资源判权 |

门禁：`scripts/validate-fg-de-contract-coverage.py`（Go `TestFGDEContractCaptureCoverage`）。

## R12-δ 增补路径（v1.85）

| 方法 | 路径 | 测试 |
|---|---|---|
| POST | `/internal/v1/services/discover` | `TestFGDEServiceDiscoverListsReplenishmentGap` |
| POST | `/internal/v1/executions` | `TestFGDEExecutionRuleDirectInvoke` |
| POST | `/internal/v1/assets/discover` | `TestFGDEContractCaptureCoverage`（选择器资产目录） |
| POST | `/internal/v1/assets/context` | `TestFGDEContractCaptureCoverage`（选择器资产上下文） |

`TestFGDEContractCaptureCoverage` 合并 SO1002 链 + 上四项写入同一 capture 文件。`TestFGABCModeWithLiveDE` 验证 `FG_CATALOG_MODE=abc` 时 SO1002 与 capture 仍有效。

## R11-β 恢复、取消与状态增补（2026-11-30）

| 方法 | 路径 | 触发点 |
|---|---|---|
| POST | `/internal/v1/execution-requests/lookup` | 直接执行后按原键与摘要恢复 |
| POST | `/internal/v1/executions/{id}/cancel` | 未知 execution 的正式 404 fail-closed |
| POST | `/internal/v1/service-executions/{id}/cancel` | 未知 service execution 的正式 404 fail-closed |
| GET | `/internal/v1/operations/status` | governance status 代理真实 D/E 状态 |

`runExtendedContractCapture` 由普通 D/E 和 ABC catalog 捕获测试共用；两张测试都在
`COGNARA_REQUIRE_FG_DE_EXTENDED=1` 下校验同一 capture 文件，当前共 13 条
`de-fg-api` 行。证据见
[test-report-r11-recovery-status-capture-20261130.md](./test-report-r11-recovery-status-capture-20261130.md)。

## v1.88 ingress（D/E→F/G，provider: fg-callback）

| 方法 | 路径 | 测试 |
|---|---|---|
| POST | `/internal/v1/audit-events` | `TestFGDEServiceExecutionDeliversUsageToFG` + capture |
| POST | `/internal/v1/usage-events` | 同上 |

## 尚未纳入 capture 的 FGX（登记豁免）

| FGX | 路径 | 原因 |
|---|---|---|
| 18 | `/internal/v1/resources/{id}/content-projection` | 当前 F/G 尚无调用点；在启用有界资源投影前不伪造 capture |
