<script setup lang="ts">
import { computed, ref, watch } from "vue";
import {
  entityDescription,
  entityName,
  objectAttributes,
  localName,
  objectRelations,
  toggleExpanded,
  visibleSlice,
  type GraphEdge,
  type InspectorItem,
  type OntologyEntity,
} from "../ontology";

const props = defineProps<{
  entity: OntologyEntity | null;
  entities: OntologyEntity[];
  edges: GraphEdge[];
  editing?: boolean;
  annotations: Record<string, string>;
}>();
const emit = defineEmits<{ open: [iri: string]; annotate: [id: string, value: string] }>();

const expanded = ref("");
const showAllAttrs = ref(false);
const showAllRels = ref(false);

const attributes = computed(() => (props.entity ? objectAttributes(props.entity.iri, props.entities) : []));
const relations = computed(() => (props.entity ? objectRelations(props.entity.iri, props.entities, props.edges) : []));
const visibleAttrs = computed(() => visibleSlice(attributes.value, showAllAttrs.value));
const visibleRels = computed(() => visibleSlice(relations.value, showAllRels.value));

watch(() => props.entity?.iri, () => {
  expanded.value = "";
  showAllAttrs.value = false;
  showAllRels.value = false;
});

function toggle(item: InspectorItem) {
  expanded.value = toggleExpanded(expanded.value, item.key);
}

function reveal(key: string) {
  if (key.startsWith("attr:") && !visibleAttrs.value.some((item) => item.key === key)) showAllAttrs.value = true;
  if (key.startsWith("rel:") && !visibleRels.value.some((item) => item.key === key)) showAllRels.value = true;
  expanded.value = key;
}

function collapseAttrs() {
  showAllAttrs.value = false;
  if (expanded.value.startsWith("attr:") && !visibleSlice(attributes.value, false).some((item) => item.key === expanded.value)) {
    expanded.value = "";
  }
}

function collapseRels() {
  showAllRels.value = false;
  if (expanded.value.startsWith("rel:") && !visibleSlice(relations.value, false).some((item) => item.key === expanded.value)) {
    expanded.value = "";
  }
}

function annotationOf(id: string) {
  return props.annotations[id] || "";
}

function ownerLabel(iri?: string) {
  const key = iri || props.entity?.iri || "";
  const found = props.entities.find((item) => item.iri === key);
  if (found) return entityName(found);
  if (props.entity && (!iri || iri === props.entity.iri)) return entityName(props.entity);
  return key ? localName(key) : "—";
}

function objectLabel(iri?: string) {
  if (!iri) return "—";
  const found = props.entities.find((item) => item.iri === iri);
  return found ? entityName(found) : localName(iri);
}

function snapshot() {
  return { expanded: expanded.value, showAllAttrs: showAllAttrs.value, showAllRels: showAllRels.value };
}

function restore(state: { expanded?: string; showAllAttrs?: boolean; showAllRels?: boolean }) {
  showAllAttrs.value = Boolean(state.showAllAttrs);
  showAllRels.value = Boolean(state.showAllRels);
  expanded.value = state.expanded || "";
}

defineExpose({ expanded, showAllAttrs, showAllRels, reveal, snapshot, restore });
</script>

