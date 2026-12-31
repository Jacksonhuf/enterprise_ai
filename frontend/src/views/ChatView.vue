<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api, credential, formatError } from "../api";
import { sessionFetch } from "../auth";
import plus from "../assets/icon-plus.svg";
import sendIcon from "../assets/icon-arrow-up.svg";

const route = useRoute();
const messages = ref<{ role: string; text: string }[]>([]);
const draft = ref("");
const error = ref("");
const attachOpen = ref(false);
const picker = ref(false);
const attachNote = ref("");
const apps = ref<{ id: string; name: string }[]>([]);
const appId = ref(String(route.params.appId || ""));
const sessionId = computed(() => String(route.params.sessionId || ""));
let loadSeq = 0;

async function loadChat() {
  const current = ++loadSeq;
  messages.value = [];
  error.value = "";
  attachNote.value = "";
  draft.value = "";
  appId.value = String(route.params.appId || "");
  try {
    const data = await api<any>("/api/v1/messages/" + encodeURIComponent(sessionId.value) + "/load");
    if (current !== loadSeq) return;
    const list = data.messages || data.items || [];
    messages.value = list.map((item: any) => ({ role: item.role || "assistant", text: item.content || item.text || "" }));
  } catch (e) {
    if (current !== loadSeq) return;
    error.value = formatError(e);
  }
  const pending = typeof route.query.q === "string" ? route.query.q : "";
  if (pending && current === loadSeq) {
    draft.value = pending;
    await send();
  }
}

onMounted(async () => {
  try {
    const data = await api<any>("/api/v1/cognitive/apps");
    const list = Array.isArray(data) ? data : data.items || [];
    apps.value = list.map((item: any) => ({ id: String(item.app_id || item.id), name: String(item.name || item.app_id || item.id) })).filter((item: { id: string }) => item.id);
  } catch {
    apps.value = [];
  }
});

watch(() => [route.params.appId, route.params.sessionId, route.query.q], () => {
  loadChat();
}, { immediate: true });

function closePops() {
  picker.value = false;
  attachOpen.value = false;
}

async function send() {
  const query = draft.value.trim();
  if (!query) return;
  error.value = "";
  attachNote.value = "";
  closePops();
  messages.value.push({ role: "user", text: query });
  draft.value = "";
  try {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    const token = credential();
    if (token) headers.Authorization = "Bearer " + token;
    const response = await sessionFetch("/api/v1/agent-chat/" + encodeURIComponent(sessionId.value), {
      method: "POST",
      headers,
      credentials: "same-origin",
      body: JSON.stringify({ query }),
    }, !token);
    if (!response.ok) {
      const data = await response.json();
      throw new Error(data?.error?.message || "运行失败");
    }
    const text = await response.text();
    const chunks = text.split("\n").filter((line) => line.startsWith("data:")).map((line) => line.slice(5).trim()).filter(Boolean);
    const answer = chunks.map((chunk) => {
      try {
        const data = JSON.parse(chunk);
        return data.content || data.text || data.answer || data.delta || "";
      } catch {
        return chunk;
      }
    }).filter(Boolean).join("");
    messages.value.push({ role: "assistant", text: answer || "服务端已返回，但没有可展示的正文。" });
  } catch (e) {
    error.value = formatError(e);
  }
}
</script>

<template>
  <div class="content chat-page" @click.self="closePops">
    <div class="chat-log">
      <div v-for="(item, index) in messages" :key="index" class="chat-msg" :class="item.role">
        <strong>{{ item.role === "user" ? "我" : "助手" }}</strong>
        <p>{{ item.text }}</p>
      </div>
      <p v-if="error" class="error">{{ error }}</p>
    </div>
    <div class="composer chat-composer">
      <textarea v-model="draft" placeholder="继续提问…" @keydown.enter.exact.prevent="send" />
      <div class="composer-bar">
        <button class="attach" type="button" aria-label="添加附件" @click="attachOpen = !attachOpen; picker = false"><img :src="plus" alt="" /></button>
        <button class="mention" type="button" aria-label="指定应用" @click="picker = !picker; attachOpen = false">@</button>
        <button v-if="appId" class="chip" type="button" @click="appId = ''">{{ apps.find((item) => item.id === appId)?.name }} ×</button>
        <button class="send" type="button" aria-label="发送" @click="send"><img :src="sendIcon" alt="" /></button>
      </div>
      <div v-if="attachOpen" class="picker-pop">
        <button type="button" @click="attachNote = '当前会话服务未提供附件上传。'; attachOpen = false">上传文件</button>
        <button type="button" @click="attachNote = '当前会话服务未提供图片上传。'; attachOpen = false">上传图片</button>
      </div>
      <div v-if="picker" class="picker-pop">
        <button v-for="item in apps" :key="item.id" type="button" @click="appId = item.id; picker = false">{{ item.name }}</button>
        <p v-if="!apps.length">没有已授权应用。</p>
      </div>
      <p v-if="attachNote" class="notice">{{ attachNote }}</p>
    </div>
  </div>
</template>
