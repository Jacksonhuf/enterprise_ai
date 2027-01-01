<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, formatError } from "../api";
import { kindIcon } from "../forms";
import { SEARCH_DEBOUNCE_MS } from "../search";
import brandMark from "../assets/brand-mark.svg";
import searchIcon from "../assets/icon-search.svg";
import collapseIcon from "../assets/icon-collapse.svg";
import chatIcon from "../assets/icon-chat.svg";
import pencilIcon from "../assets/icon-pencil.svg";
import assetsIcon from "../assets/icon-assets.svg";
import assetsIconActive from "../assets/icon-assets-active.svg";
import dataIcon from "../assets/icon-data.svg";
import dataIconActive from "../assets/icon-data-active.svg";
import devIcon from "../assets/icon-dev.svg";
import devIconActive from "../assets/icon-dev-active.svg";
import chevron from "../assets/icon-chevron.svg";
import ellipsis from "../assets/icon-ellipsis.svg";
import crumb from "../assets/icon-breadcrumb.svg";
import Icon from "../components/Icon.vue";
import { assetItems, dataItems, devItems, keepsDrawerOpen, kindLabels, NARROW_SHELL_QUERY, shellSection, visibleItems } from "../nav";
import { loadPins, pinKey, savePins } from "../recentPins";
import { useSession } from "../stores/session";

const session = useSession();
const route = useRoute();
const router = useRouter();
const desktopCollapsed = ref(false);
const narrowQuery = window.matchMedia(NARROW_SHELL_QUERY);
const narrow = ref(narrowQuery.matches);
const drawerOpen = ref(false);
const menuButton = ref<HTMLButtonElement | null>(null);
const collapseButton = ref<HTMLButtonElement | null>(null);
const collapsed = computed(() => desktopCollapsed.value && !narrow.value);
let keepDrawer = false;
const searchOpen = ref(false);
const accountOpen = ref(false);
const query = ref("");
const searchTab = ref<"session" | "asset">("asset");
const assetHits = ref<{ id: string; name: string; kind: string; domain: string; appId: string; title: string }[]>([]);
const sessionHits = ref<{ id: string; appId: string; title: string; name: string; kind: string; domain: string }[]>([]);
const searchError = ref("");
const searchEmpty = ref("");
const searchLoading = ref(false);
const searchBox = ref<HTMLInputElement | null>(null);
const composing = ref(false);
const activeHit = ref(-1);
const searchTrigger = ref<HTMLButtonElement | null>(null);
let searchTimer = 0;
let searchSeq = 0;
const recent = ref<{ id: string; appId: string; title: string; pinned: boolean }[]>([]);
const recentError = ref("");
const recentMenu = ref("");
const renameId = ref("");
const renameText = ref("");

const home = computed(() => route.path === "/");
const formPage = computed(() => {
  const path = route.path;
  if (path === "/assets" || path === "/assets/ontology" || path === "/data/sources" || path === "/data/mappings") return false;
  if (/^\/assets\/[^/]+$/.test(path)) return false;
  if (/^\/data\/sources\/[^/]+\/docs$/.test(path)) return false;
  if (path === "/assets/ontology/import" || path.startsWith("/assets/ontology/")) return true;
  if (/^\/assets\/[^/]+\/new$/.test(path)) return true;
  if (/^\/assets\/[^/]+\/[^/]+(\/edit)?$/.test(path)) return true;
  if (/^\/data\/(sources|mappings)\/.+/.test(path)) return true;
  return false;
});
const section = computed(() => shellSection(route.path));
const crumbs = computed(() => {
  const path = route.path;
  if (path.startsWith("/assets/ontology")) return ["资产", "本体模型"];
  const kind = String(route.params.kind || "");
  if (kind && kindLabels[kind]) return ["资产", kindLabels[kind]];
  if (path === "/assets") return ["资产", "资产浏览"];
  if (path.startsWith("/assets")) return ["资产", "资产浏览"];
  if (path.startsWith("/data/mappings")) return ["数据", "数据映射"];
  if (path.startsWith("/data")) return ["数据", "数据管理"];
  if (path.startsWith("/dev/services")) return ["开发", "服务开发"];
  if (path.startsWith("/dev")) return ["开发", "应用开发"];
  if (path.startsWith("/recent") || path.startsWith("/chat")) return ["会话", "最近"];
  if (path.startsWith("/settings")) return ["账户", "设置"];
  return ["资产", "资产浏览"];
});
const assets = computed(() => visibleItems(assetItems, session.user?.role));
const dataNav = computed(() => visibleItems(dataItems, session.user?.role));
const devNav = computed(() => visibleItems(devItems, session.user?.role));

