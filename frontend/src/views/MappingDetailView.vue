<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import PageHeader from "../components/PageHeader.vue";
import { dataError, granted, learnTerms, listResources, listSources, modelInfo, runtimeKey, shapesFor, termName, unknownOutcome } from "../dataApi";
import { actionLabels, intentFor, issueText, mappingKinds, receiptText, releaseActions, releaseLabel, runtimeLabel, scalarLabels, tone } from "../dataWorkbench";
import { returnTarget } from "../listState";
import { call, loadAccess, Writer, type Access } from "../workbench";
import type { Json } from "../workbenchDraft";

const route = useRoute();
const router = useRouter();
const id = String(route.params.id);
const access = ref<Access | null>(null);
const row = ref<Json | null>(null);
const head = ref(0);
const model = ref("");
const key = ref<Json | null>(null);
const runtime = ref<Json | null>(null);
const runtimeError = ref("");
const names = ref<Record<string, string>>({});
const error = ref("");
const flash = ref("");
const bad = ref(false);
const issues = ref<Json[]>([]);
const busy = ref(false);
const asking = ref("");
const plan = ref<Json | null>(null);
const unknown = ref(false);
const writer = new Writer();

const can = (a: string) => granted(access.value, a);
const c = computed<Json>(() => row.value?.candidate || {});
const graph = computed(() => c.value.kind === "PROPERTY_GRAPH");
const of = (kind: string): Json[] => (c.value.items || []).filter((i: Json) => i.kind === kind);
const owner = (item: string) => termName(of("CLASS").find((o) => o.item_id === item)?.iri || item);
const name = (r: string) => names.value[r] || r;
const status = computed(() => (row.value ? releaseLabel(row.value) : ""));
const latest = computed(() => row.value?.revision === head.value);
const actions = computed(() => (row.value ? releaseActions(row.value, runtime.value, can).filter((a) => (a === "REVOKE" ? latest.value : Boolean(key.value) && (latest.value || a === "ENABLE"))) : []));
const owners: Record<string, string> = { START: "起点", END: "终点", EDGE: "关系" };

async function load() {
  error.value = runtimeError.value = "";
  runtime.value = key.value = null;
  try {
    access.value = await loadAccess();
    const top = await call("/mappings/read", { mapping_id: id });
    head.value = top.revision;
    const v = Number(route.query.v);
    row.value = v && v !== top.revision ? await call("/mappings/read", { mapping_id: id, revision: v }) : top;
  } catch (e) {
    row.value = null;
    error.value = dataError(e, "当前账户没有查看该映射的权限。");
    return;
  }
  learnTerms(c.value);
  try {
    model.value = (await modelInfo(c.value.b1)).name || "";
    key.value = await runtimeKey(row.value!);
    if (!graph.value) {
      if (can("c2.read")) runtime.value = await call("/mappings/runtime", key.value);
      else runtimeError.value = "当前账户没有查看运行状态的权限。";
    }
  } catch (e) {
    runtimeError.value = dataError(e, "当前账户没有查看运行状态或本体模型的权限。");
  }
}
onMounted(() => {
  load();
  Promise.all([listSources(), listResources()]).then(([s, r]) => {
    names.value = Object.fromEntries([...s.items.map((x) => [x.source_id, x.title]), ...r.items.map((x) => [x.resource_id, x.title])]);
  }, () => undefined);
});
watch(() => route.query.v, () => { if (route.path.startsWith("/data/mappings/")) load(); });
const show = (v?: number) => router.replace({ query: { ...route.query, v: v && v !== head.value ? String(v) : undefined } });

function say(text: string, failed = false) { flash.value = text; bad.value = failed; }
async function run(work: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true;
  say("");
  issues.value = [];
  try { await work(); } catch (e: any) {
    issues.value = e?.issues || [];
    unknown.value = Boolean(writer.pending);
    say(dataError(e), true);
  } finally { busy.value = false; }
}

const ask = (action: string) => run(async () => {
  plan.value = null;
  if (action !== "REVOKE") {
    const shapes = await shapesFor(c.value.resources);
    const selections = Object.fromEntries(Object.values(shapes).map((s: Json) => [s.resource_id, s.digest]));
    const checked = await call("/mappings/verify", { key: key.value, revision: row.value!.revision, mapping_digest: row.value!.mapping_digest, selections });
    const before = graph.value ? null : (await call("/mappings/runtime", key.value)).before;
    plan.value = { intent: intentFor(action, key.value!, row.value!, checked.expected_generation, before), selections };
  }
  asking.value = action;
});

