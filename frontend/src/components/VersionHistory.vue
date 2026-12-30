<script setup lang="ts">
defineProps<{ versions: string[]; current?: string }>();
const emit = defineEmits<{ close: [] }>();
</script>

<template>
  <div class="overlay" @click.self="emit('close')">
    <div class="dialog" role="dialog" aria-label="版本历史">
      <button class="close" type="button" aria-label="关闭" @click="emit('close')">×</button>
      <h2>版本历史</h2>
      <p v-if="!versions.length" class="empty">服务端未返回可访问的其他正式版本。</p>
      <ul v-else class="file-list">
        <li v-for="item in versions" :key="item">{{ item }}<small v-if="item === current">　当前版本</small></li>
      </ul>
    </div>
  </div>
</template>
