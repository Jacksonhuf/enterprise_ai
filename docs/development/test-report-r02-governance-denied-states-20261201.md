# R02 治理页拒绝态与静态分区 fail-closed 清理（2026-12-01）

## 范围
- 任务：`remaining-work-and-delivery-plan.md` R02 页面状态矩阵——此前 10 条治理路由（`grants`/`users`/`groups`/`clients`/`roles`/`services`/`settings`/`audit`/`exceptions`/`usage`）仅有 empty/error/loading，缺少 `denied`（403）验收；同时发现 `Governance.vue` 静态分区刷新收到 401/403/404 时未清空旧 `data.value`，跨 Tab 切换亦未重置旧分区缓存与 `collection.error`。
- 责任边界：仅修改统一前端 F/G（`frontend/src/cognara/`、`frontend/scripts-smoke.mjs`、静态门禁、R02 矩阵夹具与测试报告）；不触碰 `ontoexec/` 与 `modules/ontologymodel/`。

## 交付
- `governanceFilters.ts` 新增 `shouldClearGovernanceData(error)`（对 `APIError` 401/403/404 返回 true，对齐 `PagedCollection` 与 `MessageHistory` 语义），并补单元测试。
- `Governance.vue`：
  - 静态分区加载遇 401/403/404 时清空 `data.value = { items: [] }`，避免权限撤销后旧用户/角色/配置/服务状态卡片继续滞留。
  - `watch(section)` 切 Tab 时失效并重置 `staticRequests`、`data.value`、`collection` 与 `error`，杜绝跨 Tab 旧行泄漏或旧 `collection.error` 屏蔽新分区空态。
- `scripts-smoke.mjs`：`governanceFailureStates`（9 条列表）与 `statusFailureStates`（服务状态）新增 403 `AUTHORIZATION_DENIED` 断言（错误提示、重试按钮可用、不叠加空态、表格行/状态卡为 0）。
- `r02-list-state-matrix-v1.json` 为 10 条治理路由补齐 `denied`（总数由 70 增至 80）。
- 新增静态门禁 `scripts-check-r02-governance-denied.mjs` 并接入 `npm run test:cognara`。

## 验证
- `npm run test:cognara`：全部静态门禁（含新门禁）与 161 项单元测试通过。
- `npx vue-tsc --noEmit -p tsconfig.cognara.json`：通过。
- `npm run build && npm run check:cognara-bundle`：3459 模块构建通过，`startup_js_bytes: 267332`，`total_js_bytes: 811632`。
- 真实 Chromium 浏览器回归（实时 Vite + `cognara-dev`）：
  - 全部 10 条治理路由 403 `AUTHORIZATION_DENIED` 均通过（0 行/0 状态卡、无空态误叠加、重试按钮可用、0 `pageerror`）。
  - 静态分区撤权刷新回归：`users` 3 行 → 403 刷新后 0 行；`services` 5 张状态卡 → 403 刷新后 0 张。
  - 跨 Tab 隔离回归：`users` 正常加载后切至 403 的 `groups`，0 行泄漏。

## 未关闭
- 其余路由（应用详情/编辑器/聊天/设置/发布历史）的 `denied` 状态、完整 R02/R18 签收、真实共享身份 403 与生产 UAT 仍开放。
