<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { APIError, searchNotice } from "../api";
import { authoring } from "../authoring";
import CreateButton from "../components/CreateButton.vue";
import FilterBar from "../components/FilterBar.vue";
import Icon from "../components/Icon.vue";
import ListPager from "../components/ListPager.vue";
import ListScroll from "../components/ListScroll.vue";
import { useListScroll } from "../listScroll";
import { catalogTruncatedNotice, loadAllCatalog, type CatalogItem } from "../catalog";
import { domainChoices } from "../forms";
import { pageCount, pageSlice, updatedWithin } from "../listPage";
import { assetSearchHit } from "../search";
import { listPath, listQuery, readListState } from "../listState";
import { readListMemory, rememberList } from "../listMemory";
import { useSession } from "../stores/session";

interface ModelHit {
  domain: string;
  model: string;
  name?: string;
  version?: string;
  owner?: string;
  status?: string;
  updated?: string;
}

const route = useRoute();
const router = useRouter();
const session = useSession();
const stored = readListState(route.query);
const query = ref(stored.q);
const domain = ref(stored.domain);
const status = ref(stored.status);
const owner = ref(stored.owner);
const period = ref(stored.period);
const pageNo = ref(stored.page);
const pageSize = ref(stored.pageSize);
const items = ref<ModelHit[]>([]);
const catalog = ref<CatalogItem[]>([]);
const truncated = ref(false);
const error = ref("");
const denied = ref(false);
const loading = ref(true);
const showLoading = ref(false);
const { list: listEl, node: listNode, top: listTop, bottom: listBottom } = useListScroll();
const requestId = ref(0);
let loadingTimer = 0;
const rows = computed(() => {
  if (items.value.length) {
    return items.value.map((item) => ({
      id: item.model,
      name: item.name || item.model,
      domain: item.domain,
      version: item.version || "—",
      owner: item.owner || "—",
      status: item.status || "—",
      updated: item.updated || "",
    }));
  }
  return catalog.value.map((item) => ({
    id: item.id,
    name: item.name,
    domain: item.domain,
    version: item.version || "—",
    owner: item.owner || "—",
    status: item.status,
    updated: item.updated || "",
  }));
});
const visible = computed(() =>
  rows.value
    .filter((item) => !query.value || Boolean(assetSearchHit(item, query.value)))
    .filter((item) => !domain.value || item.domain === domain.value)
    .filter((item) => !status.value || item.status === status.value)
    .filter((item) => !owner.value || item.owner === owner.value)
    .filter((item) => updatedWithin(item.updated || "", period.value)),
);
function previewCount(nextOwner: string, nextPeriod: string) {
  return rows.value
    .filter((item) => !query.value || Boolean(assetSearchHit(item, query.value)))
    .filter((item) => !domain.value || item.domain === domain.value)
    .filter((item) => !status.value || item.status === status.value)
    .filter((item) => !nextOwner || item.owner === nextOwner)
    .filter((item) => updatedWithin(item.updated || "", nextPeriod)).length;
}
const paged = computed(() => pageSlice(visible.value, pageNo.value, pageSize.value));
const domains = computed(() => domainChoices(rows.value.map((item) => ({ domain: item.domain }))));
const owners = computed(() => [...new Set(rows.value.map((item) => item.owner).filter((item) => item && item !== "—"))]);

function currentState() {
  return {
    q: query.value,
    group: "all",
    kind: "",
    status: status.value,
    domain: domain.value,
    owner: owner.value,
    period: period.value,
    page: pageNo.value,
    pageSize: pageSize.value,
    cursor: "",
    domainRef: "",
    tag: "",
    view: "",
  };
}

function syncRoute() {
  router.replace({ path: "/assets/ontology", query: listQuery(currentState()) });
}

