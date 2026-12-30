<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { kindLabels } from "../../nav";
import { allPages, explain, fieldsOf, isDenied, nameOf, remember, subjects } from "../../workbench";
import { allowedSources, compact, refKey, refVersion, sectionLabels, specs, type Json, type Ref, type Spec } from "../../workbenchDraft";

const props = defineProps<{ spec: Spec; domain: string; position: string }>();
const emit = defineEmits<{ pick: [target: Ref]; close: [] }>();
const tabs: Record<string, string> = { B1: "对象与属性", METRIC: "业务指标", RULE: "业务规则", B3: "业务知识" };
const sources = allowedSources(props.position);
const categories: Record<string, string> = {
  ...Object.fromEntries(Object.entries(specs).filter(([, s]) => s.group === "knowledge").map(([k, s]) => [s.code, kindLabels[k]])),
  B32_METHOD: kindLabels.analysis,
};
const tab = ref(sources[0]);
const category = ref("B31_EXPERIENCE");
const owner = ref<Ref | null>(null);
const items = ref<Ref[]>([]);
const query = ref("");
const loading = ref(false);
const error = ref("");
let seq = 0;

async function load() {
  const current = ++seq;
  loading.value = true;
  error.value = "";
  items.value = [];
  query.value = "";
  try {
    let found: Ref[];
    if (tab.value === "B1") {
      found = owner.value ? (await fieldsOf(props.spec, owner.value, props.position)).filter((i) => i.field).map((i) => i.field) : await subjects(props.spec, props.domain, props.position);
    } else {
      const page = await allPages("/knowledge/dependencies", compact({
        kind: props.spec.code, domain: props.domain, position: props.position, source: tab.value, category: tab.value === "B3" ? category.value : "",
      }));
      found = page.items.map((i: Json) => (remember(i.target, i.name), i.target));
    }
    if (current === seq) items.value = found;
  } catch (e) {
    if (current === seq) error.value = isDenied(e) ? "当前账户没有选择这类引用的权限。" : explain(e);
  } finally {
    if (current === seq) loading.value = false;
  }
}
function go(next: string, parent: Ref | null = null) {
  tab.value = next;
  owner.value = parent;
  load();
}
onMounted(load);
const shown = computed(() => items.value.filter((i) => nameOf(i).toLowerCase().includes(query.value.trim().toLowerCase())));
</script>

<template>
  <Teleport to="body">
    <div class="overlay" @click.self="emit('close')" @keydown.esc="emit('close')">
      <div class="dialog wb-dialog" role="dialog" aria-label="插入引用">
        <button class="close" type="button" aria-label="关闭" @click="emit('close')">×</button>
        <h2>插入引用 · {{ sectionLabels[position] }}</h2>
        <div class="wb-row wb-tools">
          <button v-for="s in sources" :key="s" class="wb-btn" :class="{ on: tab === s }" type="button" @click="go(s)">{{ tabs[s] }}</button>
          <select v-if="tab === 'B3'" v-model="category" class="wb-input" aria-label="知识类型" @change="load">
            <option v-for="(label, code) in categories" :key="code" :value="code">{{ label }}</option>
          </select>
        </div>
        <p v-if="owner" class="wb-crumbs"><button class="text-link" type="button" @click="go('B1')">全部对象</button> › {{ nameOf(owner) }} 的属性</p>
        <input v-model="query" class="wb-input" aria-label="搜索引用" placeholder="搜索名称" />
        <p v-if="loading" class="empty-inline">正在读取…</p>
        <p v-else-if="error" class="wb-error">{{ error }}</p>
        <div v-else class="wb-options">
          <div v-for="item in shown" :key="refKey(item)" class="wb-row">
            <button class="picker-row wb-grow" type="button" @click="emit('pick', item)">
              <strong>{{ nameOf(item) }}</strong><small>版本 {{ refVersion(item) }}</small>
            </button>
            <button v-if="item.kind === 'CLASS'" class="text-link" type="button" :aria-label="'查看' + nameOf(item) + '的属性'" @click="go('B1', item)">属性 ›</button>
          </div>
          <p v-if="!shown.length" class="empty-inline">没有可引用的内容。</p>
        </div>
      </div>
    </div>
  </Teleport>
</template>
