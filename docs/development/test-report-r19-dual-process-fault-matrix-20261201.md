# R19 双进程故障矩阵测试报告（2026-12-01）

## 1. 范围与目标

补齐 R19 中“双进程故障矩阵”验证缺口：不再仅依赖进程内 FastAPI `TestClient` 或 mock HTTP 客户端，而是启动真实 Go F/G HTTP 服务、真实 Python `uvicorn` 子进程（`ontoexec` `app.fg_api:app` 与原生 `app.api:app`）、真实 SQLite 业务数据面（由 `ontoexec/data/upstream_src/create-database.sql` 转换的 `upstream.db`），以及真实本机 TCP HTTP G1/C2 故障注入服务与上游代理，覆盖跨进程集成订单 SQL 隔离、幂等冲突、退役版本/撤权零副作用、G1 obligations/故障 fail-closed、C2 HTTP 故障映射及聊天不编数字。

入口命令：`make check-r19-dual-process`（实际执行 `COGNARA_REQUIRE_FG_DE_TESTS=1 go test -tags=nomsgpack -race -count=1 -timeout=10m -v -run '^TestR19DualProcess' ./internal/platform/api`）。

## 2. 真双进程暴露并修复的 4 处缺陷

1. **`ontoexec/app/d2.py` — `principal_context` 未透传到 `HttpC2Adapter`**
   - 根因：`d2.dispatch()` 构造 `ctx` 时漏传 `"principal": env.get("principal_context") or {}`，导致 `HttpC2Adapter.execute()` 发送给 HTTP C2 提供方的 `principal_context` 始终为空对象 `{}`。
   - 修复：在 `d2.dispatch()` 的 `ctx` 中补传 `"principal": env.get("principal_context") or {}`。
2. **`ontoexec/app/d2.py` — U-06 结构化 `columns` 导致契约校验失败**
   - 根因：U-06 HTTP C2 提供方返回的 `columns` 为 `[{"name": "...", "data_type": "..."}]`，而 `ontoexec/contracts/task_result.schema.json` 要求 `data.columns` 为字符串数组 `array[string]`，导致原生 `app.api:app` 与 `app.fg_api:app` 在真 HTTP C2 成功路径触发 `contracts.result()` 失败（400/500）。
   - 修复：在 `d2.dispatch()` 的 `RELATIONAL_SEMANTIC_QUERY` 分支将字典形态列描述符按 `name` 归一化为字符串列名，同时保持 `HttpC2Adapter.execute()` 原始返回结构不变。
3. **`ontoexec/app/scenario.py` — `PurchaseOrder` 列名映射错误导致真 `upstream.db` 下 `/healthz` 永久 `503 DEGRADED`**
   - 根因：`UP_PROPERTY_COLUMN["PurchaseOrder"]` 将字段误写为 `"quantity": "quantity"`、`"expectedArrival": "expected_arrival"`，而 `create-database.sql` 实际列名为 `ordered_quantity`、`expected_arrival_date`，导致 `scenario.database_status()` 在使用真实 `upstream.db` 时始终返回 `UNAVAILABLE`。
   - 修复：修正为 `"quantity": "ordered_quantity"`、`"expectedArrival": "expected_arrival_date"`。
4. **`ontoexec/contracts/task_result.schema.json` — `error.code.enum` 缺少 `EXECUTION_TIMEOUT`**
   - 根因：`HttpC2Adapter` 与 `app/d.py` 在 C2 超时或 HTTP 504 时抛出 `DeError("EXECUTION_TIMEOUT", ...)`，但结果契约枚举未包含该错误码，导致 `contracts.result()` 将超时结果拒绝为 `400 INVALID_REQUEST` 而非 `504 EXECUTION_TIMEOUT`。
   - 修复：将 `"EXECUTION_TIMEOUT"` 加入 `task_result.schema.json` 的 `error.code.enum`。

## 3. 测试覆盖矩阵

### 3.1 Go ↔ Python 真实双进程套件（`backend/platform/internal/platform/api/r19_dual_process_fault_matrix_test.go`）

