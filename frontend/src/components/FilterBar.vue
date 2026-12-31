<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import searchIcon from "../assets/icon-search-field.svg";
import { moreFilterCount, SEARCH_DEBOUNCE_MS } from "../search";

const props = defineProps<{
  query: string;
  placeholder: string;
  domain: string;
  status: string;
  domains: string[];
  owners: string[];
  owner: string;
  period?: string;
  kind?: string;
  kinds?: Record<string, string>;
  showKind?: boolean;
  extraActive?: boolean;
  statuses?: string[];
  simple?: boolean;
  domainLabel?: string;
  hideDomain?: boolean;
  previewCount?: (owner: string, period: string) => number;
}>();
const emit = defineEmits<{
  "update:query": [value: string];
  "update:domain": [value: string];
  "update:status": [value: string];
  "update:kind": [value: string];
  "update:owner": [value: string];
  "update:period": [value: string];
  search: [];
  reset: [];
}>();
const moreOpen = ref(false);
const draftOwner = ref(props.owner);
const draftPeriod = ref(props.period || "");
const box = ref<HTMLElement | null>(null);
const input = ref<HTMLInputElement | null>(null);
const composing = ref(false);
const timer = ref<number>(0);
const dirty = computed(() => Boolean(props.query || props.domain || props.status || props.kind || props.owner || props.period || props.extraActive));
const periodLabel = computed(() => (props.period === "7" ? "近 7 天" : props.period === "30" ? "近 30 天" : ""));
const appliedCount = computed(() => moreFilterCount(props.owner, props.period || ""));
const draftCount = computed(() => (props.previewCount ? props.previewCount(draftOwner.value, draftPeriod.value) : null));

function clearTimer() {
  if (timer.value) window.clearTimeout(timer.value);
  timer.value = 0;
}

function runSearch() {
  clearTimer();
  if (composing.value) return;
  emit("search");
}

function scheduleSearch() {
  clearTimer();
  if (composing.value) return;
  timer.value = window.setTimeout(runSearch, SEARCH_DEBOUNCE_MS);
}

function onInput(event: Event) {
  const value = (event.target as HTMLInputElement).value;
  emit("update:query", value);
  if (composing.value) return;
  if (!value.trim()) runSearch();
  else scheduleSearch();
}

function onCompositionStart() {
  composing.value = true;
  clearTimer();
}

function onCompositionEnd(event: CompositionEvent) {
  composing.value = false;
  emit("update:query", (event.target as HTMLInputElement).value);
  scheduleSearch();
}

function onKey(event: KeyboardEvent) {
  if (composing.value || event.isComposing || event.keyCode === 229) return;
  if (event.key === "Escape" && props.query) {
    event.preventDefault();
    event.stopPropagation();
    emit("update:query", "");
    runSearch();
    input.value?.focus();
    return;
  }
  if (event.key === "Enter") {
    event.preventDefault();
    runSearch();
  }
}

function clearQuery() {
  emit("update:query", "");
  runSearch();
  input.value?.focus();
}

function applyMore() {
  emit("update:owner", draftOwner.value);
  emit("update:period", draftPeriod.value);
  moreOpen.value = false;
}

function closeMore() {
  moreOpen.value = false;
  draftOwner.value = props.owner;
  draftPeriod.value = props.period || "";
}

function onDoc(event: MouseEvent) {
  if (box.value && !box.value.contains(event.target as Node)) closeMore();
}

function onDocKey(event: KeyboardEvent) {
  if (event.key === "Escape" && moreOpen.value) closeMore();
}

onMounted(() => {
  document.addEventListener("mousedown", onDoc);
  document.addEventListener("keydown", onDocKey);
});
onBeforeUnmount(() => {
  clearTimer();
  document.removeEventListener("mousedown", onDoc);
  document.removeEventListener("keydown", onDocKey);
});
</script>

<template>
  <div ref="box" class="filters">
    <label class="search-box">
      <img :src="searchIcon" alt="" />
      <input
        ref="input"
        type="text"
        autocomplete="off"
        :value="query"
        :placeholder="placeholder"
        @input="onInput"
        @compositionstart="onCompositionStart"
        @compositionend="onCompositionEnd"
        @keydown="onKey"
      />
      <button v-if="query" class="search-clear" type="button" aria-label="清除关键词" @click="clearQuery">×</button>
    </label>
    <select v-if="!hideDomain" :value="domain" :aria-label="domainLabel || '业务域'" @change="emit('update:domain', ($event.target as HTMLSelectElement).value)">
      <option value="">全部{{ domainLabel || "业务域" }}</option>
      <option v-for="item in domains" :key="item" :value="item">{{ item }}</option>
    </select>
    <select v-if="showKind" :value="kind" @change="emit('update:kind', ($event.target as HTMLSelectElement).value)">
      <option value="">全部类型</option>
      <option v-for="(label, id) in kinds" :key="id" :value="id">{{ label }}</option>
    </select>
    <slot />
    <select v-if="!statuses || statuses.length" :value="status" aria-label="状态" @change="emit('update:status', ($event.target as HTMLSelectElement).value)">
      <option value="">全部状态</option>
      <option v-for="item in statuses || ['已生效', '待生效', '已失效']" :key="item">{{ item }}</option>
    </select>
    <button v-if="!simple" class="text-filter more" :class="{ on: moreOpen || owner || period }" type="button" :aria-expanded="moreOpen" @click="moreOpen ? closeMore() : (moreOpen = true, draftOwner = owner, draftPeriod = period || '')">
      更多筛选{{ appliedCount ? " · " + appliedCount : "" }}
    </button>
    <button class="text-filter reset" type="button" :disabled="!dirty" @click="emit('reset')">重置筛选</button>
    <div v-if="moreOpen" class="filter-pop" role="dialog" aria-label="更多筛选">
      <label>责任人
        <select v-model="draftOwner">
          <option value="">全部责任人</option>
          <option v-for="item in owners" :key="item" :value="item">{{ item }}</option>
        </select>
      </label>
      <label>更新时间
        <select v-model="draftPeriod">
          <option value="">全部时间</option>
          <option value="7">近 7 天</option>
          <option value="30">近 30 天</option>
        </select>
      </label>
      <div class="row">
        <button class="text-filter" type="button" @click="draftOwner = ''; draftPeriod = ''">重置</button>
        <button class="create" type="button" @click="applyMore">确定{{ draftCount == null ? "" : " · " + draftCount }}</button>
      </div>
    </div>
    <button v-if="owner" class="chip" type="button" @click="emit('update:owner', '')">责任人 · {{ owner }} ×</button>
    <button v-if="periodLabel" class="chip" type="button" @click="emit('update:period', '')">更新时间 · {{ periodLabel }} ×</button>
  </div>
</template>
