<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { accessNotice } from "../api";
import CreateButton from "../components/CreateButton.vue";
import FilterBar from "../components/FilterBar.vue";
import Icon from "../components/Icon.vue";
import ListPager from "../components/ListPager.vue";
import ListScroll from "../components/ListScroll.vue";
import { kindIcon } from "../forms";
import { pageCount, pageSlice } from "../listPage";
import { useListScroll } from "../listScroll";
import { listPath, listQuery, readListState } from "../listState";
import { kindLabels, lifecycleLabel } from "../nav";
import { allPages, domainsFor, holds, isDenied, loadAccess } from "../workbench";
import { baseQuery, can, queryBody, specs, type Json } from "../workbenchDraft";

const route = useRoute();
const router = useRouter();
const kind = String(route.params.kind);
const spec = specs[kind];
const title = kindLabels[kind];
const state = ref(readListState(route.query));
const domains = ref<string[]>([]);
const items = ref<Json[]>([]);
const canCreate = ref(false);
const loading = ref(true);
const error = ref("");
const denied = ref(false);
const notice = ref("");
const { list: listEl, top, bottom } = useListScroll();
let seq = 0;

const visible = computed(() => items.value.filter((i) => !state.value.status || lifecycleLabel(i.display_status) === state.value.status));
const paged = computed(() => pageSlice(visible.value, state.value.page, state.value.pageSize));
const here = () => listPath("/assets/" + kind, state.value);

async function load() {
  const current = ++seq;
  loading.value = true;
  error.value = notice.value = "";
  denied.value = false;
  try {
    const access = await loadAccess();
    if (!domains.value.length) domains.value = await domainsFor();
    const scope = state.value.domain ? [state.value.domain] : domains.value;
    const formal = holds(access, spec, "draft.formal.read");
    const notes = new Set<string>();
    const results = await Promise.all(scope.map(async (domain) => {
      const body = queryBody(spec, domain, state.value.q);
      const [drafts, live] = await Promise.all([
        allPages(`/${spec.group}/drafts`, body),
        formal ? allPages(`/${spec.group}/search`, body).catch((e) => {
          notes.add("已生效资产暂时无法读取：" + accessNotice(e, "当前账户没有查看权限。"));
          return { items: [] as Json[], truncated: false };
        }) : { items: [] as Json[], truncated: false },
      ]);
      if (drafts.truncated || live.truncated) notes.add("结果较多，列表未完整显示。请缩小检索条件。");
      return { create: (drafts as Json).can_create === true, rows: [...drafts.items, ...live.items].map((r): Json => ({ ...r, domain: r.domain || domain })) };
    }));
    if (current !== seq) return;
    items.value = results.flatMap((r) => r.rows);
    canCreate.value = results.some((r) => r.create);
    notice.value = [...notes].join(" ");
    if (state.value.page > pageCount(visible.value.length, state.value.pageSize)) state.value.page = 1;
  } catch (e) {
    if (current !== seq) return;
    items.value = [];
    canCreate.value = false;
    denied.value = isDenied(e);
    error.value = accessNotice(e, "当前账户没有查看该资产列表的权限。");
  } finally {
    if (current === seq) loading.value = false;
  }
}
onMounted(load);
watch(() => state.value.domain, () => { state.value.page = 1; load(); });
watch(() => state.value.status, () => (state.value.page = 1));
watch(() => listQuery(state.value), (query) => {
  if (route.path === "/assets/" + kind) router.replace({ path: route.path, query });
});

const idOf = (row: Json) => row.draft_id || row.base.asset_id;
function open(row: Json, edit = false) {
  const from = here();
  if (row.draft_id) router.push({ path: `/assets/${kind}/drafts/${row.draft_id}`, query: { from } });
  else router.push({ path: `/assets/${kind}/${row.base.asset_id}${edit ? "/edit" : ""}`, query: { ...baseQuery(row.base), from } });
}
function reset() {
  const reload = !state.value.domain;
  Object.assign(state.value, { q: "", domain: "", status: "", page: 1 });
  if (reload) load();
}
</script>

<template>
  <div class="content list-page">
    <div class="page-head">
      <h1>{{ title }}</h1>
      <CreateButton v-if="canCreate" label="新建" :aria-label="'新建' + title" @click="router.push({ path: `/assets/${kind}/new`, query: { from: here(), ...(state.domain ? { domain: state.domain } : {}) } })" />
    </div>
    <FilterBar v-model:query="state.q" v-model:domain="state.domain" v-model:status="state.status" owner="" :owners="[]" :domains="domains"
      :statuses="['已生效', '待生效']" simple :placeholder="kind === 'terms' ? '搜索术语名称、别名或定义' : '搜索资产名称'" @search="state.page = 1; load()" @reset="reset" />
    <p v-if="loading" class="notice">正在读取。</p>
    <p v-else-if="denied" class="error">{{ error }}</p>
    <p v-else-if="error" class="error">{{ error }}　<button class="text-link" type="button" @click="load">重试</button></p>
    <template v-else>
      <p v-if="notice" class="notice">{{ notice }}</p>
      <p v-if="!domains.length" class="empty">没有可访问的业务域。请先发布本体模型。</p>
      <p v-else-if="!visible.length" class="empty">没有可显示的{{ title }}。</p>
      <ListScroll v-else ref="listEl" class="table-card">
        <table class="table">
          <thead><tr><th>资产名称</th><th v-if="kind === 'terms'">定义</th><th v-if="kind === 'metrics'">单位</th><th>业务域</th><th>版本</th><th>状态</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="row in paged" :key="idOf(row)">
              <td>
                <button class="asset-name text-link" type="button" style="color: inherit" @click="open(row)">
                  <span class="asset-icon term"><Icon :name="kindIcon(kind)" /></span><span>{{ row.name || "名称不可见" }}</span>
                </button>
              </td>
              <td v-if="kind === 'terms'">{{ row.definition_excerpt || "—" }}</td>
              <td v-if="kind === 'metrics'">{{ row.unit || "—" }}</td>
              <td>{{ row.domain }}</td>
              <td>{{ row.draft_id ? `工作稿 r${row.draft_revision}` : `v${row.base.revision}` }}</td>
              <td><span class="status" :class="{ pending: row.display_status === 'PENDING' }">{{ lifecycleLabel(row.display_status) }}</span></td>
              <td>
                <div class="row-actions">
                  <button v-if="row.draft_id" type="button" @click="open(row)">{{ can(row.allowed_actions, "save") ? "继续编辑" : "查看" }}</button>
                  <template v-else>
                    <button type="button" @click="open(row)">查看</button>
                    <button v-if="can(row.allowed_actions, 'revise')" type="button" @click="open(row, true)">编辑</button>
                  </template>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </ListScroll>
      <ListPager :total="visible.length" :page="state.page" :page-size="state.pageSize" :can-prev="state.page > 1" :can-next="state.page < pageCount(visible.length, state.pageSize)"
        @size="state.pageSize = $event; state.page = 1" @prev="state.page--" @next="state.page++" @go="state.page = $event" @top="top" @bottom="bottom" />
    </template>
  </div>
</template>