async function load() {
  const current = requestId.value + 1;
  requestId.value = current;
  loading.value = true;
  showLoading.value = false;
  error.value = "";
  denied.value = false;
  truncated.value = false;
  window.clearTimeout(loadingTimer);
  loadingTimer = window.setTimeout(() => {
    if (loading.value) showLoading.value = true;
  }, 300);
  try {
    const page = await authoring<{ items?: ModelHit[] }>("/model-discovery", { query: query.value, after: "" });
    if (current !== requestId.value) return;
    truncated.value = false;
    items.value = page.items || [];
    catalog.value = [];
  } catch (cause) {
    try {
      const page = await loadAllCatalog(query.value);
      if (current !== requestId.value) return;
      truncated.value = page.truncated;
      catalog.value = page.items.filter((item) => item.kind === "ontology");
      items.value = [];
      if (!catalog.value.length) {
        denied.value = cause instanceof APIError && (cause.status === 401 || cause.status === 403);
        error.value = searchNotice(cause, "当前账户没有查看该本体模型列表的权限。", query.value);
      }
    } catch (fallback) {
      if (current !== requestId.value) return;
      items.value = [];
      catalog.value = [];
      truncated.value = false;
      denied.value = fallback instanceof APIError && (fallback.status === 401 || fallback.status === 403);
      error.value = searchNotice(fallback, "当前账户没有查看该本体模型列表的权限。", query.value);
    }
  } finally {
    if (current === requestId.value) {
      loading.value = false;
      showLoading.value = false;
      syncRoute();
      await nextTick();
      const memory = readListMemory(listPath("/assets/ontology", currentState()));
      if (memory && listNode()) listNode()!.scrollTop = memory.scroll;
    }
  }
}

function openModel(item: { id: string; domain: string }, edit = false) {
  rememberList(listPath("/assets/ontology", currentState()), listNode()?.scrollTop || 0, item.id);
  router.push({
    path: "/assets/ontology/" + encodeURIComponent(item.id) + (edit ? "/edit" : ""),
    query: { domain: item.domain, from: listPath("/assets/ontology", currentState()) },
  });
}

onMounted(load);
watch(() => [query.value, domain.value, status.value, owner.value, period.value, pageNo.value, pageSize.value], () => {
  syncRoute();
});
</script>

<template>
  <div class="content list-page">
    <div class="page-head">
      <h1>本体模型</h1>
      <CreateButton v-if="session.build" label="新建" aria-label="新建本体模型" @click="router.push({ path: '/assets/ontology/import', query: { from: listPath('/assets/ontology', currentState()) } })" />
    </div>
    <FilterBar
      v-model:query="query"
      v-model:domain="domain"
      v-model:status="status"
      v-model:owner="owner"
      v-model:period="period"
      placeholder="搜索资产名称、别名、标识或描述"
      :domains="domains"
      :owners="owners"
      :preview-count="previewCount"
      @search="pageNo = 1; load()"
      @reset="query = ''; domain = ''; status = ''; owner = ''; period = ''; pageNo = 1; load()"
    />
    <p v-if="showLoading" class="notice">正在读取本体模型。</p>
    <p v-else-if="denied" class="error">{{ error }}</p>
    <p v-else-if="error" class="error">{{ error }}　<button class="text-link" type="button" @click="load">重试</button></p>
    <template v-else>
    <p v-if="truncated" class="notice">{{ catalogTruncatedNotice }}</p>
    <p v-if="!loading && !visible.length" class="empty">没有可显示的本体模型。</p>
    <ListScroll v-else-if="!loading && visible.length" ref="listEl" class="table-card">
      <table class="table">
        <thead><tr><th>资产名称</th><th>版本</th><th>责任人</th><th>业务域</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="item in paged" :key="item.id">
            <td>
              <button class="asset-name text-link" type="button" style="color: inherit" @click="openModel(item)">
                <span class="asset-icon"><Icon name="ontology" /></span>{{ item.name }}
              </button>
            </td>
            <td>{{ item.version }}</td>
            <td>{{ item.owner }}</td>
            <td>{{ item.domain }}</td>
            <td><span class="status" :class="{ pending: item.status === '待生效', inactive: item.status === '已失效' }">{{ item.status }}</span></td>
            <td>
              <div class="row-actions">
                <button type="button" @click="openModel(item)">查看</button>
                <button v-if="session.user" type="button" @click="openModel(item, true)">编辑</button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </ListScroll>
    <ListPager
      v-if="!loading && !error && !denied"
      :total="visible.length"
      :page="pageNo"
      :page-size="pageSize"
      :can-prev="pageNo > 1"
      :can-next="pageNo < pageCount(visible.length, pageSize)"
      @size="pageSize = $event; pageNo = 1"
      @prev="pageNo -= 1"
      @next="pageNo += 1"
      @go="pageNo = $event"
      @top="listTop"
      @bottom="listBottom"
    />
    </template>
  </div>
</template>
