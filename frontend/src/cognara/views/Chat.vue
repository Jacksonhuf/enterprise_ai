<template>
  <section class="chat-page" :aria-busy="initialLoading || running || recovering">
    <header class="chat-header" v-show="!initialLoading && !loadError">
      <div class="chat-title-group">
        <span class="chat-eyebrow">应用对话</span>
        <h1>{{ application.name || "应用对话" }}</h1>
        <span class="meta">当前应用会话 · 结果附来源与限制</span>
      </div>
      <div class="chat-status-group">
        <span class="badge success">已发布</span>
        <span class="badge traceable">结果可追溯</span>
      </div>
    </header>
    <PublishedMCPTools v-if="preferences.hostMCPEnabled && !initialLoading && !loadError" :app-id="String(route.params.appId)" />
    <t-alert v-if="loadError" theme="error" aria-live="off" :message="loadError" />
    <t-button
      v-if="loadError"
      class="chat-load-retry"
      variant="outline"
      :loading="initialLoading"
      :disabled="initialLoading"
      @click="loadSession"
      >重试进入会话</t-button
    >
    <t-alert v-if="error" theme="error" aria-live="off" :message="error" />
    <t-alert v-if="history.error" theme="error" aria-live="off" :message="history.error" />
    <div
      v-if="stopNotice"
      class="chat-stop-notice"
      role="status"
      aria-live="polite"
    >
      <span class="stop-notice-mark" aria-hidden="true">■</span>
      <div>
        <strong>已停止接收回答</strong>
        <p>{{ stopNotice }}</p>
      </div>
      <button type="button" @click="stopNotice = ''">关闭提示</button>
    </div>
    <section v-if="initialLoading" class="chat-initial-loading" aria-live="polite">
      <span class="initial-loading-mark" aria-hidden="true">◎</span>
      <div>
        <strong>正在进入应用会话</strong>
        <span>核对会话归属、应用发布与可读取的历史记录…</span>
      </div>
    </section>
    <div class="history-actions" v-show="!initialLoading && !loadError">
      <t-button :disabled="running" :loading="history.loading" variant="text" @click="refreshHistory">刷新记录</t-button>
      <t-button v-if="history.cursor" :disabled="running" :loading="history.loading" variant="outline" @click="loadOlder">加载较早消息</t-button>
    </div>
    <div ref="scrollArea" class="chat-scroll" v-show="!initialLoading && !loadError">
      <div v-if="!messages.length && !history.loading && !history.error" class="chat-welcome">
        <div class="welcome-mark"><img src="/brand/cognara-mark.svg" alt="" /></div>
        <span class="chat-eyebrow">业务问答</span>
        <h2>从一个业务问题开始</h2>
        <p class="muted welcome-copy">{{ application.welcome }}</p>
        <p v-if="application.suggested_questions?.length" class="suggestions-caption">
          可以这样开始
        </p>
        <div class="suggestions">
          <button
            v-for="q in application.suggested_questions"
            :key="q"
            @click="chooseSuggestion(q)"
          >
            <span>{{ q }}</span><span class="suggestion-arrow" aria-hidden="true">→</span>
          </button>
        </div>
      </div>
      <article
        v-for="m in messages"
        :key="m.id"
        class="message"
        :class="m.role"
      >
        <div class="message-heading">
          <span class="message-avatar" aria-hidden="true">{{
            m.role === "user" ? "你" : "AI"
          }}</span>
          <span class="message-label">
            {{ m.role === "user" ? "你" : application.name }}
          </span>
        </div>
        <t-tag v-if="m.content_redacted" theme="warning" variant="light"
          >访问受限</t-tag
        >
        <div class="message-content">{{ m.content }}</div>
        <t-alert
          v-if="resultNotice(m)"
          class="message-result-alert"
          :theme="resultNotice(m)?.tone"
          :message="resultNotice(m)?.message"
        />
        <div v-if="m.result?.result?.rows && m.result?.result?.columns" class="result-card">
          <div class="result-title">
            物料原始缺口 <span class="badge">单位：件</span>
          </div>
          <table class="data-table compact" aria-label="物料原始缺口结果">
            <thead>
              <tr>
                <th
                  v-for="c in m.result.result.columns"
                  :key="c.name"
                  scope="col"
                  :class="{ numeric: c.data_type === 'DECIMAL' }"
                >
                  {{ c.name }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, i) in m.result.result.rows" :key="i">
                <td
                  v-for="(cell, j) in row"
                  :key="j"
                  :class="{ numeric: j > 0 }"
                >
                  {{ cell }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="m.role === 'assistant'" class="message-actions">
          <t-button
            v-if="evidenceExecutionIDs(m).length"
            variant="outline"
            size="small"
            @click="showEvidence(m)"
            >{{ evidenceExecutionIDs(m).length > 1
              ? `查看全部依据（${evidenceExecutionIDs(m).length}）`
              : "查看依据与来源" }}</t-button
          ><t-button
            variant="text"
            size="small"
            @click="copy(messageClipboardText(m))"
            >复制回答</t-button
          ><span class="meta">{{
            formatDateTime(m.created_at, preferences.timezone, true)
          }}</span>
        </div>
      </article>
      <div v-if="running" class="processing">
        <span class="processing-pulse" aria-hidden="true"></span>
        <div>
          <strong>正在处理</strong>
          <span>核对授权、业务时点与物料缺口…</span>
        </div>
      </div>
    </div>
    <div ref="composerArea" class="composer" v-show="!initialLoading && !loadError">
      <div v-if="recoveryPending" class="chat-stop-notice">
        <div role="status">
          <strong>上一轮结果待确认</strong>
          <p>{{ recoveryError || "请先恢复上一轮，再发送新问题。" }}</p>
        </div>
        <t-button variant="outline" :loading="recovering" :disabled="recovering || stopping || running" @click="recoverTurn">
          恢复原轮次
        </t-button>
      </div>
      <p v-else-if="recoveryNotice" class="chat-stop-notice" role="status">{{ recoveryNotice }}</p>
      <div class="composer-header">
        <div>
          <strong>继续提问</strong>
          <span>业务数值由受控服务计算，回答会附执行依据</span>
        </div>
      </div>
      <t-textarea
        v-model="draft"
        aria-label="继续提问"
        placeholder="例如：SO1002需求增加到350后，有多少物料缺口？"
        :autosize="{ minRows: 2, maxRows: 5 }"
        :maxlength="4000"
        @keydown="(_value, context) => keydown(context.e)"
      />
      <div class="composer-bottom">
        <span class="meta composer-shortcut"><kbd>Enter</kbd> 发送 · <kbd>Shift</kbd> + <kbd>Enter</kbd> 换行</span
        ><t-button
          v-if="running"
          variant="outline"
          :disabled="stopping"
          @click="stopReceiving"
          >{{ stopping ? "正在停止" : "停止接收" }}</t-button
        ><t-button
          theme="primary"
          :loading="running"
          :disabled="!draft.trim() || sendBlocked"
          @click="send"
          >发送</t-button
        >
      </div>
      <p class="chat-disclaimer">
        结果用于验证与业务复核。未纳入替代料及后续到货，不构成交期承诺。
      </p>
    </div>
    <accessible-drawer
      v-model:visible="evidenceVisible"
      label="依据与来源"
      header="依据与来源"
      size="640px"
      :footer="false"
      role="dialog"
      aria-modal="true"
      aria-label="依据与来源"
      :close-on-esc-keydown="true"
      ><nav
        v-if="evidenceChoices.length > 1"
        class="evidence-execution-tabs"
        aria-label="选择执行凭据"
      >
        <button
          v-for="(executionId, index) in evidenceChoices"
          :key="executionId"
          type="button"
          :aria-pressed="selectedEvidenceExecution === executionId"
          @click="loadEvidenceExecution(executionId)"
        >
          凭据 {{ index + 1 }}
        </button>
      </nav><t-loading :loading="evidenceLoading"
        ><section v-if="evidenceGraph" class="evidence-graph-section">
          <div class="evidence-graph-heading">
            <div>
              <h2>业务关系图谱</h2>
              <p class="muted">只读展示本次执行的业务对象、关系与证据引用。</p>
            </div>
            <span class="badge">{{ evidenceGraphView.nodes.length }} 个对象 · {{ evidenceGraphView.edges.length }} 条关系</span>
          </div>
          <div v-if="evidenceGraphView.nodes.length" class="evidence-graph-nodes">
            <article v-for="node in evidenceGraphView.nodes" :key="node.id">
              <span>{{ node.type }}</span>
              <strong>{{ node.content }}</strong>
              <details v-if="node.properties.length">
                <summary>查看属性</summary>
                <dl>
                  <div v-for="property in node.properties" :key="property.label">
                    <dt>{{ property.label }}</dt><dd>{{ property.value }}</dd>
                  </div>
                </dl>
              </details>
            </article>
          </div>
          <p v-else class="muted">本次证据没有可展示的业务对象。</p>
          <p v-if="evidenceGraphView.truncated" class="muted">
            图谱较大，当前显示 {{ evidenceGraphView.nodes.length }}/{{ evidenceGraphView.totalNodes }} 个对象、
            {{ evidenceGraphView.edges.length }}/{{ evidenceGraphView.totalEdges }} 条关系。
          </p>
          <div v-if="evidenceGraphView.edges.length" class="evidence-graph-relations">
            <h3>业务关系</h3>
            <div v-for="edge in evidenceGraphView.edges" :key="`${edge.source_id}:${edge.type}:${edge.target_id}`">
              <strong>{{ edge.source }}</strong>
              <span>{{ edge.type }}</span>
              <strong>{{ edge.target }}</strong>
            </div>
          </div>
          <div v-if="evidenceGraphView.evidenceRefs.length" class="evidence-graph-refs">
            <h3>证据引用</h3>
            <article v-for="ref in evidenceGraphView.evidenceRefs" :key="ref.evidence_id">
              <code>{{ ref.evidence_id }}</code>
              <dl>
                <div><dt>业务对象</dt><dd>{{ ref.asset || "未提供" }}</dd></div>
                <div><dt>版本</dt><dd>{{ ref.version || "未提供" }}</dd></div>
                <div><dt>业务时点</dt><dd>{{ ref.as_of || "未提供" }}</dd></div>
                <div><dt>能力</dt><dd>{{ ref.capability || "未提供" }}</dd></div>
                <div><dt>任务</dt><dd>{{ ref.task_id || "未提供" }}</dd></div>
              </dl>
            </article>
          </div>
        </section>
        <t-alert
          v-if="evidenceGraphError"
          theme="error"
          aria-live="off"
          :message="evidenceGraphError"
        /><template v-if="evidence"
          ><t-tag theme="success" variant="light">受权只读投影</t-tag>
          <div class="detail-list">
            <div>
              <span>执行编号</span><code>{{ evidenceView.executionId }}</code>
            </div>
            <div>
              <span>执行状态</span>
              <strong class="badge" :class="evidenceView.statusTone">{{ evidenceView.status }}</strong>
            </div>
          </div>
          <section class="evidence-section">
            <h2>计算依据</h2>
            <div class="detail-list">
              <div v-if="evidenceView.formula !== '未提供'">
                <span>计算口径</span>
                <p>{{ evidenceView.formula }}</p>
              </div>
              <div v-for="row in evidenceView.calculationFields" :key="row.label">
                <span>{{ row.label }}</span>
                <p>{{ row.value }}</p>
              </div>
              <div v-if="evidenceView.formula === '未提供' && !evidenceView.calculationFields.length">
                <span>计算依据</span>
                <p>证据未提供可展示的计算口径。</p>
              </div>
            </div>
          </section>
          <section v-if="evidenceView.dependencies.length" class="evidence-section">
            <h2>实际依赖</h2>
            <div class="evidence-dependency-list">
              <div v-for="dependency in evidenceView.dependencies" :key="`${dependency.type}:${dependency.id}:${dependency.version}`">
                <strong>{{ dependency.type }}</strong>
                <code>{{ dependency.id }} · {{ dependency.version }}</code>
              </div>
            </div>
          </section>
          <section v-if="evidenceView.sources.length" class="evidence-section">
            <h2>来源引用</h2>
            <div class="detail-list">
              <div v-for="row in evidenceView.sources" :key="row.label">
                <span>{{ row.label }}</span>
                <p>{{ row.value }}</p>
              </div>
            </div>
          </section>
          <section v-if="evidenceView.redactions.length" class="evidence-section">
            <h2>脱敏说明</h2>
            <div class="detail-list">
              <div v-for="redaction in evidenceView.redactions" :key="redaction">
                <span>已脱敏</span>
                <p>{{ redaction }}</p>
              </div>
            </div>
          </section>
          <section v-if="evidenceGraphLoading || evidenceGraph || evidenceGraphError" class="evidence-section">
            <h2>业务图谱</h2>
            <t-loading :loading="evidenceGraphLoading">
              <template v-if="evidenceGraphView">
                <p class="meta">
                  {{ evidenceGraphView.nodeCount }} 个节点 · {{ evidenceGraphView.edgeCount }} 条关系
                  · {{ evidenceGraphView.readOnly ? "只读" : "可写" }}
                  · {{ evidenceGraphView.contract }}
                </p>
                <div class="evidence-graph-nodes">
                  <div v-for="node in evidenceGraphView.nodes" :key="node.id" class="evidence-graph-node">
                    <strong>{{ evidenceNodeLabel(node) }}</strong>
                    <code>{{ node.id }}</code>
                    <p v-for="(property, key) in node.properties" :key="key" class="meta">{{ key }}：{{ property }}</p>
                  </div>
                </div>
                <h3>关系</h3>
                <ul class="evidence-graph-edges">
                  <li v-for="edge in evidenceGraphView.edges" :key="`${edge.source_id}:${edge.target_id}:${edge.type}`">
                    <code>{{ edge.source_id }}</code> → <code>{{ edge.target_id }}</code>
                    <span class="meta">（{{ edge.type }}）</span>
                  </li>
                </ul>
                <h3>证据引用</h3>
                <div v-for="ref in evidenceGraphView.refs" :key="ref.evidence_id" class="evidence-graph-ref">
                  <code>{{ ref.evidence_id }}</code>
                  <p class="meta">
                    {{ ref.asset || "未提供对象" }} · {{ ref.version || "版本未提供" }}
                    · {{ ref.as_of || "时点未提供" }}
                  </p>
                </div>
              </template>
              <t-alert
                v-if="evidenceGraphError"
                theme="warning"
                aria-live="off"
                :message="`业务图谱暂不可用：${evidenceGraphError}`"
              />
            </t-loading>
          </section>
          <t-alert
            v-for="limit in evidenceView.limitations"
            :key="limit"
            class="spaced"
            theme="warning"
            :message="limit" /></template
        ><t-alert
          v-if="evidenceError"
          theme="error"
          aria-live="off"
          :message="evidenceError" /></t-loading
    ></accessible-drawer>
  </section>
</template>
<script setup lang="ts">
import { formatDateTime } from "../dateTime";
import PublishedMCPTools from "../components/PublishedMCPTools.vue";
import { useCognaraAuth } from "../stores/auth";
const preferences = useCognaraAuth();
import { Alert as TAlert } from "tdesign-vue-next/es/alert";
import { Button as TButton } from "tdesign-vue-next/es/button";
import { Loading as TLoading } from "tdesign-vue-next/es/loading";
import { Tag as TTag } from "tdesign-vue-next/es/tag";
import { Textarea as TTextarea } from "tdesign-vue-next/es/textarea";
import { ref, reactive, computed, onMounted, onBeforeUnmount, watch, nextTick } from "vue";
import { invalidateSessionHistory } from "../sessionHistory";
import { MessageHistory } from "../messageHistory";
import { RequestGeneration } from "../requestGeneration";
import { announceAssertive, announcePolite } from "../liveAnnouncements";
import { useRoute, onBeforeRouteLeave } from "vue-router";
import { MessagePlugin } from "tdesign-vue-next/es/message";
import {
  api,
  APIError,
  prefix,
  sendTurn,
  formatAPIError,
  getEvidenceGraph,
  isFailClosedStatus,
} from "../api";
import type { Message } from "../types";
import AccessibleDrawer from "../components/AccessibleDrawer.vue";
import { messageClipboardText } from "../messageClipboard";
import { serviceResultNotice } from "../serviceResultNotice";
import {
  remoteCancelNotice,
  STOP_RECEIVING_ANNOUNCEMENT,
  STOP_RECEIVING_NOTICE,
} from "../chatStop";
import {
  evidencePresentation,
  type EvidenceResponseShape,
} from "../evidencePresentation";
import {
  evidenceGraphPresentation,
  evidenceNodeLabel,
  type EvidenceGraphShape,
} from "../evidenceGraphPresentation";
import { evidenceExecutionIDs } from "../evidenceExecutions";
import {
  evidenceGraphPresentation,
  type EvidenceGraphResponseShape,
} from "../evidenceGraphPresentation";
const route = useRoute(),
  application = ref<any>({ suggested_questions: [] }),
  draft = ref(""),
  running = ref(false),
  stopping = ref(false),
  recoveryPending = ref(false),
  recovering = ref(false),
  recoveryError = ref(""),
  recoveryNotice = ref(""),
  error = ref(""),
  loadError = ref(""),
  stopNotice = ref(""),
  scrollArea = ref<HTMLElement | null>(null),
  composerArea = ref<HTMLElement | null>(null),
  evidenceVisible = ref(false),
  evidence = ref<EvidenceResponseShape | null>(null),
  evidenceGraph = ref<EvidenceGraphResponseShape | null>(null),
  evidenceError = ref(""),
  evidenceGraphError = ref(""),
  evidenceLoading = ref(false),
  evidenceGraph = ref<EvidenceGraphShape | null>(null),
  evidenceGraphError = ref(""),
  evidenceGraphLoading = ref(false),
  evidenceMessage = ref<Message | null>(null),
  evidenceChoices = ref<string[]>([]),
  selectedEvidenceExecution = ref("");
const pageController = new AbortController();
const history = reactive(new MessageHistory(cursor => {
  const params = new URLSearchParams({ limit: "50" });
  if (cursor !== null) params.set("before_message_id", cursor);
  return api(`/api/v1/messages/${encodeURIComponent(String(route.params.sessionId))}/load?` + params, {
    signal: pageController.signal,
  });
}));
const messages = computed(() => history.items);
const initialLoading = ref(true);
const sendBlocked = computed(() => initialLoading.value || !!loadError.value || running.value ||
  stopping.value || recovering.value || recoveryPending.value);
const metadataRequests = new RequestGeneration();
const evidenceRequests = new RequestGeneration();
let evidenceController: AbortController | null = null;
const evidenceView = computed(() => evidencePresentation(evidence.value));
const evidenceGraphView = computed(() => evidenceGraphPresentation(evidenceGraph.value));
async function refreshHistory() {
  if (pageController.signal.aborted) return;
  evidenceVisible.value = false; evidence.value = null;
  evidenceGraph.value = null;
  await history.refresh(); invalidateSessionHistory(); await bottom();
}
async function loadOlder() {
  const area = scrollArea.value;
  const previousHeight = area?.scrollHeight || 0, previousTop = area?.scrollTop || 0;
  await history.older(); await nextTick();
  if (area) area.scrollTop = previousTop + area.scrollHeight - previousHeight;
}
let controller: AbortController | null = null;
let remoteStopResultReceived = false;
async function stopReceiving() {
  if (stopping.value || !controller) return;
  stopping.value = true;
  stopNotice.value = "";
  remoteStopResultReceived = false;
  const stopRequest = api(
    `/api/v1/sessions/${encodeURIComponent(String(route.params.sessionId))}/stop`,
    {
      method: "POST",
      body: "{}",
      signal: AbortSignal.any([pageController.signal, AbortSignal.timeout(10000)]),
    },
  );
  controller?.abort();
  announcePolite("正在停止接收并核对远端取消状态");
  try {
    const result = await stopRequest;
    if (pageController.signal.aborted) return;
    remoteStopResultReceived = true;
    recoveryPending.value = result.recovery_required === true;
    stopNotice.value = remoteCancelNotice(
      result.remote_cancel_status,
      result.recovery_required === true,
    );
    announcePolite(stopNotice.value);
  } catch {
    if (pageController.signal.aborted) return;
    remoteStopResultReceived = true;
    stopNotice.value = STOP_RECEIVING_NOTICE;
    announcePolite(STOP_RECEIVING_ANNOUNCEMENT);
    await loadSession();
  } finally {
    stopping.value = false;
  }
}
async function bottom() {
  await nextTick();
  scrollArea.value?.scrollTo({
    top: scrollArea.value.scrollHeight,
    behavior: "smooth",
  });
}
async function loadSession() {
  const request = metadataRequests.begin();
  if (request === null) return;
  loadError.value = "";
  initialLoading.value = true;
  announcePolite("正在读取应用会话");
  try {
    const data = await api(`/api/v1/sessions/${route.params.sessionId}?include_messages=false`, {
      signal: pageController.signal,
    });
    if (!metadataRequests.isCurrent(request)) return;
    if (data.session.app_id !== route.params.appId)
      throw new Error("会话与应用不匹配");
    application.value = data.application;
    recoveryPending.value = Boolean(data.session.active_turn_id);
    await refreshHistory();
    if (pageController.signal.aborted || !metadataRequests.isCurrent(request)) return;
    announcePolite("应用会话已加载");
  } catch (e) {
    if (pageController.signal.aborted || !metadataRequests.isCurrent(request)) return;
    if (isFailClosedStatus(e)) {
      application.value = { suggested_questions: [] };
      evidenceVisible.value = false;
      evidence.value = null;
      evidenceGraph.value = null;
      evidenceError.value = "";
      evidenceGraphError.value = "";
      history.invalidate();
      history.items = [];
      history.cursor = null;
    }
    loadError.value = formatAPIError(e);
    announceAssertive(`应用会话加载失败：${loadError.value}`);
  } finally {
    if (!pageController.signal.aborted && metadataRequests.isCurrent(request)) {
      initialLoading.value = false;
    }
  }
}
const recoveryMessages: Record<string, string> = {
  COMPLETED: "原轮次已完成，请查看会话记录。",
  ABANDONED_BEFORE_EXECUTION: "原轮次在执行前已结束，可以重新提问。",
  NO_PENDING_RECOVERY: "当前没有待恢复的轮次，请查看会话记录。",
};
async function recoverTurn() {
  if (!recoveryPending.value || recovering.value || stopping.value || running.value ||
      pageController.signal.aborted) return;
  recovering.value = true;
  recoveryError.value = "";
  try {
    const result = await api<{ state: string }>(`/api/v1/sessions/${encodeURIComponent(String(route.params.sessionId))}/recover`, {
      method: "POST",
      body: "{}",
      signal: AbortSignal.any([pageController.signal, AbortSignal.timeout(30000)]),
    });
    if (pageController.signal.aborted) return;
    if (!Object.hasOwn(recoveryMessages, result.state)) throw new Error("恢复结果未确认，请稍后重试。");
    await loadSession();
    if (!pageController.signal.aborted && !loadError.value && !recoveryPending.value) {
      recoveryNotice.value = recoveryMessages[result.state];
      error.value = "";
    }
  } catch (e) {
    if (!pageController.signal.aborted) recoveryError.value = formatAPIError(e);
  } finally {
    recovering.value = false;
  }
}
onMounted(loadSession);
function disposePage() {
  metadataRequests.dispose();
  evidenceRequests.dispose();
  pageController.abort();
  evidenceController?.abort();
  evidenceController = null;
  controller?.abort();
  history.invalidate();
}
onBeforeRouteLeave(() => {
  disposePage();
  return true;
});
onBeforeUnmount(disposePage);
watch(evidenceVisible, visible => {
  if (visible) return;
  evidenceRequests.invalidate();
  evidenceController?.abort();
  evidenceController = null;
  evidenceLoading.value = false;
  evidence.value = null;
  evidenceGraph.value = null;
  evidenceError.value = "";
  evidenceGraphError.value = "";
  evidenceMessage.value = null;
  evidenceChoices.value = [];
  selectedEvidenceExecution.value = "";
});
watch(() => history.error, value => {
  if (value) announceAssertive(value);
});
function keydown(e: KeyboardEvent) {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    send();
  }
}
function resultNotice(message: Message) {
  return serviceResultNotice(message.result);
}
async function chooseSuggestion(question: string) {
  draft.value = question;
  await nextTick();
  composerArea.value
    ?.querySelector<HTMLTextAreaElement>("textarea")
    ?.focus();
}
async function send() {
  if (sendBlocked.value || !draft.value.trim()) return;
  const query = draft.value;
  draft.value = "";
  error.value = "";
  stopNotice.value = "";
  recoveryNotice.value = "";
  recoveryError.value = "";
  stopping.value = false;
  remoteStopResultReceived = false;
  running.value = true;
  announcePolite("正在处理问题");
  const runController = new AbortController();
  controller = runController;
  let completed = false;
  try {
    await sendTurn(
      String(route.params.sessionId),
      query,
      (type, data) => {
        if (!pageController.signal.aborted && type === "answer") history.items.push(data);
        if (type === "done" && data?.done === true) completed = true;
      },
      runController.signal,
    );
    if (pageController.signal.aborted) return;
    if (!completed) throw new Error("回答连接已中断，请查看会话记录或恢复原轮次。");
    await refreshHistory();
    announcePolite("回答已完成");
  } catch (e) {
    if ((e as Error).name === "AbortError") {
      if (pageController.signal.aborted) return;
      await refreshHistory();
      if (pageController.signal.aborted) return;
      error.value = "";
      if (!remoteStopResultReceived) {
        stopNotice.value = STOP_RECEIVING_NOTICE;
        announcePolite(STOP_RECEIVING_ANNOUNCEMENT);
      }
    } else {
      if (pageController.signal.aborted) return;
      error.value = formatAPIError(e);
      announceAssertive(error.value);
      await loadSession();
      if (e instanceof APIError && e.status < 500 && !pageController.signal.aborted &&
          !draft.value && !recoveryPending.value && !loadError.value) {
        draft.value = query;
      }
    }
  } finally {
    if (controller === runController) {
      controller = null;
      running.value = false;
    }
  }
}
async function showEvidence(m: Message) {
  const executionIDs = evidenceExecutionIDs(m);
  if (!executionIDs.length) return;
  evidenceMessage.value = m;
  evidenceChoices.value = executionIDs;
  evidenceVisible.value = true;
  await loadEvidenceExecution(executionIDs[0]);
}
async function loadEvidenceExecution(executionId: string) {
  const m = evidenceMessage.value;
  if (!m || !executionId) return;
  const request = evidenceRequests.begin();
  if (request === null) return;
  evidenceController?.abort();
  const currentController = new AbortController();
  evidenceController = currentController;
  selectedEvidenceExecution.value = executionId;
  evidence.value = null;
  evidenceGraph.value = null;
  evidenceError.value = "";
  evidenceGraphError.value = "";
  evidenceLoading.value = true;
  announcePolite("正在读取依据、来源与业务图谱");
  try {
    const [evidenceResult, graphResult] = await Promise.allSettled([
      api(
        prefix +
          `/evidence/${encodeURIComponent(executionId)}?session_id=${route.params.sessionId}&message_id=${m.id}`,
        { signal: currentController.signal },
      ),
      getEvidenceGraph(
        executionId,
        String(route.params.sessionId),
        m.id,
        currentController.signal,
      ),
    ]);
    if (!evidenceRequests.isCurrent(request)) return;
    if (evidenceResult.status === "fulfilled") {
      evidence.value = evidenceResult.value;
    } else if (!currentController.signal.aborted) {
      evidenceError.value = formatAPIError(evidenceResult.reason);
      announceAssertive(evidenceError.value);
    }
    if (graphResult.status === "fulfilled") {
      evidenceGraph.value = graphResult.value;
    } else if (!currentController.signal.aborted) {
      evidenceGraphError.value =
        `业务图谱暂不可用：${formatAPIError(graphResult.reason)}。` +
        "未回退到公开业务接口或演示数据。";
      announceAssertive(evidenceGraphError.value);
    }
    if (
      !currentController.signal.aborted &&
      (evidenceResult.status === "fulfilled" ||
        graphResult.status === "fulfilled")
    ) {
      announcePolite("依据与业务图谱已加载");
    }
  } finally {
    if (evidenceController === currentController) {
      evidenceController = null;
      evidenceLoading.value = false;
    }
  }
}
async function loadEvidenceGraph(
  executionId: string,
  m: Message,
  request: number,
  controller: AbortController,
) {
  evidenceGraphLoading.value = true;
  try {
    const data = await api(
      prefix +
        `/evidence/${encodeURIComponent(executionId)}/graph?session_id=${route.params.sessionId}&message_id=${m.id}`,
      { signal: controller.signal },
    );
    if (!evidenceRequests.isCurrent(request) || controller.signal.aborted) return;
    evidenceGraph.value = data;
  } catch (e) {
    if (controller.signal.aborted || !evidenceRequests.isCurrent(request)) return;
    evidenceGraphError.value = formatAPIError(e);
  } finally {
    if (evidenceRequests.isCurrent(request)) evidenceGraphLoading.value = false;
  }
}
async function copy(text: string) {
  try {
    await navigator.clipboard.writeText(text);
    MessagePlugin.success("已复制");
    announcePolite("回答已复制");
  } catch {
    MessagePlugin.warning("当前环境无法访问剪贴板");
    announceAssertive("当前环境无法访问剪贴板");
  }
}
</script>

