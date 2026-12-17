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
        <div v-if="!replenishmentAnswers.get(m.id)" class="message-content">{{ m.content }}</div>
        <t-alert
          v-if="resultNotice(m)"
          class="message-result-alert"
          :theme="resultNotice(m)?.tone"
          :message="resultNotice(m)?.message"
        />
        <div v-if="m.result?.result?.rows && m.result?.result?.columns && !hiddenStructuredResults.has(m.id)" class="result-card">
          <header v-if="replenishmentAnswers.get(m.id)" class="replenishment-conclusion">
            <h3>结论</h3>
            <p><strong>{{ replenishmentAnswers.get(m.id)?.conclusion }}</strong></p>
            <p v-if="replenishmentAnswers.get(m.id)?.basis">{{ replenishmentAnswers.get(m.id)?.basis }}</p>
          </header>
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
          <footer v-if="replenishmentAnswers.get(m.id)" class="replenishment-limitations">
            <h3>口径与限制</h3>
            <p>{{ replenishmentAnswers.get(m.id)?.limitation }}</p>
            <p
              v-if="replenishmentAnswers.get(m.id)?.contextNote"
              class="replenishment-context-note"
            >
              {{ replenishmentAnswers.get(m.id)?.contextNote }}
            </p>
          </footer>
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
            @click="copy(messageClipboardText(m, replenishmentAnswers.get(m.id)))"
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
        aria-label="选择处理记录"
      >
        <button
          v-for="(executionId, index) in evidenceChoices"
          :key="executionId"
          type="button"
          :aria-pressed="selectedEvidenceExecution === executionId"
          @click="loadEvidenceExecution(executionId)"
        >
          处理 {{ index + 1 }}
        </button>
      </nav><section v-if="evidenceContextNote" class="evidence-section context-scope">
        <h2>本次上下文范围</h2>
        <p>{{ evidenceContextNote }}</p>
      </section><t-loading :loading="evidenceLoading"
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
        <section v-if="businessSteps.length" class="evidence-section business-chain">
          <h2>处理过程</h2>
          <p class="muted">系统按以下步骤形成本次结论，每一步都说明做了什么、为什么做、结果是什么。</p>
          <ol class="business-steps">
            <li v-for="(step, index) in businessSteps" :key="`${index}:${step.title}`">
              <span class="step-index">{{ index + 1 }}</span>
              <div>
                <strong>{{ step.title }}</strong>
                <dl>
                  <div><dt>做了什么</dt><dd>{{ step.action }}</dd></div>
                  <div><dt>为什么做</dt><dd>{{ step.reason }}</dd></div>
                  <div><dt>结果</dt><dd>{{ step.result }}</dd></div>
                </dl>
                <div v-if="evidenceTable && index === businessSteps.length - 1" class="evidence-result-table">
                   <table class="data-table compact">
                     <caption>本次结果明细</caption>
                     <thead><tr><th v-for="(column, columnIndex) in evidenceTable.columns" :key="columnIndex" scope="col">{{ column }}</th></tr></thead>
                     <tbody><tr v-for="(row, rowIndex) in evidenceTable.rows" :key="rowIndex">
                       <td v-for="(cell, cellIndex) in row" :key="cellIndex">{{ cell }}</td>
                     </tr></tbody>
                   </table>
                 </div>
              </div>
            </li>
          </ol>
        </section>
        <t-alert
          v-if="evidenceGraphError"
          theme="error"
          aria-live="off"
          :message="evidenceGraphError"
        /><template v-if="evidence"
          >
          <div class="detail-list">
            <div>
              <span>处理状态</span>
              <strong class="badge" :class="evidenceView.statusTone">{{ evidenceView.status }}</strong>
            </div>
          </div>
          <section v-if="evidenceView.redactions.length" class="evidence-section">
            <h2>脱敏说明</h2>
            <div class="detail-list">
              <div v-for="redaction in evidenceView.redactions" :key="redaction">
                <span>已脱敏</span>
                <p>{{ redaction }}</p>
              </div>
            </div>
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
import { isMetaFollowUp, replenishmentAnswer } from "../replenishmentAnswer";
import { serviceResultNotice } from "../serviceResultNotice";
import {
  remoteCancelNotice,
  STOP_RECEIVING_ANNOUNCEMENT,
  STOP_RECEIVING_NOTICE,
} from "../chatStop";
import {
  evidencePresentation,
  evidenceAnswerTable,
  type EvidenceResponseShape,
} from "../evidencePresentation";
import { evidenceExecutionIDs } from "../evidenceExecutions";
import {
  evidenceGraphPresentation,
  type EvidenceGraphResponseShape,
} from "../evidenceGraphPresentation";
import { businessEvidence } from "../businessEvidence";
const businessEvidenceView = computed(() => businessEvidence(evidence.value, evidenceGraph.value));
function businessText(value: string | null | undefined): string {
  if (!value) return "";
  return String(value)
    .replaceAll("chip-gap-metric", "芯片缺口指标")
    .replaceAll("rule_so1002_replenishment", "补货缺口规则")
    .replace(/^规则\s+/, "")
    .replaceAll("fg_available", "成品可用量")
    .replaceAll("produce_qty", "需生产数量")
    .replaceAll("target_quantity", "目标数量")
    .replaceAll("BOM", "物料清单")
    .replaceAll("available_qty", "可用数量")
    .replaceAll("demand_qty", "需求数量")
    .replaceAll("gap_qty", "缺口数量")
    .replace(/max\(0,\s*需料量\s*[−-]\s*可用量\)/g, "需求数量减去可用数量，不足部分就是缺口")
    .replace(/查询结果\s+返回\s+0\s+行/g, "查询结果：暂无明细")
    .replace(/查询结果\s+返回\s+(\d+)\s+行/g, "查询结果：共 $1 条");
}

