<template>
  <component :is="inline ? 'section' : AccessibleDrawer" v-bind="drawerProps" :close-on-esc-keydown="inline ? undefined : true" @update:visible="emit('close')">
    <p>{{ isModel ? "模型与版本由 B1 登记和校验。导入的版本进入候选状态。" : "A1 会核对专业对象和责任主体，再登记资产。" }}</p>
    <form class="draft-form" @submit.prevent="submitAuthoring">
      <fieldset :disabled="submitting">
      <h2 v-if="inline">1. 模型与版本</h2>
      <label v-if="!isModel">
        专业对象类型
        <select v-model="kind">
          <option v-for="[value, label] in assetKinds" :key="value" :value="value">{{ label }}</option>
        </select>
      </label>
      <label v-if="isModel || kind === 'B1_MODEL'">
        业务域标识
        <input v-model.trim="domain" required maxlength="64" />
      </label>
      <label>
        {{ isModel ? "模型标识" : "专业对象标识" }}
        <input v-model.trim="objectId" required maxlength="64" />
      </label>
      <template v-if="isModel">
        <label>模型名称<input v-model.trim="modelName" required maxlength="160" /></label>
        <label>版本标识<input v-model.trim="version" required maxlength="64" /></label>
        <h2 v-if="inline">2. 准备 TTL 包</h2>
        <label>TTL 模型文件<input type="file" accept=".ttl" multiple required @change="selectFiles" /></label>
        <p>选择原始 TTL 文件。最多 16 个文件，每个 512 KiB，合计 2 MiB。</p>
        <label>跨业务域目标版本（可选）
          <input v-model.trim="targetVersion" placeholder="业务域/模型标识/版本" maxlength="194" />
        </label>
      </template>
      <template v-else>
        <label>
          责任主体类型
          <select v-model="ownerKind"><option value="USER">用户</option><option value="GROUP">用户组</option></select>
        </label>
        <label>责任主体标识<input v-model.trim="ownerId" required maxlength="160" /></label>
      </template>
      <p v-if="error" role="alert">{{ error }}</p>
      <h2 v-if="inline && receipt">3. 导入结果</h2>
      <p v-if="receipt" role="status">{{ receipt }}</p>
      <ul v-if="checks.length" aria-label="B1 导入校验">
        <li v-for="check in checks" :key="check.stage">第 {{ check.stage }} 级 · {{ check.status }}</li>
      </ul>
      <router-link v-if="versionLink" :to="versionLink">查看模型版本</router-link>
      <div class="header-actions">
        <button type="submit" class="draft-submit" :disabled="!!receipt">{{ isModel ? "导入模型" : "登记资产" }}</button>
        <button type="button" @click="downloadDraft">下载草稿</button>
      </div>
      </fieldset>
    </form>
  </component>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from "vue";
import { api, APIError, prefix } from "../api";
import { ontologyVersionPath, parseOntologyVersion } from "../ontologyVersion";
import AccessibleDrawer from "./AccessibleDrawer.vue";

const props = defineProps<{ mode: "asset" | "model"; inline?: boolean }>();
const emit = defineEmits<{ close: [] }>();
const isModel = computed(() => props.mode === "model");
const title = computed(() => isModel.value ? "导入本体模型" : "登记资产");
const drawerProps = computed(() => props.inline ? {} : {
  visible: true, label: title.value, header: title.value, size: "520px",
  footer: false,
});
const assetKinds = [
  ["B1_MODEL", "业务语义模型"],
  ["B2_TERM", "业务术语"],
  ["B2_METRIC", "业务指标"],
  ["B2_RULE", "业务规则"],
  ["B31_EXPERIENCE", "经验"],
  ["B32_METHOD", "分析方法"],
  ["B33_JUDGMENT", "判断"],
  ["B34_DECISION", "决策逻辑"],
  ["B35_ACTION", "行动知识"],
  ["C1_RESOURCE", "数据资源"],
  ["A5_MAPPING", "映射"],
] as const;
const kind = ref("B1_MODEL");
const domain = ref("");
const objectId = ref("");
const modelName = ref("");
const version = ref("");
const targetVersion = ref("");
const target = computed(() => parseOntologyVersion(targetVersion.value));
const ownerKind = ref("USER");
const ownerId = ref("");
const files = ref<File[]>([]);
const submitting = ref(false);
const receipt = ref("");
const versionLink = ref("");
const checks = ref<{ stage: number; status: string }[]>([]);
const request = new AbortController();
onBeforeUnmount(() => request.abort());
const error = ref("");

function selectFiles(event: Event) {
  const input = event.currentTarget as HTMLInputElement;
  files.value = Array.from(input.files ?? []);
}

