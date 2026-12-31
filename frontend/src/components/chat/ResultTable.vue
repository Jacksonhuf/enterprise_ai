<script setup lang="ts">
import type { Table } from "../../chat";
defineProps<{ table: Table; label: string }>();
</script>

<template>
  <div class="exec-table">
    <table :aria-label="label">
      <thead><tr><th v-for="(name, i) in table.columns" :key="i">{{ name }}</th></tr></thead>
      <tbody><tr v-for="(row, i) in table.rows" :key="i"><td v-for="(value, j) in row" :key="j">{{ value }}</td></tr></tbody>
    </table>
  </div>
</template>
