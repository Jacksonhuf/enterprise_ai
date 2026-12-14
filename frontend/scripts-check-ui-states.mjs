#!/usr/bin/env node
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const frontendRoot = fileURLToPath(new URL(".", import.meta.url));
const views = join(frontendRoot, "src", "cognara", "views");
const contracts = {
  "ApplicationDetail.vue": [
    "正在读取应用详情",
    "history.error",
    "release-empty",
    "尚无发布记录",
    "完善草稿并开始发布",
    "restore.error",
  ],
  "Applications.vue": [
    "<t-loading",
    "<EmptyState",
    "collection.error",
    "application-guidance",
    "application-view-tabs",
    "本机最近使用",
    "进入时重新鉴权",
    "clearApplicationSearch",
    "清除搜索条件",
    "ResourceSearchInput v-model=\"query\" wide",
    "application-card-description",
    "application-card-meta",
    "aria-labelledby",
    "enteringId",
    "正在进入应用",
    "正在进入",
    "searchQueued",
    "application-category-filter",
    "全部分类",
    "分类筛选待 A 域分类权威接入",
  ],
  "Chat.vue": [
    "chat-initial-loading",
    "loadError",
    "重试进入会话",
    "chat-welcome",
    "processing",
    "composer",
    "chooseSuggestion",
    'aria-label="继续提问"',
    "messageClipboardText(m, replenishmentAnswers.get(m.id))",
    "replenishment-conclusion",
    "replenishment-limitations",
    "复制回答",
    "stopping",
    "正在停止",
    "chat-stop-notice",
    "已停止接收回答",
    "STOP_RECEIVING_NOTICE",
    "evidenceError",
    "evidenceExecutionIDs(m)",
    "evidence-execution-tabs",
    "选择处理记录",
    "businessSteps",
    "处理过程",
    "businessEvidenceView.value.ruleResult",
    "businessEvidenceView.value.conclusion",
    "evidenceView.redactions",
    "resultNotice(m)",
  ],
  "Editor.vue": [
    "正在读取应用配置",
    "modelError",
    "state.conflict",
    "pickerLoading",
    "pickerDenied",
    "pickerError",
    "pickerSearchHost",
    "clearPickerSearch",
    "retryPickerCatalog",
    "retryPickerOpen",
    "preserveOpener: true",
    "snapshotPickerSelection",
    "pickerOpener",
    ':closable="!state.busy && !pickerLoading"',
    "清除能力筛选",
    "重新加载目录",
    "pickerEmptyState",
    "pickerSurfaceMessage",
    "showAllConfig",
    "showAllConfig = ref(true)",
    "分 Tab 查看",
    "同页查看四组配置",
    "watch(activeConfigGroup, cancelPicker)",
    "unsavedPrompt",
    "重新加载未保存草稿？",
    "离开未保存草稿？",
    "放弃修改并离开",
    "发布检查存在阻塞项",
    "editor-actions",
    "config-boundary",
    "editor-boundary-title",
    "保存草稿不会改变线上发布",
    "下一轮使用当前发布版",
  ],
  "Governance.vue": [
    "<t-loading",
    "<EmptyState",
    "collection.error",
    "status-grid",
    "grantMutation.error",
    "exceptionChange.error",
    "filterQueued",
    "hasActiveFilters",
    "清除筛选条件",
    "治理筛选条件已清除",
    "搜索${pageTitle}",
    "按审计结果筛选",
    "按处理状态筛选",
    "按用量单位筛选",
    "按时间范围筛选",
    "dataSection === 'status'",
    "services: \"服务状态\"",
    "governance-table-scroll",
  ],
  "Login.vue": [
    "v-if=\"error\"",
    "login-assurance",
  ],
  "OntologyWorkbench.vue": [
    "正在查找模型版本",
    "正在读取本体版本",
    "当前版本没有可展示的对象",
    "directoryError",
    "重试查询",
    "role=\"status\"",
    "label=\"结构列表\"",
    "label=\"三元组拓扑\"",
    "label=\"导入校验\"",
    "label=\"全图概览\"",
    "label=\"版本对比\"",
    "label=\"跨模型引用\"",
  ],
  "References.vue": [
    "<t-loading",
    "<EmptyState",
    "collection.error",
    "暂无可引用内容",
    "未找到匹配内容",
    "clearCatalogSearch",
    "清除搜索条件",
    "searchQueued",
  ],
  "Settings.vue": [
    "initialLoading",
    "form.conflict",
    "connection-empty",
    "尚未连接",
    "settings-actions",
    "settingsMode",
    "canRetryLoad",
    "重试加载",
    "设置已加载",
  ],
  "State.vue": [
    "403",
    "404",
    "state-actions",
    "state-note",
  ],
};

const missing = [];
for (const [file, anchors] of Object.entries(contracts)) {
  const source = readFileSync(join(views, file), "utf8");
  for (const anchor of anchors) {
    if (!source.includes(anchor)) missing.push(`${file}: missing state '${anchor}'`);
  }
}
const editorPickerHelper = readFileSync(
  join(frontendRoot, "src", "cognara", "editorPicker.ts"),
  "utf8",
);
for (const anchor of ["无权发现可选项", "暂无可选内容", "没有匹配的可选项", "重新加载后再试"]) {
  // Denied/empty copy lives with the helper so fail-closed never looks like catalog empty.
  if (!editorPickerHelper.includes(anchor)) missing.push(`editorPicker.ts: missing state '${anchor}'`);
}
const appShell = readFileSync(join(frontendRoot, "src", "cognara", "App.vue"), "utf8");
const ontologyComponents = {
  "OntologyModelSearch.vue": "正在搜索模型…",
  "OntologyGraph.vue": "正在读取图谱…",
  "OntologyReferences.vue": "正在读取引用…",
  "OntologyVersionComparison.vue": "正在比较版本结构…",
};
for (const [file, anchor] of Object.entries(ontologyComponents)) {
  const source = readFileSync(join(frontendRoot, "src", "cognara", "components", file), "utf8");
  if (!source.includes(anchor) || !/role="status"/.test(source))
    missing.push(`${file}: missing visible loading state '${anchor}'`);
}
const shellAnchors = [
  "语言偏好",
  "account-preferences",
  "account-context-note",
  "企业上下文隔离",
  "account-switch-scope",
  "切换组织",
  "真实组织切换待 R09/R10 身份契约接入",
  "account-cancel",
  "account-tenant-link",
  "管理企业",
  "onAccountPanelKeydown",
  "routeViewKey",
  "compactNavItems",
  "is-current",
  "aria-controls=\"primary-navigation\"",
  "clearNavigationSearch",
  "清除导航搜索",
  "clearSessionSearch",
  "清除对话搜索",
];
for (const anchor of shellAnchors) {
  if (!appShell.includes(anchor)) missing.push(`App.vue: missing state '${anchor}'`);
}

if (missing.length) {
  for (const issue of missing) console.error(issue);
  process.exit(1);
}

const count = Object.keys(ontologyComponents).length + shellAnchors.length + Object.values(contracts).reduce(
  (total, anchors) => total + anchors.length,
  0,
);
console.log(`OK: UI state contract (${Object.keys(contracts).length} views + ${Object.keys(ontologyComponents).length} ontology components + App shell, ${count} anchors)`);
