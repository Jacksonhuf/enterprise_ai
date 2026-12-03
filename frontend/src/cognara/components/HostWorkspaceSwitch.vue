<template>
  <form v-if="workspaces.length > 1" class="workspace-switch" @submit.prevent="switchWorkspace">
    <label>切换工作区
      <select v-model.number="selected" :disabled="busy">
        <option :value="0" disabled>请选择工作区</option>
        <option v-for="workspace in workspaces" :key="workspace.tenant_id" :value="workspace.tenant_id">
          {{ workspace.tenant_name || workspace.tenant_id }}
        </option>
      </select>
    </label>
    <button type="submit" :disabled="busy || !selected || String(selected) === tenantId">切换</button>
    <p v-if="error" role="alert">{{ error }}</p>
  </form>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api, formatAPIError, switchHostTenant } from "../api";
defineProps<{ tenantId: string }>();
type Workspace = {tenant_id: number; tenant_name: string};
const workspaces = ref<Workspace[]>([]);
const selected = ref(0), busy = ref(false), error = ref("");

onMounted(async () => {
  try {
    const result = await api<{data: {memberships: Workspace[]}}>("/api/v1/auth/me");
    workspaces.value = (result.data.memberships || []).filter(item => Number.isSafeInteger(item.tenant_id) && item.tenant_id > 0);
  } catch (e) {
    error.value = formatAPIError(e);
  }
});
async function switchWorkspace() {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    await switchHostTenant(selected.value);
    window.location.assign("/apps");
  } catch (e) {
    error.value = formatAPIError(e);
  } finally {
    busy.value = false;
  }
}
</script>

<style scoped>
.workspace-switch { display: flex; flex-wrap: wrap; gap: 8px; padding: 8px 0; }
.workspace-switch label { display: grid; gap: 4px; }
</style>
