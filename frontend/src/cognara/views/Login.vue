<template>
  <div class="login-page" :aria-busy="loading">
    <section ref="loginCard" class="login-card">
      <header class="login-brand-row">
        <Brand />
        <span class="login-env">验证环境</span>
      </header>
      <span class="login-eyebrow">企业认知平台</span>
      <h1>登录 Cognara</h1>
      <p class="muted login-subtitle">选择验证身份，进入应用构建、受控对话与治理工作台。</p>
      <t-alert
        theme="info"
        message="当前使用验证账户；未连接企业SSO，不接收真实密码。"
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
    </section>
  </div>
</template>
<script setup lang="ts">
import { Alert as TAlert } from "tdesign-vue-next/es/alert";
import { Button as TButton } from "tdesign-vue-next/es/button";
import { Select as TSelect } from "tdesign-vue-next/es/select";
import { ref, computed, onBeforeUnmount, onMounted, nextTick } from "vue";
import { useRouter } from "vue-router";
import Brand from "../components/Brand.vue";
import { useCognaraAuth } from "../stores/auth";
import { announceAssertive, announcePolite } from "../liveAnnouncements";
const auth = useCognaraAuth(),
  router = useRouter(),
  identity = ref("demo-user"),
  loginCard = ref<HTMLElement | null>(null),
  loading = ref(false),
  error = ref("");
const identities = [
  { label: "张敏 · 普通业务用户", value: "demo-user", mark: "业", description: "使用已发布且获授权的应用，查看会话与证据。" },
  { label: "应用开发者", value: "demo-engineer", mark: "构", description: "配置应用草稿、引用能力并执行发布前检查。" },
  { label: "企业与平台管理员", value: "demo-admin", mark: "管", description: "管理身份、资源授权、审计、运营与平台配置。" },
  { label: "隔离验证账户 · 另一企业", value: "demo-outsider", mark: "隔", description: "验证跨企业隔离，不应看到当前企业业务内容。" },
];
const selectedIdentity = computed(() => identities.find(item => item.value === identity.value) || identities[0]);
let pageActive = true;
onMounted(async () => {
  await nextTick();
  loginCard.value?.querySelector<HTMLInputElement>(".t-select input")?.setAttribute("aria-label", "选择验证身份");
});
onBeforeUnmount(() => { pageActive = false; });
async function login() {
  if (loading.value) return;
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
.login-footnote { text-align:center; }
@media (max-width:520px) {
  .login-page { padding:20px 14px; }
  .login-card { width:100%; padding:28px 22px; }
  .login-brand-row { align-items:flex-start; }
}
</style>
