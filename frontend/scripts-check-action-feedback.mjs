#!/usr/bin/env node
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const frontendRoot = fileURLToPath(new URL(".", import.meta.url));
const views = join(frontendRoot, "src", "cognara", "views");
const contracts = {
  "Applications.vue": [
    ':loading="loading" :disabled="loading"',
    "enteringId",
  ],
  "Chat.vue": [
    ':loading="running"',
    ':disabled="!draft.trim() || sendBlocked"',
    ':loading="recovering"',
    'v-if="running"',
    '/stop',
    'remoteCancelNotice',
  ],
  "Editor.vue": [
    ':loading="saving" :disabled="!state.canSave"',
    ':loading="checking" :disabled="!state.canCheck"',
    'loading: publishing',
    'disabled: !state.canPublishAt(clock)',
  ],
  "Governance.vue": [
    ':loading="loading" :disabled="loading"',
    ':loading="reloadingException"',
    ':loading="reloadingGrant"',
  ],
  "Login.vue": [
    ':loading="loading"',
    ':disabled="loading"',
  ],
  "References.vue": [
    ':loading="loading" :disabled="loading"',
    ':loading="collection.loading"',
  ],
  "Settings.vue": [
    ':disabled="form.loading || form.saving"',
    ':loading="form.saving" :disabled="!form.canSave"',
    'testing !== m.id',
  ],
  "ApplicationDetail.vue": [
    ':loading="history.loading" :disabled="history.loading"',
    ':loading="restore.saving"',
  ],
};

const missing = [];
for (const [file, anchors] of Object.entries(contracts)) {
  const source = readFileSync(join(views, file), "utf8");
  for (const anchor of anchors) {
    if (!source.includes(anchor))
      missing.push(`${file}: missing action feedback '${anchor}'`);
  }
}

if (missing.length) {
  for (const issue of missing) console.error(issue);
  process.exit(1);
}

const count = Object.values(contracts).reduce(
  (total, anchors) => total + anchors.length,
  0,
);
console.log(`OK: action feedback contract (${count} anchors)`);
