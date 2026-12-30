<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import CreateButton from "../components/CreateButton.vue";
import FilterBar from "../components/FilterBar.vue";
import Icon from "../components/Icon.vue";
import ListPager from "../components/ListPager.vue";
import ListScroll from "../components/ListScroll.vue";
import { dataError, granted, listResources, listSources } from "../dataApi";
import { dataKinds, dataTabs, tone } from "../dataWorkbench";
import { pageCount, pageSlice } from "../listPage";
import { useListScroll } from "../listScroll";
import { listQuery, readListState } from "../listState";
import { call, isDenied, loadAccess, type Access } from "../workbench";
import type { Json } from "../workbenchDraft";

const route = useRoute();
const router = useRouter();
const state = ref(readListState(route.query));
const tab = computed(() => (dataTabs[state.value.view] ? state.value.view : "sources"));
const isSources = computed(() => tab.value === "sources");
const access = ref<Access | null>(null);
const sources = ref<Json[]>([]);
const items = ref<Json[]>([]);
const totals = ref<Record<string, number>>({});
const loading = ref(true);
const error = ref("");
const denied = ref(false);
const truncated = ref(false);
const { list: listEl, top, bottom } = useListScroll();
let seq = 0;

const byId = computed(() => new Map(sources.value.map((s) => [s.source_id, s])));
const owners = computed(() => sources.value.filter((s) => s.kind === dataTabs[tab.value].source));
const ownerNames = computed(() => owners.value.map((s) => label(s)));
const label = (s: Json) => (sources.value.filter((o) => o.title === s.title).length > 1 ? `${s.title}（${s.source_id}）` : s.title);
const ownerName = computed(() => { const s = byId.value.get(state.value.domain); return s ? label(s) : ""; });
const statusOf = (row: Json) => ((isSources.value ? row : byId.value.get(row.source_id))?.enabled === false ? "已停用" : "已启用");
const visible = computed(() => items.value.filter((r) => !state.value.status || statusOf(r) === state.value.status));
const paged = computed(() => pageSlice(visible.value, state.value.page, state.value.pageSize));
const total = computed(() => Object.values(totals.value).reduce((a, b) => a + b, 0));
const canCreate = computed(() => granted(access.value, isSources.value ? "c1.configure" : "c1.bind"));
const createLabel = computed(() => ({ sources: "新建数据源", tables: "登记表或视图", graphs: "登记图数据", docs: "登记文档" })[tab.value]!);

async function count() {
  await Promise.allSettled(Object.entries(dataTabs).filter(([, t]) => t.kind).map(async ([id, t]) => {
    totals.value[id] = (await call("/resources/catalog", { section: "resources", kind: t.kind, limit: 1 })).total;
  }));
}
async function load() {
  const current = ++seq;
  loading.value = true;
  error.value = "";
  denied.value = false;
  try {
    access.value = await loadAccess();
    const query = state.value.q.trim().slice(0, 160);
    const all = await listSources();
    const page = isSources.value ? (query ? await call("/resources/catalog", { section: "sources", query, limit: 100 }) : all)
      : await listResources({ kind: dataTabs[tab.value].kind, source_id: state.value.domain, query });
    if (current !== seq) return;
    sources.value = all.items;
    items.value = page.items;
    truncated.value = Boolean((page as Json).truncated) || page.items.length < ((page as Json).total ?? 0);
    if (state.value.page > pageCount(visible.value.length, state.value.pageSize)) state.value.page = 1;
  } catch (e) {
    if (current !== seq) return;
    items.value = [];
    denied.value = isDenied(e);
    error.value = dataError(e, "当前账户没有查看该数据目录的权限。");
  } finally {
    if (current === seq) loading.value = false;
  }
}
onMounted(() => { load(); count(); });
watch(() => listQuery(state.value), (query) => { if (route.path === "/data/sources") router.replace({ path: route.path, query }); });

