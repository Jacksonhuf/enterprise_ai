<script setup lang="ts">
import ClauseBox from "./ClauseBox.vue";
import FieldPicker from "./FieldPicker.vue";
import { nameOf } from "../../workbench";
import { emptyFilter, filterText, opLabels, specs, unary, type Clause, type FieldPath, type Filter, type Ref } from "../../workbenchDraft";

defineProps<{ clause: Clause<Filter>; subject?: Ref }>();
function pick(item: Filter, path: FieldPath, datatype: string) {
  if (item.datatype !== datatype) item.value = "";
  item.field = path;
  item.datatype = datatype;
}
</script>

<template>
  <ClauseBox :clause="clause" :create="emptyFilter" add-label="添加筛选" :kept-text="filterText(clause.kept, nameOf)" :disabled="!subject">
    <template #default="{ item }">
      <div class="wb-row">
        <FieldPicker :spec="specs.metrics" :subject="subject" position="condition" :model-value="item.field" @pick="(p, t) => pick(item, p, t)" />
        <select v-model="item.op" class="wb-input" aria-label="比较符">
          <option v-for="(label, op) in opLabels" :key="op" :value="op">{{ label }}</option>
        </select>
        <template v-if="!unary(item.op)">
          <select v-if="item.op !== 'IN'" v-model="item.mode" class="wb-input" aria-label="取值方式" @change="item.value = ''">
            <option value="value">固定值</option>
            <option value="parameter">查询参数</option>
          </select>
          <select v-if="item.mode === 'value' && item.datatype === 'boolean' && item.op !== 'IN'" v-model="item.value" class="wb-input" aria-label="比较值">
            <option value="">请选择</option><option value="true">是</option><option value="false">否</option>
          </select>
          <input v-else v-model="item.value" class="wb-input wb-grow" aria-label="比较值"
            :type="item.mode === 'value' && item.datatype === 'date' && item.op !== 'IN' ? 'date' : 'text'"
            :placeholder="item.op === 'IN' ? '多个值用逗号分隔' : item.mode === 'parameter' ? '参数名，如 plant' : '比较值'" />
        </template>
      </div>
    </template>
  </ClauseBox>
</template>