| 测试用例 | 链路与模式 | 覆盖场景与断言 | 结果 |
| --- | --- | --- | --- |
| `TestR19DualProcessIntegratedMultiOrderSQLIsolation` | Go F/G ↔ `uvicorn app.fg_api:app`（`DE_FG_DOWNSTREAM=integrated` + 真 `upstream.db`） | `SO1003`（`gap=0`, `can_commit=true`, `earliest=2026-04-08*`）与 `SO1002`（`gap=180`, `can_commit=false`）5 步 SQL 结果完全隔离、步骤证据可读、用量事件回传 | PASS |
| `TestR19DualProcessIdempotencyConflictAndCallerIsolation` | Go F/G ↔ `uvicorn app.fg_api:app` | 同 `Idempotency-Key` 换订单返回 `409 IDEMPOTENCY_CONFLICT`；不同调用方（`demo-user` vs `demo-engineer`）同 key 互不复用 | PASS |
| `TestR19DualProcessRetiredAndUnregisteredServiceFailClosed` | Go F/G ↔ `uvicorn app.fg_api:app` | 退役服务 `replenishment-gap@v1.1`（`503 CAPABILITY_UNAVAILABLE`）与未注册版本 `v9.9` fail-closed 且零用量副作用 | PASS |
| `TestR19DualProcessRevokedGrantZeroSideEffectsIntegrated` | Go F/G ↔ `uvicorn app.fg_api:app`（integrated） | 撤销 `replenishment-gap` 授权后聊天轮次返回 `403`，零消息、零用量、零 outbox，不编造缺口数字 | PASS |
| `TestR19DualProcessFgApiC2HttpFaultsAndPrincipalForwarding` | Go F/G ↔ `uvicorn app.fg_api:app`（`DE_C2_MODE=http`）↔ Go HTTP C2 | 7 个子用例：成功路径透传 `principal_context` 与 `X-Request-ID`；C2 HTTP `504`/`502`/`429`/`302`/畸形 JSON 错误映射；空行返回 `EMPTY` 且 `result=null` | PASS (7/7) |
| `TestR19DualProcessNativeG1HttpObligationsAndFailClosed` | Go HTTP G1/C2 ↔ `uvicorn app.api:app`（`DE_G1_MODE=http`, `DE_C2_MODE=http`） | 6 个子用例：`ROW_FILTER` 合并并透传主体至 C2；空交集 fail-closed（`403` 且 `c2Calls==0`）；未冻结 `ROW_LIMIT`/`TIME_WINDOW`/`COLUMN_MASK` fail-closed（`403` 且 `c2Calls==0`）；显式 `DENY` fail-closed（`403` 且 `c2Calls==0`） | PASS (6/6) |
| `TestR19DualProcessNativeG1AndC2HttpFaultsMatrix` | Go HTTP G1/C2 ↔ `uvicorn app.api:app` | 12 个子用例：G1 `502`/`503`/`302`/畸形 JSON/结构非法全映射 `403 AUTHORIZATION_DENIED` 且 `c2Calls==0`；C2 `504`（`504 EXECUTION_TIMEOUT`）、`502`/`429`/`302`/畸形 JSON/非法 rows（`502 EXECUTION_ERROR`）、空行（`200 EMPTY`） | PASS (12/12) |
| `TestR19DualProcessChatUpstreamFaultProxyNoFabrication` | Go F/G ↔ HTTP 故障代理 ↔ `uvicorn app.fg_api:app` | 4 个子用例（`429`/`502`/`503`/`504`）+ 正常放行对照：上游故障时聊天返回非 200 错误，零消息与零用量副作用，不编造业务数字 | PASS (4/4) |

### 3.2 Python 回归单测（`ontoexec/tests/test_fg_http_adapters_tcp.py`）

- `test_d2_dispatch_forwards_principal_context_to_http_c2`
- `test_d2_dispatch_normalizes_structured_u06_columns_for_contract_validation`
- `test_task_result_contract_accepts_execution_timeout`
- `test_scenario_database_status_available_with_upstream_schema`

## 4. 实测命令与结果（UTC+8 2026-12-01）

- `make check-r19-dual-process`：8 组 / 29 项子测试全部通过（`-race -count=1`）。
- `COGNARA_REQUIRE_FG_DE_TESTS=1 go test -tags=nomsgpack -race -count=1 -run '^TestFGDE' ./internal/platform/api/...`：全部通过（60.01s）。
- `DE_STARTUP_BOOTSTRAP=1 python3 -m pytest -q ontoexec/tests/test_fg_http_adapters_tcp.py ontoexec/tests/test_fg_r19_http_matrix.py ontoexec/tests/test_e2e.py ontoexec/tests/test_fg_scenario_database_health.py`：34/34 通过。
- `make check-de`：全部通过（含契约门禁、FGX 元数据门禁、R02/R18 同步门禁与 357+ D/E 用例）。

## 5. 仍开放边界

- 外部正式 C2/G1 提供方联调仍依赖上游真实服务地址与凭据；本报告使用本机真实 TCP HTTP 桩服务模拟故障与协议交互。
- `ROW_LIMIT`、`TIME_WINDOW`、`COLUMN_MASK` 因字段结构与语义未冻结，继续保持 fail-closed 拒绝（403 且不调用 C2）。
