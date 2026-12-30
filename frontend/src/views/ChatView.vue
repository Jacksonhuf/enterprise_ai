<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, credential, formatError, parse } from "../api";
import plus from "../assets/icon-plus.svg";
import sendIcon from "../assets/icon-arrow-up.svg";
import { chatFailure, readAnswer, readHistory, recoveryNotice, type ChatMessage, type Status } from "../chat";
import ExecutionPanel from "../components/chat/ExecutionPanel.vue";

const route = useRoute();
const router = useRouter();
const messages = ref<ChatMessage[]>([]);
const draft = ref("");
const error = ref("");
const failure = ref<Status | null>(null);
const notice = ref("");
const attachOpen = ref(false);
const picker = ref(false);
const attachNote = ref("");
const apps = ref<{ id: string; name: string }[]>([]);
const appId = ref("");
const boundName = ref("");
const welcome = ref("");
const before = ref("");
const busy = ref(false);
const loading = ref(false);
const pending = ref(false);
const blocked = ref(false);
const log = ref<HTMLElement | null>(null);
const sessionId = computed(() => String(route.params.sessionId || ""));
const appName = computed(() => boundName.value || apps.value.find((item) => item.id === appId.value)?.name || "");
let loadSeq = 0;

const path = (prefix: string, suffix = "") => prefix + encodeURIComponent(sessionId.value) + suffix;

async function scrollDown() {
  await nextTick();
  if (log.value) log.value.scrollTop = log.value.scrollHeight;
}

async function readSession(current: number) {
  const data = await api<any>(path("/api/v1/sessions/", "?include_messages=false"));
  if (current !== loadSeq) return;
  pending.value = !!data?.session?.active_turn_id;
  appId.value = data?.application?.app_id || appId.value;
  boundName.value = data?.application?.name || "";
  welcome.value = data?.application?.welcome || "";
}

async function readLatest(current: number) {
  const page = readHistory(await api(path("/api/v1/messages/", "/load")));
  if (current !== loadSeq) return;
  messages.value = page.messages;
  before.value = page.before;
  scrollDown();
}

async function loadEarlier() {
  const current = loadSeq;
  if (!before.value || loading.value) return;
  loading.value = true;
  try {
    const page = readHistory(await api(path("/api/v1/messages/", "/load?before_message_id=" + encodeURIComponent(before.value))));
    if (current !== loadSeq) return;
    const height = log.value?.scrollHeight || 0;
    messages.value = [...page.messages, ...messages.value];
    before.value = page.before;
    await nextTick();
    if (log.value) log.value.scrollTop += log.value.scrollHeight - height;
  } catch (e) {
    if (current === loadSeq) error.value = formatError(e);
  } finally {
    if (current === loadSeq) loading.value = false;
  }
}

async function loadChat() {
  const current = ++loadSeq;
  const question = typeof route.query.q === "string" ? route.query.q : "";
  messages.value = [];
  error.value = notice.value = attachNote.value = draft.value = before.value = boundName.value = welcome.value = "";
  failure.value = null;
  busy.value = pending.value = blocked.value = false;
  loading.value = true;
  appId.value = String(route.params.appId || "");
  try {
    await Promise.all([readSession(current), readLatest(current)]);
  } catch (e) {
    if (current !== loadSeq) return;
    error.value = formatError(e);
    blocked.value = true;
    return;
  } finally {
    if (current === loadSeq) loading.value = false;
  }
  if (!question || current !== loadSeq) return;
  // Drop the question from the address so a reload cannot run it again.
  await router.replace({ query: {} });
  if (current !== loadSeq) return;
  draft.value = question;
  if (!messages.value.length) await send();
}

onMounted(async () => {
  try {
    const data = await api<any>("/api/v1/cognitive/apps");
    const list = Array.isArray(data) ? data : data.items || [];
    apps.value = list.map((item: any) => ({ id: String(item.app_id || item.id), name: String(item.draft?.basic?.name || item.name || item.app_id || item.id) })).filter((item: { id: string }) => item.id);
  } catch {
    apps.value = [];
  }
});

watch(sessionId, (id) => {
  if (id) loadChat();
}, { immediate: true });

function closePops() {
  picker.value = false;
  attachOpen.value = false;
}

async function switchApp(id: string) {
  picker.value = false;
  if (id !== appId.value) await openSession(id);
}

async function openSession(id: string) {
  try {
    const created = await api<{ session_id: string }>("/api/v1/cognitive/apps/" + encodeURIComponent(id) + "/sessions", { method: "POST", body: "{}" });
    await router.push("/chat/" + id + "/" + created.session_id);
  } catch (e) {
    attachNote.value = formatError(e);
  }
}

