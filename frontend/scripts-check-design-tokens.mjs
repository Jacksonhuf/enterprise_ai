#!/usr/bin/env node
import { readFileSync } from "node:fs";

const source = readFileSync(
  new URL("./src/cognara/theme.css", import.meta.url),
  "utf8",
);
const app = readFileSync(
  new URL("./src/cognara/App.vue", import.meta.url),
  "utf8",
);
const resourceSearch = readFileSync(
  new URL("./src/components/ResourceSearchInput.vue", import.meta.url),
  "utf8",
);
const accessibleTabs = readFileSync(
  new URL("./src/cognara/components/AccessibleTabs.vue", import.meta.url),
  "utf8",
);

const required = [
  "--app-surface:",
  "--app-border:",
  "--app-text-primary:",
  "--app-brand:",
  "--app-radius-card:",
  "--app-radius-panel:",
  "--app-shadow-card:",
  "--app-shadow-overlay:",
  "--app-focus-ring:",
  ":where(button, a, input, textarea, select, [tabindex]):focus-visible",
  ".badge.success",
  ".badge.warning",
  ".badge.danger",
  ".badge.info",
  "border-radius: var(--app-radius-card)",
  "@media (prefers-reduced-motion: reduce)",
  ".skip-link",
  ".sidebar.collapsed .compact-nav",
  ".compact-nav a.is-current",
  ".compact-nav a.is-current::before",
  ".sidebar .collapse",
];

const missing = required.filter((anchor) => !source.includes(anchor));
if (missing.length) {
  for (const anchor of missing) console.error(`missing visual foundation: ${anchor}`);
  process.exit(1);
}

const appRequired = [
  'class="skip-link" href="#main-content"',
  'id="main-content"',
  'class="compact-nav" aria-label="紧凑导航"',
  'compactNavigationItems(auth.canBuild, auth.isAdmin)',
  ':aria-label="item.label"',
  ':aria-current=',
  "'is-current': compactNavigationActive(route.path, item)",
];
const missingApp = appRequired.filter((anchor) => !app.includes(anchor));
if (missingApp.length || app.includes('v-else class="compact-nav"')) {
  for (const anchor of missingApp)
    console.error(`missing responsive navigation: ${anchor}`);
  if (app.includes('v-else class="compact-nav"'))
    console.error("compact navigation must not depend only on the collapsed flag");
  process.exit(1);
}

for (const anchor of [
  "resource-search-input--wide",
  "width: 100%",
  "margin-left: 0",
]) {
  if (!resourceSearch.includes(anchor)) {
    console.error(`missing wide resource search anchor: ${anchor}`);
    process.exit(1);
  }
}

for (const anchor of [
  ':class="$attrs.class"',
  ':style="$attrs.style"',
  'v-bind="tabAttrs"',
]) {
  if (!accessibleTabs.includes(anchor)) {
    console.error(`missing accessible tabs class scope anchor: ${anchor}`);
    process.exit(1);
  }
}

console.log(
  `OK: visual foundation (${required.length + appRequired.length + 6} anchors)`,
);
