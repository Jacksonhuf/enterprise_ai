<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { formatError } from "../api";
import { authErrorMessage, rememberNext, safeNext } from "../auth";
import { useSession } from "../stores/session";

const session = useSession();
const router = useRouter();
const route = useRoute();
const identity = ref("demo-user");
const email = ref("");
const password = ref("");
const error = ref(authErrorMessage(route.query.auth_error));
const loading = ref(false);

onMounted(async () => {
  try {
    await session.loadMode();
  } catch (e) {
    error.value = formatError(e);
  }
});

async function submit() {
  loading.value = true;
  error.value = "";
  try {
    if (session.mode?.auth_mode === "demo") await session.loginDemo(identity.value);
    else if (session.mode?.host_login_enabled) await session.loginHost(email.value, password.value);
    else if (session.mode?.sso_login_url) {
      rememberNext(route.query.next);
      location.href = session.mode.sso_login_url;
      return;
    } else throw new Error("当前环境未配置登录方式");
    await router.replace(safeNext(route.query.next));
  } catch (e) {
    error.value = formatError(e);
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div class="login">
    <form @submit.prevent="submit">
      <strong>Cognara</strong>
      <p>登录后进入统一会话。</p>
      <label v-if="session.mode?.auth_mode === 'demo'" class="field">验证账户
        <select v-model="identity">
          <option value="demo-user">普通业务用户</option>
          <option value="demo-engineer">应用开发者</option>
          <option value="demo-admin">管理员</option>
          <option value="demo-outsider">另一企业账户</option>
        </select>
      </label>
      <template v-else-if="session.mode?.host_login_enabled">
        <label class="field">邮箱<input v-model="email" type="email" autocomplete="username" /></label>
        <label class="field">密码<input v-model="password" type="password" autocomplete="current-password" /></label>
      </template>
      <p v-else-if="session.mode?.auth_mode === 'shared_sso'">将前往统一登录。</p>
      <p v-if="error" class="error">{{ error }}</p>
      <button class="create" :disabled="loading" type="submit">登录</button>
    </form>
  </div>
</template>
