<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, APIError, searchNotice } from "../api";
import BackLink from "../components/BackLink.vue";
import CreateButton from "../components/CreateButton.vue";
import FilterBar from "../components/FilterBar.vue";
import Icon from "../components/Icon.vue";
import ListPager from "../components/ListPager.vue";
import ListScroll from "../components/ListScroll.vue";
import { useListScroll } from "../listScroll";
import { domainChoices } from "../forms";
import { pageCount, pageSlice, updatedWithin } from "../listPage";
import { assetSearchHit } from "../search";
import { returnTarget } from "../listState";
import { useSession } from "../stores/session";

interface DocItem {
  id: string;
  name: string;
  resourceType: string;
  library: string;
  domain: string;
  status: string;
  updated: string;
}

const route = useRoute();
const router = useRouter();
const session = useSession();
const id = computed(() => String(route.params.id || ""));
const libraryName = ref("文档库");
const items = ref<DocItem[]>([]);
const error = ref("");
const denied = ref(false);
const loading = ref(true);
const showLoading = ref(false);
let loadingTimer = 0;
const query = ref("");
const domain = ref("");
const status = ref("");
const owner = ref("");
const period = ref("");
const page = ref(1);
const pageSize = ref(20);
const { list: listEl, top: listTop, bottom: listBottom } = useListScroll();
const visible = computed(() =>
  items.value
    .filter((item) => !query.value || Boolean(assetSearchHit(item, query.value)))
    .filter((item) => !domain.value || item.domain === domain.value)
    .filter((item) => !status.value || item.status === status.value)
    .filter((item) => updatedWithin(item.updated, period.value)),
);
function previewCount(nextOwner: string, nextPeriod: string) {
  return items.value
    .filter((item) => !query.value || Boolean(assetSearchHit(item, query.value)))
    .filter((item) => !domain.value || item.domain === domain.value)
    .filter((item) => !status.value || item.status === status.value)
    .filter((item) => updatedWithin(item.updated, nextPeriod)).length;
}
const paged = computed(() => pageSlice(visible.value, page.value, pageSize.value));
const domains = computed(() => domainChoices(items.value));

async function load() {
  loading.value = true;
  showLoading.value = false;
  error.value = "";
  denied.value = false;
  window.clearTimeout(loadingTimer);
  loadingTimer = window.setTimeout(() => {
    if (loading.value) showLoading.value = true;
  }, 300);
  try {
    const detail = await api<Record<string, unknown>>("/api/v1/cognitive/selectors/assets/" + encodeURIComponent(id.value) + "/context?level=STANDARD");
    libraryName.value = String(detail.name || "文档库");
    const raw = detail.documents || detail.items;
    items.value = Array.isArray(raw)
      ? (raw as Record<string, unknown>[]).map((item) => ({
          id: String(item.id || item.document_id || ""),
          name: String(item.name || "未命名文档"),
          resourceType: String(item.resource_type || item.type || "—"),
          library: libraryName.value,
          domain: String(item.domain || detail.domain || "—"),
          status: String(item.status || "—"),
          updated: String(item.updated_at || item.updated || ""),
        })).filter((item) => item.id)
      : [];
  } catch (cause) {
    items.value = [];
    denied.value = cause instanceof APIError && (cause.status === 401 || cause.status === 403);
    error.value = searchNotice(cause, "当前账户没有查看该文档库的权限。", query.value);
  } finally {
    loading.value = false;
    showLoading.value = false;
  }
}

onMounted(load);

function back() {
  router.push(returnTarget(route.query.from, "/data/sources/" + id.value));
}
</script>

<template>
  <div class="content list-page">
    <div class="page-head">
      <h1>文档登记</h1>
      <CreateButton v-if="session.build" label="登记文档" aria-label="登记文档" @click="router.push({ path: '/data/sources/' + id + '/docs/new', query: { from: route.fullPath } })" />
    </div>
    <p class="crumb-line">
      <BackLink label="返回详情" @go="back" />
      　{{ libraryName }}
    </p>
    <FilterBar
      v-model:query="query"
      v-model:domain="domain"
      v-model:status="status"
      v-model:owner="owner"
      v-model:period="period"
      placeholder="搜索名称、标识或描述"
      :domains="domains"
      :owners="[]"
      :preview-count="previewCount"
      @search="page = 1"
      @reset="query = ''; domain = ''; status = ''; owner = ''; period = ''; page = 1"
    />
    <p v-if="showLoading" class="notice">正在读取库内文档。</p>
    <p v-else-if="denied" class="error">{{ error }}</p>
    <p v-else-if="error" class="error">{{ error }}　<button class="text-link" type="button" @click="load">重试</button></p>
    <p v-else-if="!loading && !visible.length" class="empty">当前文档库没有可显示的登记记录。</p>
    <ListScroll v-else-if="!loading && visible.length" ref="listEl" class="table-card">
      <table class="table">
        <thead><tr><th>名称</th><th>资源类型</th><th>所属文档库</th><th>业务域</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="item in paged" :key="item.id">
            <td><span class="asset-name"><span class="asset-icon"><Icon name="data" /></span>{{ item.name }}</span></td>
            <td>{{ item.resourceType }}</td>
            <td>{{ item.library }}</td>
            <td>{{ item.domain }}</td>
            <td><span class="status">{{ item.status }}</span></td>
            <td>
              <div class="row-actions">
                <button type="button" @click="router.push({ path: '/data/sources/' + id + '/docs/' + item.id, query: { from: route.fullPath } })">查看</button>
                <button v-if="session.build" type="button" @click="router.push({ path: '/data/sources/' + id + '/docs/' + item.id, query: { edit: '1', from: route.fullPath } })">编辑</button>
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
  </div>
</template>
