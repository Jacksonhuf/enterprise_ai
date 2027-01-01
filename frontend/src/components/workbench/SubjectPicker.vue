<script setup lang="ts">
import { computed, ref, watch } from "vue";
import ObjectPicker from "../ObjectPicker.vue";
import { explain, isDenied, nameOf, subjects } from "../../workbench";
import { refKey, shortName, type Ref, type Spec } from "../../workbenchDraft";

const props = defineProps<{ spec: Spec; domain: string; label: string; modelValue?: Ref }>();
const emit = defineEmits<{ "update:modelValue": [value: Ref | undefined] }>();
const options = ref<Ref[]>([]);
const error = ref("");
const loading = ref(false);

watch(() => props.domain, async (domain) => {
  options.value = [];
  error.value = "";
  if (!domain) return;
  loading.value = true;
  try {
    const found = await subjects(props.spec, domain);
    if (domain === props.domain) options.value = found;
  } catch (e) {
    error.value = isDenied(e) ? "当前账户没有选择业务对象的权限。" : explain(e);
  } finally {
    loading.value = false;
  }
}, { immediate: true });

const all = computed(() => {
  const current = props.modelValue;
  return current && !options.value.some((o) => refKey(o) === refKey(current)) ? [current, ...options.value] : options.value;
});
const items = computed(() => all.value.map((o) => ({ id: refKey(o), name: nameOf(o), hint: `${shortName(o.iri)} · ${o.version}` })));
const placeholder = computed(() => !props.domain ? "请先选择业务域" : loading.value ? "正在读取…" : items.value.length ? "搜索并选择业务对象" : "当前业务域暂无可选对象");
</script>

<template>
  <div>
    <ObjectPicker :model-value="refKey(modelValue)" :label="label" required :disabled="!domain" :placeholder="placeholder" :items="items"
      @update:model-value="emit('update:modelValue', all.find((o) => refKey(o) === $event))" />
    <p v-if="error" class="wb-error">{{ error }}</p>
  </div>
</template>
