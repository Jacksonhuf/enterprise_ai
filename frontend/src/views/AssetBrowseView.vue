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
import { catalogTruncatedNotice, facetChoices, filterCatalog, loadAllCatalog, type CatalogItem } from "../catalog";
import { kindIcon } from "../forms";
import { pageCount, pageSlice, updatedWithin } from "../listPage";
import { assetSearchHit } from "../search";
import { listPath, listQuery, readListState } from "../listState";
import { readListMemory, rememberList } from "../listMemory";
import { kindFitsGroup, kindLabels } from "../nav";
import { useSession } from "../stores/session";
import ontologyIcon from "../assets/icon-create-ontology.svg";
import termIcon from "../assets/icon-create-term.svg";
import metricIcon from "../assets/icon-create-metric.svg";
import ruleIcon from "../assets/icon-create-rule.svg";
import processIcon from "../assets/icon-create-process.svg";
import policyIcon from "../assets/icon-create-policy.svg";
import experienceIcon from "../assets/icon-create-experience.svg";
import analysisIcon from "../assets/icon-create-analysis.svg";
import reasoningIcon from "../assets/icon-create-reasoning.svg";
import decisionIcon from "../assets/icon-create-decision.svg";
import actionIcon from "../assets/icon-create-action.svg";

const route = useRoute();
const router = useRouter();
const session = useSession();
const items = ref<CatalogItem[]>([]);
const truncated = ref(false);
const searched = ref("");
const local = ref(false);
const knownDomains = ref<string[]>([]);
const knownTags = ref<string[]>([]);
const error = ref("");
const denied = ref(false);
const loading = ref(false);
const showLoading = ref(false);
const state = ref(readListState(route.query));
const choosing = ref(false);
const { list: listEl, node: listNode, top: listTop, bottom: listBottom } = useListScroll();
const requestId = ref(0);
let loadingTimer = 0;

const choices = [
  { id: "ontology", label: "本体模型", hint: "导入 TTL 文件，定义业务对象、属性与关系", color: "#315ef5", icon: ontologyIcon, wide: true, group: "业务语义" },
  { id: "terms", label: "业务术语", hint: "解释业务含义，维护同义词和别名", color: "#3664db", icon: termIcon, group: "业务运营" },
  { id: "metrics", label: "业务指标", hint: "定义统计口径、计算方法和数据来源", color: "#247cc9", icon: metricIcon, group: "业务运营" },
  { id: "rules", label: "业务规则", hint: "规定适用条件与必须满足的要求", color: "#ce732c", icon: ruleIcon, group: "业务运营" },
  { id: "processes", label: "流程与操作规范", hint: "明确办理步骤、责任角色和控制点", color: "#516bd4", icon: processIcon, group: "业务运营" },
  { id: "policies", label: "制度与业务知识", hint: "记录制度条款并关联原始文档", color: "#7661ce", icon: policyIcon, group: "业务运营" },
  { id: "experiences", label: "业务经验", hint: "记录实践发现和适用条件", color: "#c27527", icon: experienceIcon, group: "推理与行动" },
  { id: "analysis", label: "分析方法与路径", hint: "组织分析视角、步骤和前后依赖", color: "#3c70e7", icon: analysisIcon, group: "推理与行动" },
  { id: "reasoning", label: "业务推理判断", hint: "根据证据推断问题原因与结论", color: "#7d55ca", icon: reasoningIcon, group: "推理与行动" },
  { id: "decisions", label: "决策逻辑与方法", hint: "比较候选方案，明确如何取舍", color: "#4167bd", icon: decisionIcon, group: "推理与行动" },
  { id: "actions", label: "业务行动知识", hint: "说明何时行动、由谁执行及注意事项", color: "#a2529f", icon: actionIcon, group: "推理与行动" },
];

