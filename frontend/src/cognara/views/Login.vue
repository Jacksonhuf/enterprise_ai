<template>
  <div class="login-page" :aria-busy="loading">
    <section ref="loginCard" class="login-card" :aria-busy="checkingMode">
      <header class="login-brand-row">
        <Brand />
        <span class="login-env">{{ envBadge }}</span>
      </header>
      <span class="login-eyebrow">企业认知平台</span>
      <h1>登录 Cognara</h1>

      <template v-if="checkingMode">
        <p class="muted login-subtitle">正在检查当前环境的身份认证模式…</p>
        <div class="login-assurance">
          <span>企业身份校验</span><span>按服务端模式生效</span>
        </div>
      </template>

      <template v-else-if="auth.authMode === 'shared_sso'">
        <p class="muted login-subtitle">
          通过{{ auth.authProviderName || "企业共享身份源" }}认证进入应用构建、受控对话与治理工作台。
        </p>
        <t-alert
          theme="info"
          message="当前已接入企业共享身份源；演示验证账户已禁用。"
        />
        <a
          v-if="auth.ssoLoginUrl"
          class="sso-link-button"
          :href="auth.ssoLoginUrl"
          rel="noopener noreferrer"
          >前往企业单点登录（SSO）</a
        >
        <form v-if="auth.hostLoginEnabled" class="host-login" @submit.prevent="submitHostLogin">
          <label>邮箱 <input v-model.trim="email" type="email" autocomplete="email" required /></label>
          <label v-if="hostAction !== 'login'">姓名 <input v-model.trim="username" autocomplete="name" required /></label>
          <label>密码 <input v-model="password" type="password" :autocomplete="hostAction === 'login' ? 'current-password' : 'new-password'" required /></label>
          <label v-if="hostAction === 'invite'">邀请令牌 <input v-model.trim="invite" type="password" autocomplete="off" required /></label>
          <t-button type="submit" block theme="primary" :loading="loading" :disabled="loading">
            {{ hostAction === "login" ? "登录" : "注册并登录" }}
          </t-button>
          <div class="host-login-actions">
            <button v-if="hostAction !== 'login'" type="button" :disabled="loading" @click="selectHostAction('login')">返回登录</button>
            <button v-if="registrationMode === 'self_serve' && hostAction !== 'register'" type="button" :disabled="loading" @click="selectHostAction('register')">个人注册</button>
            <button v-if="['self_serve', 'invite_register'].includes(registrationMode) && hostAction !== 'invite'" type="button" :disabled="loading" @click="selectHostAction('invite')">接受邀请</button>
          </div>
        </form>
        <details v-if="auth.hostLoginEnabled">
          <summary>使用共享身份令牌</summary>
          <label class="field-label" for="host-shared-token">共享身份令牌（Bearer JWT）</label>
          <input id="host-shared-token" v-model="sharedToken" type="password" autocomplete="off" class="shared-token-input" @keydown.enter.prevent="loginWithSharedToken" />
          <t-button :disabled="loading || !sharedToken.trim()" @click="loginWithSharedToken">使用共享身份登录</t-button>
        </details>
        <template v-else-if="!auth.ssoLoginUrl">
        <label class="field-label" for="shared-identity-token">共享身份令牌（Bearer JWT）</label>
        <input
          id="shared-identity-token"
          v-model="sharedToken"
          class="shared-token-input"
          type="password"
          autocomplete="off"
          placeholder="粘贴企业身份源签发的访问令牌"
          @keydown.enter.prevent="loginWithSharedToken"
        />
        <t-button
          block
          theme="primary"
          :loading="loading"
          :disabled="loading || !sharedToken.trim()"
          @click="loginWithSharedToken"
          >使用共享身份登录</t-button
        >
        </template>
        <t-alert v-if="error" theme="error" aria-live="off" :message="error" />
        <div class="login-assurance">
          <span>共享身份源</span><span>按租户与用户组授权</span><span>退出即撤销</span>
        </div>
        <p class="login-footnote">令牌仅存于当前浏览器会话，退出时将向服务端申请撤销并清理本地缓存。</p>
      </template>

      <template v-else-if="auth.authMode === 'demo'">
        <p class="muted login-subtitle">选择验证身份，进入应用构建、受控对话与治理工作台。</p>
        <t-alert
          theme="info"
          message="当前使用本地验证账户；未连接企业SSO，不接收真实密码。"
        /><label class="field-label">选择验证身份</label
        ><t-select
          v-model="identity"
          :options="identities"
          aria-label="选择验证身份"
          @enter="login"
        />
        <div class="identity-preview">
          <span class="identity-avatar" aria-hidden="true">{{ selectedIdentity.mark }}</span>
          <div>
            <strong>{{ selectedIdentity.label }}</strong>
            <p>{{ selectedIdentity.description }}</p>
          </div>
        </div>
        <t-alert v-if="error" theme="error" aria-live="off" :message="error" /><t-button
          block
          theme="primary"
          :loading="loading"
          :disabled="loading"
          @click="login"
          >进入验证工作台</t-button
        >
        <div class="login-assurance">
          <span>本地验证</span><span>合成业务数据</span><span>不接收生产凭据</span>
        </div>
        <p class="login-footnote">运行服务只监听本机。请勿在此输入生产凭据。</p>
      </template>

      <template v-else>
        <p class="muted login-subtitle">当前环境尚未配置可用的企业身份认证源，已按安全策略拒绝登录。</p>
        <t-alert
          theme="error"
          aria-live="off"
          :message="error || auth.authModeError || '未配置共享身份源且已禁用本地验证账户，请联系平台管理员。'"
        />
        <t-button
          block
          theme="default"
          :loading="loading || checkingMode"
          :disabled="loading || checkingMode"
          @click="checkMode"
          >重新检测身份模式</t-button
        >
        <div class="login-assurance">
          <span>默认拒绝</span><span>未回退演示账户</span>
        </div>
        <p class="login-footnote">生产环境不会自动展示本地演示账户列表。</p>
      </template>
    </section>
  </div>
