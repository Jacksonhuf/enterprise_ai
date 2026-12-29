import { defineStore } from "pinia";
import { computed, ref } from "vue";
import {
  api,
  clearCredentials,
  fetchAuthMode,
  setAuthToken,
  setDemoIdentity,
  type AuthModeInfo,
  type Principal,
} from "../api";
import { canBuild } from "../nav";

export const useSession = defineStore("session", () => {
  const user = ref<Principal | null>(null);
  const mode = ref<AuthModeInfo | null>(null);
  const ready = ref(false);
  const error = ref("");
  const build = computed(() => canBuild(user.value?.role));

  async function loadMode() {
    mode.value = await fetchAuthMode();
    return mode.value;
  }

  async function loadUser() {
    user.value = await api<Principal>("/api/v1/cognitive/me");
    ready.value = true;
    error.value = "";
    return user.value;
  }

  async function loginDemo(id: string) {
    setDemoIdentity(id);
    await loadUser();
  }

  async function loginHost(email: string, password: string) {
    const response = await fetch("/api/v1/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const data = await response.json();
    if (!response.ok || !data.access_token) {
      throw new Error(data?.error?.message || "登录失败");
    }
    setAuthToken(data.access_token);
    await loadUser();
  }

  async function logout() {
    const token = sessionStorage.getItem("cognara_auth_token") || "";
    clearCredentials();
    user.value = null;
    ready.value = false;
    if (token) {
      await fetch("/api/v1/cognitive/logout", {
        method: "POST",
        headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
        body: "{}",
      }).catch(() => null);
    }
  }

  return { user, mode, ready, error, build, loadMode, loadUser, loginDemo, loginHost, logout };
});
