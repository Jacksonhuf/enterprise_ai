<template>
  <section class="center-state">
    <div class="state-card" :class="{ forbidden }">
      <div class="state-code">{{ forbidden ? "403" : "404" }}</div>
      <span class="state-mark" aria-hidden="true">{{ forbidden ? "!" : "?" }}</span>
      <span class="state-eyebrow">{{ forbidden ? "访问受限" : "页面不存在" }}</span>
      <h1>{{ forbidden ? "当前无法访问此功能" : "未找到可访问的内容" }}</h1>
      <p>{{ forbidden ? "请由企业管理员核对角色、资源范围与授权状态。" : "链接可能已变更，或当前范围内无可访问的对象。" }}</p>
      <div class="state-actions">
        <t-button theme="primary" @click="$router.push('/apps')">返回应用</t-button>
        <t-button variant="outline" @click="goBack">返回上一页</t-button>
      </div>
      <div class="state-note">
        {{ forbidden ? "平台不会通过隐藏菜单来判断权限；服务端仍会重新校验。" : "如果链接来自应用或服务详情，可回到对应目录重新查找。" }}
      </div>
    </div>
  </section>
</template>
<script setup lang="ts">
import { Button as TButton } from "tdesign-vue-next/es/button";
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
const route = useRoute(),
  router = useRouter(),
  forbidden = computed(() => route.path === "/forbidden");
function goBack() {
  if (window.history.length > 1) router.back();
  else void router.push("/apps");
}
</script>

<style scoped>
.center-state {
  min-height:calc(100vh - 94px);
  display:grid;
  place-items:center;
  padding:32px 18px;
}
.state-card {
  position:relative;
  width:min(620px,100%);
  padding:46px 34px;
  overflow:hidden;
  border:1px solid #e1e7f1;
  border-radius:18px;
  background:
    radial-gradient(circle at 50% 0,rgba(111,143,232,.12),transparent 50%),
    linear-gradient(180deg,#fff,#fbfcff);
  box-shadow:0 22px 60px rgba(31,50,92,.09);
  text-align:center;
}
.state-code {
  position:absolute;
  right:22px;
  top:14px;
  color:#edf1fa;
  font-size:76px;
  font-weight:800;
  letter-spacing:-.06em;
  line-height:1;
  pointer-events:none;
}
.state-card.forbidden .state-code { color:#fff1ef; }
.state-mark {
  display:grid;
  place-items:center;
  width:58px;
  height:58px;
  margin:0 auto 18px;
  border-radius:18px;
  background:#eef3ff;
  color:#3154c7;
  font-size:25px;
  font-weight:700;
  box-shadow:0 8px 20px rgba(49,84,199,.10);
}
.state-card.forbidden .state-mark {
  background:#fff1ef;
  color:#b42318;
  box-shadow:0 8px 20px rgba(180,35,24,.08);
}
.state-eyebrow {
  display:block;
  color:#6d7788;
  font-size:10px;
  font-weight:700;
  letter-spacing:.08em;
  text-transform:uppercase;
}
.state-card h1 { margin:7px 0 10px; font-size:24px; }
.state-card > p { max-width:430px; margin:0 auto; color:#667085; line-height:1.75; }
.state-actions {
  display:flex;
  justify-content:center;
  flex-wrap:wrap;
  gap:10px;
  margin-top:26px;
}
.state-note {
  margin-top:24px;
  padding-top:18px;
  border-top:1px solid #edf0f4;
  color:#8790a0;
  font-size:11px;
  line-height:1.65;
}
@media (max-width:520px) {
  .state-card { padding:36px 20px; }
  .state-code { right:14px; font-size:60px; }
  .state-actions { flex-direction:column; }
  .state-actions :deep(.t-button) { width:100%; }
}
</style>