const counted = computed(() =>
  items.value
    .filter((item) => !state.value.status || item.status === state.value.status)
    .filter((item) => !state.value.owner || item.owner === state.value.owner)
    .filter((item) => updatedWithin(item.updated, state.value.period)),
);
const visible = computed(() =>
  filterCatalog(counted.value, state.value.group, state.value.kind, "")
);
function previewCount(nextOwner: string, nextPeriod: string) {
  return items.value
    .filter((item) => !state.value.status || item.status === state.value.status)
    .filter((item) => !nextOwner || item.owner === nextOwner)
    .filter((item) => updatedWithin(item.updated, nextPeriod))
    .filter((item) => state.value.group === "all" || filterCatalog([item], state.value.group, "", "").length)
    .filter((item) => !state.value.kind || item.kind === state.value.kind).length;
}
// A4 also matches aliases, tags, content and relations, so its hits are kept as returned.
function hitOf(item: CatalogItem) {
  if (!searched.value) return null;
  const hit = assetSearchHit({ ...item, summary: "" }, searched.value);
  if (hit) return hit;
  const needle = searched.value.toLowerCase();
  const tag = item.tags.find((t) => t.toLowerCase().includes(needle));
  if (tag) return { nameHit: false, field: "标签", snippet: tag };
  return { nameHit: false, field: "命中", snippet: item.match || (local.value ? "业务域" : "资产内容") };
}
function toggleGroup(group: string) {
  state.value.group = state.value.group === group && group !== "all" ? "all" : group;
  if (!kindFitsGroup(state.value.kind, state.value.group)) state.value.kind = "";
  state.value.page = 1;
}
const governance = computed(() => state.value.view === "GOVERNANCE");
const canGovern = computed(() => session.user?.role === "admin");
const owners = computed(() => [...new Set(items.value.map((item) => item.owner).filter(Boolean))]);
const counts = computed(() => ({
  all: counted.value.length,
  semantic: counted.value.filter((item) => item.kind === "ontology").length,
  operations: counted.value.filter((item) => ["terms", "metrics", "rules", "processes", "policies"].includes(item.kind)).length,
  reasoning: counted.value.filter((item) => ["experiences", "analysis", "reasoning", "decisions", "actions"].includes(item.kind)).length,
}));
const paged = computed(() => pageSlice(visible.value, state.value.page, state.value.pageSize));
const kindChoices = computed(() => {
  const entries = Object.entries(kindLabels).filter(([id]) => kindFitsGroup(id, state.value.group));
  return Object.fromEntries(entries);
});

function syncRoute() {
  router.replace({ path: "/assets", query: listQuery(state.value) });
}

async function collectCatalog(query: string) {
  return loadAllCatalog(query, 20, 40, { domain: state.value.domainRef, tag: state.value.tag, view: state.value.view });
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
    const query = state.value.q.trim();
    const collected = await collectCatalog(query);
    if (current !== requestId.value) return;
    truncated.value = collected.truncated;
    searched.value = query;
    local.value = collected.local;
    items.value = collected.items.filter((item) => Boolean(kindLabels[item.kind]));
    knownDomains.value = facetChoices(knownDomains.value, items.value.map((i) => i.domains), state.value.domainRef);
    knownTags.value = facetChoices(knownTags.value, items.value.map((i) => i.tags), state.value.tag);
    syncRoute();
    await nextTick();
    const memory = readListMemory(listPath("/assets", state.value));
    if (memory && listNode()) listNode()!.scrollTop = memory.scroll;
  } catch (e) {
    if (current !== requestId.value) return;
    items.value = [];
    truncated.value = false;
    denied.value = e instanceof APIError && (e.status === 401 || e.status === 403);
    error.value = searchNotice(e, governance.value ? "当前账户没有查看治理目录的权限。" : "当前账户没有查看该资产目录的权限。", state.value.q);
    knownDomains.value = facetChoices(knownDomains.value, [], state.value.domainRef);
    knownTags.value = facetChoices(knownTags.value, [], state.value.tag);
  } finally {
    if (current === requestId.value) {
      loading.value = false;
      showLoading.value = false;
    }
  }
}