<style scoped>
.history-actions { display: flex; gap: 8px; padding: 8px 20px; }
.evidence-graph-nodes { display: grid; gap: 8px; margin-top: 8px; }
.evidence-graph-node { border: 1px solid var(--td-component-stroke, #d9e1e8); border-radius: 8px; padding: 8px 10px; }
.evidence-graph-node code { display: block; margin-top: 3px; overflow-wrap: anywhere; }
.evidence-graph-edges { margin: 6px 0 0; padding-left: 1.1rem; }
.evidence-graph-edges li { margin: 4px 0; overflow-wrap: anywhere; }
.evidence-graph-ref { margin-top: 6px; }
.chat-load-retry { margin: 10px 0; }
.chat-stop-notice {
  display:flex;
  align-items:flex-start;
  gap:10px;
  margin:10px 0;
  padding:12px 14px;
  border:1px solid #f0dfbc;
  border-radius:10px;
  background:#fffaf0;
  color:#6f4b12;
}
.stop-notice-mark {
  display:grid;
  place-items:center;
  width:24px;
  height:24px;
  flex:0 0 24px;
  border-radius:7px;
  background:#fff0cf;
  font-size:9px;
}
.chat-stop-notice > div { flex:1; min-width:0; }
.chat-stop-notice strong,
.chat-stop-notice p { display:block; }
.chat-stop-notice strong { font-size:12px; }
.chat-stop-notice p { margin-top:3px; line-height:1.6; font-size:11px; }
.chat-stop-notice button {
  flex:0 0 auto;
  padding:5px 9px;
  border:1px solid #e3cfa7;
  border-radius:7px;
  background:#fff;
  color:#815d20;
  font-size:11px;
}
.evidence-execution-tabs {
  display:flex;
  flex-wrap:wrap;
  gap:7px;
  margin-bottom:14px;
  padding:8px;
  border:1px solid #e4eaf3;
  border-radius:10px;
  background:#f7f9fc;
}
.evidence-execution-tabs button {
  padding:5px 10px;
  border:1px solid #d8e1ee;
  border-radius:999px;
  background:#fff;
  color:#536079;
  font-size:11px;
  cursor:pointer;
}
.evidence-execution-tabs button[aria-pressed="true"] {
  border-color:#3d6cc4;
  background:#edf3ff;
  color:#244f9d;
  font-weight:600;
}
.evidence-execution-tabs button:focus-visible {
  outline:2px solid #3d6cc4;
  outline-offset:2px;
}
.evidence-graph-section {
  margin-bottom:18px;
  padding:14px;
  border:1px solid #dfe7f2;
  border-radius:12px;
  background:linear-gradient(180deg, #fbfcff 0%, #f6f9fd 100%);
}
.evidence-graph-heading {
  display:flex;
  align-items:flex-start;
  justify-content:space-between;
  gap:12px;
  margin-bottom:12px;
}
.evidence-graph-heading > div {
  min-width:0;
}
.evidence-graph-heading h2 {
  margin:0;
  color:#26354c;
  font-size:14px;
}
.evidence-graph-heading p {
  margin:4px 0 0;
  font-size:11px;
  line-height:1.6;
}
.evidence-graph-heading .badge {
  flex:0 0 auto;
  white-space:nowrap;
}
.evidence-graph-nodes {
  display:grid;
  grid-template-columns:repeat(auto-fit, minmax(180px, 1fr));
  gap:8px;
  max-height:280px;
  overflow:auto;
}
.evidence-graph-nodes article,
.evidence-graph-refs article {
  min-width:0;
  padding:10px 11px;
  border:1px solid #e2e9f3;
  border-radius:9px;
  background:#fff;
  overflow-wrap:anywhere;
}
.evidence-graph-nodes article > span {
  display:block;
  margin-bottom:4px;
  color:#64748b;
  font-size:10px;
  letter-spacing:.04em;
}
.evidence-graph-nodes article > strong {
  display:block;
  color:#26354c;
  font-size:12px;
  line-height:1.55;
}
.evidence-graph-nodes details {
  margin-top:8px;
  border-top:1px solid #edf1f7;
  padding-top:7px;
}
.evidence-graph-nodes summary {
  color:#42639a;
  cursor:pointer;
  font-size:10px;
}
.evidence-graph-nodes dl,
.evidence-graph-refs dl {
  display:grid;
  gap:5px;
  margin:7px 0 0;
}
.evidence-graph-nodes dl > div,
.evidence-graph-refs dl > div {
  display:grid;
  grid-template-columns:minmax(64px, auto) minmax(0, 1fr);
  gap:8px;
}
.evidence-graph-nodes dt,
.evidence-graph-refs dt {
  color:#718096;
  font-size:10px;
}
.evidence-graph-nodes dd,
.evidence-graph-refs dd {
  min-width:0;
  margin:0;
  color:#344054;
  font-size:10px;
  overflow-wrap:anywhere;
}
.evidence-graph-relations,
.evidence-graph-refs {
  margin-top:12px;
  padding-top:11px;
  border-top:1px solid #e3eaf4;
}
.evidence-graph-relations h3,
.evidence-graph-refs h3 {
  margin:0 0 8px;
  color:#40516b;
  font-size:11px;
}
.evidence-graph-relations > div {
  display:grid;
  grid-template-columns:minmax(0, 1fr) auto minmax(0, 1fr);
  align-items:center;
  gap:8px;
  padding:8px 9px;
  border:1px solid #e5ebf4;
  border-radius:8px;
  background:#fff;
  overflow-wrap:anywhere;
}
.evidence-graph-relations > div + div {
  margin-top:6px;
}
.evidence-graph-relations strong {
  min-width:0;
  color:#26354c;
  font-size:10px;
}
.evidence-graph-relations span {
  padding:2px 6px;
  border-radius:999px;
  background:#edf3ff;
  color:#315daa;
  font-size:9px;
  white-space:nowrap;
}
.evidence-graph-refs {
  display:grid;
  gap:7px;
}
.evidence-graph-refs h3 {
  margin-bottom:0;
}
.evidence-graph-refs code {
  display:block;
  color:#315daa;
  font-size:10px;
  overflow-wrap:anywhere;
}
.evidence-section {
  margin-top:18px;
  padding-top:16px;
  border-top:1px solid #e8edf5;
}
.evidence-section h2 {
  margin:0 0 10px;
  font-size:14px;
}
.evidence-dependency-list {
  display:grid;
  gap:8px;
}
.evidence-dependency-list > div {
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:12px;
  padding:9px 11px;
  border:1px solid #e6ebf3;
  border-radius:9px;
  background:#fafbfe;
}
.evidence-dependency-list strong {
  color:#536079;
  font-size:10px;
  letter-spacing:.05em;
}
.evidence-dependency-list code {
  overflow-wrap:anywhere;
  color:#344054;
  font-size:11px;
}
.detail-list code {
  overflow-wrap:anywhere;
}
@media (max-width: 560px) {
  .evidence-graph-heading {
    display:block;
  }
  .evidence-graph-heading .badge {
    display:inline-block;
    margin-top:8px;
  }
  .evidence-graph-nodes {
    grid-template-columns:1fr;
    max-height:240px;
  }
  .evidence-graph-relations > div {
    grid-template-columns:1fr;
    gap:4px;
  }
  .evidence-graph-relations span {
    justify-self:start;
  }
}
.message-result-alert { margin-top:12px; }
</style>
