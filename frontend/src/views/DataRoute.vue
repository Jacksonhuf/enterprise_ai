<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { dataEnabled } from "../dataApi";
import { loadAccess, type Access } from "../workbench";

const props = defineProps<{ section: "sources" | "mappings"; page: "list" | "detail" | "edit"; resource?: boolean }>();
const route = useRoute();
const access = ref<Access | null>(null);
const legacy = {
  list: defineAsyncComponent(() => import("./DataView.vue")),
  detail: defineAsyncComponent(() => import("./DataDetailView.vue")),
  edit: defineAsyncComponent(() => import("./DataEditView.vue")),
};
const professional = {
  sources: {
    list: defineAsyncComponent(() => import("./ResourceListView.vue")),
    detail: defineAsyncComponent(() => import("./ResourceDetailView.vue")),
    edit: defineAsyncComponent(() => import("./ResourceEditView.vue")),
  },
  mappings: {
    list: defineAsyncComponent(() => import("./MappingListView.vue")),
    detail: defineAsyncComponent(() => import("./MappingDetailView.vue")),
    edit: defineAsyncComponent(() => import("./MappingEditView.vue")),
  },
};
onMounted(async () => (access.value = await loadAccess()));
const on = computed(() => Boolean(access.value && dataEnabled(access.value, props.section === "mappings")));
</script>

<template>
  <component :is="professional[section][page]" v-if="on" :key="route.path" v-bind="page === 'list' || section === 'mappings' ? {} : { resource }" />
  <p v-else-if="access && resource" class="notice">当前账户没有查看该数据资源的权限。</p>
  <component :is="legacy[page]" v-else-if="access" />
</template>
