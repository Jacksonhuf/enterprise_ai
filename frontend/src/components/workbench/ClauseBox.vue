<script setup lang="ts" generic="T">
import type { Clause } from "../../workbenchDraft";

const props = defineProps<{ clause: Clause<T>; create: () => T; addLabel?: string; keptText?: string; disabled?: boolean }>();
function setOp(op: string) {
  props.clause.op = op as Clause<T>["op"];
}
</script>

<template>
  <div class="wb-clause">
    <div v-if="clause.kept" class="wb-row">
      <span class="wb-code">{{ keptText || "已保存的组合条件" }}</span>
      <small>该结构在当前页面只读保留。</small>
      <button class="text-link" type="button" @click="clause.kept = undefined">清除</button>
    </div>
    <template v-else>
      <div v-if="clause.items.length" class="wb-row">
        <select class="wb-input" aria-label="组合方式" :value="clause.op" @change="setOp(($event.target as HTMLSelectElement).value)">
          <option value="AND">全部满足（AND）</option>
          <option value="OR">任一满足（OR）</option>
          <option value="NOT" :disabled="clause.items.length > 1">不满足（NOT）</option>
        </select>
      </div>
      <div v-for="(item, i) in clause.items" :key="i" class="wb-item">
        <div class="wb-grow"><slot :item="item" :index="i" /></div>
        <button class="text-link wb-danger" type="button" @click="clause.items.splice(i, 1)">移除</button>
      </div>
      <button v-if="clause.items.length < (clause.op === 'NOT' ? 1 : 16)" class="text-link" type="button" :disabled="disabled" @click="clause.items.push(create())">＋ {{ addLabel || "添加比较" }}</button>
    </template>
  </div>
</template>