</template>
<script setup lang="ts">
import { Alert as TAlert } from "tdesign-vue-next/es/alert";
import { Button as TButton } from "tdesign-vue-next/es/button";
import { Input as TInput } from "tdesign-vue-next/es/input";
import { Select as TSelect } from "tdesign-vue-next/es/select";
import { ref, computed, onBeforeUnmount, onMounted, nextTick, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  APIError,
  credentialVersion,
  formatAPIError,
  hostAuthRecoveryAction,
  hostAuthRequest,
} from "../api";
import Brand from "../components/Brand.vue";
import { useCognaraAuth } from "../stores/auth";
import { announceAssertive, announcePolite } from "../liveAnnouncements";
const auth = useCognaraAuth(),
  router = useRouter(),
  route = useRoute(),
  identity = ref("demo-user"),
  sharedToken = ref(""),
  loginCard = ref<HTMLElement | null>(null),
  checkingMode = ref(true),
  loading = ref(false),
  error = ref("");
const email = ref(""), username = ref(""), password = ref(""), invite = ref("");
const registrationMode = ref("");
const hostAction = ref<"login" | "register" | "invite">("login");
function selectHostAction(action: typeof hostAction.value) {
  hostAction.value = action;
  password.value = "";
  invite.value = "";
  error.value = "";
}
async function submitHostLogin() {
  if (loading.value || !auth.hostLoginEnabled) return;
  const epoch = credentialVersion();
  const credentials = { email: email.value, password: password.value };
  loading.value = true;
  error.value = "";
  try {
    if (hostAction.value === "register") {
      await hostAuthRequest("register", { ...credentials, username: username.value });
    }
    if (!pageActive || epoch !== credentialVersion()) return;
    const session = hostAction.value === "invite"
      ? await hostAuthRequest<{token: string; refresh_token: string}>("register-by-invite", { ...credentials, username: username.value, token: invite.value })
      : await hostAuthRequest<{token: string; refresh_token: string}>("login", credentials);
    if (!pageActive || epoch !== credentialVersion()) return;
    if (!session.token || !session.refresh_token) throw new Error("登录会话无效");
    await auth.loginWithToken(session.token, session.refresh_token);
    if (pageActive) await router.push("/apps");
  } catch (e) {
    if (e instanceof APIError && hostAuthRecoveryAction(e) === "login") {
      hostAction.value = "login";
      password.value = "";
    }
    if (pageActive) {
      error.value = formatAPIError(e);
      announceAssertive(error.value);
    }
  } finally {
    if (pageActive) loading.value = false;
    password.value = "";
    invite.value = "";
  }
}
const identities = [
  { label: "张敏 · 普通业务用户", value: "demo-user", mark: "业", description: "使用已发布且获授权的应用，查看会话与证据。" },
  { label: "应用开发者", value: "demo-engineer", mark: "构", description: "配置应用草稿、引用能力并执行发布前检查。" },
  { label: "企业与平台管理员", value: "demo-admin", mark: "管", description: "管理身份、资源授权、审计、运营与平台配置。" },
  { label: "隔离验证账户 · 另一企业", value: "demo-outsider", mark: "隔", description: "验证跨企业隔离，不应看到当前企业业务内容。" },
];
const selectedIdentity = computed(() => identities.find(item => item.value === identity.value) || identities[0]);
const envBadge = computed(() =>
  auth.authMode === "shared_sso"
    ? "共享身份"
    : auth.authMode === "demo"
      ? "验证环境"
      : "未配置认证",
);
let pageActive = true;
async function syncDemoSelectLabel() {
  await nextTick();
  loginCard.value?.querySelector<HTMLInputElement>(".t-select input")?.setAttribute("aria-label", "选择验证身份");
}
async function checkMode() {
  checkingMode.value = true;
  error.value = "";
  try {
    await auth.loadAuthMode();
    if (auth.hostLoginEnabled) {
      const config = await hostAuthRequest<{ registration_mode: string }>("config").catch(() => null);
      registrationMode.value = config?.registration_mode || "";
    }
  } catch (e) {
    if (pageActive) {
      error.value = (e as Error).message || "无法获取身份认证模式";
      announceAssertive(error.value);
    }
  } finally {
    if (pageActive) {
      checkingMode.value = false;
      if (auth.authMode === "demo") await syncDemoSelectLabel();
    }
  }
}
watch(() => auth.authMode, async (mode) => {
  if (mode === "demo" && pageActive) await syncDemoSelectLabel();
});
onMounted(async () => {
  const inviteToken = route.path === "/register" && typeof route.query.token === "string" ? route.query.token : "";
  if (inviteToken) await router.replace("/login");
  await checkMode();
  const callbackError = typeof route.query.auth_error === "string" ? route.query.auth_error : "";
  if (pageActive && callbackError) {
    error.value =
      callbackError === "IDENTITY_PROVIDER_UNAVAILABLE"
        ? "身份提供方暂时不可用，请稍后重试。"
        : callbackError === "IDENTITY_NOT_ALLOWED"
          ? "当前身份未获准登录本系统。"
          : "单点登录未完成，请重新登录。";
    announceAssertive(error.value);
  }
  if (pageActive && auth.hostLoginEnabled && inviteToken &&
      ["self_serve", "invite_register"].includes(registrationMode.value)) {
    selectHostAction("invite");
    invite.value = inviteToken;
  }
});
onBeforeUnmount(() => { pageActive = false; });
async function login() {
  if (loading.value || auth.authMode !== "demo") return;
  loading.value = true;
  error.value = "";
  announcePolite("正在验证身份");
  try {
    await auth.login(identity.value);
    if (!pageActive) return;
    router.push("/apps");
  } catch (e) {
    if (pageActive) {
      error.value = (e as Error).message;
      announceAssertive(error.value);
    }
  } finally {
    if (pageActive) loading.value = false;
  }
}
async function loginWithSharedToken() {
  if (loading.value || auth.authMode !== "shared_sso") return;
  const token = sharedToken.value.trim();
  if (!token) {
    error.value = "请输入企业身份令牌";
    announceAssertive(error.value);
    return;
  }
  loading.value = true;
  error.value = "";
  announcePolite("正在校验企业身份令牌");
  try {
    await auth.loginWithToken(token);
    if (!pageActive) return;
    sharedToken.value = "";
    router.push("/apps");
  } catch (e) {
    if (pageActive) {
      error.value = (e as Error).message;
      announceAssertive(error.value);
    }
  } finally {
    if (pageActive) loading.value = false;
  }
}
</script>

