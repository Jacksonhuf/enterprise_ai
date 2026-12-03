<template>
  <div class="sr-only" role="status" aria-live="polite" aria-atomic="true">{{ liveAnnouncements.polite }}</div>
  <div class="sr-only" role="alert" aria-live="assertive" aria-atomic="true">{{ liveAnnouncements.assertive }}</div>
  <router-view v-if="route.meta.public" />
  <div v-else class="app-shell" :data-density="auth.density">
    <a class="skip-link" href="#main-content">跳到主要内容</a>
    <aside class="sidebar" :class="{ collapsed }">
      <div class="sidebar-brand">
        <Brand :compact="collapsed" /><button
          class="icon-button collapse"
          aria-label="折叠或展开侧栏"
          @click="collapsed = !collapsed"
        >
          {{ collapsed ? "›" : "‹" }}
        </button>
      </div>
      <template v-if="!collapsed"
        ><div
          v-if="!isChat"
          class="nav-search-shell"
          @keydown.esc.stop.prevent="clearNavigationSearch"
        >
          <t-input
            v-model="navQuery"
            aria-label="搜索导航功能"
            placeholder="搜索导航"
            clearable
            aria-keyshortcuts="/"
            aria-controls="primary-navigation"
          />
        </div>
        <nav id="primary-navigation" class="nav-scroll" aria-label="主导航">
          <template v-if="isChat"
            ><router-link class="nav-link chat-back-link" to="/apps"
              ><span class="nav-mark" aria-hidden="true">‹</span
              ><span>返回应用</span></router-link
            >
            <section class="chat-sidebar-context" aria-label="当前会话范围">
              <span class="chat-sidebar-mark" aria-hidden="true">应</span>
              <div>
                <strong>当前应用会话</strong>
                <small>历史、结果与证据按会话隔离</small>
              </div>
            </section>
            <button class="nav-link new-chat-link" :disabled="creatingSession" @click="newChat">
              <span class="nav-mark" aria-hidden="true">＋</span><span>新建对话</span>
            </button>
            <div class="nav-group-label">历史对话</div>
            <div class="session-search">
            <t-input v-model="historyQuery" aria-label="搜索对话标题" placeholder="搜索对话标题" clearable aria-keyshortcuts="/" @enter="loadSessions" />
              <button
                class="session-search-button"
                type="button"
                :disabled="sessionPages.loading || creatingSession"
                @click="loadSessions"
              >{{ sessionPages.loading ? "搜索中" : "搜索会话" }}</button>
            </div>
            <p v-if="sessionPages.error || sessionError" class="meta">{{ sessionPages.error || sessionError }}</p>
            <div v-for="s in sessionPages.items" :key="s.session_id" class="session-history-row">
              <router-link class="nav-link" :to="`/apps/${s.app_id}/chat/${s.session_id}`">{{ s.title }}</router-link>
              <button class="icon-button" :aria-label="`重命名：${s.title}`" @click="renameDraft.open(s)">✎</button>
            </div>
            <button v-if="sessionPages.nextCursor" class="nav-link" :disabled="sessionPages.loading" @click="sessionPages.next()">加载更多对话</button>
            <div v-if="!sessionPages.loading && !sessionPages.items.length && !sessionPages.error" class="session-empty">
              <span>{{ historyQuery.trim() ? "没有匹配的对话" : "暂无对话" }}</span>
              <button v-if="historyQuery.trim()" type="button" @click="clearSessionSearch">清除对话搜索</button>
            </div>
            </template
          ><template v-else
            ><div
              v-for="group in visibleGroups"
              :key="group.label"
              class="nav-group"
            >
              <div class="nav-group-label">{{ group.label }}</div>
              <router-link
                v-for="item in group.items"
                :key="item.path"
                class="nav-link"
                :to="item.path"
                ><span class="nav-mark" aria-hidden="true">{{ item.mark }}</span
                ><span>{{ item.label }}</span></router-link
              >
            </div>
            <div
              v-if="navQuery.trim() && !visibleGroups.length"
              class="nav-empty"
              role="status"
            >
              <span>没有匹配的导航功能</span>
              <button type="button" @click="clearNavigationSearch">
                清除导航搜索
              </button>
            </div></template
          >
        </nav></template
      >
      <nav class="compact-nav" aria-label="紧凑导航">
        <router-link
          v-for="item in compactNavItems"
          :key="item.path"
          :to="item.path"
          :title="item.label"
          :aria-label="item.label"
          :class="{ 'is-current': compactNavigationActive(route.path, item) }"
          :aria-current="
            compactNavigationActive(route.path, item) ? 'page' : undefined
          "
        >
          <span aria-hidden="true">{{ item.mark }}</span>
        </router-link>
      </nav>
      <div
        ref="accountArea"
        class="account-area"
        @keydown.esc.stop.prevent="closeAccount(true)"
      >
        <button
          ref="accountButton"
          class="account-button"
          type="button"
          @click="toggleAccount"
          aria-label="账户菜单"
          aria-haspopup="dialog"
          aria-controls="account-panel"
          :aria-expanded="accountOpen"
        >
          <span class="avatar">{{
            auth.user?.name?.slice(0, 1) || "人"
          }}</span><span v-if="!collapsed"
            ><strong>{{ auth.user?.name }}</strong
            ><small>{{ tenantDisplayName }} · {{ roleLabel }}</small></span
          >
        </button>
        <div
          v-if="accountOpen"
          ref="accountPanel"
          id="account-panel"
          class="account-popover"
          role="dialog"
          aria-label="账户与当前企业"
          tabindex="-1"
          @keydown="onAccountPanelKeydown"
        >
          <header class="account-panel-header">
            <span class="account-panel-avatar">{{ auth.user?.name?.slice(0, 1) || "人" }}</span>
            <div>
              <strong>{{ auth.user?.name }}</strong>
              <span>{{ roleLabel }}</span>
            </div>
            <button
              ref="accountClose"
              class="account-close"
              type="button"
              aria-label="关闭账户菜单"
              @click="closeAccount(true)"
            >×</button>
          </header>
          <section class="account-tenant" aria-label="当前企业">
            <span class="tenant-mark" aria-hidden="true">企</span>
            <div>
              <small>当前企业</small>
              <strong>{{ tenantDisplayName }}</strong>
              <router-link
                v-if="auth.isAdmin"
                class="account-tenant-link"
                to="/settings/tenant"
                @click="closeAccount(false)"
              >
                管理企业
              </router-link>
            </div>
            <span class="tenant-status">当前</span>
          </section>
          <section class="account-switch-scope" aria-label="组织切换">
            <div>
              <strong>切换组织</strong>
              <small>待统一身份源提供组织目录、目标租户与切换撤销契约。</small>
            </div>
            <button
              type="button"
              class="account-switch-button"
              disabled
              title="真实组织切换待 R09/R10 身份契约接入"
            >
              切换组织
            </button>
          </section>
          <section class="account-context-note" aria-label="企业上下文规则">
            <span class="context-rule-mark" aria-hidden="true">隔</span>
            <div>
              <strong>企业上下文隔离</strong>
              <small>会话、证据与偏好按当前企业读取；切换由身份源重新授权。</small>
            </div>
          </section>
          <section class="account-preferences" aria-label="当前语言偏好">
            <span class="preference-mark" aria-hidden="true">文</span>
            <div>
              <small>语言偏好</small>
              <strong>{{ languageLabel }}</strong>
            </div>
            <router-link @click="closeAccount(false)" to="/settings/general">调整</router-link>
          </section>
          <HostWorkspaceSwitch v-if="auth.user && hasHostSession()" :tenant-id="auth.user.tenant_id" />
          <nav class="account-links" aria-label="账户设置">
            <router-link @click="closeAccount(false)" to="/settings/profile">
              <span>个人资料</span>
              <small>姓名与展示信息</small>
            </router-link>
            <router-link @click="closeAccount(false)" to="/settings/general">
              <span>通用偏好</span>
              <small>密度、语言与时区</small>
            </router-link>
          </nav>
          <button class="account-cancel" type="button" @click="closeAccount(true)">
            取消
          </button>
          <button class="account-logout" type="button" @click="logout">
            <span>退出当前账户</span>
            <small>清除当前登录状态</small>
          </button>
        </div>
      </div>
    </aside>
    <section class="workspace">
      <div class="validation-banner">
        <span class="status-dot" :data-tone="auth.environmentTone"></span>{{ auth.environmentNotice }}
        <span class="banner-side"
          >{{ auth.catalogLabel }}；{{
            auth.modelsConfigured ? "模型按应用发布配置运行" : "模型未配置"
          }}</span
        >
      </div>
      <main ref="mainContent" id="main-content" class="page-canvas" tabindex="-1"><router-view :key="pageKey" /></main>
    </section>
    <accessible-dialog v-model:visible="renameDraft.visible" label="重命名对话" header="重命名对话" :confirm-btn="{ content: '保存', loading: renameDraft.saving, disabled: renameDraft.conflict }" :close-on-overlay-click="false" :close-on-esc-keydown="!renameDraft.saving" @confirm="saveRename">
      <t-input v-model="renameDraft.title" :disabled="renameDraft.saving" :maxlength="80" placeholder="输入对话标题" />
      <p v-if="renameDraft.conflict" class="meta">关闭窗口，刷新历史后重新打开以获取最新标题。</p>
      <p v-if="renameDraft.error" class="meta">{{ renameDraft.error }}</p>
    </accessible-dialog>
  </div>