function reload(next: Json = {}) { Object.assign(state.value, next, { page: 1 }); load(); }
const pathOf = (row: Json) => (isSources.value ? `/data/sources/${row.source_id}` : `/data/sources/items/${row.resource_id}`);
const open = (row: Json, edit = false) => router.push({ path: pathOf(row) + (edit ? "/edit" : ""), query: { from: route.fullPath, ...(isSources.value ? {} : { source: row.source_id }) } });
const canEdit = (row: Json) => canCreate.value && (isSources.value || byId.value.get(row.source_id)?.enabled !== false);
</script>

<template>
  <div class="content list-page">
    <div class="page-head">
      <h1>数据管理</h1>
      <div class="wb-row">
        <span v-if="Object.keys(totals).length === 3" class="owner-text">共 {{ sources.length }} 个数据源、{{ total }} 项数据资源</span>
        <CreateButton v-if="canCreate" :label="createLabel" @click="router.push({ path: '/data/sources/new', query: { view: tab, from: route.fullPath, ...(state.domain ? { source: state.domain } : {}) } })" />
      </div>
    </div>
    <div class="tabs">
      <button v-for="(t, id) in dataTabs" :key="id" type="button" :class="{ active: tab === id }" @click="reload({ view: id, q: '', domain: '', status: '' })">
        {{ t.label }}<small v-if="id === 'sources' ? !error && !loading : totals[id] !== undefined">{{ id === "sources" ? sources.length : totals[id] }}</small>
      </button>
    </div>
    <FilterBar v-model:query="state.q" v-model:status="state.status" :domain="ownerName" :domains="ownerNames" domain-label="数据源" :hide-domain="isSources"
      :statuses="['已启用', '已停用']" owner="" :owners="[]" simple placeholder="搜索名称或标识" @update:status="state.page = 1"
      @update:domain="(v) => reload({ domain: owners.find((s) => label(s) === v)?.source_id || '' })" @search="reload()" @reset="reload({ q: '', domain: '', status: '' })" />
    <p v-if="loading" class="notice">正在读取。</p>
    <p v-else-if="denied" class="error">{{ error }}</p>
    <p v-else-if="error" class="error">{{ error }}　<button class="text-link" type="button" @click="load">重试</button></p>
    <template v-else>
      <p v-if="truncated" class="notice">结果较多，列表未完整显示。请缩小检索条件。</p>
      <p v-if="!visible.length" class="empty">没有可显示的{{ dataTabs[tab].label }}。</p>
      <ListScroll v-else ref="listEl" class="table-card">
        <table class="table">
          <thead><tr><th>名称</th><th>标识</th><th>{{ isSources ? "类型" : "所属数据源" }}</th><th>版本</th><th>{{ isSources ? "状态" : "数据源状态" }}</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="row in paged" :key="row.resource_id || row.source_id">
              <td><button class="asset-name text-link" type="button" style="color: inherit" @click="open(row)"><span class="asset-icon"><Icon name="data" /></span>{{ row.title }}</button></td>
              <td>{{ row.resource_id || row.source_id }}</td>
              <td>{{ isSources ? dataKinds[row.kind] || row.kind : byId.get(row.source_id)?.title || row.source_id }}</td>
              <td>r{{ row.resource_revision || row.source_revision }}</td>
              <td><span class="status" :class="tone(statusOf(row))">{{ statusOf(row) }}</span></td>
              <td><div class="row-actions"><button type="button" @click="open(row)">查看</button><button v-if="canEdit(row)" type="button" @click="open(row, true)">编辑</button></div></td>
            </tr>
          </tbody>
        </table>
      </ListScroll>
      <ListPager :total="visible.length" :page="state.page" :page-size="state.pageSize" :can-prev="state.page > 1" :can-next="state.page < pageCount(visible.length, state.pageSize)"
        @size="state.pageSize = $event; state.page = 1" @prev="state.page--" @next="state.page++" @go="state.page = $event" @top="top" @bottom="bottom" />
    </template>
  </div>
</template>
