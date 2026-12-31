<script setup lang="ts">
import { computed, ref, watch } from "vue";
import TermNamePicker from "../TermNamePicker.vue";
import AliasInput from "./AliasInput.vue";
import SubjectPicker from "./SubjectPicker.vue";
import type { TermSourceItem } from "../../semantic";
import { allPages, explain, isDenied } from "../../workbench";
import { nameSourceKey, refType, refVersion, sameRef, shortName, specs, type Json, type Ref, type TermForm } from "../../workbenchDraft";

const props = defineProps<{ form: TermForm; domains: string[]; locked: boolean; canCheck: boolean }>();
const emit = defineEmits<{ check: [] }>();
const choices = ref<Json[]>([]);
const error = ref("");
const notice = ref("");
const aliases = ref<InstanceType<typeof AliasInput> | null>(null);
const groups: Record<string, TermSourceItem["group"]> = { OBJECT: "对象", PROPERTY: "属性", METRIC: "指标" };

watch(() => props.form.subject, async (subject) => {
  choices.value = [];
  error.value = "";
  if (!subject) return;
  try {
    const page = await allPages("/terms/name-candidates", { domain: props.form.domain, subject });
    if (sameRef(subject, props.form.subject)) choices.value = page.items;
  } catch (e) {
    error.value = isDenied(e) ? "当前账户没有选择名称来源的权限。" : explain(e);
  }
}, { immediate: true });

const items = computed<TermSourceItem[]>(() => choices.value.map((c) => ({
  id: nameSourceKey(c.name_source), name: c.display_name, group: groups[c.name_source.kind] || "对象",
  version: c.name_source.kind === "METRIC" ? "v" + c.version : String(c.version), description: c.source_description,
})));
const picked = computed(() => choices.value.find((c) => nameSourceKey(c.name_source) === nameSourceKey(props.form.name_source)));
const target = computed<Ref | undefined>(() => props.form.name_source && (props.form.name_source.target || props.form.subject));

function setDomain(domain: string) {
  props.form.domain = domain;
  setSubject(undefined);
}
function setSubject(subject: Ref | undefined) {
  if (sameRef(subject, props.form.subject)) return;
  notice.value = props.form.name_source ? "原名称来源已清除，请重新选择并核对定义与别名。" : "";
  props.form.subject = subject;
  props.form.name_source = undefined;
  props.form.name = "";
}
function setSource(key: string) {
  const choice = choices.value.find((c) => nameSourceKey(c.name_source) === key);
  if (!choice) return;
  props.form.name_source = choice.name_source;
  props.form.name = choice.display_name;
  notice.value = "";
}
defineExpose({ flush: () => aliases.value?.flush() ?? true });
</script>

<template>
  <section class="sheet">
    <div class="pair">
      <label class="field">业务域 <em>*</em>
        <select :value="form.domain" :disabled="locked" @change="setDomain(($event.target as HTMLSelectElement).value)">
          <option value="">请选择业务域</option>
          <option v-for="d in domains" :key="d" :value="d">{{ d }}</option>
        </select>
      </label>
      <SubjectPicker :spec="specs.terms" :domain="form.domain" label="相关对象" :model-value="form.subject" @update:model-value="setSubject" />
    </div>
    <TermNamePicker :model-value="nameSourceKey(form.name_source)" :items="items" :disabled="!form.subject" @update:model-value="setSource" />
    <p v-if="error" class="wb-error">{{ error }}</p>
    <small v-if="target" class="source-line">名称来源　{{ refType(target) }} · {{ form.name }}<template v-if="target.iri"> · {{ shortName(target.iri) }}</template> · {{ refVersion(target) }}</small>
    <p v-else-if="form.name" class="warn-inline">原名称「{{ form.name }}」。编辑保存前需补选名称来源。</p>
    <small v-else class="hint">从相关对象、其属性或已生效指标中选择。</small>
    <div v-if="picked?.source_description" class="wb-gap">
      <small class="source-line">来源说明</small>
      <p class="source-desc">{{ picked.source_description }}</p>
    </div>
    <p v-if="notice" class="warn-inline">{{ notice }}</p>
    <label class="field wb-gap">正式定义（选填）<textarea v-model="form.definition" maxlength="2000" placeholder="说明术语的业务含义、适用范围和判断条件。" /></label>
    <AliasInput ref="aliases" v-model="form.aliases" :name="form.name">
      <button v-if="canCheck" class="wb-btn" type="button" :disabled="!form.name_source" @click="aliases?.flush() && emit('check')">检查重复</button>
    </AliasInput>
  </section>
</template>