</template>
<script setup lang="ts">
import HostWorkspaceSwitch from "./components/HostWorkspaceSwitch.vue";
import { Input as TInput } from "tdesign-vue-next/es/input";
import { computed, ref, watch, reactive, onMounted, onBeforeUnmount, nextTick } from "vue";
import { useRoute, useRouter } from "vue-router";
import Brand from "./components/Brand.vue";
import { useCognaraAuth } from "./stores/auth";
import { api, post, put, prefix, formatAPIError, hasHostSession } from "./api";
import { SessionRename } from "./sessionRename";
import { PagedCollection } from "./pagedCollection";
import { sessionHistoryVersion } from "./sessionHistory";
import { announcePolite, clearAnnouncements, liveAnnouncements } from "./liveAnnouncements";
import AccessibleDialog from "./components/AccessibleDialog.vue";
import { wrappedFocusIndex } from "./dialogFocus";
import { routeViewKey } from "./routeViewKey";
import { pageDocumentTitle } from "./pageTitle";
import {
  compactNavigationActive,
  compactNavigationItems,
} from "./compactNavigation";
const auth = useCognaraAuth(),
  route = useRoute(),
  router = useRouter();
const collapsed = ref(localStorage.getItem("cognara_collapsed") === "true"),
  accountOpen = ref(false),
  navQuery = ref(""),
  sessionError = ref("");
