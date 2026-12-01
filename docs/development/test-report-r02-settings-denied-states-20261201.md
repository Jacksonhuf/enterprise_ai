# R02 Settings Denied (403) States & Fail-Closed Model Clearing Test Report

- Date: 2026-12-01 (UTC+8)
- Branch: `cursor/r02-settings-denied-states-d21b` (stacked on `#348` / `cursor/r02-governance-denied-states-d21b`)
- Scope: Unified frontend (`frontend/src/cognara/`, `frontend/scripts-*`, `docs/development/fixtures/r02-list-state-matrix-v1.json`) — strictly within F/G + frontend ownership.

## Summary of Changes

1. **Fixed fail-closed model-list leaks in `frontend/src/cognara/views/Settings.vue` and `frontend/src/cognara/settingsDraft.ts`**:
   - Exported `shouldClearSettingsData(error)` in `frontend/src/cognara/settingsDraft.ts` returning `true` for `APIError` with HTTP status `401`, `403`, or `404` (matching `PagedCollection`, `MessageHistory`, and `shouldClearGovernanceData`).
   - Updated `Settings.vue` `loadPage()` so `/models` items are buffered in a local `loadedModels` variable and committed to `models.value` only after both `/models` and `/settings/<section>` succeed for the active request generation. If either request fails with `401`/`403`/`404`, `models.value` is cleared to `[]`.
   - Updated `Settings.vue` `testModel()` catch path to clear `models.value = []` and skip the fallback `GET /models` call when `shouldClearSettingsData(e)` is true, preventing previously rendered model cards from remaining visible after authorization revocation.
2. **Added R02 `denied` (403 `AUTHORIZATION_DENIED`) coverage across all 5 settings routes**:
   - Extended `settingsFailureStates`, `settingsSectionFailureStates`, and `modelSettingsFailureStates` in `frontend/scripts-smoke.mjs` with `denied` assertions for `/settings/general`, `/settings/tenant`, `/settings/profile`, `/settings/public`, and `/settings/models`.
   - Added 5 `"state": "denied"` entries to `docs/development/fixtures/r02-list-state-matrix-v1.json` (80 → 85 cases).
3. **Added automated unit test & CI static gate**:
   - Added `shouldClearSettingsData` unit test in `frontend/src/cognara/settingsDraft.test.ts`.
   - Added `frontend/scripts-check-r02-settings-denied.mjs`, whitelisted it in `.gitignore`, and wired `check:r02-settings-denied` into `frontend/package.json` (`test:cognara`).

## Verification Evidence

### Automated Gates, Unit Tests, Typecheck & Production Build

```text
cd frontend && npm run test:cognara && npx vue-tsc --noEmit -p tsconfig.cognara.json && npm run build && npm run check:cognara-bundle
```

- Static gates: 11/11 passed (including `R02 settings denied gate passed (5 settings routes in smoke+matrix + Settings.vue fail-closed cleanup).`)
- Unit tests (`node --import tsx --test`): 162/162 passed, 0 failed
- Typecheck (`vue-tsc --noEmit -p tsconfig.cognara.json`): 0 errors
- Build & bundle budget (`vite build` + `check:cognara-bundle`): passed (`startup_js_bytes: 267332`, `total_js_bytes: 811805`)

### Live Chromium Browser Verification

Executed headless Chromium (`playwright-core` + `/usr/local/bin/google-chrome`) against live Vite (`http://127.0.0.1:5173`) proxying to live `cognara-dev --demo` (`http://127.0.0.1:8080`):

- `denied:/settings/general` — passed (`设置访问授权已拒绝`, `重试加载` enabled, `保存` disabled, `无法编辑` badge)
- `denied:/settings/tenant` — passed (`企业设置`, `设置访问授权已拒绝`, `重试加载` enabled)
- `denied:/settings/profile` — passed (`个人资料`, `设置访问授权已拒绝`, `重试加载` enabled, `保存` disabled, `无法编辑` badge)
- `denied:/settings/public` — passed (`公共配置`, `设置访问授权已拒绝`, `重试加载` enabled, `保存` disabled, `无法编辑` badge)
- `denied:/settings/models` — passed (`模型配置访问授权已拒绝`, `重试加载` enabled, 0 `.settings-model-row`, 0 `测试连接`, 0 `当前没有可用模型`)
- `regression:models-200-settings-403-atomic` — passed (`GET /models` 200 + `GET /settings/models` 403 renders 0 `.settings-model-row` and shows error alert)
- `regression:testModel-403-clears-models` — passed (clicking `测试连接` under 403 drops `.settings-model-row` from 1 → 0 and skips fallback `GET /models`)
- `recovery:settings-models-retry` — passed (clicking `重试加载` after removing interception restores live models from `cognara-dev` with 0 error alerts)
- `zero-pageerrors` — passed (0 uncaught runtime errors)
