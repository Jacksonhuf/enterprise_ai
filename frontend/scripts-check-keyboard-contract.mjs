#!/usr/bin/env node
import { readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { collectLocalImportClosure } from "./scripts-local-import-closure.mjs";

const closure = collectLocalImportClosure();
const root = closure.sourceRoot;
const files = closure.files.filter((file) => file.endsWith(".vue"));

const issues = [];
for (const file of files) {
  const source = readFileSync(file, "utf8");
  const relativeFile = relative(root, file).replaceAll("\\", "/");
  for (const tag of ["t-drawer"]) {
    for (const match of source.matchAll(
      new RegExp(`<${tag}\\b[^>]*>`, "gis"),
    )) {
      if (relativeFile === "cognara/components/AccessibleDrawer.vue") continue;
      if (!/:close-on-esc-keydown\s*=/.test(match[0]))
        issues.push(`${relativeFile}: ${tag} must declare close-on-esc-keydown`);
    }
  }
  for (const match of source.matchAll(/<accessible-dialog\b[^>]*>/gis)) {
    if (!/:close-on-esc-keydown\s*=/.test(match[0]))
      issues.push(`${relativeFile}: accessible-dialog must declare close-on-esc-keydown`);
  }
  for (const match of source.matchAll(/<accessible-drawer\b[^>]*>/gis)) {
    if (!/:close-on-esc-keydown\s*=/.test(match[0]))
      issues.push(`${relativeFile}: accessible-drawer must declare close-on-esc-keydown`);
  }
}

const app = readFileSync(join(root, "cognara", "App.vue"), "utf8");
const chat = readFileSync(join(root, "cognara", "views", "Chat.vue"), "utf8");
const login = readFileSync(join(root, "cognara", "views", "Login.vue"), "utf8");
const browserSmoke = readFileSync(
  join(root, "..", "scripts-smoke.mjs"),
  "utf8",
);
const accessibleDialog = readFileSync(
  join(root, "cognara", "components", "AccessibleDialog.vue"),
  "utf8",
);
const accessibleDrawer = readFileSync(
  join(root, "cognara", "components", "AccessibleDrawer.vue"),
  "utf8",
);
const ontologyWorkbench = readFileSync(
  join(root, "cognara", "views", "OntologyWorkbench.vue"),
  "utf8",
);

if ((app.match(/aria-keyshortcuts="\/"/g) || []).length < 2)
  issues.push("App.vue: sidebar search must expose the / keyboard shortcut");
if (!/function focusSidebarSearch/.test(app) ||
    !/addEventListener\("keydown", focusSidebarSearch\)/.test(app) ||
    !/removeEventListener\("keydown", focusSidebarSearch\)/.test(app))
  issues.push("App.vue: / shortcut must be installed and cleaned up");
if (!/function clearNavigationSearch/.test(app) ||
    !/class="nav-search-shell"[\s\S]*@keydown\.esc\.stop\.prevent="clearNavigationSearch"/.test(app) ||
    !/focusSidebarInput\("搜索导航"\)/.test(app))
  issues.push("App.vue: navigation search must clear with Escape and restore focus");
if (!/@keydown\.esc/.test(app))
  issues.push("App.vue: account panel must close on Escape");
if (!/function onAccountPanelKeydown/.test(app) ||
    !/wrappedFocusIndex/.test(app))
  issues.push("App.vue: account panel must contain Tab focus and restore the trigger");
if (!/@keydown=.*keydown\(context\.e\)/.test(chat) ||
    !/function keydown\(e: KeyboardEvent\)/.test(chat))
  issues.push("Chat.vue: composer keyboard handler is missing");
if (!/@enter="login"/.test(login))
  issues.push("Login.vue: identity select must support Enter login");
if (!/page\.keyboard\.press\('Escape'\)/.test(browserSmoke) ||
    !/\.t-drawer'\)\.waitFor\(\{state:'hidden'\}\)/.test(browserSmoke))
  issues.push("scripts-smoke.mjs: browser smoke must verify Escape closes a drawer");
if (!/getByRole\('tablist'/.test(browserSmoke) ||
    !/page\.keyboard\.press\('ArrowRight'\)/.test(browserSmoke) ||
    !/page\.keyboard\.press\('Enter'\)/.test(browserSmoke))
  issues.push("scripts-smoke.mjs: browser smoke must verify tab arrow and activation keys");
if (!/wrappedFocusIndex/.test(accessibleDialog) ||
    !/event\.key !== "Tab"/.test(accessibleDialog) ||
    !/restore\.focus\(\)/.test(accessibleDialog))
  issues.push("AccessibleDialog.vue: Tab loop or focus restoration is missing");
if (!/wrappedFocusIndex/.test(accessibleDrawer) ||
    !/event\.key !== "Tab"/.test(accessibleDrawer) ||
    !/restore\.focus\(\)/.test(accessibleDrawer))
  issues.push("AccessibleDrawer.vue: Tab loop or focus restoration is missing");
if (!/@keydown="moveEntityFocus"/.test(ontologyWorkbench) ||
    !/nextRovingIndex/.test(ontologyWorkbench) ||
    !/role="status"/.test(ontologyWorkbench))
  issues.push("OntologyWorkbench.vue: object roving focus or visible loading status is missing");
if (!/ontology-version-structure/.test(browserSmoke) ||
    !/ontology-version-references/.test(browserSmoke) ||
    !/press\('ArrowDown'\)/.test(browserSmoke) ||
    !/getByRole\('tab',\{name:spot\.ontologyTab/.test(browserSmoke))
  issues.push("scripts-smoke.mjs: ontology route/tab/keyboard matrix is missing");

if (issues.length) {
  for (const issue of issues) console.error(issue);
  process.exit(1);
}

console.log(`OK: keyboard contract (${files.length} Vue files)`);
