<script setup lang="ts">
import { computed, ref } from "vue";
import { explain, fieldsOf, isDenied, nameOf } from "../../workbench";
import { fieldPath, pathKey, pathLabel, typeLabels, type FieldPath, type Json, type Ref, type Spec, type Step } from "../../workbenchDraft";

const props = defineProps<{ spec: Spec; subject?: Ref; position: string; modelValue?: FieldPath; label?: string; direct?: boolean; types?: string[] }>();
const emit = defineEmits<{ pick: [path: FieldPath, datatype: string] }>();
const open = ref(false);
const steps = ref<Step[]>([]);
const items = ref<Json[]>([]);
const query = ref("");
const error = ref("");
const loading = ref(false);

async function load() {
  if (!props.subject) return;
  loading.value = true;
  error.value = "";
  items.value = [];
  try {
    items.value = await fieldsOf(props.spec, props.subject, props.position, steps.value);
  } catch (e) {
    error.value = isDenied(e) ? "当前账户没有选择属性的权限。" : explain(e);
  } finally {
    loading.value = false;
  }
}
function show() {
  steps.value = [];
  query.value = "";
  open.value = true;
  load();
}
function go(next: Step[]) {
  steps.value = next;
  query.value = "";
  load();
}
function choose(item: Json) {
  emit("pick", fieldPath(item.field, [...steps.value]), item.datatype || "");
  open.value = false;
}
const shown = computed(() => items.value.filter((i) => {
  if (i.step && props.direct) return false;
  if (i.field && props.types && !props.types.includes(i.datatype)) return false;
  return !query.value.trim() || `${i.name} ${i.target_name || ""} ${i.field?.iri || ""}`.toLowerCase().includes(query.value.trim().toLowerCase());
}));
</script>

<template>
  <button class="wb-pick" type="button" :disabled="!subject" :aria-label="label || '选择属性'" @click="show">
    <span v-if="modelValue" class="wb-ref">@{{ pathLabel(modelValue, nameOf) }}</span>
    <span v-else class="placeholder">@ {{ label || "选择属性" }}</span>
  </button>
  <Teleport to="body">
    <div v-if="open" class="overlay" @click.self="open = false" @keydown.esc="open = false">
      <div class="dialog wb-dialog" role="dialog" :aria-label="label || '选择属性'">
        <button class="close" type="button" aria-label="关闭" @click="open = false">×</button>
        <h2>{{ label || "选择属性" }}</h2>
        <p class="wb-crumbs">
          <button class="text-link" type="button" @click="go([])">{{ nameOf(subject!) }}</button>
          <template v-for="(step, i) in steps" :key="i"> › <button class="text-link" type="button" @click="go(steps.slice(0, i + 1))">{{ nameOf(step.target) }}</button></template>
          <small>　模型版本 {{ subject!.version }}</small>
        </p>
        <input v-model="query" class="wb-input" placeholder="搜索属性" />
        <p v-if="loading" class="empty-inline">正在读取…</p>
        <p v-else-if="error" class="wb-error">{{ error }}</p>
        <div v-else class="wb-options">
          <template v-for="(item, i) in shown" :key="i">
            <button v-if="item.field" class="picker-row" :class="{ on: pathKey(fieldPath(item.field, steps)) === pathKey(modelValue) }" type="button" :disabled="!item.valid" @click="choose(item)">
              <strong>{{ item.name }}</strong>
              <small>{{ typeLabels[item.datatype] || item.datatype }}{{ item.valid ? "" : " · 当前用途不可用" }}</small>
            </button>
            <button v-else class="picker-row" type="button" :disabled="!item.valid" @click="go([...steps, item.step])">
              <strong>{{ item.name }} → {{ item.target_name }} ›</strong>
              <small>{{ item.valid ? "关联对象" : "多值或基数未知的关联，当前不可用" }}</small>
            </button>
          </template>
          <p v-if="!shown.length" class="empty-inline">没有可选择的属性。</p>
        </div>
      </div>
    </div>
  </Teleport>
</template>
