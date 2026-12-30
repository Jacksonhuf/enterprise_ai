<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{
  total: number;
  page: number;
  pageSize: number;
  canPrev: boolean;
  canNext: boolean;
}>();
const emit = defineEmits<{ prev: []; next: []; go: [value: number]; size: [value: number]; top: []; bottom: [] }>();
const start = computed(() => (props.total ? (props.page - 1) * props.pageSize + 1 : 0));
const end = computed(() => Math.min(props.total, props.page * props.pageSize));
const pages = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)));
const pageButtons = computed(() => {
  const total = pages.value;
  if (total <= 5) return Array.from({ length: total }, (_, index) => index + 1);
  const start = Math.max(1, Math.min(props.page - 2, total - 4));
  return Array.from({ length: 5 }, (_, index) => start + index);
});
</script>

<template>
  <div class="pager">
    <span>共 {{ total }} 项　·　第 {{ start }}–{{ end }} 项</span>
    <span class="spacer"></span>
    <button class="jump" type="button" @click="emit('top')">↑ 回顶部</button>
    <button class="jump" type="button" @click="emit('bottom')">↓ 到页底</button>
    <select class="page-size" :value="pageSize" @change="emit('size', Number(($event.target as HTMLSelectElement).value))">
      <option :value="10">10 条 / 页</option>
      <option :value="20">20 条 / 页</option>
      <option :value="50">50 条 / 页</option>
    </select>
    <template v-if="pages > 1">
      <button class="page-btn" type="button" :disabled="!canPrev" @click="emit('prev')">‹</button>
      <button v-for="item in pageButtons" :key="item" class="page-btn" :class="{ current: item === page }" type="button" @click="emit('go', item)">{{ item }}</button>
      <button class="page-btn" type="button" :disabled="!canNext" @click="emit('next')">›</button>
    </template>
  </div>
</template>