function businessMaterialSummary(value: unknown): string {
  const raw = String(value || "");
  const match = raw.match(/版本\s+([^\s·]+)/);
  return match ? raw.slice(0, match.index).trim() : (/^[0-9a-f]{32} · 版本 /.test(raw) ? "本次供应链补货模型" : raw);
}

function businessType(value: string | null | undefined): string {
  const labels: Record<string, string> = {
    "业务对象": "业务资料",
    "业务规则": "业务规则",
    "查询结果": "查询结果",
    "判定依据": "使用的规则",
  };
  return labels[String(value || "")] || String(value || "业务信息");
}

function businessLabel(value: string): string {
  const labels: Record<string, string> = {
    formula: "计算口径",
    limitations: "限制条件",
    demand_qty: "需求数量",
    available_qty: "可用数量",
    gap_qty: "缺口数量",
    order_id: "订单",
    item_id: "物料",
  };
  return labels[value] || value;
}

function ruleContent(node: { properties?: { label: string; value: string }[] }): string {
  const row = (node.properties || []).find((item) => item.label === "规则内容" || item.label === "definition");
  return row?.value || "";
}

function businessCapability(value: string | null | undefined): string {
  const labels: Record<string, string> = {
    BASIC_RULE: "规则判断",
    BASIC_METRIC: "指标计算",
    RELATIONAL_SEMANTIC_QUERY: "数据查询",
    GRAPH_QUERY: "关系查询",
  };
  return labels[String(value || "")] || "业务处理";
}

const businessSteps = computed(() => {
  const steps: { title: string; action: string; reason: string; result: string }[] = [];
  const flow = evidence.value?.business_evidence?.flow;
  if (Array.isArray(flow) && flow.length) {
    return flow.map((step) => ({
      title: String(step.business_step || "业务处理"),
      action: String(step.what || ""),
      reason: String(step.why || ""),
      result: String(step.result || ""),
    }));
  }
  const materials = businessEvidenceView.value.businessMaterials;
  if (materials) steps.push({ title: "读取业务资料", action: "核对订单及其关联的成品、物料清单和库存",
    reason: "确认物料需求和可用库存都对应本次测算的订单", result: materials });
  for (const node of evidenceGraphView.value?.nodes || []) {
    const type = String(node.type || "");
    const content = businessText(node.content);
    if (type.includes("业务对象") && !materials) {
      const label = businessMaterialSummary(content);
      steps.push({ title: "读取业务资料", action: "读取本次业务判断使用的资料和口径",
        reason: "只有先确认本次使用的指标和口径，才能保证算出的缺口和您问的订单口径一致",
        result: /[\u4e00-\u9fff]/.test(label) ? label : "本次记录未提供业务资料名称。" });
    } else if (type.includes("业务规则")) {
      steps.push({ title: "应用业务规则", action: "按本次执行记录所用的规则处理业务数据",
        reason: "确定需求和可用量如何比较，区分算出的缺口与是否补货的决策",
        result: businessEvidenceView.value.ruleResult });
    } else if (type.includes("查询结果")) {
      const empty = /返回\s*0\s*行/.test(String(node.content));
      steps.push({ title: "查询业务数据", action: "读取订单、库存等业务事实",
        reason: "订单和库存是计算缺口的依据；没有事实数据，规则判断无法落地",
        result: empty
          ? "这份记录没有返回数据明细，不能仅凭“0 行”判断库存为零或没有缺口；是否影响结论，需要核对计算实际采用的数据。"
          : `${content}；这些明细作为本次结论的业务事实依据。` });
    }
  }
  if (businessEvidenceView.value.dataSource) {
    steps.push({
      title: "核对数据来源",
      action: "区分订单目标、用于计算的库存和物料用量",
      reason: "区分您指定的目标和计算所用的数据，避免把历史快照误当成实时库存",
      result: businessEvidenceView.value.dataSource,
    });
  }
  if (evidence.value) {
    const result = businessEvidenceView.value.conclusion;
    steps.push({
      title: "形成业务结论",
      action: "汇总业务事实、计算口径和限制条件",
      reason: "对比各物料需求与可用库存，确定哪些物料不足、还缺多少；未核实的数据不能当作补货依据",
      result,
    });
  }
  return steps;
});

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
  evidenceMessage = ref<Message | null>(null),
  evidenceChoices = ref<string[]>([]),
  selectedEvidenceExecution = ref("");
