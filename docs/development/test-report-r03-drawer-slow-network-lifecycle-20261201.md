# R03 Drawer / Popover / Slow-Network Lifecycle Closure Verification Report (2026-12-01)

## Scope

Follow-up closure for `R03` (`偶发UI生命周期异常根因未确认 — 已复现并修复发布Drawer及恢复Dialog在Tab路由变化后残留，其他Drawer、慢网、真实身份与生产交互仍开放` in `docs/development/remaining-work-and-delivery-plan.md`), targeting remaining drawer, popover, and slow-network lifecycle leaks across `Governance.vue`, `App.vue`, `Editor.vue`, `Applications.vue`, `References.vue`, and `Chat.vue`.

## Root Causes Reproduced & Fixed

1. **`Governance.vue` (`grantVisible` leaked across `?tab=` Back/Forward)**
   - Root cause: `routeViewKey` ignores `?tab=` query changes so `Governance.vue` stays mounted across `/governance/access?tab=grants` → `/governance/access`. `watch(section, ...)` closed `grantMutation` and `exceptionChange` and cleared `selected`, but omitted `grantVisible.value = false;`.
   - Fix: Added `grantVisible.value = false;` inside `watch(section, ...)` and reset `grantVisible.value = false; selected.value = null;` inside `onBeforeUnmount`.
2. **`App.vue` (`#account-panel` popover and `renameDraft` leaked across `?tab=` / `?view=` Back/Forward)**
   - Root cause: `accountOpen.value = false; renameDraft.close();` only ran in `watch(() => pageKey.value, ...)`. Because `routeViewKey` strips `tab` and `/apps?view=...`, navigating Back/Forward across tab/view query params left `#account-panel` stuck open.
   - Fix: Added `watch(() => route.fullPath, () => { accountOpen.value = false; renameDraft.close(); });`.
3. **`Editor.vue` (slow-network asset/service picker Drawer popped open on the wrong tab)**
   - Root cause: `openAssets()` and `openServices()` passed `pageController.signal` to `loadOptions()` without a per-picker `AbortController` or a `watch(tab, ...)` cancellation hook. Under slow network on `GET /api/v1/cognitive/selectors/assets*`, switching from `能力引用` to `基本信息` before the response returned caused `pickerVisible.value = true` to open `选择认知资产` on the wrong tab.
   - Fix: Added `pickerController`, `cancelPicker()` (invalidating `pickerRequests`, aborting `pickerController`, clearing `pickerLoading` and `pickerVisible`), passed `controller.signal` through `loadOptions()`, wired `watch(tab, cancelPicker)`, and called `cancelPicker()` + `publishVisible.value = false` in `onBeforeUnmount`.

## Automated Gates & Build Verification

- `node --check frontend/scripts-smoke.mjs` — PASS
- `npm run test:cognara` — PASS (13/13 static gates including new `check:r03-drawer-lifecycle` + 163/163 unit tests)
- `npx vue-tsc --noEmit -p tsconfig.cognara.json` — PASS
- `npm run build` & `npm run check:cognara-bundle` — PASS (`startup_js_bytes: 267453`, `total_js_bytes: 812680`)

## Live Chromium Verification (6 Scenarios × 5 Rounds = 30 Rounds)

Executed against live Vite (`http://127.0.0.1:5173`) proxying live `cognara-dev` (`http://127.0.0.1:8080`) with `demo-admin`:

| # | Scenario | Rounds | Residual Drawer / Popover | Uncaught `pageerror` | Console Errors | Result |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `governance-grant-drawer-back-to-users` | 5/5 | 0 | 0 | 0 | PASS |
| 2 | `account-panel-tab-back-forward` | 5/5 | 0 | 0 | 0 | PASS |
| 3 | `editor-picker-slow-network-tab-switch` | 5/5 | 0 | 0 | 0 | PASS |
| 4 | `create-app-drawer-radiogroup-back-forward` | 5/5 | 0 | 0 | 0 | PASS |
| 5 | `references-asset-drawer-slow-network-back` | 5/5 | 0 | 0 | 0 | PASS |
| 6 | `chat-evidence-drawer-slow-network-back` | 5/5 | 0 | 0 | 0 | PASS |

All 6 scenarios are also permanently appended to `lifecycleNavigationStress()` in `frontend/scripts-smoke.mjs` and guarded by `frontend/scripts-check-r03-drawer-lifecycle.mjs`.

## Remaining Open Portion of R03

- Real external IdP identity (`R09/R10`) and production interactive stress remain open pending R09/R10 backend identity integration and production-like load validation.
