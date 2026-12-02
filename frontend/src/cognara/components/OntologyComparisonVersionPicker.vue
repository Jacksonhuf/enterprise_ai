<template>
  <div class="version-picker" :aria-busy="versions.loading">
    <label>对比版本标识 <input v-model.trim="version" maxlength="64" required /></label>
    <button v-if="!opened" type="button" @click="open">从版本列表选择</button>
    <template v-else>
      <p v-if="versions.error" role="status">版本列表暂不可用，可手动输入精确版本标识。</p>
      <label v-if="versions.items.length">可选版本
        <select :value="versions.items.includes(version) ? version : ''" @change="choose">
          <option value="" disabled>请选择对比版本</option>
          <option v-for="item in versions.items" :key="item" :value="item">{{ item }}</option>
        </select>
      </label>
      <button v-if="versions.nextCursor !== null" type="button" :disabled="versions.loading" @click="versions.next()">加载更多对比版本</button>
      <button v-else-if="versions.error" type="button" :disabled="versions.loading" @click="versions.reset()">重试版本列表</button>
      <p v-else-if="versions.loading" role="status">正在读取版本列表</p>
      <p v-else-if="!versions.items.length" role="status">列表中没有其他版本。</p>
    </template>
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, reactive, ref } from "vue";
import { api, prefix } from "../api";
import { PagedCollection } from "../pagedCollection";
import type { OntologyVersionKey } from "../ontologyVersion";

const props = defineProps<{ versionKey: OntologyVersionKey }>();
const version = defineModel<string>({ required: true });
const opened = ref(false);
const request = new AbortController();
const versions = reactive(new PagedCollection<string>(async (_query, cursor) => {
  const { domain, model, version: baseline } = props.versionKey;
  const page = await api<{ versions: string[]; next_after: string | null }>(prefix + "/authoring/model-versions", {
    method: "POST", body: JSON.stringify({ domain, model, after: cursor ?? "" }), signal: request.signal,
  });
  return { items: page.versions.filter(item => item !== baseline), next_cursor: page.next_after };
}, item => item));

function open() {
  opened.value = true;
  void versions.reset();
}
function choose(event: Event) {
  version.value = (event.currentTarget as HTMLSelectElement).value;
}
onBeforeUnmount(() => { versions.invalidate(); request.abort(); });
</script>

<style scoped>
.version-picker, label { display: grid; gap: 4px; max-width: 100%; }
input, select, button { min-width: 0; max-width: 100%; padding: 7px; border: 1px solid #bac6d6; border-radius: 6px; background: white; }
</style>