const pageKey = computed(() =>
  routeViewKey(route.path, route.query as Record<string, unknown>),
);
const compactNavItems = computed(() =>
  compactNavigationItems(auth.canBuild, auth.isAdmin),
);
const accountArea = ref<HTMLElement | null>(null),
  accountButton = ref<HTMLButtonElement | null>(null),
  accountPanel = ref<HTMLElement | null>(null),
  accountClose = ref<HTMLButtonElement | null>(null),
  mainContent = ref<HTMLElement | null>(null);
const languageLabel = computed(() =>
  auth.language === "en-US" ? "English" : "简体中文",
);
function toggleAccount() {
  accountOpen.value = !accountOpen.value;
}
function closeAccount(restoreFocus: boolean) {
  if (!accountOpen.value) return;
  accountOpen.value = false;
  if (restoreFocus) void nextTick(() => accountButton.value?.focus());
}
function closeAccountOnOutsidePointer(event: PointerEvent) {
  const target = event.target;
  if (accountOpen.value && accountArea.value && (!(target instanceof Node) || !accountArea.value.contains(target))) {
    accountOpen.value = false;
  }
}
function accountFocusables() {
  const panel = accountPanel.value;
  if (!panel) return [];
  return [...panel.querySelectorAll<HTMLElement>(
    'button:not(:disabled), [href], [tabindex]:not([tabindex="-1"])',
  )].filter(element => {
    const style = getComputedStyle(element);
    const rect = element.getBoundingClientRect();
    return style.display !== "none" && style.visibility !== "hidden" && rect.width > 0 && rect.height > 0;
  });
}
function onAccountPanelKeydown(event: KeyboardEvent) {
  if (event.key !== "Tab" || !accountOpen.value) return;
  const items = accountFocusables();
  if (!items.length) {
    event.preventDefault();
    accountPanel.value?.focus();
    return;
  }
  const active = items.indexOf(document.activeElement as HTMLElement);
  const next = wrappedFocusIndex(active, items.length, event.shiftKey);
  if (
    next >= 0 &&
    (active === -1 ||
      (event.shiftKey && active === 0) ||
      (!event.shiftKey && active === items.length - 1))
  ) {
    event.preventDefault();
    items[next]?.focus();
  }
}
function focusSidebarSearch(event: KeyboardEvent) {
  if (
    event.defaultPrevented ||
    event.key !== "/" ||
    event.metaKey ||
    event.ctrlKey ||
    event.altKey
  ) return;
  const target = event.target as HTMLElement | null;
  if (target?.matches("input, textarea, select, [contenteditable='true']")) return;
  event.preventDefault();
  void focusSidebarInput(isChat.value ? "搜索对话标题" : "搜索导航");
}
async function focusSidebarInput(placeholder: string) {
  if (collapsed.value) collapsed.value = false;
  await nextTick();
  document
    .querySelector<HTMLInputElement>(`.sidebar input[placeholder="${placeholder}"]`)
    ?.focus();
}
function clearNavigationSearch() {
  if (!navQuery.value.trim()) {
    void focusSidebarInput("搜索导航");
    return;
  }
  navQuery.value = "";
  void focusSidebarInput("搜索导航");
  announcePolite("导航搜索已清除");
}
onMounted(() => {
  document.addEventListener("pointerdown", closeAccountOnOutsidePointer);
  document.addEventListener("keydown", focusSidebarSearch);
});
onBeforeUnmount(() => {
  document.removeEventListener("pointerdown", closeAccountOnOutsidePointer);
  document.removeEventListener("keydown", focusSidebarSearch);
});
watch(accountOpen, async (open) => {
  if (!open) return;
  await nextTick();
  accountClose.value?.focus();
});
const historyQuery = ref("");
const sessionPages = reactive(new PagedCollection<any>((query, cursor) => {
  const params = new URLSearchParams({ app_id: String(route.params.appId), query, limit: "20" });
  if (cursor) params.set("cursor", cursor);
  return isChat.value ? api("/api/v1/sessions?" + params) : Promise.resolve({ items: [] });
}, item => item.session_id));
async function loadSessions() { sessionError.value = ""; await sessionPages.reset(historyQuery.value); }
async function clearSessionSearch() {
  if (!historyQuery.value.trim()) return;
  historyQuery.value = "";
  await loadSessions();
  announcePolite("对话搜索已清除");
}
const renameDraft = reactive(new SessionRename((id, payload) => put(`/api/v1/sessions/${encodeURIComponent(id)}`, payload)));
async function saveRename() { if (await renameDraft.save()) await loadSessions(); }
watch(sessionHistoryVersion, () => { if (isChat.value) void loadSessions(); });
watch(collapsed, (v) => localStorage.setItem("cognara_collapsed", String(v)));
const isChat = computed(() => route.path.includes("/chat/"));
const roleLabel = computed(
  () =>
    ({ user: "业务用户", engineer: "应用开发者", admin: "管理员" })[
      auth.user?.role || "user"
    ],
);
const tenantDisplayName = computed(() => {
  if (auth.authMode === "shared_sso") {
    return auth.user?.tenant_id ? `企业 #${auth.user.tenant_id}` : "当前企业";
  }
  return "演示企业";
});
const visibleGroups = computed(() => {
  const groups = [{ label: "应用", items: [{ label: "应用", path: "/apps", mark: "应" }] }];
  if (auth.hostKnowledgeEnabled) groups[0].items.push({ label: "文档知识库", path: "/knowledge", mark: "文" });
  if (auth.canBuild)
    groups.push(
      {
        label: "认知资产",
        items: [
          { label: "认知资产目录", path: "/assets", mark: "资" },
          { label: "本体模型", path: "/assets/ontology-models", mark: "模" },
        ],
      },
      {
        label: "构建",
        items: [
          { label: "认知服务", path: "/services", mark: "服" },
          { label: "认知应用管理", path: "/build/apps", mark: "构" },
        ],
      },
    );
  if (auth.isAdmin)
    groups.push({
      label: "治理",
      items: [
        { label: "身份与权限", path: "/governance/access", mark: "权" },
        { label: "审计与追溯", path: "/governance/audit", mark: "审" },
        { label: "平台运行与运营", path: "/governance/operations", mark: "运" },
        { label: "平台配置", path: "/settings/models", mark: "配" },
        { label: "企业管理", path: "/settings/tenant", mark: "企" },
      ],
    });
  return groups
    .map((g) => ({
      ...g,
      items: g.items.filter((i) =>
        i.label.toLocaleLowerCase().includes(navQuery.value.trim().toLocaleLowerCase()),
      ),
    }))
    .filter((g) => g.items.length);
});
watch(
  () => route.fullPath,
  () => {
    accountOpen.value = false;
    renameDraft.close();
  },
);
watch(
  () => pageKey.value,
  async () => {
    clearAnnouncements();
    accountOpen.value = false; renameDraft.close(); historyQuery.value = "";
    await nextTick();
    document.title = pageDocumentTitle(route.path);
    mainContent.value?.focus({ preventScroll: true });
    await loadSessions();
  },
  { immediate: true },
);
const creatingSession = ref(false);
async function newChat() {
  if (creatingSession.value) return;
  creatingSession.value = true;
  try {
    const s = await post(prefix + `/apps/${route.params.appId}/sessions`, {});
    router.push(`/apps/${route.params.appId}/chat/${s.session_id}`);
  } catch (e) { sessionError.value = formatAPIError(e); }
  finally { creatingSession.value = false; }
}
async function logout() {
  closeAccount(false);
  renameDraft.close();
  navQuery.value = "";
  historyQuery.value = "";
  sessionError.value = "";
  sessionPages.invalidate();
  sessionPages.items = [];
  sessionPages.nextCursor = null;
  sessionPages.error = "";
  await auth.signOut();
  router.push("/login");
}
</script>

