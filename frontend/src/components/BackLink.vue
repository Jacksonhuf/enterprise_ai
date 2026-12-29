<script setup lang="ts">
import backIcon from "../assets/icon-back.svg";
import backHover from "../assets/icon-back-hover.svg";
import backPressed from "../assets/icon-back-pressed.svg";

defineProps<{ label: string }>();
const emit = defineEmits<{ go: [] }>();
</script>

<template>
  <button class="back-link" type="button" @click="emit('go')">
    <span class="back-slot" aria-hidden="true">
      <img class="back-idle" :src="backIcon" alt="" />
      <img class="back-hover" :src="backHover" alt="" />
      <img class="back-press" :src="backPressed" alt="" />
    </span>
    {{ label }}
  </button>
</template>