function validate() {
  if (!objectId.value || ((isModel.value || kind.value === "B1_MODEL") && !domain.value) ||
      (isModel.value ? !modelName.value || !version.value : !ownerId.value)) {
    error.value = "请填写必填字段。";
    return false;
  }
  if (isModel.value && (!files.value.length || files.value.some(name => !name.name.endsWith(".ttl")))) {
    error.value = "请选择 TTL 模型文件。";
    return false;
  }
  if (isModel.value && targetVersion.value && (!target.value || target.value.domain === domain.value)) {
    error.value = "请填写不同业务域的目标版本，格式为业务域/模型标识/版本。";
    return false;
  }
  error.value = "";
  return true;
}

function assetDetails() {
  return {
    professional_ref: { kind: kind.value, object_id: objectId.value, domain: kind.value === "B1_MODEL" ? domain.value : "" },
    owner: { kind: ownerKind.value, subject: ownerId.value },
  };
}

function modelDetails() {
  return {
    domain: domain.value, model: objectId.value, name: modelName.value, version: version.value,
    ...(target.value ? { targets: [target.value] } : {}),
  };
}

function encodeFile(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1]);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

const authoringErrors: Record<string, string> = {
  AUTHORIZATION_DENIED: "A1/B1 拒绝了当前身份的操作，请核对专业对象及操作权限。",
  UNAVAILABLE: "A1/B1 编制服务暂不可用，表单内容仍保留。",
  MODEL_CONFLICT: "模型标识已存在且名称不同，请核对原模型名称。",
  VERSION_CONFLICT: "该版本已存在且 TTL 内容不同，请选择新的版本标识。",
  VALIDATION_FAILED: "TTL 模型包未通过 B1 校验，请核对内容后使用相同模型标识重试。",
  NOT_FOUND: "未找到指定对象，请核对标识。",
};

async function submitAuthoring() {
  if (submitting.value || receipt.value || !validate()) return;
  if (isModel.value && (files.value.length > 16 ||
      files.value.some(file => !file.size || file.size > 512 * 1024) ||
      files.value.reduce((bytes, file) => bytes + file.size, 0) > 2 * 1024 * 1024)) {
    error.value = "TTL 文件数量或大小超出限制。";
    return;
  }
  submitting.value = true;
  try {
    const model = isModel.value;
    const body = model ? {
      ...modelDetails(),
      members: await Promise.all(files.value.map(async file => ({
        name: file.name, content_base64: await encodeFile(file),
      }))),
    } : assetDetails();
    const result = await api<{ asset_id?: string; technical_status?: string; digest?: string; validation?: { stage: number; status: string }[] }>(
      prefix + "/authoring/" + (model ? "model-imports" : "assets"),
      { method: "POST", body: JSON.stringify(body), signal: request.signal },
    );
    if (model && result.technical_status === "CANDIDATE" && result.digest) {
      receipt.value = "B1 候选版本已保存。包摘要 " + result.digest;
      checks.value = result.validation ?? [];
      versionLink.value = ontologyVersionPath(domain.value, objectId.value, version.value);
    } else if (!model && result.asset_id) {
      receipt.value = "资产已登记。资产标识 " + result.asset_id;
    } else {
      error.value = "服务未确认写入结果，请核对记录后重试。";
    }
  } catch (cause) {
    if (request.signal.aborted) return;
    error.value = cause instanceof APIError
      ? (Object.hasOwn(authoringErrors, cause.code) ? authoringErrors[cause.code] : "操作失败，服务返回 " + cause.code)
      : "无法完成提交，请核对连接及选中的 TTL 文件。";
  } finally {
    submitting.value = false;
  }
}

function downloadDraft() {
  if (!validate()) return;
  const draft = isModel.value
    ? { type: "ontology-model-draft", ...modelDetails(), filenames: files.value.map(file => file.name) }
    : { type: "asset-registration-draft", ...assetDetails() };
  const url = URL.createObjectURL(new Blob([JSON.stringify(draft, null, 2)], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = draft.type + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
</script>

<style scoped>
.draft-form { margin-top: 16px; }
.draft-form fieldset { display: grid; gap: 12px; min-width: 0; padding: 0; border: 0; }
.draft-form label { display: grid; gap: 4px; }
.draft-form input, .draft-form select { width: 100%; min-width: 0; padding: 8px; border: 1px solid #b6c0cf; border-radius: 6px; }
.draft-submit { justify-self: start; padding: 8px 16px; border: 0; border-radius: 6px; background: var(--td-brand-color); color: white; }
</style>
