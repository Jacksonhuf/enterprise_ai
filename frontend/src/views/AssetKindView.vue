<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { APIError, searchNotice } from "../api";
import CreateButton from "../components/CreateButton.vue";
import FilterBar from "../components/FilterBar.vue";
import Icon from "../components/Icon.vue";
import ListPager from "../components/ListPager.vue";
import ListScroll from "../components/ListScroll.vue";
import { useListScroll } from "../listScroll";
import { catalogTruncatedNotice, loadAllCatalog, type CatalogItem } from "../catalog";
import { domainChoices, isReviewKind, kindIcon, kindListSpec } from "../forms";
import { pageCount, pageSlice, updatedWithin } from "../listPage";
import { assetSearchHit } from "../search";
import { listPath, listQuery, readListState } from "../listState";
import { readListMemory, rememberList } from "../listMemory";
import { kindLabels } from "../nav";
import { useSession } from "../stores/session";

const route = useRoute();
const router = useRouter();
const session = useSession();
const kind = computed(() => String(route.params.kind || ""));
const title = computed(() => kindLabels[kind.value] || "资产");
const items = ref<CatalogItem[]>([]);
const truncated = ref(false);
const error = ref("");
const denied = ref(false);
const loading = ref(true);
const showLoading = ref(false);
const state = ref(readListState(route.query));
const owner = ref(state.value.owner);
const period = ref(state.value.period);
const page = ref(state.value.page);
const { list: listEl, node: listNode, top: listTop, bottom: listBottom } = useListScroll();
const requestId = ref(0);
let loadingTimer = 0;
const visible = computed(() =>
  items.value
    .filter((item) => item.kind === kind.value)
    .filter((item) => !state.value.q || Boolean(assetSearchHit(item, state.value.q)))
    .filter((item) => !state.value.domain || item.domain === state.value.domain)
    .filter((item) => !state.value.status || item.status === state.value.status)
    .filter((item) => !owner.value || item.owner === owner.value)
    .filter((item) => updatedWithin(item.updated, period.value)),
);
function previewCount(nextOwner: string, nextPeriod: string) {
  return items.value
    .filter((item) => item.kind === kind.value)
    .filter((item) => !state.value.q || Boolean(assetSearchHit(item, state.value.q)))
    .filter((item) => !state.value.domain || item.domain === state.value.domain)
    .filter((item) => !state.value.status || item.status === state.value.status)
    .filter((item) => !nextOwner || item.owner === nextOwner)
    .filter((item) => updatedWithin(item.updated, nextPeriod)).length;
}
function hitOf(item: CatalogItem) {
  return assetSearchHit(item, state.value.q);
}
const paged = computed(() => pageSlice(visible.value, page.value, state.value.pageSize));
const domains = computed(() => domainChoices(items.value));
const owners = computed(() => [...new Set(items.value.map((item) => item.owner).filter(Boolean))]);
const columns = computed(() => kindListSpec(kind.value));
function cell(item: CatalogItem, key: string) {
  const value = item[key as keyof CatalogItem];
  return typeof value === "string" && value ? value : "—";
}

function syncRoute() {
  state.value.owner = owner.value;
  state.value.period = period.value;
  state.value.page = page.value;
  router.replace({ path: "/assets/" + kind.value, query: listQuery(state.value) });
}

onMounted(load);
watch(kind, () => {
  const next = readListState(route.query);
  state.value = next;
  owner.value = next.owner;
  period.value = next.period;
  page.value = next.page;
  load();
});
watch(() => [state.value.q, state.value.domain, state.value.status, owner.value, period.value], () => {
  page.value = 1;
  syncRoute();
});
watch(() => [page.value, state.value.pageSize], () => syncRoute());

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
    const page = await loadAllCatalog(state.value.q.trim(), 20, 40, { domain: state.value.domainRef, tag: state.value.tag, view: state.value.view });
    if (current !== requestId.value) return;
    truncated.value = page.truncated;
    items.value = page.items;
    await nextTick();
    const memory = readListMemory(listPath("/assets/" + kind.value, state.value));
    if (memory && listNode()) listNode()!.scrollTop = memory.scroll;
  } catch (e) {
    if (current !== requestId.value) return;
    items.value = [];
    truncated.value = false;
    denied.value = e instanceof APIError && (e.status === 401 || e.status === 403);
    error.value = searchNotice(e, "当前账户没有查看该资产列表的权限。", state.value.q);
  } finally {
    if (current === requestId.value) {
      loading.value = false;
      showLoading.value = false;
    }
  }
}

