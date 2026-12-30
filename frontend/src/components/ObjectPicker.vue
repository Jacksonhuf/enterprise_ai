<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { foldSearch, matchRank } from "../search";

export interface PickItem {
  id: string;
  name: string;
  hint?: string;
  group?: string;
}

const props = defineProps<{
  label: string;
  required?: boolean;
  disabled?: boolean;
  placeholder: string;
  items: PickItem[];
  modelValue: string;
}>();
const emit = defineEmits<{ "update:modelValue": [value: string] }>();
const open = ref(false);
const query = ref("");
const page = ref(0);
const active = ref(0);
const upward = ref(false);
const composing = ref(false);
const box = ref<HTMLElement | null>(null);
const search = ref<HTMLInputElement | null>(null);
const trigger = ref<HTMLButtonElement | null>(null);
const selected = computed(() => props.items.find((item) => item.id === props.modelValue));
const filtered = computed(() => {
  const text = composing.value ? "" : foldSearch(query.value.trim());
  return props.items
    .filter((item) => !text || matchRank(item.name, text) < 9 || matchRank(item.id, text) < 9 || matchRank(item.hint || "", text) < 9)
    .slice()
    .sort((left, right) => {
      const leftRank = Math.min(matchRank(left.name, text), matchRank(left.id, text), matchRank(left.hint || "", text));
      const rightRank = Math.min(matchRank(right.name, text), matchRank(right.id, text), matchRank(right.hint || "", text));
      return leftRank - rightRank || left.name.localeCompare(right.name, "zh");
    });
});
const pageItems = computed(() => filtered.value.slice(page.value * 5, page.value * 5 + 5));
const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / 5)));

watch(query, () => {
  if (composing.value) return;
  page.value = 0;
  active.value = 0;
});
watch(open, async (value) => {
  if (!value) return;
  const selectedIndex = filtered.value.findIndex((item) => item.id === props.modelValue);
  page.value = selectedIndex >= 0 ? Math.floor(selectedIndex / 5) : 0;
  active.value = selectedIndex >= 0 ? selectedIndex % 5 : 0;
  await nextTick();
  const rect = trigger.value?.getBoundingClientRect();
  upward.value = Boolean(rect && window.innerHeight - rect.bottom < 280 && rect.top > 280);
  search.value?.focus();
});

function choose(item: PickItem) {
  emit("update:modelValue", item.id);
  open.value = false;
}

function resetQuery() {
  query.value = "";
  page.value = 0;
  active.value = 0;
  search.value?.focus();
}

function onKey(event: KeyboardEvent) {
  if (!open.value) return;
  if (composing.value || event.isComposing || event.keyCode === 229) return;
  if (event.key === "Escape") {
    open.value = false;
    return;
  }
  if (event.key === "ArrowDown") {
    event.preventDefault();
    active.value = Math.min(pageItems.value.length - 1, active.value + 1);
  }
  if (event.key === "ArrowUp") {
    event.preventDefault();
    active.value = Math.max(0, active.value - 1);
  }
  if (event.key === "PageDown") {
    event.preventDefault();
    page.value = Math.min(pages.value - 1, page.value + 1);
  }
  if (event.key === "PageUp") {
    event.preventDefault();
    page.value = Math.max(0, page.value - 1);
  }
  if (event.key === "Enter" && pageItems.value[active.value]) {
    event.preventDefault();
    choose(pageItems.value[active.value]);
  }
}

function onDoc(event: MouseEvent) {
  if (box.value && !box.value.contains(event.target as Node)) open.value = false;
}

onMounted(() => document.addEventListener("mousedown", onDoc));
onBeforeUnmount(() => document.removeEventListener("mousedown", onDoc));
</script>

<template>
  <div ref="box" class="picker field" @keydown="onKey">
    <label>{{ label }} <em v-if="required">*</em></label>
    <div class="picker-ctrl">
      <button ref="trigger" class="picker-trigger" type="button" :disabled="disabled" :aria-expanded="open" @click="open = !open">
        <span v-if="selected">{{ selected.name }}<small v-if="selected.hint"> · {{ selected.hint }}</small></span>
        <span v-else class="placeholder">{{ placeholder }}</span>
        <span v-if="modelValue" class="picker-clear" role="button" tabindex="0" aria-label="移除关联对象" @click.stop="emit('update:modelValue', '')" @keydown.enter.stop.prevent="emit('update:modelValue', '')">×</span>
      </button>
    </div>
    <div v-if="open" class="picker-panel" :class="{ up: upward }">
      <div class="picker-search">
        <input
          ref="search"
          v-model="query"
          placeholder="搜索名称或标识"
          @compositionstart="composing = true"
          @compositionend="composing = false"
        />
        <button v-if="query" class="search-clear" type="button" aria-label="清空搜索" @click="resetQuery">×</button>
      </div>
      <template v-for="(item, index) in pageItems" :key="item.id">
        <p v-if="item.group && item.group !== pageItems[index - 1]?.group" class="picker-group">{{ item.group }}</p>
        <button class="picker-row" :class="{ on: index === active }" type="button" @click="choose(item)">
          <strong>{{ item.name }}</strong>
          <small>{{ item.hint || item.id }}</small>
        </button>
      </template>
      <p v-if="!pageItems.length" class="empty-inline">
        没有可选择的对象。
        <button v-if="query" class="text-link" type="button" @click="resetQuery">清空搜索</button>
      </p>
      <div class="picker-page">
        <span>共 {{ filtered.length }} 项</span>
        <button type="button" :disabled="page === 0" @click="page -= 1">上一页</button>
        <button type="button" :disabled="page + 1 >= pages" @click="page += 1">下一页</button>
      </div>
    </div>
  </div>
</template>
