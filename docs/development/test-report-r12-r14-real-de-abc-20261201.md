# 真实 D/E 集成、R14 SIGKILL 恢复与 INT-02 A4 对接验证（2026-12-01）

## 背景与修复项

在 `main@42e6dc7` 完成本地 Python/Go/Node 环境初始化并启用 `COGNARA_REQUIRE_FG_DE_TESTS=1` 与真实 A/B/C `a4_rest` 路由联调时，定位并修复了以下阻塞问题：

1. **D/E SQLite 冷启动目录初始化**：`ontoexec/app/store.py` 的 `connect()` 在 `DE_DATA_DIR` 尚未创建时直接调用 `sqlite3.connect(PLATFORM_DB)` 导致 `python3 -m app.init_db` 与 `make fg-de-smoke` 失败；`ontoexec/scripts/fg_abc_a4_de_smoke.py` 未先初始化 `DE_DATA_DIR` 下平台库导致 `fg_api` 拒绝启动。已改为在 `store.connect()` 创建父目录、在 `fg_abc_a4_de_smoke.py` 先执行 `app.init_db`，并补充 `ontoexec/tests/test_store_init.py`。
2. **真实 D/E 取消/停止集成测试契约对齐**：
   - `TestFGDESyncRestartKeepsInterruptedExecutionBlocked`：补齐取消请求 `reason` 及服务执行重提的 `channel` + `correlation_context`，恢复对重启后中断执行 `409` 拦截的验证。
   - `TestFGDEUnknownExecutionCancelFailsClosed`：补齐 `TurnID` 与 `reason`，恢复对未知执行取消 fail-closed 返回 `404 ASSET_UNAVAILABLE` 的验证。
   - `TestStopClearsActiveTurnAndReportsRemoteCancel`：在已完成轮次上显式设置 `ActiveTurnID` 后调用 `/stop`，验证真实 D/E 远端取消状态透传与活动轮次清理。
3. **F/G A4 客户端对齐 INT-02 真实 A4 路由（Issue `#240`）**：
   - `backend/platform/internal/platform/connectors/abc/client.go` 的 `GetContext` 补齐 `1 MiB` 响应大小上限检查、`UseNumber()` 精确大整数解码与单 JSON 值尾随 token 校验；
   - `MapContextResponse` / `MapContextItem` 对齐 `modules/ontologymodel` 真实 `a4_rest.py` 返回字段：`professional.model_label`（兼容 `model_name`）、`professional.package_digest`、`asset.version.activation_revision`、`exact_reference`；
   - 新增 `ontoexec/scripts/fg_abc_int02_provider_smoke.py`，挂载真实 `build_abc_providers()` (`OfflineScene`) + `a4_rest.router`，联动真实 `cognara-dev` (`FG_CATALOG_MODE=abc`) 与 `fg_api` 完成端到端冒烟验证。

## 执行与结果

- **全量仓库回归（`make check`）**：通过（`bootstrap`、`check-de` 全部 231 + 123 pytest、R02/R18 文档与矩阵校验、Go `-race` 全量 `./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications`、前端 `test:cognara` + `vue-tsc` + `vite build`）。
- **全量真实 D/E Go API 集成回归**：
  ```text
  COGNARA_REQUIRE_FG_DE_TESTS=1 go test -tags=nomsgpack -count=1 ./internal/platform/api
  ```
  全部通过（`ok github.com/Tencent/WeKnora/internal/platform/api 150.906s`），包含前次因未启真实 D/E 跳过的 4 个 R14 SIGKILL 用例：
  - `TestPreparedModelAnswerSIGKILLRecoveryWithRealDE`
  - `TestModelContinuationSIGKILLBeforeFinalAnswerWithRealDE`
  - `TestResumeLeaseSIGKILLWaitsForExpiryBeforeReclaim`
  - `TestPredispatchSIGKILLRecoveryWithRealDE`
- **洁净目录冷启动冒烟与单测**：
  - `python3 -m pytest -q ontoexec/tests/test_store_init.py`：1 passed；
  - `COGNARA_SERVICE_TOKEN=smoke-token FG_PORT=18080 DE_PORT=18033 python3 ontoexec/scripts/fg_de_smoke.py`：通过；
  - `python3 ontoexec/scripts/fg_abc_a4_de_smoke.py`：通过（`ABC_A4 + D/E smoke OK`）；
  - `python3 ontoexec/scripts/fg_abc_int02_provider_smoke.py`：通过（`INT-02 real A4 + F/G + D/E smoke OK`，验证 `OfflineScene` 资产发现、`STANDARD` / `EXECUTION_CONTEXT` 映射、未知资产 fail-closed 与 D/E 服务发现）；
  - `modules/ontologymodel` INT-02：`scripts.poc.int02.verify_abc_provider` 与 `backend/tests/contract/test_int02_abc_provider.py` 26/26 passed。

## 边界

- INT-02 真实 A4 冒烟使用 `modules/ontologymodel` 离线 `OfflineScene`，未连接独立 MySQL 8.x 实库或 SC-SEED（Issue `#239`）；
- 本报告不修改 `docs/development/remaining-work-and-delivery-plan.md`（由 Codex 统一维护总账与交付状态）；生产 G1、跨主机租约、多实例原子恢复与 TLS 联调仍按原交付计划推进。

## 发布、授权与业务运行的浏览器联调

用 Chromium、F/G 和独立的 `fg_api` integrated 进程验证复制应用。新应用发布后，
管理员分别审核用户使用权、应用身份的补货服务调用权和物料缺口指标执行权。
只有使用权与服务调用权时，真实 D/E 返回 403；补齐当前发布引用的指标执行权后，
普通用户从门户进入复制应用，取得 SO1002 缺口结果并打开执行证据。

该验证使用临时存储、演示身份和集成测试数据，生产身份和业务数据仍待联调。
