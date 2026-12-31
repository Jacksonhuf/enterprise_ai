import { defineStore } from "pinia";
import { computed, ref } from "vue";
import {
  api,
  APIError,
  clearCredentials,
  fetchAuthMode,
  setAuthToken,
  setDemoIdentity,
  type AuthModeInfo,
  type Principal,
} from "../api";
import { endSession } from "../auth";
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
    const principal = await api<Principal>("/api/v1/cognitive/me");
    if (!principal?.actor_user_id) throw new APIError(502, "INVALID_RESPONSE", "无法读取当前账户，请稍后重试。");
    user.value = principal;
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

  async function completeSso() {
    // A leftover local credential would hide the cookie session issued by the callback.
    clearCredentials();
    await loadUser();
  }

  async function logout() {
    const token = sessionStorage.getItem("cognara_auth_token") || "";
    const demo = !token && Boolean(localStorage.getItem("cognara_demo_identity"));
    if (!demo) await endSession(token);
    clearCredentials();
    user.value = null;
    ready.value = false;
  }

  return { user, mode, ready, error, build, loadMode, loadUser, loginDemo, loginHost, completeSso, logout };
});
