<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { foldSearch } from "../search";
import type { TermSourceItem } from "../semantic";

export type { TermSourceItem };

const props = defineProps<{
  modelValue: string;
  items: TermSourceItem[];
  disabled?: boolean;
}>();
const emit = defineEmits<{ "update:modelValue": [value: string] }>();
const open = ref(false);
const query = ref("");
const composing = ref(false);
const groups = ["对象", "属性", "指标"] as const;
const selected = computed(() => props.items.find((item) => item.id === props.modelValue));
const filtered = computed(() => {
  const text = composing.value ? "" : foldSearch(query.value.trim());
  return props.items.filter((item) => !text || foldSearch(item.name + " " + item.id).includes(text));
});

function chip(item: TermSourceItem) {
  return item.version && item.version !== "—" ? item.name + " · " + item.version : item.name;
}

function choose(item: TermSourceItem) {
  emit("update:modelValue", item.id);
  open.value = false;
}

function onKey(event: KeyboardEvent) {
  if (event.key === "Escape" && open.value) {
    event.preventDefault();
    open.value = false;
  }
}

onMounted(() => document.addEventListener("keydown", onKey));
onBeforeUnmount(() => document.removeEventListener("keydown", onKey));
</script>

<template>
  <div class="field">
    <span>术语名称 <em>*</em></span>
    <button class="picker-trigger term-name-trigger" type="button" :disabled="disabled" @click="open = true">
      <span v-if="selected">{{ selected.name }}</span>
      <span v-else class="placeholder">请选择名称来源</span>
      <span class="term-name-chev" aria-hidden="true">⌄</span>
    </button>
    <div v-if="open" class="overlay" @click.self="open = false">
      <div class="dialog term-source-dialog" role="dialog" aria-label="选择术语名称来源">
        <button class="close term-source-close" type="button" @click="open = false">关闭</button>
        <h2>选择术语名称来源</h2>
        <input
          v-model="query"
          placeholder="搜索对象、属性或已生效指标"
          @compositionstart="composing = true"
          @compositionend="composing = false"
        />
        <section v-for="group in groups" :key="group">
          <h3 v-if="filtered.some((item) => item.group === group)">{{ group }}</h3>
          <div class="term-source-chips">
            <button
              v-for="item in filtered.filter((entry) => entry.group === group)"
              :key="item.id"
              class="chip"
              :class="{ on: item.id === modelValue }"
              type="button"
              @click="choose(item)"
            >{{ chip(item) }}</button>
          </div>
        </section>
        <p v-if="!filtered.length" class="empty-inline">没有匹配的名称。</p>
      </div>
    </div>
  </div>
</template>
