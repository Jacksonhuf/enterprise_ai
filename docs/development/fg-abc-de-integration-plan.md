# F/G 对接 ABC 与 D/E 任务清单（负责人：F/G）

> 更新：2026-11-23（Asia/Shanghai）  
> 范围：仅 **F/G 界面与平台 API**（`backend/platform` cognara、`frontend/src/cognara`）。不包含 ontoexec 内 D 引擎改造、不含 ABC 模块内 BE-08/BE-10 实现。

## 目标

1. **F/G ↔ D/E**：用户在 F/G 内完成资产/服务选择、发布、聊天调用、证据查看；全部由 `cognitive.Client` 访问 `ontoexec/app.fg_api` 的 `internal/v1/*`。
2. **F/G ↔ ABC**：资产目录与上下文对齐 **BE-09 A4**（HTTP 只读）；**不**在 F/G 内直连 MySQL、不执行 C2/BE-08 查询。
3. **界面闭环**：去掉「仅验证集」产品表述，用 `runtime-status` 标明真实数据源（bridge / abc / de）。

## 边界

| 责任方 | 内容 |
|--------|------|
| **F/G（你）** | selectors、应用引用、release-check、会话与 Agent 工具调用、治理 grants/outbox、References/证据 UI、A4 目录代理（可选模式） |
| **D/E** | `internal/v1` 契约实现、执行与证据字段、integrated 模式下 C2/G1 HTTP |
| **ABC** | A4/C1/G1/C2 权威服务、BE-08 版本消费、正式 G1 交付 |

## 阶段与任务

### P0 — 基线（阻塞后续）

- [x] **P0-1** 合并 `origin/main`（含 `modules/ontologymodel`），本地可引用契约与 A4 路由定义。
- [x] **P0-2** 精读 `BE-09_a4_discovery_context_contract.md`、`BE-02` G1、`BE-08` 中 A4/D 交接段；对照 `fg-de-contract-capture-ledger.md`。
- [x] **P0-3** 在 `implementation-status.md` 或本文件维护「当前 catalog = FG_VALIDATION」与目标状态。

### P1 — F/G ↔ D/E（优先交付）

- [x] **P1-1** 双进程联调：`uvicorn app.fg_api:8033` + `go run ./cmd/cognara-dev --demo --cognitive-url=http://127.0.0.1:8033`（`DE_FG_URL` 回 F/G）。见 `docs/development/fg-abc-de-ops.md`。
- [x] **P1-2** 走通界面路径：References → 应用草稿引用 → release-check → publish → Chat `cognitive_call_service` → 证据页。（`ontoexec/scripts/fg_de_smoke.py` + `TestFGDE*`）
- [x] **P1-3** ContractCapture 覆盖：`services/discover`、`executions`、`assets/discover`、`assets/context`（`validate-fg-de-contract-coverage.py` + `TestFGDEContractCaptureCoverage`）。
- [x] **P1-4** 治理：撤销 grant 后执行/证据拒绝（`TestFGDERevocationAndIsolation`）；工程师构建角色对验证资产的 discover 旁路见 `canResource`。
- [x] **P1-5** `References.vue`：根据 `GET /api/v1/cognitive/runtime-status` 展示目录来源，替代固定「验证集」文案。

### P2 — F/G ↔ ABC（A4 目录）

- [x] **P2-1** 配置：默认 `FG_CATALOG_MODE=abc`；`ABC_BASE_URL` 指向 cognitive_platform（仅服务端持有，不进前端）。只有显式 `bridge` 才用于 D/E 兼容回滚。
- [x] **P2-2** Go selector/handler：默认直连 `GET /api/a4/assets`；映射为现有 `asset_id`、`name`、`summary`、`lifecycle_revision`。
- [x] **P2-3** Context **STANDARD/EXECUTION** 默认经 `GET .../selectors/assets/{id}/context` 直连 A4；显式 bridge 才读 D/E；release-check 仍 D/E。
- [x] **P2-4** **EXECUTION_CONTEXT**：References 详情展示 `COMPATIBLE`/`NOT_READY` 与 `evidence_id`；执行仍仅经 D/E。
- [x] **P2-5** A4 错误码 → F/G API 错误与用户文案映射（503 时回退 D/E discover）。

### P3 — F/G 界面产品化

- [x] **P3-1** `runtime-status` 增加 `catalog_source`、`observability.cognitive_url`（与现有 outbox 字段并列）。
- [x] **P3-2** ApplicationDetail / Editor 引用卡片显示 `lifecycle_revision`、`data_source`（References 列表与详情）。
- [x] **P3-3** Chat 证据抽屉：渲染 D/E `upstream`（待 DE 回填 ABC 引用后启用字段）。
- [x] **P3-4** 审计：继续 `POST /internal/v1/audit-events`；ABC 凭证不进浏览器、不进日志。

### P4 — 验证与文档

- [x] **P4-1** CI 必跑：`TestFGDE*`、`fg_de_integration_test.go`、前端 `cognara/*.test.ts` 相关套件。
- [x] **P4-2** 可选 nightly：`FG_CATALOG_MODE=abc` + mock A4 或临时 cognitive_platform。（`TestAssetSelectorABC*`）
- [x] **P4-3** 运维一页纸：`COGNITIVE_URL`、`ABC_BASE_URL`、`FG_CATALOG_MODE`、服务 token 与 delegation 说明（`fg-abc-de-ops.md`）。

### P5 — CI 与编辑器收口

- [x] **P5-1** `fg-validation.yml` 增加 `fg_abc_a4_de_smoke.py`（`COGNARA_RUNTIME_BINARY=/tmp/cognara-dev`）。
- [x] **P5-2** Editor 资产标签/选择器展示 `data_source`、`lifecycle_revision`；A4 目录提示文案。
- [x] **P5-3** `implementation-status.md` 登记 `catalog_source` 与 assets context 路由。

### P6 — 界面与烟测加固

- [x] **P6-1** `fg_de_smoke.py` 探针：`runtime-status.catalog_source`、F/G assets discover/context。
- [x] **P6-2** `scripts-smoke.mjs`：`/assets` 断言目录来源文案与详情字段。
- [ ] **P6-3** GitHub Actions `validation` 若仍「0 steps / log not found」，属仓库计费/配额限制，非本 PR 代码失败（需恢复 Actions 额度后复跑）。

### P7 — mock A4 夹具与详情页

- [x] **P7-1** `ontoexec/scripts/mock_a4_fixture.py`：可独立启动的 BE-09 形 A4 夹具；烟测复用。
- [x] **P7-2** browser smoke 自动探测 Chrome/Chromium 可执行文件。
- [x] **P7-3** ApplicationDetail 展示草稿资产标签（含目录 `data_source`/`revision`）与 `catalog_source`。

## 协作项（非 F/G 实现，但需联调窗口）

- D/E：`HttpC2Adapter` 与 BE-10 形状对齐（影响 evidence `upstream`，非阻塞 P1）。
- ABC：正式 G1 `decide` 与 F/G `authorization/check` 联合验收。
- 总体验收：`ABC_BACKEND_E2E`（独立里程碑）。

## 参考

- `ontoexec/FG_INTEGRATION.md`
- `docs/development/remaining-work-and-delivery-plan.md`（R11–R14、FG–DE 捕获）
- Canvas：**F/G 对接 ABC 与 D/E 任务计划**（与本文同步）
