#!/usr/bin/env node
import { readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { collectLocalImportClosure } from "./scripts-local-import-closure.mjs";

const closure = collectLocalImportClosure();
const root = closure.sourceRoot;
const files = closure.files.filter((file) => /\.(vue|css)$/.test(file));

const issues = [];
const views = [
  "ApplicationDetail.vue",
  "Applications.vue",
  "Chat.vue",
  "Editor.vue",
  "Governance.vue",
  "Login.vue",
  "References.vue",
  "Settings.vue",
  "State.vue",
];

for (const file of files) {
  const source = readFileSync(file, "utf8");
  const relativeFile = relative(root, file).replaceAll("\\", "/");

  if (file.endsWith(".vue")) {
    for (const match of source.matchAll(/<img\b[^>]*>/gis)) {
      if (!/\balt\s*=/.test(match[0]))
        issues.push(`${relativeFile}: image requires alt text`);
    }
    for (const [name, tag] of [
      ["drawer", "t-drawer"],
      ["dialog", "t-dialog"],
    ]) {
      for (const match of source.matchAll(
        new RegExp(`<${tag}\\b[^>]*>`, "gis"),
      )) {
        if (
          relativeFile !== "cognara/components/AccessibleDialog.vue" &&
          relativeFile !== "cognara/components/AccessibleDrawer.vue" &&
          !/:?header\s*=/.test(match[0])
        )
          issues.push(`${relativeFile}: ${name} requires a header`);
      }
    }
    for (const match of source.matchAll(/<t-drawer\b[^>]*>/gis)) {
      const opening = match[0];
      if (relativeFile === "cognara/components/AccessibleDrawer.vue") continue;
      if (!/\bv-if\s*=/.test(opening))
        issues.push(`${relativeFile}: drawer must unmount while closed`);
      if (!/\brole="dialog"/.test(opening))
        issues.push(`${relativeFile}: drawer requires role="dialog"`);
      if (!/\baria-modal="true"/.test(opening))
        issues.push(`${relativeFile}: drawer requires aria-modal="true"`);
      if (!/:?aria-label\s*=/.test(opening))
        issues.push(`${relativeFile}: drawer requires an accessible label`);
    }
    for (const match of source.matchAll(/<accessible-dialog\b[^>]*>/gis)) {
      const opening = match[0];
      if (!/:?header\s*=/.test(opening) || !/\blabel\s*=/.test(opening))
        issues.push(`${relativeFile}: accessible dialog requires header and label`);
    }
    for (const match of source.matchAll(/<accessible-drawer\b[^>]*>/gis)) {
      const opening = match[0];
      if (!/\blabel\s*=/.test(opening))
        issues.push(`${relativeFile}: accessible drawer requires an accessible label`);
    }
    for (const match of source.matchAll(/<accessible-tabs\b[^>]*>/gis)) {
      if (!/:?panel-id\s*=/.test(match[0]))
        issues.push(`${relativeFile}: accessible tabs require a real panel-id`);
    }
    for (const match of source.matchAll(
      /<button\b([^>]*)>([\s\S]*?)<\/button>/gis,
    )) {
      const [, attributes, content] = match;
      const labelled = /:?aria-label\s*=|\btitle\s*=/.test(attributes);
      const visibleText = content
        .replace(/<[^>]+>/g, " ")
        .replace(/{{[\s\S]*?}}/g, "text")
        .replace(/&[a-z#0-9]+;/gi, " ")
        .trim();
      if (!labelled && (!visibleText || !/[\p{L}\p{N}]/u.test(visibleText)))
        issues.push(`${relativeFile}: icon-only button requires an accessible name`);
    }
    for (const match of source.matchAll(/<a\b([^>]*)>/gis)) {
      if (/target\s*=\s*["']_blank["']/i.test(match[1]) &&
          !/rel\s*=\s*["'][^"']*noopener/i.test(match[1]))
        issues.push(`${relativeFile}: target=_blank link requires rel=noopener`);
    }
    for (const match of source.matchAll(/<table\b[^>]*>/gis)) {
      if (!/\baria-label\s*=/.test(match[0]))
        issues.push(`${relativeFile}: table requires an accessible label`);
    }
    for (const match of source.matchAll(/<th\b[^>]*>/gis)) {
      if (!/\bscope\s*=/.test(match[0]))
        issues.push(`${relativeFile}: table header requires a scope`);
    }
  }
}

const viewsRoot = join(root, "cognara", "views");
for (const view of views) {
  const source = readFileSync(join(viewsRoot, view), "utf8");
  if (!/<h1\b/i.test(source)) issues.push(`views/${view}: requires an h1`);
}

const app = readFileSync(join(root, "cognara", "App.vue"), "utf8");
if (!/class="skip-link"\s+href="#main-content"/.test(app))
  issues.push("App.vue: requires a skip link to main content");
if (!/id="main-content"/.test(app))
  issues.push("App.vue: main content requires id=main-content");
if (!/ref="mainContent"/.test(app) || !/mainContent\.value\?\.focus/.test(app))
  issues.push("App.vue: route changes must focus main content");
if (!/pageDocumentTitle/.test(app))
  issues.push("App.vue: route changes must update the document title");
if (!/@keydown="onAccountPanelKeydown"/.test(app) || !/function onAccountPanelKeydown/.test(app))
  issues.push("App.vue: account dialog requires keyboard focus containment");
if (!/aria-label="当前语言偏好"/.test(app))
  issues.push("App.vue: account language preference requires an accessible label");
if (!/compactNavigationItems/.test(app) ||
    !/:aria-label="item\.label"/.test(app) ||
    !/:aria-current=/.test(app))
  issues.push("App.vue: compact navigation requires full accessible names and current-page semantics");

const theme = readFileSync(join(root, "cognara", "theme.css"), "utf8");
if (/outline\s*:\s*(?:none|0)\b/i.test(theme))
  issues.push("theme.css: focus outlines must not be globally removed");
if (!/\.sr-only\s*\{/.test(theme))
  issues.push("theme.css: visually hidden live-region styles are required");
if (!/\.sidebar\s*\{[^}]*z-index\s*:\s*40\b/s.test(theme))
  issues.push("theme.css: sticky sidebar must establish a stacking context above page content");

const live = readFileSync(join(root, "cognara", "liveAnnouncements.ts"), "utf8");
for (const anchor of ["announcePolite", "announceAssertive", "clearAnnouncements"]) {
  if (!live.includes(`function ${anchor}`))
    issues.push(`liveAnnouncements.ts: missing ${anchor}`);
}
if (!/role="status"[\s\S]*aria-live="polite"[\s\S]*aria-atomic="true"/.test(app))
  issues.push("App.vue: polite live region is missing");
if (!/role="alert"[\s\S]*aria-live="assertive"[\s\S]*aria-atomic="true"/.test(app))
  issues.push("App.vue: assertive live region is missing");

const chat = readFileSync(join(root, "cognara", "views", "Chat.vue"), "utf8");
const login = readFileSync(join(root, "cognara", "views", "Login.vue"), "utf8");
if (!login.includes('setAttribute("aria-label", "选择验证身份")'))
  issues.push("Login.vue: identity selector must expose its visible field label as the native accessible name");
const settings = readFileSync(join(root, "cognara", "views", "Settings.vue"), "utf8");
for (const [file, source] of [["Chat.vue", chat], ["Login.vue", login]]) {
  if (!source.includes("announcePolite") || !source.includes("announceAssertive"))
    issues.push(`${file}: dynamic states must announce through live regions`);
}
if (settings.includes("window.confirm") || !settings.includes("AccessibleDialog"))
  issues.push("Settings.vue: unsaved changes must use AccessibleDialog");
if (!settings.includes("labelSettingsControls"))
  issues.push("Settings.vue: visible form labels must be applied to native controls");

const browserSmoke = readFileSync(
  fileURLToPath(new URL("./scripts-smoke.mjs", import.meta.url)),
  "utf8",
);
if (!browserSmoke.includes("async function assertBasicA11y"))
  issues.push("scripts-smoke.mjs: browser accessibility helper is missing");
if (!browserSmoke.includes("await assertBasicA11y(page,route)"))
  issues.push("scripts-smoke.mjs: main routes must run basic accessibility checks");
if (!browserSmoke.includes("await assertBasicA11y(page,'login')"))
  issues.push("scripts-smoke.mjs: login must run basic accessibility checks");
if (!browserSmoke.includes("getByRole('tablist',{name:'应用配置分组'})") ||
    !browserSmoke.includes("page.keyboard.press('ArrowRight')"))
  issues.push("scripts-smoke.mjs: browser smoke must exercise accessible tab keyboard navigation");
if (!browserSmoke.includes("getByRole('tablist',{name:'应用视图'})"))
  issues.push("scripts-smoke.mjs: browser smoke must exercise the application view tabs");
if (!browserSmoke.includes("getByRole('tabpanel',{name:'最近使用',exact:true}).locator('.application-card')"))
  issues.push("scripts-smoke.mjs: application tabs must control the real card panel");
if (!browserSmoke.includes("全部分类，分类筛选待接入资产分类权威") ||
    !browserSmoke.includes("categoryScope.getByRole('textbox').isDisabled()"))
  issues.push("scripts-smoke.mjs: application category scope must remain disabled and labelled");
if (!browserSmoke.includes("getByRole('button',{name:'切换组织',exact:true})") ||
    !browserSmoke.includes("getByRole('button',{name:'取消',exact:true}).click()"))
  issues.push("scripts-smoke.mjs: account switch scope and cancel behavior require browser coverage");

const accessibleTabs = readFileSync(
  join(root, "cognara", "components", "AccessibleTabs.vue"),
  "utf8",
);
for (const anchor of [
  '"role", "tablist"',
  '"role", "tab"',
  '"role", "tabpanel"',
  '"aria-selected"',
  '"aria-controls"',
  '"aria-labelledby"',
  "panelTabIndex",
  'event.key === "Enter"',
  'event.key === " "',
]) {
  if (!accessibleTabs.includes(anchor))
    issues.push(`AccessibleTabs.vue: missing ${anchor}`);
}
for (const file of [
  "ApplicationDetail.vue",
  "Applications.vue",
  "Editor.vue",
  "Governance.vue",
  "References.vue",
]) {
  const source = readFileSync(join(root, "cognara", "views", file), "utf8");
  if (!source.includes('from "../components/AccessibleTabs.vue"'))
    issues.push(`${file}: must use AccessibleTabs`);
  if (source.includes("Tabs as TTabs"))
    issues.push(`${file}: direct TDesign Tabs imports bypass accessibility semantics`);
}

const governanceView = readFileSync(
  join(root, "cognara", "views", "Governance.vue"),
  "utf8",
);
if (!/class="governance-table-scroll"\s+role="region"\s+tabindex="0"[\s\S]*?@keydown="scrollGovernanceTable"/.test(governanceView) ||
    !/:aria-label="pageTitle \+ '列表，可左右滚动'"/.test(governanceView))
  issues.push("Governance.vue: horizontally scrollable table regions require a keyboard-focusable accessible name");

const accessibleDialog = readFileSync(
  join(root, "cognara", "components", "AccessibleDialog.vue"),
  "utf8",
);
for (const anchor of [
  ':lazy="true"',
  ':destroy-on-close="true"',
  '@closed="onClosed"',
  'setAttribute("role", "dialog")',
  'setAttribute("aria-modal", "true")',
  '"aria-labelledby"',
  'data-cognara-dialog-close',
  'setAttribute("role", "button")',
  "labelNativeFormControls",
  'event.key !== "Tab"',
  "wrappedFocusIndex",
  "previousFocus",
  "restore.focus()",
]) {
  if (!accessibleDialog.includes(anchor))
    issues.push(`AccessibleDialog.vue: missing ${anchor}`);
}
for (const file of ["App.vue", "ApplicationDetail.vue", "Governance.vue"]) {
  const source = readFileSync(
    file === "App.vue"
      ? join(root, "cognara", file)
      : join(root, "cognara", "views", file),
    "utf8",
  );
  if (!source.includes("AccessibleDialog"))
    issues.push(`${file}: must use AccessibleDialog`);
  if (source.includes("Dialog as TDialog"))
    issues.push(`${file}: direct TDesign Dialog imports bypass accessibility behavior`);
}

const accessibleDrawer = readFileSync(
  join(root, "cognara", "components", "AccessibleDrawer.vue"),
  "utf8",
);
for (const anchor of [
  'setAttribute("role", "dialog")',
  'setAttribute("aria-modal", "true")',
  '"aria-label"',
  'data-cognara-drawer-close',
  'setAttribute("role", "button")',
  "labelNativeFormControls",
  'event.key !== "Tab"',
  "wrappedFocusIndex",
  "previousFocus",
  "restore.focus()",
  'maxWidth: "100vw"',
]) {
  if (!accessibleDrawer.includes(anchor))
    issues.push(`AccessibleDrawer.vue: missing ${anchor}`);
}
for (const file of [
  "ApplicationDetail.vue",
  "Applications.vue",
  "Chat.vue",
  "Editor.vue",
  "Governance.vue",
  "References.vue",
]) {
  const source = readFileSync(join(root, "cognara", "views", file), "utf8");
  if (source.includes("Drawer as TDrawer"))
    issues.push(`${file}: direct TDesign Drawer imports bypass accessibility behavior`);
}
for (const file of ["Editor.vue", "Settings.vue"]) {
  const source = readFileSync(join(root, "cognara", "views", file), "utf8");
  if (!source.includes("labelNativeFormControls"))
    issues.push(`${file}: native form controls require visible label linkage`);
}

const busyContracts = {
  "Login.vue": ':aria-busy="loading"',
  "Applications.vue": ':aria-busy="loading"',
  "Chat.vue": ':aria-busy="initialLoading || running || recovering"',
  "Editor.vue": ':aria-busy="state.busy"',
  "Governance.vue": ':aria-busy="loading"',
  "References.vue": ':aria-busy="loading"',
  "Settings.vue": ':aria-busy="initialLoading || form.loading || form.saving || !!testing"',
  "ApplicationDetail.vue": ':aria-busy="history.loading || restore.saving"',
};
for (const [file, anchor] of Object.entries(busyContracts)) {
  const source = readFileSync(join(root, "cognara", "views", file), "utf8");
  if (!source.includes(anchor))
    issues.push(`${file}: async page must expose aria-busy`);
}
for (const file of files) {
  const source = readFileSync(file, "utf8");
  if (/tabindex\s*=\s*["']?[1-9]/i.test(source))
    issues.push(`${relative(root, file)}: positive tabindex is not allowed`);
}

if (issues.length) {
  for (const issue of issues) console.error(issue);
  process.exit(1);
}
console.log(`OK: accessibility contract (${files.length} frontend files)`);
