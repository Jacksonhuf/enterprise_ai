<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";
const route = useRoute();
const title = computed(() => {
  if (route.path.startsWith("/settings")) return "设置";
  if (route.params.section === "services") return "服务开发";
  return "应用开发";
});
</script>

<template>
  <div class="content">
    <h1>{{ title }}</h1>
    <p class="notice">该页面仍在 #476 评审或待设计，当前只保留导航入口，不按评审稿交付最终界面。</p>
  </div>
</template>
