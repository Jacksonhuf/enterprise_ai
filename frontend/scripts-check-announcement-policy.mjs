#!/usr/bin/env node
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const frontendRoot = fileURLToPath(new URL(".", import.meta.url));
const views = join(frontendRoot, "src", "cognara", "views");
const files = {
  "Login.vue": [
    /<t-alert\s+v-if="error"[^>]*aria-live="off"[^>]*>/s,
  ],
  "Chat.vue": [
    /<t-alert\s+v-if="error"[^>]*aria-live="off"[^>]*>/s,
    /<t-alert\s+v-if="history\.error"[^>]*aria-live="off"[^>]*>/s,
    /<t-alert\s+v-if="evidenceError"[^>]*aria-live="off"[^>]*>/s,
  ],
  "Applications.vue": [
    /<t-alert\s+v-if="error \|\| collection\.error"[^>]*aria-live="off"[^>]*>/s,
  ],
};

const issues = [];
for (const [file, patterns] of Object.entries(files)) {
  const source = readFileSync(join(views, file), "utf8");
  for (const pattern of patterns) {
    if (!pattern.test(source))
      issues.push(`${file}: manually announced error alert must set aria-live=off`);
  }
}

for (const file of ["Login.vue", "Chat.vue", "Applications.vue"]) {
  const source = readFileSync(join(views, file), "utf8");
  if (/MessagePlugin\.error\s*\(/.test(source))
    issues.push(`${file}: avoid duplicate error toast with assertive live region`);
}

for (const file of [
  "ApplicationDetail.vue",
  "Applications.vue",
  "Chat.vue",
  "Editor.vue",
  "Governance.vue",
  "Login.vue",
  "References.vue",
  "Settings.vue",
]) {
  const source = readFileSync(join(views, file), "utf8");
  if (!source.includes('"../liveAnnouncements"'))
    issues.push(`${file}: dynamic feedback must use the shared live announcement module`);
}

if (issues.length) {
  for (const issue of issues) console.error(issue);
  process.exit(1);
}

console.log("OK: announcement deduplication policy");
