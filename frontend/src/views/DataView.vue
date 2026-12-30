<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { APIError, searchNotice } from "../api";
import CreateButton from "../components/CreateButton.vue";
import FilterBar from "../components/FilterBar.vue";
import Icon from "../components/Icon.vue";
import ListPager from "../components/ListPager.vue";
import ListScroll from "../components/ListScroll.vue";
import { useListScroll } from "../listScroll";
import { catalogTruncatedNotice, loadAllCatalog, relatedCatalogName, type CatalogItem } from "../catalog";
import { displayResourceType, filterDataItems, mappingTypeLabel, type DataViewKind } from "../data";
import { domainChoices } from "../forms";
import { pageCount, pageSlice, updatedWithin } from "../listPage";
import { assetSearchHit } from "../search";
import { listQuery, readListState } from "../listState";
import { useSession } from "../stores/session";

const route = useRoute();
const router = useRouter();
const session = useSession();
const mapping = computed(() => route.path.startsWith("/data/mappings"));
const view = computed<DataViewKind>(() => {
  const value = typeof route.query.view === "string" ? route.query.view : "sources";
  return value === "tables" || value === "graphs" ? value : "sources";
});
const items = ref<CatalogItem[]>([]);
const truncated = ref(false);
const error = ref("");
const denied = ref(false);
const loading = ref(true);
const showLoading = ref(false);
const stored = readListState(route.query);
const query = ref(stored.q);
const domain = ref(stored.domain);
const status = ref(stored.status);
const owner = ref(stored.owner);
const period = ref(stored.period);
const page = ref(stored.page);
const pageSize = ref(stored.pageSize);
const requestId = ref(0);
let loadingTimer = 0;
const { list: listEl, top: listTop, bottom: listBottom } = useListScroll();
const choosing = ref(false);

const title = computed(() => (mapping.value ? "数据映射" : "数据管理"));
const createLabel = computed(() => {
  if (mapping.value) return "新建";
  if (view.value === "tables") return "登记表或视图";
  if (view.value === "graphs") return "登记图数据";
  return "新建";
});
const createAria = computed(() => {
  if (mapping.value) return "新建数据映射";
  if (view.value === "tables") return "登记表或视图";
  if (view.value === "graphs") return "登记图数据";
  return "新建数据源";
});
const visible = computed(() =>
  filterDataItems(items.value, view.value, mapping.value)
    .filter((item) => !query.value || Boolean(assetSearchHit(item, query.value)))
    .filter((item) => !domain.value || item.domain === domain.value)
    .filter((item) => !status.value || item.status === status.value)
    .filter((item) => !owner.value || item.owner === owner.value)
    .filter((item) => updatedWithin(item.updated, period.value)),
);
function previewCount(nextOwner: string, nextPeriod: string) {
  return filterDataItems(items.value, view.value, mapping.value)
    .filter((item) => !query.value || Boolean(assetSearchHit(item, query.value)))
    .filter((item) => !domain.value || item.domain === domain.value)
    .filter((item) => !status.value || item.status === status.value)
    .filter((item) => !nextOwner || item.owner === nextOwner)
    .filter((item) => updatedWithin(item.updated, nextPeriod)).length;
}
const paged = computed(() => pageSlice(visible.value, page.value, pageSize.value));
const domains = computed(() => domainChoices(items.value));
const owners = computed(() => [...new Set(items.value.map((item) => item.owner).filter(Boolean))]);
function relatedLabel(item: CatalogItem) {
  return relatedCatalogName(items.value, item.subject) || "—";
}

function syncRoute() {
  const path = mapping.value ? "/data/mappings" : "/data/sources";
  const queryState = listQuery({
    q: query.value,
    group: "all",
    kind: "",
    status: status.value,
    domain: domain.value,
    owner: owner.value,
    period: period.value,
    page: page.value,
    pageSize: pageSize.value,
    cursor: "",
    domainRef: "",
    tag: "",
    view: "",
  });
  if (!mapping.value) queryState.view = view.value;
  router.replace({ path, query: queryState });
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
    const result = await loadAllCatalog(query.value.trim());
    if (current !== requestId.value) return;
    truncated.value = result.truncated;
    items.value = result.items;
    syncRoute();
  } catch (e) {
    if (current !== requestId.value) return;
    items.value = [];
    truncated.value = false;
    denied.value = e instanceof APIError && (e.status === 401 || e.status === 403);
    error.value = searchNotice(e, "当前账户没有查看该数据目录的权限。", query.value);
  } finally {
    if (current === requestId.value) {
      loading.value = false;
      showLoading.value = false;
    }
  }
}

function startCreate() {
  if (mapping.value) {
    choosing.value = true;
    return;
  }
  router.push({ path: "/data/sources/new", query: { view: view.value, from: route.fullPath } });
}

function openCreate(type: string) {
  choosing.value = false;
  router.push({ path: "/data/mappings/new", query: { type, from: route.fullPath } });
}

