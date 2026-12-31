<script setup lang="ts">
import { computed, reactive } from "vue";
import { api, APIError, formatError } from "../../api";
import { evidenceView, executionRows, type ChatMessage, type EvidenceView, type ResultView, type Table } from "../../chat";
import ResultTable from "./ResultTable.vue";

const props = defineProps<{ message: ChatMessage; sessionId: string }>();
const rows = computed(() => executionRows(props.message));
const panels = reactive<Record<string, { open: boolean; loading: boolean; error: string; retry: boolean; view: EvidenceView | null }>>({});

const sameAsShown = (shown: ResultView | null, table: Table) =>
  !!shown?.table && !shown.folded && JSON.stringify(shown.table) === JSON.stringify(table);

async function load(id: string) {
  const panel = panels[id];
  Object.assign(panel, { loading: true, error: "", retry: false, view: null });
  try {
    const query = new URLSearchParams({ session_id: props.sessionId, message_id: props.message.id });
    const raw = await api<unknown>(`/api/v1/cognitive/evidence/${encodeURIComponent(id)}?${query}`);
    panel.view = evidenceView(raw, id);
    if (!panel.view) panel.error = "返回的证据与这次执行不一致，已停止展示。";
  } catch (e) {
    const status = e instanceof APIError ? e.status : 0;
    if (status === 401 || status === 403) panel.error = "当前账户无权查看这次执行的证据。";
    else if (status === 404) panel.error = "这次执行没有可查看的证据。";
    else {
      panel.error = "证据读取失败。" + formatError(e);
      panel.retry = true;
    }
  } finally {
    panel.loading = false;
  }
}

function toggle(id: string) {
  const panel = panels[id];
  if (panel?.open) {
    panel.open = false;
    return;
  }
  panels[id] = { open: true, loading: false, error: "", retry: false, view: null };
  load(id);
}
</script>

<template>
  <section v-if="rows.length" class="exec-panel" aria-label="执行记录">
    <div v-for="row in rows" :key="row.key" class="exec-row">
      <div class="exec-head">
        <span class="exec-title">{{ row.title }}</span>
        <span v-if="row.status" class="exec-tag" :class="'tone-' + row.status.tone">{{ row.status.label }}</span>
        <span v-if="row.result?.value" class="exec-value">{{ row.result.value }}</span>
        <span v-if="row.executionId" class="exec-id">执行号 <code>{{ row.executionId }}</code></span>
        <button v-if="row.executionId && message.id" type="button" class="exec-link" :aria-expanded="!!panels[row.executionId]?.open" @click="toggle(row.executionId)">
          {{ panels[row.executionId]?.open ? "收起证据" : "查看证据" }}
        </button>
      </div>
      <p v-if="row.status?.detail" class="exec-note">{{ row.status.detail }}</p>
      <template v-if="row.result">
        <p v-for="note in row.result.notes" :key="note" class="exec-note">{{ note }}</p>
        <details v-if="row.result.table && row.result.folded"><summary>展开结果明细</summary><ResultTable :table="row.result.table" label="执行结果" /></details>
        <ResultTable v-else-if="row.result.table" :table="row.result.table" label="执行结果" />
      </template>
      <div v-if="panels[row.executionId]?.open" class="exec-evidence">
        <p v-if="panels[row.executionId].loading" class="exec-note" role="status">正在读取证据…</p>
        <p v-else-if="panels[row.executionId].error" class="exec-error" role="alert">
          {{ panels[row.executionId].error }}
          <button v-if="panels[row.executionId].retry" type="button" class="exec-link" @click="load(row.executionId)">重试</button>
        </p>
        <template v-for="view in panels[row.executionId].view ? [panels[row.executionId].view!] : []" :key="row.executionId">
          <div v-if="!row.status" class="exec-head"><span class="exec-tag" :class="'tone-' + view.status.tone">{{ view.status.label }}</span></div>
          <div v-for="(item, i) in view.tables" :key="i">
            <h4>{{ item.title }}</h4>
            <p v-if="item.summary" class="exec-note">{{ item.summary }}</p>
            <p v-if="item.table && sameAsShown(row.result, item.table)" class="exec-note">与上方结果明细一致。</p>
            <ResultTable v-else-if="item.table" :table="item.table" :label="item.title" />
          </div>
          <template v-if="view.flow.length">
            <h4>处理过程</h4>
            <ol class="exec-flow">
              <li v-for="(step, i) in view.flow" :key="i">
                <strong>{{ step.title }}</strong>
                <p v-if="step.what">{{ step.what }}</p>
                <p v-if="step.why" class="exec-note">原因：{{ step.why }}</p>
                <p v-if="step.result">结果：{{ step.result }}</p>
                <p v-for="source in step.sources" :key="source" class="exec-note">资料：{{ source }}</p>
              </li>
            </ol>
          </template>
          <template v-if="view.formula"><h4>计算口径</h4><p>{{ view.formula }}</p></template>
          <template v-if="view.sources.length"><h4>数据来源</h4><ul><li v-for="s in view.sources" :key="s">{{ s }}</li></ul></template>
          <template v-if="view.limits.length"><h4>使用限制</h4><ul><li v-for="s in view.limits" :key="s">{{ s }}</li></ul></template>
          <p v-if="!view.flow.length && !view.formula && !view.tables.length" class="exec-note">这次执行没有提供业务过程说明。</p>
          <p v-if="view.versions.length" class="exec-note">所用版本：{{ view.versions.join("；") }}</p>
          <p v-if="view.redacted" class="exec-note">部分证据内容已按权限隐藏。</p>
        </template>
      </div>
    </div>
  </section>
</template>