onMounted(() => {
  // Older links carry the domain as a client-side filter.
  if (state.value.domain && !state.value.domainRef) Object.assign(state.value, { domainRef: state.value.domain, domain: "" });
  load();
});
function refilter(next: Partial<typeof state.value>) {
  Object.assign(state.value, next, { page: 1 });
  syncRoute();
  load();
}
function switchView(view: string) {
  knownDomains.value = [];
  knownTags.value = [];
  refilter({ view, domainRef: "", tag: "", status: "" });
}
watch(() => [state.value.domain, state.value.kind, state.value.status, state.value.group, state.value.owner, state.value.period, state.value.page, state.value.pageSize], () => {
  if (!kindFitsGroup(state.value.kind, state.value.group)) state.value.kind = "";
  syncRoute();
});
watch(() => state.value.pageSize, () => {
  state.value.page = 1;
});

function resetFilters() {
  state.value = { ...state.value, q: "", group: "all", kind: "", status: "", domain: "", owner: "", period: "", page: 1, cursor: "", domainRef: "", tag: "" };
  load();
}

function open(path: string, id: string) {
  rememberList(listPath("/assets", state.value), listNode()?.scrollTop || 0, id);
  router.push({ path, query: { from: listPath("/assets", state.value) } });
}

function startCreate(id: string) {
  choosing.value = false;
  const from = listPath("/assets", state.value);
  rememberList(from, listNode()?.scrollTop || 0);
  router.push({ path: id === "ontology" ? "/assets/ontology/import" : "/assets/" + id + "/new", query: { from } });
}

function statusClass(status: string) {
  if (status === "待生效" || status === "已登记") return "pending";
  if (status === "已失效") return "inactive";
  return "";
}
</script>

