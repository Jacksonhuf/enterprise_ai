<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { enabled, loadAccess, type Access } from "../workbench";
import { specs } from "../workbenchDraft";

const props = defineProps<{ page: "list" | "detail" | "edit" }>();
const route = useRoute();
const access = ref<Access | null>(null);
const kind = computed(() => String(route.params.kind || ""));
const legacy = {
  list: defineAsyncComponent(() => import("./AssetKindView.vue")),
  detail: defineAsyncComponent(() => import("./AssetDetailView.vue")),
  edit: defineAsyncComponent(() => import("./AssetEditView.vue")),
};
const professional = {
  list: defineAsyncComponent(() => import("./WorkbenchListView.vue")),
  detail: defineAsyncComponent(() => import("./WorkbenchDetailView.vue")),
  edit: defineAsyncComponent(() => import("./WorkbenchEditView.vue")),
};
onMounted(async () => (access.value = await loadAccess()));
const on = computed(() => Boolean(access.value && enabled(access.value, specs[kind.value])));
</script>

<template>
  <component :is="professional[props.page]" v-if="on" :key="kind + page" />
  <component :is="legacy[props.page]" v-else-if="access" />
</template>
