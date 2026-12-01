#!/usr/bin/env node
/**
 * R02 gate: /assets and /services catalog pages must register a denied (403)
 * state alongside empty/error/loading, matching /apps applicationsFailureStates.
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
const references = readFileSync(
  join(root, "frontend/src/cognara/views/References.vue"),
  "utf8",
);

const failures = [];

const catalogFn = smoke.match(
  /async function catalogFailureStates[\s\S]*?^async function /m,
);
if (!catalogFn) {
  failures.push("catalogFailureStates function not found in scripts-smoke.mjs");
} else {
  const body = catalogFn[0];
  for (const needle of [
    "await run('denied'",
    "AUTHORIZATION_DENIED",
    "目录访问授权已拒绝",
    "暂无可引用内容",
    ".catalog-card",
  ]) {
    if (!body.includes(needle)) {
      failures.push(`catalogFailureStates missing denied gate '${needle}'`);
    }
  }
  const deniedIdx = body.indexOf("await run('denied'");
  const errorIdx = body.indexOf("await run('error'");
  if (deniedIdx < 0 || errorIdx < 0 || deniedIdx > errorIdx) {
    failures.push("catalogFailureStates must run denied before error");
  }
}

for (const route of ["/assets", "/services"]) {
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
  "collection.error",
  "!collection.error",
  "重试加载",
  "暂无可引用内容",
]) {
  if (!references.includes(anchor)) {
    failures.push(`References.vue missing denied-safe anchor '${anchor}'`);
  }
}

if (failures.length) {
  console.error("R02 catalog denied gate failed:");
  for (const line of failures) console.error(`- ${line}`);
  process.exit(1);
}
console.log(
  "R02 catalog denied gate passed (/assets+/services denied in smoke+matrix).",
);
