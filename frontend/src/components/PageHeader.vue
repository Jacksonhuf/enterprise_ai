<script setup lang="ts">
import BackLink from "./BackLink.vue";

defineProps<{
  backLabel: string;
  title: string;
  status?: string;
  owner?: string;
  tone?: string;
}>();
const emit = defineEmits<{ back: [] }>();
</script>

<template>
  <header class="form-head">
    <BackLink :label="backLabel" @go="emit('back')" />
    <h1><slot name="icon" />{{ title }}</h1>
    <span v-if="status" class="status-pill" :class="tone ?? { pending: status === '待生效', inactive: status === '已失效' }">{{ status }}</span>
    <div class="form-head-side">
      <span v-if="owner" class="owner-text">责任人　{{ owner }}</span>
      <slot />
    </div>
  </header>
</template>
