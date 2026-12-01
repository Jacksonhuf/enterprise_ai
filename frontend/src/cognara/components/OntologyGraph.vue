<template>
  <section class="overview" :aria-busy="loading">
    <form class="graph-controls" @submit.prevent="load">
      <label>按类名称或 IRI 筛选 <input v-model.trim="query" maxlength="160" /></label>
      <button type="submit" :disabled="loading">更新图谱</button>
    </form>
    <p v-if="loading" role="status">正在读取图谱…</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="graph">
      <p role="status">版本共 {{ graph.total_classes }} 个类，匹配 {{ graph.matched_classes }} 个，当前显示 {{ graph.nodes.length }} 个类、{{ graph.edges.length }} 条关系。</p>
      <p v-if="graph.matched_classes > graph.nodes.length || graph.matched_edges > graph.edges.length">画布最多显示 60 个类、120 条关系，可按类筛选查看其他部分。</p>
      <p v-if="!graph.nodes.length">没有匹配的类。</p>
      <template v-else>
        <div class="graph-controls">
          <button type="button" :disabled="zoom <= 0.5" @click="zoom -= 0.25">缩小</button>
          <button type="button" :disabled="zoom >= 2" @click="zoom += 0.25">放大</button>
          <button type="button" @click="zoom = 1">重置缩放</button>
          <span>缩放 {{ zoom * 100 }}%</span>
        </div>
        <p>实线为父类声明，虚线为对象属性投影。可在下方对象与关系列表中查看完整标识。</p>
        <div class="canvas-scroll" tabindex="0" role="region" aria-label="本体全图画布">
          <canvas ref="canvas" aria-hidden="true" :style="{ width: width * zoom + 'px', height: height * zoom + 'px' }" @click="onCanvasClick" />
        </div>
        <details class="graph-details">
          <summary>对象与关系列表</summary>
          <h2>类</h2>
          <ul><li v-for="node in graph.nodes" :key="node.iri">
            <button type="button" @click="emit('open', node.iri)">{{ node.name }}</button>
            <span v-if="node.external"> · 外部占位</span>
            <span v-if="node.name !== node.iri"> · {{ node.iri }}</span>
          </li></ul>
          <h2>关系</h2>
          <ul><li v-for="edge in graph.edges" :key="JSON.stringify(edge)">
            {{ edge.source }} → {{ edge.predicate }} → {{ edge.target }}
            （{{ edge.kind === "DECLARED" ? "声明" : "投影" }}）
          </li></ul>
        </details>
      </template>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue";
import { api, APIError, prefix } from "../api";
import type { OntologyVersionKey } from "../ontologyVersion";

type GraphNode = { iri: string; name: string; external: boolean };
type Graph = {
  nodes: GraphNode[];
  edges: { source: string; predicate: string; target: string; kind: "DECLARED" | "PROJECTION" }[];
  total_classes: number;
  matched_classes: number;
  matched_edges: number;
};
const props = defineProps<{ versionKey: OntologyVersionKey }>();
const emit = defineEmits<{ open: [iri: string]; denied: [] }>();
const query = ref("");
const loading = ref(false);
const error = ref("");
const graph = ref<Graph | null>(null);
const canvas = ref<HTMLCanvasElement | null>(null);
const zoom = ref(1);
const request = new AbortController();
const width = 900;
const height = computed(() => Math.max(240, Math.ceil((graph.value?.nodes.length ?? 0) / 5) * 95 + 40));
const positions = computed(() => new Map(graph.value?.nodes.map((node, index) => [
  node.iri, { x: 90 + index % 5 * 180, y: 70 + Math.floor(index / 5) * 95 },
])));

async function load() {
  if (loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    graph.value = await api<Graph>(prefix + "/authoring/version-graph", {
      method: "POST", body: JSON.stringify({ ...props.versionKey, query: query.value }), signal: request.signal,
    });
    await nextTick();
    draw();
  } catch (cause) {
    if (request.signal.aborted) return;
    graph.value = null;
    if (cause instanceof APIError && [401, 403, 404].includes(cause.status)) emit("denied");
    else error.value = "图谱暂不可用，请重试。";
  } finally {
    loading.value = false;
  }
}
function draw() {
  const element = canvas.value;
  const data = graph.value;
  if (!element || !data) return;
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  element.width = width * ratio;
  element.height = height.value * ratio;
  const ctx = element.getContext("2d");
  if (!ctx) return;
  ctx.scale(ratio, ratio);
  ctx.lineWidth = 1.3;
  for (const edge of data.edges) {
    const from = positions.value.get(edge.source);
    const to = positions.value.get(edge.target);
    if (!from || !to) continue;
    ctx.strokeStyle = edge.kind === "DECLARED" ? "#526889" : "#7653a1";
    ctx.setLineDash(edge.kind === "DECLARED" ? [] : [5, 4]);
    ctx.beginPath();
    if (from === to) {
      ctx.arc(to.x, to.y - 23, 16, 0, Math.PI * 2);
    } else {
      const angle = Math.atan2(to.y - from.y, to.x - from.x);
      const padding = Math.min(73 / Math.max(Math.abs(Math.cos(angle)), 0.001), 17 / Math.max(Math.abs(Math.sin(angle)), 0.001));
      const endX = to.x - padding * Math.cos(angle);
      const endY = to.y - padding * Math.sin(angle);
      ctx.moveTo(from.x, from.y);
      ctx.lineTo(endX, endY);
      for (const offset of [-0.48, 0.48]) {
        ctx.moveTo(endX, endY);
        ctx.lineTo(endX - 8 * Math.cos(angle + offset), endY - 8 * Math.sin(angle + offset));
      }
    }
    ctx.stroke();
  }
  ctx.setLineDash([]);
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.font = "13px sans-serif";
  for (const node of data.nodes) {
    const point = positions.value.get(node.iri);
    if (!point) continue;
    ctx.fillStyle = node.external ? "#f3ebfa" : "#eef3fc";
    ctx.strokeStyle = node.external ? "#8c70ab" : "#6b83ae";
    ctx.fillRect(point.x - 73, point.y - 17, 146, 34);
    ctx.strokeRect(point.x - 73, point.y - 17, 146, 34);
    ctx.fillStyle = "#23314a";
    let label = node.name;
    while (ctx.measureText(label).width > 132) label = label.slice(0, -2) + "…";
    ctx.fillText(label, point.x, point.y);
  }
}
function onCanvasClick(event: MouseEvent) {
  const rect = canvas.value?.getBoundingClientRect();
  if (!rect) return;
  const x = (event.clientX - rect.left) / zoom.value;
  const y = (event.clientY - rect.top) / zoom.value;
  for (const [iri, point] of positions.value) {
    if (Math.abs(x - point.x) <= 73 && Math.abs(y - point.y) <= 17) {
      emit("open", iri);
      return;
    }
  }
}
onMounted(load);
onBeforeUnmount(() => request.abort());
</script>

<style scoped>
.overview { padding: 16px; background: white; }
.graph-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin: 8px 0; }
.graph-controls label { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
input, button { min-width: 0; max-width: 100%; padding: 6px 9px; border: 1px solid #bac6d6; border-radius: 6px; background: white; }
.canvas-scroll { max-width: 100%; overflow: auto; max-height: 65vh; border: 1px solid #d6dfed; background: #f7f9fd; }
canvas { display: block; cursor: pointer; }
.graph-details { margin-top: 12px; overflow-wrap: anywhere; }
</style>
