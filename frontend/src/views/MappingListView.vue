<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import CreateButton from "../components/CreateButton.vue";
import FilterBar from "../components/FilterBar.vue";
import Icon from "../components/Icon.vue";
import ListPager from "../components/ListPager.vue";
import ListScroll from "../components/ListScroll.vue";
import { dataError, eachLimited, granted, listSources, runtimeKey } from "../dataApi";
import { mappingKinds, releaseLabel, runtimeLabel, tone } from "../dataWorkbench";
import { pageCount, pageSlice } from "../listPage";
import { useListScroll } from "../listScroll";
import { listQuery, readListState } from "../listState";
import { allPages, call, isDenied, loadAccess, type Access } from "../workbench";
import type { Json } from "../workbenchDraft";

const route = useRoute();
const router = useRouter();
const state = ref(readListState(route.query));
const access = ref<Access | null>(null);
const items = ref<Json[]>([]);
const detail = reactive<Record<string, Json>>({});
const names = ref<Record<string, string>>({});
const loading = ref(true);
const pending = ref(0);
const error = ref("");
const denied = ref(false);
const truncated = ref(false);
const choosing = ref(false);
const { list: listEl, top, bottom } = useListScroll();
let seq = 0;

const releaseOf = (r: Json) => { const d = detail[r.mapping_id]; return !d ? "读取中" : d.error ? "不可用" : releaseLabel(d.row); };
const runOf = (r: Json) => {
  const d = detail[r.mapping_id];
  if (r.kind === "PROPERTY_GRAPH") return "不适用";
  if (!d) return "读取中";
  return d.runtimeError ? "无法读取" : runtimeLabel(d.runtime);
};
const groupOf = (r: Json) => {
  const d = detail[r.mapping_id];
  if (!d?.row) return "";
  if (runOf(r) === "运行中") return "运行中";
  return !d.row.formal ? "未发布" : d.row.formal.status === "REVOKED" ? "已撤销" : "已发布";
};
const matches = (r: Json) => !state.value.status || groupOf(r) === state.value.status || (state.value.status === "已发布" && groupOf(r) === "运行中");
const visible = computed(() => items.value.filter((r) => (!state.value.kind || r.kind === state.value.kind) && matches(r)));
const paged = computed(() => pageSlice(visible.value, state.value.page, state.value.pageSize));
const running = computed(() => items.value.filter((r) => runOf(r) === "运行中").length);
const sourceOf = (r: Json) => [...new Set<string>((detail[r.mapping_id]?.row?.candidate.resources || []).map((x: Json) => names.value[x.source_id] || x.source_id))].join("、") || "—";

async function inspect(r: Json, current: number) {
  const d: Json = {};
  try {
    d.row = await call("/mappings/read", { mapping_id: r.mapping_id });
    if (r.kind === "RELATIONAL" && granted(access.value, "c2.read")) {
      try { d.runtime = await call("/mappings/runtime", await runtimeKey(d.row)); } catch { d.runtimeError = true; }
    }
  } catch (e) {
    d.error = dataError(e, "当前账户没有查看该映射的权限。");
  }
  if (current !== seq) return;
  detail[r.mapping_id] = d;
  pending.value--;
}

async function load() {
  const current = ++seq;
  loading.value = true;
  error.value = "";
  denied.value = false;
  pending.value = 0;
  for (const k of Object.keys(detail)) delete detail[k];
  try {
    access.value = await loadAccess();
    const query = state.value.q.trim().slice(0, 160);
    const pages = await Promise.all(Object.keys(mappingKinds).map(async (kind) => {
      const p = await allPages("/mappings/catalog", { kind, query });
      return { rows: p.items.map((i): Json => ({ ...i, kind })), truncated: p.truncated };
    }));
    if (current !== seq) return;
    items.value = pages.flatMap((p) => p.rows);
    truncated.value = pages.some((p) => p.truncated);
    loading.value = false;
    if (granted(access.value, "a5.read")) {
      pending.value = items.value.length;
      // Rows on the open page first.
      const first = new Set(paged.value);
      await eachLimited([...first, ...items.value.filter((r) => !first.has(r))], 4, (r) => (current === seq ? inspect(r, current) : Promise.resolve()));
    }
  } catch (e) {
    if (current !== seq) return;
    items.value = [];
    denied.value = isDenied(e);
    error.value = dataError(e, "当前账户没有查看数据映射的权限。");
    loading.value = false;
  }
}
onMounted(() => {
  load();
  listSources().then((p) => (names.value = Object.fromEntries(p.items.map((s) => [s.source_id, s.title]))), () => undefined);
});
watch(() => listQuery(state.value), (query) => { if (route.path === "/data/mappings") router.replace({ path: route.path, query }); });
const open = (r: Json, edit = false) => router.push({ path: `/data/mappings/${encodeURIComponent(r.mapping_id)}${edit ? "/edit" : ""}`, query: { from: route.fullPath } });
const create = (kind: string) => router.push({ path: "/data/mappings/new", query: { kind, from: route.fullPath } });
</script>