<style scoped>
.chat-back-link { color:#566174; }
.chat-sidebar-context {
  display:flex;
  align-items:center;
  gap:10px;
  margin:10px 2px 12px;
  padding:12px;
  border:1px solid #e1e7f6;
  border-radius:10px;
  background:linear-gradient(135deg,#f7f9ff,#eef3ff);
}
.chat-sidebar-mark {
  display:grid;
  place-items:center;
  width:30px;
  height:30px;
  flex:0 0 30px;
  border-radius:9px;
  background:#fff;
  color:#3154c7;
  font-size:12px;
  font-weight:700;
  box-shadow:0 2px 8px rgba(49,84,199,.10);
}
.chat-sidebar-context div { min-width:0; }
.chat-sidebar-context strong,
.chat-sidebar-context small { display:block; }
.chat-sidebar-context strong { font-size:12px; color:#344054; }
.chat-sidebar-context small { margin-top:3px; color:#6d7788; font-size:11px; line-height:1.5; }
.new-chat-link { color:#3154c7; background:#f6f8ff; }
.session-search { display:grid; gap:7px; margin:2px 2px 10px; }
.session-search-button {
  width:100%;
  min-height:32px;
  border:1px solid #dce2ef;
  border-radius:7px;
  background:#fff;
  color:#42506a;
  font-size:12px;
  font-weight:500;
}
.session-search-button:hover:not(:disabled) { border-color:#b8c6eb; background:#f7f9ff; color:#3154c7; }
.session-search-button:disabled { opacity:.6; }
.session-empty {
  margin:8px 2px;
  padding:14px 10px;
  border:1px dashed #d8deea;
  border-radius:8px;
  color:#7a8494;
  font-size:12px;
  text-align:center;
}
.session-empty button {
  margin-top:8px;
  padding:4px 9px;
  border:1px solid #d7dfef;
  border-radius:7px;
  background:#fff;
  color:#3154c7;
  font-size:11px;
}
.session-empty button:hover {
  border-color:#b8c6eb;
  background:#f7f9ff;
}
.session-history-row { display:flex; align-items:center; gap:4px; }
.session-history-row .nav-link { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.session-history-row .icon-button {
  width:28px;
  height:28px;
  flex:0 0 28px;
  border-radius:7px;
  font-size:15px;
}
.session-history-row .icon-button:hover { background:#eef1f6; color:#3154c7; }
</style>
