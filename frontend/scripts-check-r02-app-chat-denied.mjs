#!/usr/bin/env node
/**
 * R02 completion gate: verifies the final 4 app detail/editor/releases/chat
 * routes register denied (403) states, verifies every route in
 * r02-list-state-matrix-v1.json has a passing denied state (23/23 complete),
 * and checks fail-closed cleanup anchors in ApplicationDetail.vue, Editor.vue,
 * and Chat.vue.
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
const detailView = readFileSync(
  join(root, "frontend/src/cognara/views/ApplicationDetail.vue"),
  "utf8",
);
const editorView = readFileSync(
  join(root, "frontend/src/cognara/views/Editor.vue"),
  "utf8",
);
const chatView = readFileSync(
  join(root, "frontend/src/cognara/views/Chat.vue"),
  "utf8",
);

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

checkSmokeFn("editorFailureStates", [
  "AUTHORIZATION_DENIED",
  "应用配置访问授权已拒绝",
  "state:'denied'",
  "保存草稿",
  "检查并发布",
]);
checkSmokeFn("detailFailureStates", [
  "AUTHORIZATION_DENIED",
  "应用详情访问授权已拒绝",
  "state:'denied'",
  "编辑草稿",
]);
checkSmokeFn("releaseHistoryFailureStates", [
  "AUTHORIZATION_DENIED",
  "发布历史访问授权已拒绝",
  "state:'denied'",
  ".release-table tbody tr",
  "尚无发布记录",
]);
checkSmokeFn("chatFailureStates", [
  "AUTHORIZATION_DENIED",
  "会话访问授权已拒绝",
  "state:'denied'",
  ".chat-welcome",
]);

const routes = new Map();
for (const c of matrix.cases) {
  if (!routes.has(c.route)) routes.set(c.route, []);
  routes.get(c.route).push(c);
}

for (const [route, cases] of routes.entries()) {
  const denied = cases.find((c) => c.state === "denied");
  if (!denied) {
    failures.push(`matrix missing denied state for route ${route}`);
  } else if (denied.passed !== true) {
    failures.push(`matrix denied state for route ${route} must be passed=true`);
  }
}

for (const [label, source, anchors] of [
  [
    "ApplicationDetail.vue",
    detailView,
    ["isFailClosedStatus", "application.value = null;"],
  ],
  [
    "Editor.vue",
    editorView,
    [
      "isFailClosedStatus",
      "formatAPIError(e)",
      "classifyPickerFailure",
      "pickerDenied",
    ],
  ],
  [
    "Chat.vue",
    chatView,
    [
      "!messages.length && !history.loading && !history.error",
      "isFailClosedStatus",
      "history.items = [];",
    ],
  ],
]) {
  for (const anchor of anchors) {
    if (!source.includes(anchor)) {
      failures.push(`${label} missing fail-closed anchor '${anchor}'`);
    }
  }
}
if (!/assets\.value\s*=\s*\[\]/.test(editorView) || !/services\.value\s*=\s*\[\]/.test(editorView)) {
  failures.push("Editor.vue must clear assets/services lists on picker fail-closed denial");
}


if (failures.length) {
  console.error("R02 app/chat denied completion gate failed:");
  for (const line of failures) console.error(`- ${line}`);
  process.exit(1);
}
console.log(
  `R02 app/chat denied gate passed (${routes.size}/${routes.size} matrix routes have passing denied states + ApplicationDetail/Editor/Chat fail-closed cleanup).`,
);
