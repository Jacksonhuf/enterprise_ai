# R02 App Detail, Editor, Releases & Chat Denied (403) States Test Report

- Date: 2026-12-01 (Asia/Shanghai, UTC+8)
- Branch: `cursor/r02-app-chat-denied-states-d21b` (stacked on `#350` / `cursor/r02-settings-denied-states-d21b`)
- Scope: Final 4 routes of `docs/development/fixtures/r02-list-state-matrix-v1.json` (achieving **23/23 routes = 100%** `denied` state coverage, 89 matrix cases total) + fail-closed 401/403/404 cleanup in `ApplicationDetail.vue`, `Editor.vue`, and `Chat.vue` + fixing `Chat.vue` welcome-over-error overlay bug.

## Summary of Changes

1. **Shared Fail-Closed Status Helper (`frontend/src/cognara/api.ts`, `frontend/src/cognara/api.test.ts`)**
   - Exported `isFailClosedStatus(error: unknown): boolean` returning `true` only for `APIError` with HTTP `401`, `403`, or `404`.
   - Added unit test covering `401`/`403`/`404` vs `400`/`409`/`429`/`500`/`502`/`503`/plain `Error`/`null`.
2. **Fail-Closed & Error-Overlay Fixes**
   - `frontend/src/cognara/views/Chat.vue`:
     - Guarded `.chat-welcome` with `v-if="!messages.length && !history.loading && !history.error"` so a `403`/`503` on `GET /api/v1/messages/:id/load` never overlays the welcome prompt (`从一个业务问题开始`) underneath `history.error`.
     - In `loadSession()` `catch (e)`, cleared `application`, `evidenceVisible`, `evidence`, `history.invalidate()`, `history.items = []`, and `history.cursor = null` on `401`/`403`/`404`.
   - `frontend/src/cognara/views/ApplicationDetail.vue`:
     - In `load()` `catch (e)`, cleared `application.value = null`, `selected.value = null`, and `restore.close()` on `401`/`403`/`404`.
   - `frontend/src/cognara/views/Editor.vue`:
     - In `loadModels()` `catch (e)`, reset `modelOptions.value` to the safe `validation-only` fallback on `401`/`403`/`404` and formatted errors via `formatAPIError(e)`.
     - In `openAssets()` and `openServices()` `catch (e)`, cleared `assets.value = []` / `services.value = []`, closed `pickerVisible.value = false` on `401`/`403`/`404`, and formatted errors via `formatAPIError(e)`.
3. **Smoke Suite, R02 Matrix (23/23 Complete), and CI Static Gate**
   - Updated `frontend/scripts-smoke.mjs` (`editorFailureStates`, `detailFailureStates`, `releaseHistoryFailureStates`, `chatFailureStates`) to verify HTTP `403` `AUTHORIZATION_DENIED` states and record `state: "denied"`.
   - Updated `docs/development/fixtures/r02-list-state-matrix-v1.json` (85 -> 89 cases; **23/23 routes** now include a passing `denied` state).
   - Added `frontend/scripts-check-r02-app-chat-denied.mjs`, whitelisted it in `.gitignore`, and wired `check:r02-app-chat-denied` into `frontend/package.json` (`test:cognara`).

## Verification Results

### 1. Frontend Automated Tests, Static Gates, Typecheck & Build
Command:
```bash
cd frontend && node --check scripts-smoke.mjs && npm run test:cognara && npx vue-tsc --noEmit -p tsconfig.cognara.json && npm run build && npm run check:cognara-bundle
```
- **Static gates**: 12/12 passed, including:
  - `R02 app/chat denied gate passed (23/23 matrix routes have passing denied states + ApplicationDetail/Editor/Chat fail-closed cleanup).`
- **Unit tests**: 163/163 passed (`0` failed, `0` skipped).
- **Typecheck**: `vue-tsc --noEmit -p tsconfig.cognara.json` passed (`0` errors).
- **Production build & bundle budget**: passed (`startup_js_bytes: 267407`, `total_js_bytes: 812215`).

### 2. Live Chromium End-to-End Verification (`127.0.0.1:5173` + `127.0.0.1:8080`)
8/8 assertions passed with `0` uncaught `pageerror`s:
1. `/build/apps/channel-replenishment/edit` (`403`): error banner (`应用配置访问授权已拒绝（请求编号：req-r02-editor-403）`), enabled `重新加载草稿`, `0` `保存草稿`, `0` `检查并发布`.
2. `/build/apps/channel-replenishment` (`403`): error banner (`应用详情访问授权已拒绝（请求编号：req-r02-detail-403）`), enabled `重新加载`, `0` `发布历史` tab, `0` `编辑草稿`.
3. `/build/apps/channel-replenishment?tab=releases` (`403`): error banner (`发布历史访问授权已拒绝（请求编号：req-r02-releases-403）`), enabled `重试加载`, `0` `.release-table tbody tr`, `0` `尚无发布记录`.
4. Regression C (`ApplicationDetail` releases recovery): after clearing 403 and clicking `重试加载`, live release rows loaded (`1` row) without page reload.
5. `/apps/channel-replenishment/chat/<session>` (`403` session): error banner (`会话访问授权已拒绝（请求编号：req-r02-chat-403）`), enabled `重试进入会话`, composer hidden, `0` `.message`, `.chat-welcome` hidden.
6. Regression A (`Chat.vue` message history `403`): error alert (`会话消息历史访问授权已拒绝（请求编号：req-r02-chat-history-403）`) rendered with `0` `.message` and `0` `.chat-welcome` (`从一个业务问题开始`) overlay.
7. Regression B (`Editor.vue` `openAssets()` `403`): formatted error with `request_id` (`资产目录访问授权已拒绝（请求编号：req-r02-assets-403）`) shown in editor alert, picker drawer remained closed.
8. Regression D (`Editor.vue` `loadModels()` `403`): formatted warning with `request_id` (`模型目录访问授权已拒绝（请求编号：req-r02-models-403）`) and `重新加载模型目录` button shown on `模型与提示词` tab.