function open(path: string, id: string) {
  rememberList(listPath("/assets/" + kind.value, state.value), listNode()?.scrollTop || 0, id);
  router.push({ path, query: { from: listPath("/assets/" + kind.value, state.value) } });
}
</script>

<template>
  <div class="content list-page">
    <div class="page-head">
      <h1>{{ title }}</h1>
      <CreateButton v-if="session.build" label="新建" :aria-label="'新建' + title" @click="router.push({ path: '/assets/' + kind + '/new', query: { from: listPath('/assets/' + kind, state) } })" />
    </div>
    <p v-if="isReviewKind(kind)" class="notice">该类型的专业字段仍在 #476 评审中。当前只提供已确认的列表入口，以及服务端已经返回的记录。</p>
    <p v-if="kind === 'processes' || kind === 'policies'" class="notice">可保存为待生效并继续编辑。本版本暂不开放发布。</p>
    <FilterBar
      v-model:query="state.q"
      v-model:domain="state.domain"
      v-model:status="state.status"
      v-model:owner="owner"
      v-model:period="period"
      placeholder="搜索资产名称、别名、标识或描述"
      :domains="domains"
      :owners="owners"
      :preview-count="previewCount"
      @search="page = 1; load()"
      @reset="state.q = ''; state.domain = ''; state.status = ''; owner = ''; period = ''; page = 1; load()"
    />
    <p v-if="showLoading" class="notice">正在读取。</p>
    <p v-else-if="denied" class="error">{{ error }}</p>
    <p v-else-if="error" class="error">{{ error }}　<button class="text-link" type="button" @click="load">重试</button></p>
    <template v-else>
    <p v-if="truncated" class="notice">{{ catalogTruncatedNotice }}</p>
    <p v-if="!loading && !visible.length" class="empty">没有可显示的{{ title }}。</p>
    <ListScroll v-else-if="!loading && visible.length" ref="listEl" class="table-card">
      <table class="table">
        <thead>
          <tr>
            <th>资产名称</th>
            <th>{{ columns.mid }}</th>
            <th>{{ columns.extra }}</th>
            <th>业务域</th>
            <th>状态</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in paged" :key="item.id">
            <td>
              <button class="asset-name text-link" type="button" style="color: inherit" @click="open('/assets/' + kind + '/' + item.id, item.id)">
                <span class="asset-icon term"><Icon :name="kindIcon(kind)" /></span>
                <span>
                  <mark v-if="hitOf(item)?.nameHit">{{ item.name }}</mark>
                  <template v-else>{{ item.name }}</template>
                  <small v-if="hitOf(item) && !hitOf(item)?.nameHit" class="hit-line">{{ hitOf(item)?.field }}　{{ hitOf(item)?.snippet }}</small>
                </span>
              </button>
            </td>
            <td>{{ cell(item, columns.midKey) }}</td>
            <td>{{ cell(item, columns.extraKey) }}</td>
            <td>{{ item.domain }}</td>
            <td><span class="status" :class="{ pending: item.status === '待生效', inactive: item.status === '已失效' }">{{ item.status }}</span></td>
            <td>
              <div class="row-actions">
                <button type="button" @click="open('/assets/' + kind + '/' + item.id, item.id)">查看</button>
                <button v-if="session.user" type="button" @click="open('/assets/' + kind + '/' + item.id + '/edit', item.id)">编辑</button>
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
      :page-size="state.pageSize"
      :can-prev="page > 1"
      :can-next="page < pageCount(visible.length, state.pageSize)"
      @size="state.pageSize = $event; page = 1"
      @prev="page -= 1"
      @next="page += 1"
      @go="page = $event"
      @top="listTop"
      @bottom="listBottom"
    />
    </template>
  </div>
</template>