async function recover() {
  const current = loadSeq;
  if (busy.value) return;
  busy.value = true;
  error.value = notice.value = "";
  failure.value = null;
  try {
    const data = await api<{ state?: string }>(path("/api/v1/sessions/", "/recover"), { method: "POST", body: "{}" });
    if (current !== loadSeq) return;
    notice.value = recoveryNotice(data?.state);
    await Promise.all([readSession(current), readLatest(current)]);
  } catch (e) {
    if (current === loadSeq) error.value = formatError(e);
  } finally {
    if (current === loadSeq) busy.value = false;
  }
}

function onEnter(event: KeyboardEvent) {
  if (event.isComposing) return;
  event.preventDefault();
  send();
}

async function send() {
  const query = draft.value.trim();
  if (!query || busy.value || loading.value || pending.value || blocked.value) return;
  const current = loadSeq;
  error.value = notice.value = attachNote.value = "";
  failure.value = null;
  closePops();
  const asked: ChatMessage = { id: "", role: "user", content: query };
  messages.value.push(asked);
  draft.value = "";
  busy.value = true;
  scrollDown();
  try {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    const token = credential();
    if (token) headers.Authorization = "Bearer " + token;
    const response = await fetch(path("/api/v1/agent-chat/"), { method: "POST", headers, credentials: "same-origin", body: JSON.stringify({ query }) });
    if (!response.ok) await parse(response);
    const answer = readAnswer(await response.text());
    if (!answer) throw new Error("incomplete stream");
    if (current !== loadSeq) return;
    messages.value.push(answer);
  } catch (e) {
    if (current !== loadSeq) return;
    failure.value = chatFailure(e);
    messages.value.pop();
    if (!draft.value) draft.value = query;
    try {
      await readSession(current);
    } catch {
      // Without a confirmed state, offer verification before another send.
      if (current === loadSeq) pending.value = true;
    }
  } finally {
    if (current === loadSeq) {
      busy.value = false;
      scrollDown();
    }
  }
}
</script>

<template>
  <div class="content chat-page" @click.self="closePops">
    <div ref="log" class="chat-log">
      <button v-if="before" type="button" class="exec-link chat-earlier" :disabled="loading" @click="loadEarlier">查看更早的消息</button>
      <p v-if="loading && !messages.length" class="exec-note" role="status">正在读取会话…</p>
      <p v-else-if="welcome && !messages.length && !failure" class="exec-note">{{ welcome }}</p>
      <div v-for="(item, index) in messages" :key="item.id || 'local' + index" class="chat-msg" :class="item.role">
        <strong>{{ item.role === "user" ? "我" : "助手" }}</strong>
        <span v-if="item.content_redacted" class="exec-tag tone-bad chat-redacted">访问受限</span>
        <p class="chat-text">{{ item.content || "服务端已返回，但没有可展示的正文。" }}</p>
        <ExecutionPanel v-if="item.role === 'assistant'" :message="item" :session-id="sessionId" />
      </div>
      <p v-if="busy" class="exec-note" role="status">正在处理，请稍候…</p>
      <div v-if="failure" class="error" role="alert"><span class="exec-tag" :class="'tone-' + failure.tone">{{ failure.label }}</span> {{ failure.detail }}</div>
      <p v-if="error" class="error" role="alert">{{ error }} <button v-if="blocked" type="button" class="exec-link" @click="loadChat">重新读取</button></p>
      <p v-if="notice" class="notice" role="status">{{ notice }}</p>
      <div v-if="pending" class="notice chat-pending">
        <span>这个会话有一次尚未确认结果的执行，核实后才能继续提问。</span>
        <button type="button" class="exec-link" :disabled="busy" @click="recover">核实执行结果</button>
        <button v-if="appId" type="button" class="exec-link" :disabled="busy" @click="openSession(appId)">另开新会话</button>
      </div>
    </div>
    <div class="composer chat-composer">
      <textarea v-model="draft" placeholder="继续提问…" @keydown.enter.exact="onEnter" />
      <div class="composer-bar">
        <button class="attach" type="button" aria-label="添加附件" @click="attachOpen = !attachOpen; picker = false"><img :src="plus" alt="" /></button>
        <button class="mention" type="button" aria-label="指定应用" @click="picker = !picker; attachOpen = false">@</button>
        <span v-if="appName" class="chip">{{ appName }}</span>
        <button class="send" type="button" aria-label="发送" :disabled="busy || pending || blocked" @click="send"><img :src="sendIcon" alt="" /></button>
      </div>
      <div v-if="attachOpen" class="picker-pop">
        <button type="button" @click="attachNote = '当前会话服务未提供附件上传。'; attachOpen = false">上传文件</button>
        <button type="button" @click="attachNote = '当前会话服务未提供图片上传。'; attachOpen = false">上传图片</button>
      </div>
      <div v-if="picker" class="picker-pop">
        <button v-for="item in apps" :key="item.id" type="button" @click="switchApp(item.id)">{{ item.name }}</button>
        <p v-if="!apps.length">没有已授权应用。</p>
      </div>
      <p v-if="attachNote" class="notice">{{ attachNote }}</p>
    </div>
  </div>
</template>
