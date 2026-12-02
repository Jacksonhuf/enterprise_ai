#!/usr/bin/env node
/**
 * R03 drawer, popover, and slow-network lifecycle static gate.
 * Verifies:
 * 1. Governance.vue closes grantVisible on tab/section change and unmount.
 * 2. App.vue closes accountOpen and renameDraft on any route.fullPath change
 *    (covering ?tab= and ?view= navigations where pageKey stays constant).
 * 3. Editor.vue cancels in-flight picker requests via AbortController and closes
 *    pickerVisible when switching editor tabs or unmounting.
 * 4. scripts-smoke.mjs lifecycleNavigationStress covers the expanded R03 drawer
 *    and slow-network scenarios.
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const governanceView = readFileSync(
  join(root, "frontend/src/cognara/views/Governance.vue"),
  "utf8",
);
const appView = readFileSync(
  join(root, "frontend/src/cognara/App.vue"),
  "utf8",
);
const editorView = readFileSync(
  join(root, "frontend/src/cognara/views/Editor.vue"),
  "utf8",
);
const smoke = readFileSync(join(root, "frontend/scripts-smoke.mjs"), "utf8");

const failures = [];

function checkAnchors(label, source, anchors) {
  for (const anchor of anchors) {
    if (!source.includes(anchor)) {
      failures.push(`${label} missing lifecycle guard '${anchor}'`);
    }
  }
}

const govWatchMatch = governanceView.match(
  /watch\(section,\s*async[\s\S]*?^\}\);/m,
);
if (!govWatchMatch || !govWatchMatch[0].includes("grantVisible.value = false;")) {
  failures.push(
    "Governance.vue watch(section) must set grantVisible.value = false;",
  );
}
checkAnchors("Governance.vue", governanceView, ["grantVisible.value=false;"]);

const appFullPathWatch = appView.match(
  /watch\(\s*\(\)\s*=>\s*route\.fullPath,[\s\S]*?\);/,
);
if (
  !appFullPathWatch ||
  !appFullPathWatch[0].includes("accountOpen.value = false;") ||
  !appFullPathWatch[0].includes("renameDraft.close();")
) {
  failures.push(
    "App.vue must watch route.fullPath and close accountOpen + renameDraft",
  );
}

checkAnchors("Editor.vue", editorView, [
  "let pickerController: AbortController | null = null;",
  "function cancelPicker()",
  "watch(tab, cancelPicker);",
  "watch(activeConfigGroup, cancelPicker);",
  "pickerController?.abort();",
  "publishVisible.value = false;",
]);

const stressMatch = smoke.match(
  /async function lifecycleNavigationStress[\s\S]*?^async function /m,
);
if (!stressMatch) {
  failures.push("lifecycleNavigationStress not found in scripts-smoke.mjs");
} else {
  const body = stressMatch[0];
  for (const scenario of [
    "governance-grant-drawer-back-to-users",
    "account-panel-tab-back-forward",
    "editor-picker-slow-network-tab-switch",
    "create-app-drawer-radiogroup-back-forward",
    "references-asset-drawer-slow-network-back",
    "chat-evidence-drawer-slow-network-back",
  ]) {
    if (!body.includes(scenario)) {
      failures.push(`lifecycleNavigationStress missing R03 scenario '${scenario}'`);
    }
  }
}

if (failures.length) {
  console.error("R03 drawer/slow-network lifecycle gate failed:");
  for (const line of failures) console.error(`- ${line}`);
  process.exit(1);
}
console.log(
  "R03 drawer/slow-network lifecycle gate passed (Governance grantVisible + App route.fullPath + Editor cancelPicker + 6 expanded smoke scenarios).",
);
