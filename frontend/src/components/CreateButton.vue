<script setup lang="ts">
import plus from "../assets/icon-create-plus.svg";

defineProps<{ label: string; ariaLabel?: string }>();
</script>

<template>
  <button class="create create-action" type="button" :aria-label="ariaLabel || label">
    <img :src="plus" alt="" />{{ label }}
  </button>
</template>
