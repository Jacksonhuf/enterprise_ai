#!/usr/bin/env node
/**
 * R02 gate: all 5 settings routes must register denied (403) states alongside
 * their existing error/loading/(empty/forbidden) states, and Settings.vue must
 * fail closed by committing models atomically after both reads succeed and
 * clearing cached models on 401/403/404.
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const smoke = readFileSync(join(root, "frontend/scripts-smoke.mjs"), "utf8");
const matrix = JSON.parse(
  readFileSync(
    join(root, "docs/development/fixtures/r02-list-state-matrix-v1.json"),
    "utf8",
  ),
);
const settingsView = readFileSync(
  join(root, "frontend/src/cognara/views/Settings.vue"),
  "utf8",
);

const settingsRequirements = [
  { route: "/settings/general", states: ["loading", "denied", "error"] },
  { route: "/settings/tenant", states: ["loading", "denied", "error"] },
  { route: "/settings/profile", states: ["loading", "denied", "error"] },
  { route: "/settings/public", states: ["loading", "denied", "error"] },
  {
    route: "/settings/models",
    states: ["forbidden", "empty", "denied", "error", "loading"],
  },
];

const failures = [];

function checkSmokeFn(name, needles) {
  const match = smoke.match(
    new RegExp(`async function ${name}[\\s\\S]*?^async function `, "m"),
  );
  if (!match) {
    failures.push(`${name} not found in scripts-smoke.mjs`);
    return;
  }
  const body = match[0];
  for (const needle of needles) {
    if (!body.includes(needle)) {
      failures.push(`${name} missing denied gate '${needle}'`);
    }
  }
  const deniedIdx = body.indexOf("state:'denied'");
  const errorIdx = body.indexOf("state:'error'");
  if (deniedIdx < 0 || errorIdx < 0 || deniedIdx > errorIdx) {
    failures.push(`${name} must record state:'denied' before state:'error'`);
  }
}

checkSmokeFn("settingsFailureStates", [
  "AUTHORIZATION_DENIED",
  "设置访问授权已拒绝",
  "state:'denied'",
  "无法编辑",
]);
checkSmokeFn("settingsSectionFailureStates", [
  "AUTHORIZATION_DENIED",
  "设置访问授权已拒绝",
  "state:'denied'",
  "无法编辑",
]);
checkSmokeFn("modelSettingsFailureStates", [
  "AUTHORIZATION_DENIED",
  "模型配置访问授权已拒绝",
  "state:'denied'",
  ".settings-model-row",
  "当前没有可用模型",
]);

for (const { route, states: requiredStates } of settingsRequirements) {
  const states = new Set(
    matrix.cases.filter((c) => c.route === route).map((c) => c.state),
  );
  for (const required of requiredStates) {
    if (!states.has(required)) {
      failures.push(`matrix missing ${route} state=${required}`);
    }
  }
  const denied = matrix.cases.find(
    (c) => c.route === route && c.state === "denied",
  );
  if (denied && denied.passed !== true) {
    failures.push(`matrix ${route} denied must be passed=true`);
  }
}

for (const anchor of [
  "shouldClearSettingsData",
  "let loadedModels: any[] | null = null;",
  "if (loadedModels !== null) models.value = loadedModels;",
  "if (shouldClearSettingsData(e)) models.value = [];",
]) {
  if (!settingsView.includes(anchor)) {
    failures.push(`Settings.vue missing fail-closed anchor '${anchor}'`);
  }
}

if (failures.length) {
  console.error("R02 settings denied gate failed:");
  for (const line of failures) console.error(`- ${line}`);
  process.exit(1);
}
console.log(
  `R02 settings denied gate passed (${settingsRequirements.length} settings routes in smoke+matrix + Settings.vue fail-closed cleanup).`,
);