<template>
  <section class="panel inspector" aria-label="对象详情">
    <h2>对象详情</h2>
    <div class="inspector-scroll">
      <p v-if="!entity" class="empty">从左侧对象树选择一个对象。</p>
      <template v-else>
        <p class="object-name">{{ entityName(entity) }}</p>
        <p class="iri">{{ localName(entity.iri) }}</p>
        <p>{{ entityDescription(entity) || "服务端未返回业务描述。" }}</p>
        <h3>主要属性 <span>{{ attributes.length }}</span></h3>
        <p v-if="!attributes.length" class="empty">当前对象没有可展示的属性。</p>
        <template v-for="item in visibleAttrs" :key="item.key">
          <button class="inspector-row" type="button" :aria-expanded="expanded === item.key" @click="toggle(item)">
            <span>{{ item.name }}</span>
            <svg class="chev-mark" viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
              <path :d="expanded === item.key ? 'M4 10l4-4 4 4' : 'M4 6l4 4 4-4'" />
            </svg>
          </button>
          <div v-if="expanded === item.key" class="inspector-detail">
            <p><small>标识</small>{{ localName(item.iri) }}</p>
            <p><small>业务描述</small>{{ item.description || "暂无说明" }}</p>
            <p><small>所属对象</small>{{ ownerLabel(item.owner || entity.iri) }}</p>
            <p><small>值域</small>{{ item.range ? localName(item.range) : "—" }}</p>
            <p><small>模型标识 / IRI</small>{{ item.iri }}</p>
            <label v-if="editing" class="anno-label">语义标注
              <textarea :value="annotationOf(item.iri)" rows="3" placeholder="输入语义标注" @input="emit('annotate', item.iri, ($event.target as HTMLTextAreaElement).value)" />
            </label>
            <p v-else-if="annotationOf(item.iri)">语义标注：{{ annotationOf(item.iri) }}</p>
          </div>
        </template>
        <button v-if="attributes.length > 4" class="back" type="button" @click="showAllAttrs ? collapseAttrs() : (showAllAttrs = true)">
          {{ showAllAttrs ? "收起属性" : "查看全部属性（" + attributes.length + "）" }}
        </button>
        <h3>业务关系 <span>{{ relations.length }}</span></h3>
        <p v-if="!relations.length" class="empty">当前对象没有可展示的关系。</p>
        <template v-for="item in visibleRels" :key="item.key">
          <button class="inspector-row relation" type="button" :aria-expanded="expanded === item.key" @click="toggle(item)">
            <span class="rel-dir" aria-hidden="true">{{ item.source === entity.iri ? "→" : "←" }}</span>
            <span>
              <strong>{{ item.name }}</strong>
              <small>{{ objectLabel(item.source === entity.iri ? item.target : item.source) }}</small>
            </span>
            <svg class="chev-mark" viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
              <path :d="expanded === item.key ? 'M4 10l4-4 4 4' : 'M4 6l4 4 4-4'" />
            </svg>
          </button>
          <div v-if="expanded === item.key" class="inspector-detail">
            <p><small>关系标识</small>{{ localName(item.iri) }}</p>
            <p><small>业务描述</small>{{ item.description || "暂无说明" }}</p>
            <p><small>所属对象</small>{{ ownerLabel(item.owner || entity.iri) }}</p>
            <p><small>值域</small>{{ item.range ? localName(item.range) : "—" }}</p>
            <p><small>{{ item.source === entity.iri ? "目标对象" : "来源对象" }}</small>{{ objectLabel(item.source === entity.iri ? item.target : item.source) }}</p>
            <p><small>模型标识 / IRI</small>{{ item.iri }}</p>
            <button v-if="item.target" class="back" type="button" @click="emit('open', item.target)">查看目标对象</button>
            <button v-if="item.source && item.source !== entity.iri" class="back" type="button" @click="emit('open', item.source)">查看来源对象</button>
            <label v-if="editing" class="anno-label">语义标注
              <textarea :value="annotationOf(item.iri)" rows="3" placeholder="输入语义标注" @input="emit('annotate', item.iri, ($event.target as HTMLTextAreaElement).value)" />
            </label>
            <p v-else-if="annotationOf(item.iri)">语义标注：{{ annotationOf(item.iri) }}</p>
          </div>
        </template>
        <button v-if="relations.length > 4" class="back" type="button" @click="showAllRels ? collapseRels() : (showAllRels = true)">
          {{ showAllRels ? "收起关系" : "查看全部关系（" + relations.length + "）" }}
        </button>
        <h3>模型标识 / IRI</h3>
        <p class="iri">{{ entity.iri }}</p>
        <label v-if="editing" class="anno-label">语义标注
          <textarea :value="annotationOf(entity.iri)" rows="3" placeholder="输入语义标注" @input="emit('annotate', entity.iri, ($event.target as HTMLTextAreaElement).value)" />
        </label>
        <p v-else-if="annotationOf(entity.iri)">语义标注：{{ annotationOf(entity.iri) }}</p>
      </template>
    </div>
  </section>
</template>
