<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api, formatError } from "../api";
import brand from "../assets/brand-mark-lg.svg";
import plus from "../assets/icon-plus.svg";
import sendIcon from "../assets/icon-arrow-up.svg";
import { useSession } from "../stores/session";

const session = useSession();
const router = useRouter();
const text = ref("");
const apps = ref<{ id: string; name: string }[]>([]);
const appId = ref("");
const picker = ref(false);
const attachOpen = ref(false);
const attachNote = ref("");
const error = ref("");

onMounted(async () => {
  try {
    const data = await api<any>("/api/v1/cognitive/apps");
    const list = Array.isArray(data) ? data : data.items || [];
    apps.value = list.map((item: any) => ({ id: String(item.app_id || item.id), name: String(item.draft?.basic?.name || item.name || item.app_id || item.id) })).filter((item: { id: string }) => item.id);
  } catch (e) {
    error.value = formatError(e);
  }
});

function closePops() {
  picker.value = false;
  attachOpen.value = false;
}

async function send() {
  error.value = "";
  attachNote.value = "";
  closePops();
  if (!text.value.trim()) return;
  const chosen = appId.value || apps.value[0]?.id || "";
  if (!chosen) {
    error.value = apps.value.length ? "当前没有可使用的已发布应用。" : error.value || "当前没有可使用的已发布应用。";
    return;
  }
  try {
    const created = await api<{ session_id?: string; id?: string }>("/api/v1/cognitive/apps/" + encodeURIComponent(chosen) + "/sessions", {
      method: "POST",
      body: JSON.stringify({ title: text.value.trim().slice(0, 40) }),
    });
    const sessionId = created.session_id || created.id;
    await router.push({ path: "/chat/" + chosen + "/" + sessionId, query: { q: text.value.trim() } });
  } catch (e) {
    error.value = formatError(e);
  }
}
</script>

<template>
  <div class="content home" @click.self="closePops">
    <div class="home-glow"></div>
    <div class="home-card">
      <img class="hero" :src="brand" alt="" />
      <h1>你好，{{ session.user?.name }}</h1>
      <p>今天想解决什么业务问题？</p>
      <div class="composer">
        <textarea v-model="text" placeholder="输入问题，或描述你想完成的任务…" />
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
      </div>
      <p v-if="attachNote" class="notice">{{ attachNote }}</p>
      <p v-if="error" class="error">{{ error }}</p>
    </div>
  </div>
</template>