onMounted(() => {
  loadRecent();
  document.addEventListener("keydown", onSearchKey);
  narrowQuery.addEventListener("change", onNarrowChange);
});
onBeforeUnmount(() => {
  document.removeEventListener("keydown", onSearchKey);
  narrowQuery.removeEventListener("change", onNarrowChange);
  stopDrawerWatch();
});

const stopDrawerWatch = router.afterEach((to, from, failure) => {
  const keep = keepDrawer && !failure;
  keepDrawer = false;
  if (narrow.value && !keep && to.path !== from.path) closeDrawer();
});

function onNarrowChange() {
  narrow.value = narrowQuery.matches;
  drawerOpen.value = false;
}

async function openDrawer() {
  drawerOpen.value = true;
  await nextTick();
  collapseButton.value?.focus();
}

async function closeDrawer() {
  if (!drawerOpen.value) return;
  drawerOpen.value = false;
  accountOpen.value = false;
  recentMenu.value = "";
  await nextTick();
  if (!searchOpen.value) menuButton.value?.focus();
}

function toggleSidebar() {
  if (narrow.value) closeDrawer();
  else desktopCollapsed.value = !desktopCollapsed.value;
}

function onDrawerClick(event: MouseEvent) {
  if (!narrow.value || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const link = (event.target as Element).closest("a");
  if (!link) return;
  const to = link.getAttribute("href") || "/";
  if (keepsDrawerOpen(route.path, to, link.classList.contains("nav-primary"))) keepDrawer = true;
  else closeDrawer();
}

function closeSearch() {
  searchOpen.value = false;
  (narrow.value ? menuButton : searchTrigger).value?.focus();
}

function openSearch() {
  drawerOpen.value = false;
  searchOpen.value = true;
  searchTab.value = "asset";
  activeHit.value = -1;
  search();
  window.setTimeout(() => searchBox.value?.focus(), 0);
}

function onSearchKey(event: KeyboardEvent) {
  if (!searchOpen.value) {
    if (drawerOpen.value && event.key === "Escape") closeDrawer();
    return;
  }
  if (event.key === "Escape") {
    if (query.value && document.activeElement === searchBox.value) {
      event.preventDefault();
      query.value = "";
      search();
      return;
    }
    closeSearch();
  }
}

function clearSearchTimer() {
  if (searchTimer) window.clearTimeout(searchTimer);
  searchTimer = 0;
}

function onSearchInput() {
  if (composing.value) return;
  clearSearchTimer();
  searchTimer = window.setTimeout(() => search(), SEARCH_DEBOUNCE_MS);
}

function onSearchCompositionStart() {
  composing.value = true;
  clearSearchTimer();
}

function onSearchCompositionEnd() {
  composing.value = false;
  onSearchInput();
}

function onFinderKey(event: KeyboardEvent) {
  if (composing.value || event.isComposing || event.keyCode === 229) return;
  const hits = currentHits();
  if (event.key === "Enter") {
    event.preventDefault();
    if (activeHit.value >= 0 && hits[activeHit.value]) openHit(hits[activeHit.value]);
    else search();
    return;
  }
  if (event.key === "ArrowDown") {
    event.preventDefault();
    activeHit.value = Math.min(hits.length - 1, activeHit.value + 1);
    return;
  }
  if (event.key === "ArrowUp") {
    event.preventDefault();
    activeHit.value = Math.max(0, activeHit.value - 1);
  }
}

const searchRows = computed(() => (searchTab.value === "session" ? sessionHits.value : assetHits.value));

function currentHits() {
  return searchRows.value;
}

function switchTab(tab: "session" | "asset") {
  searchTab.value = tab;
  activeHit.value = -1;
  search();
  searchBox.value?.focus();
}

async function loadRecent() {
  recentError.value = "";
  try {
    const apps = await api<{ items?: { app_id?: string; id?: string; name?: string }[] } | { app_id?: string; id?: string }[]>("/api/v1/cognitive/apps");
    const list = Array.isArray(apps) ? apps : apps.items || [];
    const found: { id: string; appId: string; title: string; pinned: boolean }[] = [];
    const pins = loadPins();
    for (const app of list.slice(0, 4)) {
      const appId = String(app.app_id || app.id || "");
      if (!appId) continue;
      try {
        const page = await api<{ items?: { session_id?: string; id?: string; title?: string }[] }>(
          "/api/v1/sessions?app_id=" + encodeURIComponent(appId) + "&limit=5",
        );
        for (const item of page.items || []) {
          const id = String(item.session_id || item.id);
          found.push({ id, appId, title: item.title || "未命名会话", pinned: pins.has(pinKey(appId, id)) });
        }
      } catch {
        // A single application may be unauthorized; keep the others.
      }
    }
    recent.value = found.sort((a, b) => Number(b.pinned) - Number(a.pinned)).slice(0, 8);
  } catch (e) {
    recentError.value = e instanceof Error ? e.message : "最近会话不可用";
  }
}

async function search() {
  clearSearchTimer();
  const seq = searchSeq + 1;
  searchSeq = seq;
  const text = query.value.trim();
  searchError.value = "";
  searchEmpty.value = "";
  searchLoading.value = false;
  const loadingTimer = window.setTimeout(() => {
    if (seq === searchSeq) searchLoading.value = true;
  }, 300);
  try {
    if (searchTab.value === "session") {
      const hits = await loadSessionHits(text);
      if (seq !== searchSeq) return;
      sessionHits.value = hits;
      if (!hits.length) searchEmpty.value = text ? "当前范围没有匹配的会话。" : "暂无最近会话。";
      return;
    }
    const { loadCatalog } = await import("../catalog");
    const page = await loadCatalog(text, "", 20);
    if (seq !== searchSeq) return;
    assetHits.value = page.items
      .filter((item) => item.kind && item.kind !== "data" && item.kind !== "mapping")
      .map((item) => ({ id: item.id, name: item.name, kind: item.kind, domain: item.domain, appId: "", title: item.name }));
    if (!assetHits.value.length) searchEmpty.value = text ? "当前范围没有匹配的资产。" : "暂无最近访问的资产。";
  } catch (e) {
    if (seq !== searchSeq) return;
    assetHits.value = [];
    sessionHits.value = [];
    searchError.value = text ? "搜索失败，请重试。" + formatError(e) : formatError(e);
  } finally {
    window.clearTimeout(loadingTimer);
    if (seq === searchSeq) searchLoading.value = false;
  }
}

async function loadSessionHits(text: string) {
  const apps = await api<{ items?: { app_id?: string; id?: string }[] } | { app_id?: string; id?: string }[]>("/api/v1/cognitive/apps");
  const list = Array.isArray(apps) ? apps : apps.items || [];
  const found: { id: string; appId: string; title: string; name: string; kind: string; domain: string }[] = [];
  for (const app of list) {
    const appId = String(app.app_id || app.id || "");
    if (!appId) continue;
    try {
      const page = await api<{ items?: { session_id?: string; id?: string; title?: string }[] }>(
        "/api/v1/sessions?app_id=" + encodeURIComponent(appId) + "&limit=20",
      );
      for (const item of page.items || []) {
        const title = item.title || "未命名会话";
        if (!text || title.toLowerCase().includes(text.toLowerCase())) {
          found.push({ id: String(item.session_id || item.id), appId, title, name: title, kind: "session", domain: "" });
        }
      }
    } catch {
      // A single application may be unauthorized; keep the others.
    }
  }
  return found.slice(0, 20);
}

function openHit(item: { id: string; kind?: string; appId?: string }) {
  closeSearch();
  if (searchTab.value === "session" && item.appId) {
    router.push("/chat/" + item.appId + "/" + item.id);
    return;
  }
  router.push("/assets/" + (item.kind || "browse") + "/" + item.id);
}

async function logout() {
  accountOpen.value = false;
  try {
    await session.logout();
  } catch (e) {
    window.alert(formatError(e));
    return;
  }
  await router.replace("/login");
}

function openRecent(item: { id: string; appId: string }) {
  recentMenu.value = "";
  router.push("/chat/" + item.appId + "/" + item.id);
}

function togglePin(item: { id: string; appId: string }) {
  const pins = loadPins();
  const key = pinKey(item.appId, item.id);
  if (pins.has(key)) pins.delete(key);
  else pins.add(key);
  savePins(pins);
  recentMenu.value = "";
  loadRecent();
}

function startRename(item: { id: string; title: string }) {
  renameId.value = item.id;
  renameText.value = item.title;
  recentMenu.value = "";
}

async function saveRename(item: { id: string; title: string }) {
  recentError.value = "";
  try {
    await api("/api/v1/sessions/" + encodeURIComponent(item.id), {
      method: "PATCH",
      body: JSON.stringify({ title: renameText.value.trim() || item.title }),
    });
    renameId.value = "";
    await loadRecent();
  } catch (e) {
    recentError.value = e instanceof Error ? e.message : "重命名未完成";
  }
}

async function removeRecent(item: { id: string }) {
  recentMenu.value = "";
  if (!window.confirm("确认删除该会话？")) return;
  try {
    await api("/api/v1/sessions/" + encodeURIComponent(item.id), { method: "DELETE" });
    await loadRecent();
  } catch (e) {
    recentError.value = e instanceof Error ? e.message : "删除未完成";
  }
}
</script>

<template>
  <div class="shell" :class="{ 'home-shell': home }">
    <div v-if="narrow && drawerOpen" class="drawer-mask" @click="closeDrawer"></div>
    <aside id="shell-sidebar" class="sidebar" :class="{ collapsed, open: drawerOpen }" @click.capture="onDrawerClick">
      <div class="brand-row">
        <router-link class="brand" to="/"><img class="mark" :src="brandMark" alt="" /><span v-if="!collapsed">Cognara</span></router-link>
        <div v-if="!collapsed" class="brand-actions">
          <button ref="searchTrigger" class="icon-btn" type="button" aria-label="全局搜索" @click="openSearch"><img :src="searchIcon" alt="" /></button>
          <button ref="collapseButton" class="icon-btn" type="button" :aria-label="narrow ? '关闭菜单' : '折叠或展开侧栏'" @click="toggleSidebar"><img :src="collapseIcon" alt="" /></button>
        </div>
        <button v-else class="icon-btn" type="button" aria-label="折叠或展开侧栏" @click="toggleSidebar"><img :src="collapseIcon" alt="" /></button>
      </div>
      <div class="sidebar-nav">
      <router-link class="nav-primary" :class="{ 'active-home': section === 'chat' }" to="/">
        <span class="glyph"><img :src="chatIcon" alt="" /><img class="pencil" :src="pencilIcon" alt="" /></span>
        <span v-if="!collapsed">新聊天</span>
      </router-link>
      <router-link class="nav-primary" :class="{ 'section-on': section === 'assets' }" to="/assets">
        <span class="nav-icon"><img :src="section === 'assets' ? assetsIconActive : assetsIcon" alt="" /></span><span v-if="!collapsed">资产</span><span v-if="!collapsed" class="chev-slot"><img class="chev" :class="{ open: section === 'assets' }" :src="chevron" alt="" /></span>
      </router-link>
      <nav v-if="section === 'assets' && !collapsed" class="subnav" aria-label="资产">
        <template v-for="item in assets" :key="item.id">
          <div v-if="item.group && item.group !== assets[assets.indexOf(item) - 1]?.group" class="group">{{ item.group }}</div>
          <router-link :to="item.path" :class="{ active: item.path === '/assets' ? route.path === '/assets' : route.path === item.path || route.path.startsWith(item.path + '/') }">
            <Icon :name="item.icon || 'browse'" />{{ item.label }}
          </router-link>
        </template>
      </nav>
      <div v-if="section === 'assets' && !collapsed" class="menu-rule"></div>
      <router-link class="nav-primary" :class="{ 'section-on': section === 'data' }" to="/data/sources">
        <span class="nav-icon"><img :src="section === 'data' ? dataIconActive : dataIcon" alt="" /></span><span v-if="!collapsed">数据</span><span v-if="!collapsed" class="chev-slot"><img class="chev" :class="{ open: section === 'data' }" :src="chevron" alt="" /></span>
      </router-link>
      <nav v-if="section === 'data' && !collapsed" class="subnav subnav-plain" aria-label="数据">
        <router-link v-for="item in dataNav" :key="item.id" :to="item.path" :class="{ active: item.id === 'sources' ? route.path.startsWith('/data/sources') : route.path.startsWith(item.path) }">{{ item.label }}</router-link>
      </nav>
      <router-link v-if="devNav.length" class="nav-primary" :class="{ 'section-on': section === 'dev' }" to="/dev/apps">
        <span class="nav-icon"><img class="dev-glyph" :src="section === 'dev' ? devIconActive : devIcon" alt="" /></span><span v-if="!collapsed">开发</span><span v-if="!collapsed" class="chev-slot"><img class="chev" :class="{ open: section === 'dev' }" :src="chevron" alt="" /></span>
      </router-link>
      <nav v-if="section === 'dev' && !collapsed" class="subnav subnav-plain" aria-label="开发">
        <router-link v-for="item in devNav" :key="item.id" :to="item.path" :class="{ active: route.path === item.path }">{{ item.label }}</router-link>
      </nav>
      <div v-if="!collapsed" class="recent">
        <router-link class="recent-head" to="/recent">最近</router-link>
        <p v-if="recentError">{{ recentError }}</p>
        <p v-else-if="!recent.length">暂无最近会话</p>
        <div v-for="item in recent" :key="item.appId + item.id" class="recent-row">
          <input v-if="renameId === item.id" v-model="renameText" @keyup.enter="saveRename(item)" />
          <router-link v-else :to="'/chat/' + item.appId + '/' + item.id">{{ item.pinned ? "置顶 · " : "" }}{{ item.title }}</router-link>
          <button class="more" type="button" aria-label="更多操作" @click="recentMenu = recentMenu === item.id ? '' : item.id"><img :src="ellipsis" alt="" /></button>
          <div v-if="recentMenu === item.id" class="account-menu">
            <button type="button" @click="openRecent(item)">打开会话</button>
            <button type="button" @click="togglePin(item)">{{ item.pinned ? "取消置顶" : "置顶" }}</button>
            <button type="button" @click="startRename(item)">重命名</button>
            <button type="button" @click="removeRecent(item)">删除</button>
          </div>
        </div>
      </div>
      </div>
      <button class="account" type="button" @click="accountOpen = !accountOpen">
        <div class="avatar">{{ (session.user?.name || "用").slice(0, 1) }}</div>
        <div v-if="!collapsed">
          <strong>{{ session.user?.name }}</strong>
          <small>{{ session.user?.scope || "当前账户" }}</small>
        </div>
      </button>
      <div v-if="accountOpen" class="account-menu">
        <button type="button" @click="accountOpen = false; router.push('/settings')">设置</button>
        <button type="button" @click="logout">退出</button>
      </div>
    </aside>
    <section class="main" :inert="narrow && drawerOpen">
      <header v-if="narrow || (!home && !formPage)" class="topbar" :class="{ 'topbar-narrow': narrow }">
        <button v-if="narrow" ref="menuButton" class="icon-btn menu-btn" type="button" aria-label="打开菜单" aria-controls="shell-sidebar" :aria-expanded="drawerOpen" @click="openDrawer">
          <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true"><path d="M3 5h14M3 10h14M3 15h14" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" /></svg>
        </button>
        <strong v-if="home || formPage">Cognara</strong>
        <template v-else>
          <strong>{{ crumbs[0] }}</strong>
          <span class="crumb-sep"><img :src="crumb" alt="" /></span>
          <span>{{ crumbs[1] }}</span>
        </template>
      </header>
      <router-view />
    </section>
    <div v-if="searchOpen" class="overlay" @click.self="closeSearch">
      <div class="dialog search-dialog" role="dialog" aria-label="全局搜索">
        <label class="search-dialog-bar">
          <img :src="searchIcon" alt="" />
          <input
            ref="searchBox"
            class="search-global"
            type="text"
            autocomplete="off"
            v-model="query"
            :placeholder="searchTab === 'session' ? '搜索会话' : '搜索资产名称、术语或关键词'"
            @input="onSearchInput"
            @compositionstart="onSearchCompositionStart"
            @compositionend="onSearchCompositionEnd"
            @keydown="onFinderKey"
          />
          <button class="search-dialog-close" type="button" aria-label="关闭搜索" @click="closeSearch">×</button>
        </label>
        <div class="search-pills">
          <button type="button" :class="{ on: searchTab === 'session' }" @click="switchTab('session')">会话</button>
          <button type="button" :class="{ on: searchTab === 'asset' }" @click="switchTab('asset')">资产</button>
          <button v-if="searchTab === 'asset' && !query.trim()" class="search-try" type="button" @click="query = '库存'; search()">试搜「库存」</button>
        </div>
        <p class="search-hint">{{ query.trim() ? "搜索结果" : searchTab === "session" ? "最近会话" : "最近访问的资产" }}</p>
        <p v-if="searchLoading" class="notice">正在搜索。</p>
        <p v-else-if="searchError" class="error">{{ searchError }}　<button class="text-link" type="button" @click="search">重试</button></p>
        <p v-else-if="searchEmpty" class="empty">{{ searchEmpty }}</p>
        <button
          v-for="(item, index) in searchRows"
          :key="searchTab === 'session' ? item.appId + item.id : item.id"
          class="search-row"
          :class="{ on: activeHit === index }"
          type="button"
          @click="openHit(item)"
          @mouseenter="activeHit = index"
        >
          <span class="asset-icon">
            <Icon :name="searchTab === 'session' ? 'browse' : kindIcon(item.kind)" />
          </span>
          <span>
            <strong>{{ searchTab === 'session' ? item.title : item.name }}</strong>
            <small>{{ searchTab === 'session' ? "会话" : "资产 / " + (kindLabels[item.kind] || "") + " · " + (item.domain || "—") }}</small>
          </span>
          <span class="go">›</span>
        </button>
      </div>
    </div>
  </div>
</template>
