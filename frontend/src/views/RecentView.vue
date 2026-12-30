<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api, formatError } from "../api";
import { loadPins, pinKey, savePins } from "../recentPins";

interface RecentItem {
  id: string;
  appId: string;
  title: string;
  pinned: boolean;
}

const router = useRouter();
const items = ref<RecentItem[]>([]);
const error = ref("");
const menu = ref("");
const renameId = ref("");
const renameText = ref("");

async function load() {
  error.value = "";
  try {
    const apps = await api<{ items?: { app_id?: string; id?: string }[] } | { app_id?: string; id?: string }[]>("/api/v1/cognitive/apps");
    const list = Array.isArray(apps) ? apps : apps.items || [];
    const found: RecentItem[] = [];
    const pins = loadPins();
    for (const app of list.slice(0, 8)) {
      const appId = String(app.app_id || app.id || "");
      if (!appId) continue;
      const page = await api<{ items?: { session_id?: string; id?: string; title?: string }[] }>("/api/v1/sessions?app_id=" + encodeURIComponent(appId) + "&limit=20");
      for (const item of page.items || []) {
        const id = String(item.session_id || item.id);
        found.push({ id, appId, title: item.title || "未命名会话", pinned: pins.has(pinKey(appId, id)) });
      }
    }
    items.value = found.sort((a, b) => Number(b.pinned) - Number(a.pinned));
  } catch (e) {
    error.value = formatError(e);
  }
}

onMounted(load);

function togglePin(item: RecentItem) {
  const pins = loadPins();
  const key = pinKey(item.appId, item.id);
  if (pins.has(key)) pins.delete(key);
  else pins.add(key);
  savePins(pins);
  menu.value = "";
  load();
}

function startRename(item: RecentItem) {
  renameId.value = item.id;
  renameText.value = item.title;
  menu.value = "";
}

async function saveRename(item: RecentItem) {
  error.value = "";
  try {
    await api("/api/v1/sessions/" + encodeURIComponent(item.id), {
      method: "PATCH",
      body: JSON.stringify({ title: renameText.value.trim() || item.title }),
    });
    renameId.value = "";
    await load();
  } catch (e) {
    error.value = formatError(e);
  }
}

async function remove(item: RecentItem) {
  error.value = "";
  menu.value = "";
  if (!window.confirm("确认删除该会话？")) return;
  try {
    await api("/api/v1/sessions/" + encodeURIComponent(item.id), { method: "DELETE" });
    await load();
  } catch (e) {
    error.value = formatError(e);
  }
}
</script>

<template>
  <div class="content">
    <h1>最近</h1>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-else-if="!items.length" class="empty">暂无最近会话。</p>
    <table v-else class="table">
      <thead><tr><th>会话</th><th>操作</th></tr></thead>
      <tbody>
        <tr v-for="item in items" :key="item.appId + item.id">
          <td>
            <span v-if="item.pinned" class="chip">置顶</span>
            <input v-if="renameId === item.id" v-model="renameText" @keyup.enter="saveRename(item)" />
            <span v-else>{{ item.title }}</span>
          </td>
          <td>
            <div class="row-actions">
              <button type="button" @click="router.push('/chat/' + item.appId + '/' + item.id)">打开</button>
              <button type="button" @click="menu = menu === item.id ? '' : item.id">更多</button>
            </div>
            <div v-if="menu === item.id" class="account-menu recent-menu">
              <button type="button" @click="togglePin(item)">{{ item.pinned ? "取消置顶" : "置顶" }}</button>
              <button type="button" @click="startRename(item)">重命名</button>
              <button type="button" @click="remove(item)">删除</button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
