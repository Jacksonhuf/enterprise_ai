import { defineStore } from "pinia";
import { ref, computed } from "vue";
import {
  api,
  prefix,
  credential,
  credentialVersion,
  formatAPIError,
  setAuthToken,
  setDemoIdentity,
  clearDemoIdentity,
  clearCredentials,
  fetchAuthMode,
  logoutRemote,
  hasHostSession,
} from "../api";
import { supportedTimeZone } from "../dateTime";
import { clearRecentApplications } from "../recentApplications";
import type { AuthModeKind, Principal } from "../types";
import {
  catalogSourceLabel,
  runtimeEnvironmentNotice,
  runtimeEnvironmentTone,
} from "../runtimeStatusPresentation";
export const useCognaraAuth = defineStore("cognara-auth", () => {
  const user = ref<Principal | null>(null);
  const hostMCPEnabled = ref(false);
  const hostKnowledgeEnabled = ref(false);
  const hostModelsEnabled = ref(false);
  const hostLoginEnabled = ref(false);
  const modelsConfigured = ref(false);
  const runtimeMode = ref("");
  const catalogSource = ref("");
  const density = ref<"comfortable" | "compact">("comfortable");
  const language = ref<"zh-CN" | "en-US">("zh-CN");
  const timezone = ref("");
  const preferencesError = ref("");
  const authMode = ref<AuthModeKind>("unconfigured");
  const demoIdentitiesEnabled = ref(false);
  const authProviderName = ref("");
  const ssoLoginUrl = ref("");
  const authModeLoaded = ref(false);
  const authModeError = ref("");
  let preferenceRequest = 0;
  let authModeRequest = 0;
  const environmentNotice = computed(() =>
    runtimeEnvironmentNotice(runtimeMode.value),
  );
  const environmentTone = computed(() =>
    runtimeEnvironmentTone(runtimeMode.value),
  );
  const catalogLabel = computed(() =>
    catalogSourceLabel(catalogSource.value),
  );
  const canBuild = computed(() =>
    ["engineer", "admin"].includes(user.value?.role || ""),
  );
  const isAdmin = computed(() => user.value?.role === "admin");
  let generation = 0;
  function clearState() {
    user.value = null;
    modelsConfigured.value = false;
    hostModelsEnabled.value = false;
    hostKnowledgeEnabled.value = false;
    hostMCPEnabled.value = false;
    runtimeMode.value = "";
    catalogSource.value = "";
    density.value = "comfortable";
    language.value = "zh-CN";
    timezone.value = "";
    preferencesError.value = "";
    preferenceRequest++;
  }
  function active(version: number, identity: number) {
    return generation === version && credentialVersion() === identity;
  }
  async function loadAuthMode() {
    const request = ++authModeRequest;
    authModeError.value = "";
    try {
      const info = await fetchAuthMode();
      if (request !== authModeRequest) return info;
      authMode.value = info.auth_mode;
      hostLoginEnabled.value = info.host_login_enabled === true;
      demoIdentitiesEnabled.value = info.demo_identities_enabled;
      authProviderName.value = info.provider_name;
      ssoLoginUrl.value = info.sso_login_url;
      authModeLoaded.value = true;
      if (info.auth_mode !== "demo") clearDemoIdentity();
      return info;
    } catch (e) {
      if (request === authModeRequest) {
        authMode.value = "unconfigured";
        hostLoginEnabled.value = false;
        demoIdentitiesEnabled.value = false;
        authProviderName.value = "";
        ssoLoginUrl.value = "";
        authModeLoaded.value = true;
        authModeError.value = formatAPIError(e);
      }
      throw e;
    }
  }
  async function load() {
    const version = ++generation, identity = credentialVersion();
    clearState();
    const latest = await api<Principal>(prefix + "/me");
    if (!active(version, identity)) throw new Error("账户已变化，请重新登录");
    const runtime = await api(prefix + "/runtime-status");
    if (!active(version, identity)) throw new Error("账户已变化，请重新登录");
    // Publish both results together; partial initialization must not enable navigation.
    user.value = latest;
    applyRuntime(runtime);
    await refreshPreferences();
    if (!active(version, identity)) throw new Error("账户已变化，请重新登录");
  }
  function applyRuntime(runtime: Record<string, unknown>) {
    modelsConfigured.value = runtime.models_configured === true;
    hostModelsEnabled.value = runtime.host_models_enabled === true;
    hostKnowledgeEnabled.value = runtime.host_knowledge_enabled === true;
    hostMCPEnabled.value = runtime.host_mcp_enabled === true;
    runtimeMode.value = typeof runtime.mode === "string" ? runtime.mode : "";
    catalogSource.value =
      typeof runtime.catalog_source === "string" ? runtime.catalog_source : "";
  }
  async function refreshRuntime() {
    const version = generation, identity = credentialVersion();
    const runtime = await api(prefix + "/runtime-status");
    if (active(version, identity)) applyRuntime(runtime);
  }
  async function refreshPreferences() {
    const current = user.value, version = generation, identity = credentialVersion(), request = ++preferenceRequest;
    if (!current) return;
    const isCurrent = () => active(version, identity) && request === preferenceRequest && user.value?.actor_user_id === current.actor_user_id && user.value?.tenant_id === current.tenant_id;
    try {
      const snapshot = await api(prefix + "/settings/general", { signal: AbortSignal.timeout(5000) });
      if (!isCurrent()) return;
      if (!snapshot.revision || !snapshot.values || typeof snapshot.values !== "object" || Array.isArray(snapshot.values))
        throw new Error("偏好响应无效，请重试");
      density.value = snapshot.values.density === "compact" ? "compact" : "comfortable";
      language.value = snapshot.values.language === "en-US" ? "en-US" : "zh-CN";
      timezone.value = supportedTimeZone(snapshot.values.timezone);
      preferencesError.value = "";
    } catch (e) {
      if (isCurrent()) preferencesError.value = formatAPIError(e);
    }
  }
  async function refreshProfile() {
    const current = user.value, version = generation, identity = credentialVersion();
    if (!current) return;
    const latest = await api<Principal>(prefix + "/me");
    if (active(version, identity) && latest.actor_user_id === current.actor_user_id && latest.tenant_id === current.tenant_id && user.value?.actor_user_id === current.actor_user_id && user.value?.tenant_id === current.tenant_id)
      user.value = latest;
  }
  async function login(id: string) {
    setDemoIdentity(id);
    const pending = load(), version = generation, identity = credentialVersion();
    try { await pending; }
    catch (e) {
      // A failure from an earlier login must not log out the newer account.
      if (active(version, identity)) logout();
      throw e;
    }
  }
  async function loginWithToken(rawToken: string, refreshToken = "") {
    const token = rawToken.trim();
    if (!token) throw new Error("请输入企业身份令牌");
    setAuthToken(token, refreshToken);
    const pending = load(), version = generation, identity = credentialVersion();
    try { await pending; }
    catch (e) {
      if (active(version, identity)) logout();
      throw e;
    }
  }
  function logout() {
    generation++;
    clearCredentials();
    clearRecentApplications();
    clearState();
  }
  async function signOut() {
    const token = credential(), hostSession = hasHostSession();
    logout();
    await logoutRemote(token, hostSession);
  }
  return {
    user,
    modelsConfigured,
    hostModelsEnabled,
    hostKnowledgeEnabled,
    hostMCPEnabled,
    hostLoginEnabled,
    runtimeMode,
    catalogSource,
    environmentNotice,
    environmentTone,
    catalogLabel,
    density,
    language,
    timezone,
    preferencesError,
    authMode,
    demoIdentitiesEnabled,
    authProviderName,
    ssoLoginUrl,
    authModeLoaded,
    authModeError,
    canBuild,
    isAdmin,
    loadAuthMode,
    load,
    refreshPreferences,
    refreshRuntime,
    refreshProfile,
    login,
    loginWithToken,
    logout,
    signOut,
  };
});
