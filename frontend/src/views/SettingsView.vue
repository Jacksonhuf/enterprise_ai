<script setup lang="ts">
import { useSession } from "../stores/session";

const session = useSession();
</script>

<template>
  <div class="content">
    <h1>设置</h1>
    <section class="sheet settings-sheet">
      <h2>个人设置</h2>
      <div class="settings-row">
        <div class="avatar settings-avatar">{{ (session.user?.name || "用").slice(0, 1) }}</div>
        <div>
          <strong>{{ session.user?.name || "当前账户" }}</strong>
          <p>{{ session.user?.scope || "当前账户" }}</p>
        </div>
      </div>
      <label class="field">界面语言
        <select disabled>
          <option>跟随系统</option>
        </select>
      </label>
      <p class="notice">系统管理页面仍在 #476 待设计。当前只提供个人头像与默认跟随系统的界面语言。</p>
    </section>
  </div>
</template>
