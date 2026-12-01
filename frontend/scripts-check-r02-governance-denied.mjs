#!/usr/bin/env node
/**
 * R02 gate: governance routes must register denied (403) states alongside
 * empty/error/loading, and Governance.vue must clear cached static data on
 * 401/403/404 and across section tab switches.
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
const governance = readFileSync(
  join(root, "frontend/src/cognara/views/Governance.vue"),
  "utf8",
);

const governanceRoutes = [
  "/governance/access?tab=grants",
  "/governance/access?tab=users",
  "/governance/access?tab=groups",
  "/governance/access?tab=clients",
  "/governance/access?tab=roles",
  "/governance/operations?tab=services",
  "/governance/operations?tab=settings",
  "/governance/audit",
  "/governance/operations?tab=exceptions",
  "/governance/operations?tab=usage",
];

const failures = [];

const govFn = smoke.match(
  /async function governanceFailureStates[\s\S]*?^async function /m,
);
if (!govFn) {
  failures.push("governanceFailureStates not found in scripts-smoke.mjs");
} else {
  const body = govFn[0];
  for (const needle of [
    "await run('denied'",
    "AUTHORIZATION_DENIED",
    "治理访问授权已拒绝",
    ".governance-table tbody tr",
  ]) {
    if (!body.includes(needle)) {
      failures.push(`governanceFailureStates missing denied gate '${needle}'`);
    }
  }
  const deniedIdx = body.indexOf("await run('denied'");
  const errorIdx = body.indexOf("await run('error'");
  if (deniedIdx < 0 || errorIdx < 0 || deniedIdx > errorIdx) {
    failures.push("governanceFailureStates must run denied before error");
  }
}

const statusFn = smoke.match(
  /async function statusFailureStates[\s\S]*?^async function /m,
);
if (!statusFn) {
  failures.push("statusFailureStates not found in scripts-smoke.mjs");
} else {
  const body = statusFn[0];
  for (const needle of [
    "await run('denied'",
    "AUTHORIZATION_DENIED",
    "服务状态访问授权已拒绝",
    ".status-card",
  ]) {
    if (!body.includes(needle)) {
      failures.push(`statusFailureStates missing denied gate '${needle}'`);
    }
  }
  const deniedIdx = body.indexOf("await run('denied'");
  const errorIdx = body.indexOf("await run('error'");
  if (deniedIdx < 0 || errorIdx < 0 || deniedIdx > errorIdx) {
    failures.push("statusFailureStates must run denied before error");
  }
}

for (const route of governanceRoutes) {
  const states = new Set(
    matrix.cases.filter((c) => c.route === route).map((c) => c.state),
  );
  for (const required of ["empty", "denied", "error", "loading"]) {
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
  "shouldClearGovernanceData",
  "data.value = { items: [] }",
  "staticRequests.invalidate()",
  "collection.error = \"\"",
]) {
  if (!governance.includes(anchor)) {
    failures.push(`Governance.vue missing fail-closed anchor '${anchor}'`);
  }
}

if (failures.length) {
  console.error("R02 governance denied gate failed:");
  for (const line of failures) console.error(`- ${line}`);
  process.exit(1);
}
console.log(
  `R02 governance denied gate passed (${governanceRoutes.length} governance routes in smoke+matrix + Governance.vue fail-closed cleanup).`,
);