let sent = "";
async function settle(out: Json) {
  unknown.value = false;
  const r = receiptText(sent, out);
  await load();
  say(r.text, !r.ok);
}
const confirm = () => run(async () => {
  sent = asking.value;
  asking.value = "";
  if (sent === "REVOKE") {
    try {
      await call("/mappings/revoke", { kind: c.value.kind, mapping_id: id, expected_generation: row.value!.formal.generation });
      say("已撤销发布。");
    } catch (e) {
      say(unknownOutcome(e) ? "暂时无法确认结果，已重新读取当前状态。" : dataError(e), true);
    }
    await load();
    return;
  }
  try { await settle(await writer.send("/mappings/execute", plan.value)); } catch (e) { if (!writer.pending) await load(); throw e; }
});
const retry = () => run(async () => settle(await writer.retry()));
const hint: Record<string, string> = {
  PUBLISH_ENABLE: "发布该版本，并生成、验证和启用运行配置。",
  PUBLISH: "只发布该版本，运行配置保持不变。",
  ENABLE: "为已发布版本生成、验证并启用运行配置。",
  PUBLISH_GRAPH: "发布后该图映射即可使用。",
  REVOKE: "撤销后，依赖该映射的指标和查询将无法继续使用。",
};
</script>

<template>
  <div class="form-page">
    <PageHeader back-label="返回" :title="row?.name || '数据映射'" :status="status" :tone="tone(status)" @back="router.push(returnTarget(route.query.from, '/data/mappings'))">
      <button v-if="row && latest && can('a5.revise') && (!graph || c.graph)" class="create edit-action" type="button" @click="router.push({ path: route.path + '/edit', query: { from: route.fullPath } })">编辑</button>
    </PageHeader>
    <div class="form-body">
      <p v-if="error" class="error">{{ error }}　<button class="text-link" type="button" @click="load">重试</button></p>
      <p v-else-if="!row" class="notice">正在读取。</p>
      <template v-else>
        <p class="version-line">
          <select v-if="head > 1" class="wb-input" aria-label="版本" :value="row.revision" @change="show(Number(($event.target as HTMLSelectElement).value))">
            <option v-for="n in head" :key="n" :value="head - n + 1">版本 v{{ head - n + 1 }}{{ n === 1 ? "（最新）" : "" }}</option>
          </select>
          <template v-else>版本 v{{ row.revision }}</template>
          　<span :title="row.mapping_digest">摘要 {{ row.mapping_digest.slice(0, 12) }}</span>
        </p>
        <section class="sheet">
          <h2>基本信息</h2>
          <dl class="wb-dl">
            <dt>标识</dt><dd>{{ id }}</dd>
            <dt>映射类型</dt><dd>{{ mappingKinds[c.kind] }}</dd>
            <dt>本体模型</dt><dd>{{ model || c.b1.model }} · {{ c.b1.version }}（{{ c.b1.domain }}）</dd>
            <dt>数据资源</dt><dd><div v-for="r in c.resources" :key="r.resource_id"><button class="text-link" type="button" @click="router.push({ path: `/data/sources/items/${r.resource_id}`, query: { source: r.source_id, from: route.fullPath } })">{{ name(r.resource_id) }}</button> r{{ r.revision }} · {{ name(r.source_id) }}</div></dd>
            <template v-if="c.description"><dt>说明</dt><dd>{{ c.description }}</dd></template>
          </dl>
        </section>

        <section class="sheet" aria-label="发布与运行">
          <h2>发布与运行</h2>
          <dl class="wb-dl">
            <dt>发布状态</dt>
            <dd><template v-if="row.formal">{{ row.formal.status === "PUBLISHED" ? "已发布" : "已撤销" }} v{{ row.formal.revision }} · 第 {{ row.formal.generation }} 次变更
              <button v-if="row.formal.revision !== row.revision" class="text-link" type="button" @click="show(row.formal.revision)">　查看该版本</button></template><template v-else>未发布</template></dd>
            <template v-if="!graph">
              <dt>运行状态</dt>
              <dd><span v-if="runtimeError" class="wb-error">{{ runtimeError }}</span>
                <template v-else-if="runtime"><span class="status" :class="tone(runtimeLabel(runtime))">{{ runtimeLabel(runtime) }}</span>
                  <template v-if="runtime.current">　运行配置 r{{ runtime.current.config.revision }} · 对应映射 v{{ runtime.current.mapping_revision }}<template v-if="runtime.current.reason"> · {{ runtime.current.reason }}</template></template></template>
                <template v-else>正在读取</template></dd>
            </template>
          </dl>
          <p v-if="runtime?.current && row.formal?.status === 'PUBLISHED' && runtime.current.mapping_revision !== row.formal.revision" class="warn-inline">运行配置对应的版本与已发布版本不一致。</p>
        </section>

        <template v-if="!graph">
          <section v-for="o in of('CLASS')" :key="o.item_id" class="sheet">
            <h2>{{ termName(o.iri) }} <small>{{ name(o.resource_id) }}</small></h2>
            <dl class="wb-dl"><dt>标识列</dt><dd>{{ o.keys.join("、") }}</dd><dt>标识模板</dt><dd>{{ o.template }}</dd></dl>
            <table v-if="of('DATA_PROPERTY').some((f) => f.subject === o.item_id)" class="table wb-table wb-gap">
              <thead><tr><th>业务属性</th><th>数据列</th><th>类型</th></tr></thead>
              <tbody><tr v-for="f in of('DATA_PROPERTY').filter((x) => x.subject === o.item_id)" :key="f.item_id">
                <td>{{ termName(f.iri) }}</td><td>{{ f.column }}<template v-if="f.equals">（{{ f.equals[0] }} = {{ f.equals[1] }}）</template></td>
                <td>{{ scalarLabels[f.datatype] || f.datatype }}<template v-if="f.conversion === 'INT01_BOOLEAN'">（0/1 转换）</template></td>
              </tr></tbody>
            </table>
          </section>
          <section v-if="of('OBJECT_PROPERTY').length" class="sheet">
            <h2>关系映射</h2>
            <table class="table wb-table">
              <thead><tr><th>业务关系</th><th>关联表</th><th>起点列</th><th>终点列</th></tr></thead>
              <tbody><tr v-for="l in of('OBJECT_PROPERTY')" :key="l.item_id"><td>{{ owner(l.subject) }} —{{ termName(l.iri) }}→ {{ owner(l.object) }}</td><td>{{ name(l.via) }}</td><td>{{ l.subject_columns.join("、") }}</td><td>{{ l.object_columns.join("、") }}</td></tr></tbody>
            </table>
          </section>
        </template>
        <section v-else-if="c.graph" class="sheet">
          <h2>图关系</h2>
          <dl class="wb-dl">
            <dt>业务关系</dt><dd>{{ termName(c.graph.start.iri) }} —{{ termName(c.graph.predicate) }}→ {{ termName(c.graph.end.iri) }}</dd>
            <dt>图关系</dt><dd>{{ c.graph.start.label }} {{ c.graph.direction === "OUT" ? `—${c.graph.relationship}→` : `←${c.graph.relationship}—` }} {{ c.graph.end.label }}</dd>
            <dt>起点标识</dt><dd>{{ c.graph.start.keys.join("、") }}</dd>
            <dt>终点标识</dt><dd>{{ c.graph.end.keys.join("、") }}</dd>
            <dt>加载批次</dt><dd>{{ c.graph.load_batch_id }}</dd>
          </dl>
          <table v-if="c.graph.fields.length" class="table wb-table wb-gap">
            <thead><tr><th>所属</th><th>图属性</th><th>业务属性</th><th>类型</th></tr></thead>
            <tbody><tr v-for="(f, i) in c.graph.fields" :key="i"><td>{{ owners[f.owner] }}</td><td>{{ f.name }}</td><td>{{ f.iri ? termName(f.iri) : "—" }}</td><td>{{ scalarLabels[f.datatype] }}</td></tr></tbody>
          </table>
        </section>
        <section v-if="issues.length" class="sheet wb-issues"><h2>待处理项</h2><ul><li v-for="(i, n) in issues" :key="n">{{ i.item_id ? i.item_id + "：" : "" }}{{ issueText(i.code) }}</li></ul></section>
      </template>
    </div>
    <div v-if="flash || busy" class="wb-flash" role="status" :class="{ bad }">{{ busy ? "正在处理，请稍候。" : flash }}<button v-if="unknown && !busy" class="text-link" type="button" @click="retry">确认原操作结果</button></div>
    <footer v-if="actions.length" class="form-foot">
      <button v-if="actions.includes('REVOKE')" class="ghost" type="button" :disabled="busy || unknown" @click="ask('REVOKE')">撤销发布</button>
      <span class="spacer"></span>
      <button v-for="a in actions.filter((x) => x !== 'REVOKE').reverse()" :key="a" :class="a === actions[0] ? 'create' : 'ghost'" type="button" :disabled="busy || unknown" @click="ask(a)">{{ actionLabels[a] }}</button>
    </footer>
    <div v-if="asking" class="overlay" @click.self="asking = ''">
      <div class="dialog" role="dialog" aria-label="确认操作">
        <h2>{{ actionLabels[asking] }}</h2>
        <p>{{ row!.name }} · v{{ asking === "REVOKE" ? row!.formal.revision : row!.revision }}</p>
        <p>{{ hint[asking] }}</p>
        <div class="dialog-actions"><button class="ghost" type="button" @click="asking = ''">取消</button><button class="create" type="button" @click="confirm">确认{{ actionLabels[asking] }}</button></div>
      </div>
    </div>
  </div>
</template>