<template>
  <div class="content list-page">
    <div class="page-head">
      <h1>资产浏览</h1>
      <div class="wb-row">
        <select v-if="canGovern || governance" class="wb-input" aria-label="目录视图" :value="governance ? 'GOVERNANCE' : ''" @change="switchView(($event.target as HTMLSelectElement).value)">
          <option value="">消费视图</option>
          <option value="GOVERNANCE">治理视图</option>
        </select>
        <CreateButton v-if="session.build" label="新建资产" @click="choosing = true" />
      </div>
    </div>
    <div class="tabs">
      <button type="button" :class="{ active: state.group === 'all' }" @click="toggleGroup('all')">全部资产 <small v-if="!error && !loading">{{ counts.all }}</small></button>
      <button type="button" :class="{ active: state.group === 'semantic' }" @click="toggleGroup('semantic')">业务语义资产 <small v-if="!error && !loading">{{ counts.semantic }}</small></button>
      <button type="button" :class="{ active: state.group === 'operations' }" @click="toggleGroup('operations')">业务运营资产 <small v-if="!error && !loading">{{ counts.operations }}</small></button>
      <button type="button" :class="{ active: state.group === 'reasoning' }" @click="toggleGroup('reasoning')">推理与行动资产 <small v-if="!error && !loading">{{ counts.reasoning }}</small></button>
    </div>
    <FilterBar
      v-model:query="state.q"
      :domain="state.domainRef"
      @update:domain="refilter({ domainRef: $event })"
      v-model:status="state.status"
      v-model:kind="state.kind"
      v-model:owner="state.owner"
      v-model:period="state.period"
      placeholder="搜索资产名称、别名、标识或描述"
      :domains="knownDomains"
      :statuses="governance ? ['已生效', '已登记', '已失效'] : undefined"
      :owners="owners"
      :kinds="kindChoices"
      :preview-count="previewCount"
      :extra-active="state.group !== 'all' || Boolean(state.tag)"
      show-kind
      @search="state.page = 1; load()"
      @reset="resetFilters"
    >
      <select aria-label="标签" :value="state.tag" @change="refilter({ tag: ($event.target as HTMLSelectElement).value })">
        <option value="">全部标签</option>
        <option v-for="tag in knownTags" :key="tag" :value="tag">{{ tag }}</option>
      </select>
    </FilterBar>
    <p v-if="showLoading" class="notice">正在读取资产目录。</p>
    <p v-else-if="denied" class="error">{{ error }}</p>
    <p v-else-if="error" class="error">{{ error }}　<button class="text-link" type="button" @click="load">重试</button></p>
    <template v-else>
    <p v-if="truncated" class="notice">{{ catalogTruncatedNotice }}</p>
    <p v-if="local && !loading" class="notice">治理视图的关键词只匹配资产名称、标识、业务域和标签。按别名或内容检索请切换到消费视图。</p>
    <p v-if="!loading && !visible.length" class="empty">
      当前条件下没有可显示的资产。
      <button v-if="state.q || state.group !== 'all' || state.kind || state.domainRef || state.tag || state.status || state.owner || state.period" class="text-link" type="button" @click="resetFilters">重置筛选</button>
    </p>
    <ListScroll v-else-if="!loading && visible.length" ref="listEl" class="table-card">
      <table class="table">
        <thead><tr><th>资产名称</th><th>资产类型</th><th>业务域</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="item in paged" :key="item.id">
            <td>
              <button class="asset-name text-link" type="button" style="color: inherit" @click="open('/assets/' + (item.kind || 'browse') + '/' + item.id, item.id)">
                <span class="asset-icon" :class="{ term: item.kind !== 'ontology' }"><Icon :name="kindIcon(item.kind)" /></span>
                <span>
                  <mark v-if="hitOf(item)?.nameHit">{{ item.name }}</mark>
                  <template v-else>{{ item.name }}</template>
                  <small v-if="hitOf(item) && !hitOf(item)?.nameHit" class="hit-line">{{ hitOf(item)?.field }}　{{ hitOf(item)?.snippet }}</small>
                </span>
              </button>
            </td>
            <td>{{ item.kindLabel }}</td>
            <td>{{ item.domains.join("、") || item.domain }}</td>
            <td><span class="status" :class="statusClass(item.status)">{{ item.status }}</span></td>
            <td>
              <div class="row-actions">
                <button type="button" @click="open('/assets/' + (item.kind || 'browse') + '/' + item.id, item.id)">查看</button>
                <button v-if="session.user" type="button" @click="open('/assets/' + (item.kind || 'browse') + '/' + item.id + '/edit', item.id)">编辑</button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </ListScroll>
    <ListPager
      v-if="!loading && !error && !denied"
      :total="visible.length"
      :page="state.page"
      :page-size="state.pageSize"
      :can-prev="state.page > 1"
      :can-next="state.page < pageCount(visible.length, state.pageSize)"
      @size="state.pageSize = $event; state.page = 1"
      @prev="state.page -= 1"
      @next="state.page += 1"
      @go="state.page = $event"
      @top="listTop"
      @bottom="listBottom"
    />
    </template>

    <div v-if="choosing" class="overlay" @click.self="choosing = false">
      <div class="dialog" role="dialog" aria-label="新建资产">
        <button class="close" type="button" aria-label="关闭" @click="choosing = false">×</button>
        <h2>新建资产</h2>
        <p class="label">业务语义</p>
        <button class="choice wide" type="button" @click="startCreate('ontology')">
          <span class="tile" style="background: #315ef5"><img :src="ontologyIcon" alt="" /></span>
          <span><strong>本体模型</strong><small>导入 TTL 文件，定义业务对象、属性与关系</small></span>
          <span class="go">›</span>
        </button>
        <div class="choice-grid">
          <div>
            <p class="label">业务运营</p>
            <button v-for="item in choices.filter((entry) => entry.group === '业务运营')" :key="item.id" class="choice" type="button" @click="startCreate(item.id)">
              <span class="tile" :style="{ background: item.color }"><img :src="item.icon" alt="" /></span>
              <span><strong>{{ item.label }}</strong><small>{{ item.hint }}</small></span>
              <span class="go">›</span>
            </button>
          </div>
          <div>
            <p class="label">推理与行动</p>
            <button v-for="item in choices.filter((entry) => entry.group === '推理与行动')" :key="item.id" class="choice" type="button" @click="startCreate(item.id)">
              <span class="tile" :style="{ background: item.color }"><img :src="item.icon" alt="" /></span>
              <span><strong>{{ item.label }}</strong><small>{{ item.hint }}</small></span>
              <span class="go">›</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
