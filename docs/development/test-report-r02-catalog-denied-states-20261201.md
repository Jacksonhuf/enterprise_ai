# R02 目录页拒绝态（/assets、/services）（2026-12-01）

## 范围
- 任务：`remaining-work-and-delivery-plan.md` R02 列表状态矩阵缺口——`/apps` 已有 `denied`，`/assets` 与 `/services` 仅有 empty/error/loading。
- 责任边界：统一前端 F/G（`frontend/scripts-smoke.mjs`、fixture、静态门禁）；不改 `ontoexec/` 与 `modules/ontologymodel/`。

## 交付
- `catalogFailureStates` 增加 403 `AUTHORIZATION_DENIED`：断言错误文案、重试按钮、不叠加「暂无可引用内容」、卡片数为 0。
- `r02-list-state-matrix-v1.json` 为 `/assets`、`/services` 登记 `denied`。
- 新增 `scripts-check-r02-catalog-denied.mjs` 与 `catalogDeniedStates.test.ts` 作为无浏览器回归门禁。
- `References.vue` 既有 `collection.error` + EmptyState 互斥与 `PagedCollection` 403 清表行为已满足拒绝态，本切片未改目录业务契约。

## 验证
- `node frontend/scripts-check-r02-catalog-denied.mjs`
- `npm run test:cognara`（含新门禁与单元测试）

## 未关闭
- 完整 R02 全页面状态矩阵、Figma 签收、真实身份 403 与生产 UAT 仍开放。
- 本机完整 Chromium `COGNARA_R02_STATE_CAPTURE` 跑批依赖 F/G 宿主；CI/本地有宿主时由 `scripts-smoke.mjs` 执行。