<template>
  <div class="content list-page">
    <div class="page-head">
      <h1>数据映射</h1>
      <div class="wb-row">
        <span v-if="!loading && !error" class="owner-text">共 {{ items.length }} 项映射<template v-if="granted(access, 'c2.read')"> · {{ pending ? `正在读取状态（剩余 ${pending}）` : `${running} 组运行中` }}</template></span>
        <CreateButton v-if="granted(access, 'a5.create')" label="新建" aria-label="新建数据映射" @click="choosing = true" />
      </div>
    </div>
    <FilterBar v-model:query="state.q" v-model:status="state.status" v-model:kind="state.kind" domain="" :domains="[]" hide-domain show-kind :kinds="mappingKinds"
      :statuses="['未发布', '已发布', '运行中', '已撤销']" owner="" :owners="[]" simple placeholder="搜索映射名称或标识"
      @update:status="state.page = 1" @update:kind="state.page = 1" @search="state.page = 1; load()" @reset="Object.assign(state, { q: '', kind: '', status: '', page: 1 }); load()" />
    <p v-if="loading" class="notice">正在读取。</p>
    <p v-else-if="denied" class="error">{{ error }}</p>
    <p v-else-if="error" class="error">{{ error }}　<button class="text-link" type="button" @click="load">重试</button></p>
    <template v-else>
      <p v-if="truncated" class="notice">结果较多，列表未完整显示。请缩小检索条件。</p>
      <p v-if="!visible.length" class="empty">{{ pending && state.status ? "正在读取映射状态。" : "没有可显示的数据映射。" }}</p>
      <ListScroll v-else ref="listEl" class="table-card">
        <table class="table">
          <thead><tr><th>名称</th><th>映射类型</th><th>数据源</th><th>版本</th><th>发布状态</th><th>运行状态</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="r in paged" :key="r.mapping_id">
              <td><button class="asset-name text-link" type="button" style="color: inherit" @click="open(r)"><span class="asset-icon"><Icon name="mapping" /></span>{{ r.name }}</button></td>
              <td>{{ mappingKinds[r.kind] }}</td>
              <td>{{ sourceOf(r) }}</td>
              <td>v{{ r.revision }}</td>
              <td><span class="status" :class="tone(releaseOf(r))" :title="detail[r.mapping_id]?.error">{{ releaseOf(r) }}</span></td>
              <td><span v-if="r.kind === 'RELATIONAL'" class="status" :class="tone(runOf(r))">{{ runOf(r) }}</span><template v-else>不适用</template></td>
              <td><div class="row-actions"><button type="button" @click="open(r)">查看</button><button v-if="granted(access, 'a5.revise') && detail[r.mapping_id]?.row" type="button" @click="open(r, true)">编辑</button></div></td>
            </tr>
          </tbody>
        </table>
      </ListScroll>
      <ListPager :total="visible.length" :page="state.page" :page-size="state.pageSize" :can-prev="state.page > 1" :can-next="state.page < pageCount(visible.length, state.pageSize)"
        @size="state.pageSize = $event; state.page = 1" @prev="state.page--" @next="state.page++" @go="state.page = $event" @top="top" @bottom="bottom" />
    </template>
    <div v-if="choosing" class="overlay" @click.self="choosing = false">
      <div class="dialog" role="dialog" aria-label="新建数据映射">
        <button class="close" type="button" aria-label="关闭" @click="choosing = false">×</button>
        <h2>新建数据映射</h2>
        <p class="label">选择映射类型</p>
        <button class="choice wide" type="button" @click="create('RELATIONAL')"><span><strong>关系映射</strong><small>把数据表的对象、标识列、属性和关系对应到本体模型</small></span><span class="go">›</span></button>
        <button class="choice wide" type="button" @click="create('PROPERTY_GRAPH')"><span><strong>图映射</strong><small>把图中的一条关系及其两端节点对应到本体模型</small></span><span class="go">›</span></button>
      </div>
    </div>
  </div>
</template>