<style scoped>
.login-card {
  position:relative;
  overflow:hidden;
  background:linear-gradient(180deg,#fff 0%,#fcfdff 100%);
  border-color:#dfe5f0;
  box-shadow:0 28px 80px rgba(31,50,92,.12);
}
.login-card::before {
  content:"";
  position:absolute;
  inset:0 0 auto;
  height:4px;
  background:linear-gradient(90deg,#3154c7,#7b9aef,#b8c9fa);
}
.login-brand-row {
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:16px;
  margin-bottom:30px;
}
.login-brand-row :deep(.brand) { margin-bottom:0; }
.login-env {
  padding:4px 9px;
  border-radius:999px;
  background:#eef3ff;
  color:#3154c7;
  font-size:11px;
  font-weight:600;
}
.login-eyebrow {
  display:block;
  margin-bottom:5px;
  color:#6d7788;
  font-size:10px;
  font-weight:700;
  letter-spacing:.08em;
  text-transform:uppercase;
}
.login-subtitle { line-height:1.7; }
.sso-link-button {
  display:block;
  margin:0 0 16px;
  padding:10px 14px;
  border:1px solid #c9d6f6;
  border-radius:8px;
  background:#f4f7ff;
  color:#3154c7;
  font-size:13px;
  font-weight:600;
  text-align:center;
  text-decoration:none;
}
.sso-link-button:hover {
  background:#eaf0ff;
}
.shared-token-input {
  display:block;
  width:100%;
  box-sizing:border-box;
  height:36px;
  margin:0 0 16px;
  padding:0 12px;
  border:1px solid #d5dce8;
  border-radius:6px;
  background:#fff;
  color:#1f2937;
  font-size:13px;
  outline:none;
  transition:border-color .15s ease,box-shadow .15s ease;
}
.shared-token-input:focus-visible {
  border-color:#3154c7;
  box-shadow:0 0 0 2px rgba(49,84,199,.18);
}
.identity-preview {
  display:flex;
  align-items:flex-start;
  gap:11px;
  margin:-8px 0 20px;
  padding:13px;
  border:1px solid #e3e8f1;
  border-radius:10px;
  background:#fafbfe;
}
.identity-avatar {
  display:grid;
  place-items:center;
  width:32px;
  height:32px;
  flex:0 0 32px;
  border-radius:9px;
  background:#eaf0ff;
  color:#3154c7;
  font-size:11px;
  font-weight:700;
}
.identity-preview strong,
.identity-preview p { display:block; }
.identity-preview strong { font-size:13px; }
.identity-preview p { margin:4px 0 0; color:#6d7788; font-size:11px; line-height:1.55; }
.login-assurance {
  display:flex;
  flex-wrap:wrap;
  justify-content:center;
  gap:6px;
  margin-top:18px;
}
.login-assurance span {
  padding:3px 7px;
  border-radius:999px;
  background:#f3f5f8;
  color:#6d7788;
  font-size:10px;
}
.host-login { display: grid; gap: 12px; margin: 12px 0; }
.host-login label { display: grid; gap: 4px; }
.host-login input { width: 100%; box-sizing: border-box; padding: 8px; border: 1px solid #aab5c4; border-radius: 6px; }
.host-login-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.login-footnote { text-align:center; }
@media (max-width:520px) {
  .login-page { padding:20px 14px; }
  .login-card { width:100%; padding:28px 22px; }
  .login-brand-row { align-items:flex-start; }
}
</style>
