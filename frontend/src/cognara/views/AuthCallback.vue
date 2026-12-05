<template>
  <div class="callback-page" role="status" aria-live="polite">
    <section class="callback-card">
      <Brand />
      <h1>{{ error ? "单点登录未完成" : "正在完成登录" }}</h1>
      <p v-if="!error" class="muted">正在校验登录会话并加载当前账户…</p>
      <t-alert v-else theme="error" :message="error" />
      <router-link v-if="error" class="callback-link" to="/login">返回登录</router-link>
    </section>
  </div>
</template>

<script setup lang="ts">
import { Alert as TAlert } from "tdesign-vue-next/es/alert";
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import Brand from "../components/Brand.vue";
import { formatAPIError } from "../api";
import { useCognaraAuth } from "../stores/auth";

const auth = useCognaraAuth();
const router = useRouter();
const error = ref("");

onMounted(async () => {
  try {
    const mode = await auth.loadAuthMode();
    if (mode.auth_mode !== "shared_sso") {
      throw new Error("当前环境未启用企业单点登录");
    }
    await auth.load();
    await router.replace("/apps");
  } catch (cause) {
    error.value = formatAPIError(cause);
  }
});
</script>

<style scoped>
.callback-page {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 24px;
  background: #f5f7fb;
}
.callback-card {
  width: min(420px, 100%);
  padding: 32px;
  border: 1px solid #dfe5f0;
  border-radius: 14px;
  background: #fff;
  box-shadow: 0 28px 80px rgba(31, 50, 92, .12);
}
.callback-card h1 { margin: 24px 0 12px; font-size: 22px; }
.callback-link { display: inline-block; margin-top: 18px; color: #3154c7; }
</style>
