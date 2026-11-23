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

## 尚未纳入 capture 的 FGX（登记豁免）

| FGX | 路径 | 原因 |
|---|---|---|
| 04 | `/internal/v1/services/discover` | 种子应用已内置服务引用；择器专项另测 |
| 05 | `/internal/v1/executions` | SO1002 主链走 service-executions；metric 另测 |
| 08–18 | 事件/outbox/取消等 | R13/R14；mockae 回归保留 |