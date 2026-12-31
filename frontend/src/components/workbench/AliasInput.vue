<script setup lang="ts">
import { ref } from "vue";
import { aliasError } from "../../forms";

const props = withDefaults(defineProps<{ modelValue: string[]; name: string; max?: number }>(), { max: 32 });
const emit = defineEmits<{ "update:modelValue": [value: string[]] }>();
const text = ref("");
const error = ref("");

function add() {
  error.value = props.modelValue.length >= props.max ? `最多 ${props.max} 个别名。` : aliasError(props.name, props.modelValue, text.value);
  if (error.value) return;
  emit("update:modelValue", [...props.modelValue, text.value.trim()]);
  text.value = "";
}
defineExpose({ flush: () => (text.value.trim() ? (add(), !error.value) : true) });
</script>

<template>
  <div class="field">
    <span>同义词与别名</span>
    <div v-if="modelValue.length" class="chips">
      <button v-for="item in modelValue" :key="item" class="chip" type="button" :aria-label="'移除别名 ' + item"
        @click="emit('update:modelValue', modelValue.filter((a) => a !== item))">{{ item }} ×</button>
    </div>
    <div class="wb-row wb-full">
      <input v-model="text" class="wb-grow" aria-label="别名" placeholder="输入别名后按回车添加" @keydown.enter.prevent="add" />
      <button class="wb-btn" type="button" @click="add">添加</button>
      <slot />
    </div>
    <p v-if="error" class="wb-error">{{ error }}</p>
  </div>
</template>