const evidenceTable = computed(() => evidenceAnswerTable(evidence.value, selectedEvidenceExecution.value));
const pageController = new AbortController();
const history = reactive(new MessageHistory(cursor => {
  const params = new URLSearchParams({ limit: "50" });
  if (cursor !== null) params.set("before_message_id", cursor);
  return api(`/api/v1/messages/${encodeURIComponent(String(route.params.sessionId))}/load?` + params, {
    signal: pageController.signal,
  });
}));
const messages = computed(() => history.items);
const replenishmentState = computed(() => {
  const answers = new Map<string, ReturnType<typeof replenishmentAnswer>>();
  const hiddenResults = new Set<string>();
  let lastUserQuestion = "";
  for (const message of messages.value) {
    if (message.role === "user") {
      lastUserQuestion = message.content ?? "";
      continue;
    }
    const answer = replenishmentAnswer(message, lastUserQuestion);
    answers.set(message.id, answer);
    if (
      !answer
      && isMetaFollowUp(lastUserQuestion)
      && message.result?.service_ref?.service_id === "replenishment-gap"
    ) {
      hiddenResults.add(message.id);
    }
  }
  return { answers, hiddenResults };
});
const replenishmentAnswers = computed(() => replenishmentState.value.answers);
const hiddenStructuredResults = computed(() => replenishmentState.value.hiddenResults);
const initialLoading = ref(true);
const sendBlocked = computed(() => initialLoading.value || !!loadError.value || running.value ||
  stopping.value || recovering.value || recoveryPending.value);
const metadataRequests = new RequestGeneration();
const evidenceRequests = new RequestGeneration();
let evidenceController: AbortController | null = null;
const evidenceView = computed(() => evidencePresentation(evidence.value));
const evidenceGraphView = computed(() => evidenceGraphPresentation(evidenceGraph.value));
const evidenceContextNote = computed(() =>
  evidenceMessage.value ? replenishmentAnswer(evidenceMessage.value)?.contextNote ?? "" : "",
);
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
.business-steps { list-style:none; padding:0; margin:10px 0 0; display:grid; gap:10px; }
.business-steps li { display:grid; grid-template-columns:26px 1fr; gap:10px; padding:12px; border:1px solid #e4e7ec; border-radius:10px; background:#fff; }
.step-index { width:24px; height:24px; border-radius:50%; display:grid; place-items:center; background:#eef2ff; color:#3538cd; font-weight:700; font-size:12px; }
.business-steps strong { display:block; font-size:13px; margin-bottom:6px; }
.business-steps dl { margin:0; display:grid; gap:4px; }
.business-steps dl div { display:grid; grid-template-columns:56px 1fr; gap:8px; }
.business-steps dt { color:#667085; font-size:12px; }
.business-steps dd { white-space:pre-line; margin:0; color:#344054; font-size:12px; line-height:1.6; }
.evidence-result-table { margin-top: 12px; max-width: 100%; overflow-x: auto; }
.evidence-result-table caption { text-align: left; font-weight: 600; padding-bottom: 6px; }
.message-result-alert { margin-top:12px; }
.replenishment-context-note {
  margin-top: 8px !important;
  padding: 9px 11px;
  border-left: 3px solid #d97706;
  border-radius: 0 7px 7px 0;
  background: #fff8eb;
  color: #7a4b00;
  font-size: 12.5px;
  white-space: pre-line;
}
.context-scope p {
  margin: 0;
  padding: 10px 12px;
  border-left: 3px solid #d97706;
  border-radius: 0 7px 7px 0;
  background: #fff8eb;
  color: #7a4b00;
  font-size: 12px;
  line-height: 1.65;
  white-space: pre-line;
}
</style>
