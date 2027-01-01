<script setup lang="ts">
import { nextTick, ref } from "vue";
import AliasInput from "./AliasInput.vue";
import RefPicker from "./RefPicker.vue";
import { refLabel } from "../../workbench";
import { insertRef, necessityLabels, removeRef, sectionGroups, sectionLabels, sectionPrompts, type Json, type KnowledgeForm, type Ref, type Spec } from "../../workbenchDraft";

const props = defineProps<{ form: KnowledgeForm; spec: Spec; domains: string[]; locked: boolean }>();
const aliases = ref<InstanceType<typeof AliasInput> | null>(null);
const host = ref<HTMLElement | null>(null);
const picking = ref<{ position: string; paragraph: number; index: number; offset: number; drop: number } | null>(null);
let caret = { position: "", paragraph: 0, index: 0, offset: 0 };

const refOf = (id?: string) => props.form.references.find((r) => r.ref_id === id);
const label = (r?: Json) => (!r || r.redacted ? "受限引用" : refLabel(r.target));
const pinned = (r: Json) => r.position === "asset" && r.necessity === "REQUIRED" && props.form.saved.includes(r.ref_id);
const hiddenIn = (position: string) => props.form.references.some((r) => r.redacted && r.position === position);

function track(event: Event, position: string, paragraph: number, index: number) {
  caret = { position, paragraph, index, offset: (event.target as HTMLInputElement).selectionStart ?? 0 };
}
function typed(event: Event, position: string, paragraph: number, index: number) {
  track(event, position, paragraph, index);
  if ((event as InputEvent).data === "@" && !hiddenIn(position)) picking.value = { ...caret, drop: 1 };
}
function open(position: string, paragraph: number) {
  const segments = props.form.sections[position][paragraph];
  const here = caret.position === position && caret.paragraph === paragraph && segments[caret.index]?.text !== undefined;
  const index = here ? caret.index : segments.length - 1;
  const length = (segments[index].text || "").length;
  picking.value = { position, paragraph, index, offset: here ? Math.min(caret.offset, length) : length, drop: 0 };
}
async function pick(target: Ref) {
  const at = picking.value!;
  picking.value = null;
  if (props.form.references.length >= 32) return;
  insertRef(props.form, at.position, at.paragraph, at.index, at.offset, target, at.drop);
  await nextTick();
  host.value?.querySelector<HTMLElement>(`[data-at="${at.position}.${at.paragraph}.${at.index + 2}"]`)?.focus();
}
function dropParagraph(position: string, index: number) {
  const rows = props.form.sections[position];
  for (const s of rows[index]) if (s.ref_id) removeRef(props.form, s.ref_id);
  props.form.sections[position].splice(index, 1);
}
function setDomain(domain: string) {
  for (const r of [...props.form.references]) removeRef(props.form, r.ref_id);
  props.form.domain = domain;
}
defineExpose({ flush: () => aliases.value?.flush() ?? true });
</script>

<template>
  <div ref="host" class="wb-stack">
    <section class="sheet">
      <div class="pair">
        <label class="field">资产名称 <em>*</em><input v-model="form.name" maxlength="160" placeholder="请输入名称" /></label>
        <label class="field">业务域 <em>*</em>
          <select :value="form.domain" :disabled="locked" @change="setDomain(($event.target as HTMLSelectElement).value)">
            <option value="">请选择业务域</option><option v-for="d in domains" :key="d" :value="d">{{ d }}</option>
          </select>
        </label>
      </div>
      <label class="field">定义 <em>*</em><textarea v-model="form.definition" class="wb-short" maxlength="2000" placeholder="用一两句话说明这条知识" /></label>
      <label class="field">摘要（选填）<input v-model="form.summary" maxlength="2000" placeholder="留空时沿用定义" /></label>
      <AliasInput ref="aliases" v-model="form.aliases" :name="form.name" :max="12" />
    </section>

    <section v-for="[title, ...keys] in sectionGroups[form.kind]" :key="title" class="sheet">
      <h2>{{ title }}</h2>
      <div v-for="key in keys" :key="key" class="wb-section">
        <div class="wb-label">{{ sectionLabels[key] }} <em>*</em></div>
        <div v-for="(p, i) in form.sections[key]" :key="i" class="wb-para">
          <div class="wb-inline-edit">
            <template v-for="(s, j) in p" :key="j">
              <span v-if="s.ref_id" class="wb-ref">@{{ label(refOf(s.ref_id)) }}<button v-if="!hiddenIn(key)" type="button" :aria-label="'移除引用 ' + label(refOf(s.ref_id))" @click="removeRef(form, s.ref_id)">×</button></span>
              <textarea v-else v-model="s.text" :data-at="`${key}.${i}.${j}`" :class="{ solo: p.length === 1, tail: j === p.length - 1 }" :rows="p.length === 1 ? 2 : 1" maxlength="2000"
                :aria-label="sectionLabels[key]" :placeholder="p.length === 1 ? sectionPrompts[key] : ''"
                @input="typed($event, key, i, j)" @keyup="track($event, key, i, j)" @click="track($event, key, i, j)" @focus="track($event, key, i, j)" />
            </template>
          </div>
          <div class="wb-row">
            <button class="text-link" type="button" :disabled="!form.domain || hiddenIn(key) || form.references.length >= 32" :aria-label="'在' + sectionLabels[key] + '插入引用'" @mousedown.prevent @click="open(key, i)">@ 插入引用</button>
            <button v-if="form.sections[key].length > 1 && !hiddenIn(key)" class="text-link wb-danger" type="button" @click="dropParagraph(key, i)">删除本段</button>
          </div>
        </div>
        <button v-if="form.sections[key].length < 12" class="text-link" type="button" @click="form.sections[key].push([{ text: '' }])">＋ 添加一段</button>
      </div>
    </section>

    <section v-if="form.references.length" class="sheet">
      <h2>引用说明</h2>
      <div v-for="r in form.references" :key="r.ref_id" class="wb-row wb-inputs">
        <span class="wb-slot">{{ label(r) }} <small>{{ sectionLabels[r.position] || r.position }}</small></span>
        <template v-if="!r.redacted">
          <input v-model="r.purpose" class="wb-input wb-grow" maxlength="500" aria-label="引用用途" placeholder="引用用途" />
          <select v-model="r.necessity" class="wb-input" aria-label="使用要求" :disabled="pinned(r)">
            <option v-for="(text, k) in necessityLabels" :key="k" :value="k">{{ text }}</option>
          </select>
          <input v-if="r.necessity === 'CONDITIONAL'" v-model="r.condition" class="wb-input wb-grow" maxlength="500" aria-label="适用条件" placeholder="适用条件" />
          <button v-if="!hiddenIn(r.position)" class="text-link wb-danger" type="button" @click="removeRef(form, r.ref_id)">移除</button>
        </template>
      </div>
    </section>
    <RefPicker v-if="picking" :spec="spec" :domain="form.domain" :position="picking.position" @pick="pick" @close="picking = null" />
  </div>
</template>