function open(item: CatalogItem, edit = false) {
  const base = mapping.value ? "/data/mappings/" + encodeURIComponent(item.id) : "/data/sources/" + encodeURIComponent(item.id);
  router.push({ path: edit ? base + "/edit" : base, query: { view: mapping.value ? undefined : view.value, from: route.fullPath } });
}

onMounted(load);
watch(() => [route.path, route.query.view], () => { page.value = 1; load(); });
watch(() => [query.value, domain.value, status.value, owner.value, period.value, page.value, pageSize.value], () => {
  syncRoute();
});
watch(() => [query.value, domain.value, status.value, owner.value, period.value], () => {
  page.value = 1;
});
</script>

<template>
  <div class="content list-page">
    <div class="page-head">
      <h1>{{ title }}</h1>
      <CreateButton v-if="session.build" :label="createLabel" :aria-label="createAria" @click="startCreate" />
    </div>
    <div v-if="!mapping" class="tabs">
      <button type="button" :class="{ active: view === 'sources' }" @click="router.replace({ path: '/data/sources', query: { view: 'sources' } })">数据源</button>
      <button type="button" :class="{ active: view === 'tables' }" @click="router.replace({ path: '/data/sources', query: { view: 'tables' } })">数据表与视图</button>
      <button type="button" :class="{ active: view === 'graphs' }" @click="router.replace({ path: '/data/sources', query: { view: 'graphs' } })">图数据</button>
    </div>
    <FilterBar
      v-model:query="query"
      v-model:domain="domain"
      v-model:status="status"
      v-model:owner="owner"
      v-model:period="period"
      placeholder="搜索名称、标识或描述"
      :domains="domains"
      :owners="owners"
      :preview-count="previewCount"
      @search="page = 1; load()"
      @reset="query = ''; domain = ''; status = ''; owner = ''; period = ''; page = 1; load()"
    />
    <p v-if="showLoading" class="notice">正在读取服务端记录。</p>
    <p v-else-if="denied" class="error">{{ error }}</p>
    <p v-else-if="error" class="error">{{ error }}　<button class="text-link" type="button" @click="load">重试</button></p>
    <template v-else>
    <p v-if="truncated" class="notice">{{ catalogTruncatedNotice }}</p>
    <p v-if="!loading && !visible.length" class="empty">当前条件下没有可显示的记录。</p>
    <ListScroll v-else-if="!loading && visible.length" ref="listEl" class="table-card">
      <table class="table">
        <thead>
          <tr>
            <th>名称</th>
            <th v-if="mapping">映射类型</th>
            <th v-else-if="view === 'sources'">资源类型</th>
            <th v-else>资源类型</th>
            <th v-if="mapping">数据源</th>
            <th v-else-if="view !== 'sources'">所属数据源</th>
            <th v-else>责任人</th>
            <th>业务域</th>
            <th>状态</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in paged" :key="item.id">
            <td>
              <button class="asset-name text-link" type="button" style="color: inherit" @click="open(item)">
                <span class="asset-icon"><Icon :name="mapping ? 'mapping' : 'data'" /></span>{{ item.name }}
              </button>
            </td>
            <td v-if="mapping">{{ mappingTypeLabel(item.resourceType) || item.resourceType || "—" }}</td>
            <td v-else>{{ displayResourceType(item, view) }}</td>
            <td v-if="mapping || view !== 'sources'">{{ relatedLabel(item) }}</td>
            <td v-else>{{ item.owner || "—" }}</td>
            <td>{{ item.domain }}</td>
            <td><span class="status" :class="{ pending: item.status === '待生效', inactive: item.status === '已失效' }">{{ item.status }}</span></td>
            <td>
              <div class="row-actions">
                <button type="button" @click="open(item)">查看</button>
                <button v-if="session.build" type="button" @click="open(item, true)">编辑</button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </ListScroll>
    <ListPager
      v-if="!loading && !error && !denied"
      :total="visible.length"
      :page="page"
      :page-size="pageSize"
      :can-prev="page > 1"
      :can-next="page < pageCount(visible.length, pageSize)"
      @size="pageSize = $event; page = 1"
      @prev="page -= 1"
      @next="page += 1"
      @go="page = $event"
      @top="listTop"
      @bottom="listBottom"
    />
    </template>

    <div v-if="choosing" class="overlay" @click.self="choosing = false">
      <div class="dialog" role="dialog" aria-label="新建数据映射">
        <button class="close" type="button" aria-label="关闭" @click="choosing = false">×</button>
        <h2>新建数据映射</h2>
        <p class="label">选择映射类型</p>
        <button class="choice wide" type="button" @click="openCreate('事实映射')">
          <span><strong>事实映射</strong><small>对象、唯一键、标识模板与字段</small></span>
          <span class="go">›</span>
        </button>
        <button class="choice wide" type="button" @click="openCreate('结果绑定')">
          <span><strong>结果绑定</strong><small>度量、维度、粒度、时间与贡献依据</small></span>
          <span class="go">›</span>
        </button>
        <button class="choice wide" type="button" @click="openCreate('图映射')">
          <span><strong>图映射</strong><small>端点标签、关系方向与属性</small></span>
          <span class="go">›</span>
        </button>
      </div>
    </div>
  </div>
</template>
