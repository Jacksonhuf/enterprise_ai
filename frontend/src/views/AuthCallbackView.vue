<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { APIError, formatError } from "../api";
import { takeNext } from "../auth";
import { useSession } from "../stores/session";

const session = useSession();
const router = useRouter();
const error = ref("");
const next = takeNext();

async function finish() {
  error.value = "";
  try {
    await session.completeSso();
    await router.replace(next);
  } catch (e) {
    error.value = e instanceof APIError && e.status === 401 ? "单点登录未完成，请重新登录。" : formatError(e);
  }
}

onMounted(finish);
</script>

<template>
  <div class="login">
    <form role="status" @submit.prevent="router.replace({ path: '/login', query: { next } })">
      <strong>Cognara</strong>
      <p v-if="!error">正在完成登录…</p>
      <template v-else>
        <p class="error">{{ error }}</p>
        <button class="create" type="submit">返回登录</button>
      </template>
    </form>
  </div>
</template>
