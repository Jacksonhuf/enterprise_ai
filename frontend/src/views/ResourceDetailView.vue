<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import PageHeader from "../components/PageHeader.vue";
import { dataError, findResource, findSource, granted, listResources, readStructure, unknownOutcome } from "../dataApi";
import { dataKinds, fieldsFor, locationLabels, resourceKey, sourceKey, tabOfKind, tone } from "../dataWorkbench";
import { returnTarget } from "../listState";
import { call, isDenied, loadAccess, type Access } from "../workbench";
import type { Json } from "../workbenchDraft";

const props = defineProps<{ resource?: boolean }>();
const route = useRoute();
const router = useRouter();
const id = String(route.params.id);
const access = ref<Access | null>(null);
const source = ref<Json | null>(null);
const view = ref<Json | null>(null);
const limited = ref(false);
const children = ref<Json[]>([]);
const shape = ref<Json | null>(null);
const shapeError = ref("");
const shaping = ref(false);
const error = ref("");
const flash = ref("");
const bad = ref(false);
const busy = ref(false);
const asking = ref(false);

const can = (a: string) => granted(access.value, a);
const status = computed(() => (source.value ? (source.value.enabled ? "已启用" : "已停用") : ""));
const back = computed(() => returnTarget(route.query.from, props.resource && view.value ? `/data/sources?view=${tabOfKind(view.value.kind)}` : "/data/sources"));
const toggle = computed(() => (source.value?.enabled ? "停用" : "启用"));
const canEdit = computed(() => !limited.value && (props.resource ? can("c1.bind") && source.value?.enabled : can("c1.configure")));
const canToggle = computed(() => !props.resource && !limited.value && can(source.value?.enabled ? "c1.disable" : "c1.enable"));
const when = (t: string) => new Date(t).toLocaleString("zh-CN", { hour12: false });

async function load() {
  error.value = "";
  limited.value = false;
  try {
    access.value = await loadAccess();
    let row: Json;
    if (props.resource) {
      const found = await findResource(id, String(route.query.source || ""));
      source.value = found.source;
      row = found.row;
    } else {
      row = source.value = await findSource(id);
      children.value = (await listResources({ source_id: id })).items;
    }
    try {
      view.value = props.resource ? await call("/resources/resources/read", resourceKey(row)) : await call("/resources/sources/read", sourceKey(row));
    } catch (e) {
      if (!isDenied(e)) throw e;
      view.value = row;
      limited.value = true;
      return;
    }
    if (props.resource && view.value!.kind !== "DOCUMENT" && source.value.enabled) inspect(false);
  } catch (e) {
    error.value = dataError(e, "当前账户没有查看该记录的权限。");
  }
}
onMounted(load);

async function inspect(probe: boolean) {
  shaping.value = true;
  shapeError.value = "";
  try {
    shape.value = probe ? await call("/resources/resources/readiness", resourceKey(view.value!)) : await readStructure(view.value!);
  } catch (e) {
    shapeError.value = dataError(e, "当前账户没有查看该数据结构的权限。");
  } finally {
    shaping.value = false;
  }
}

async function setState() {
  asking.value = false;
  busy.value = true;
  flash.value = "";
  bad.value = false;
  const enabled = !source.value!.enabled;
  try {
    await call("/resources/sources/state", { ...sourceKey(source.value!), enabled });
    flash.value = enabled ? "数据源已启用。" : "数据源已停用。";
  } catch (e) {
    bad.value = true;
    flash.value = unknownOutcome(e) ? "暂时无法确认结果，已重新读取当前状态。" : dataError(e);
  } finally {
    await load();
    busy.value = false;
  }
}
const edit = () => router.push({ path: route.path + "/edit", query: { from: route.fullPath, ...(props.resource ? { source: source.value!.source_id } : {}) } });
</script>

<template>
  <div class="form-page">
    <PageHeader back-label="返回" :title="view?.title || (resource ? '数据资源' : '数据源')" :status="status" :tone="tone(status)" @back="router.push(back)">
      <button v-if="view && canToggle" class="ghost" type="button" :disabled="busy" @click="asking = true">{{ toggle }}</button>
      <button v-if="view && canEdit" class="create edit-action" type="button" @click="edit">编辑</button>
    </PageHeader>
    <div class="form-body">
      <p v-if="error" class="error">{{ error }}　<button class="text-link" type="button" @click="load">重试</button></p>
      <p v-else-if="!view" class="notice">正在读取。</p>
      <template v-else>
        <p class="version-line">版本 r{{ view.resource_revision || view.source_revision }}</p>
        <p v-if="limited" class="warn">当前账户只能查看目录信息。{{ resource ? "物理位置" : "连接信息和凭据引用" }}需要单独授权。</p>
        <section class="sheet">
          <h2>基本信息</h2>
          <dl class="wb-dl">
            <dt>标识</dt><dd>{{ id }}</dd>
            <dt>类型</dt><dd>{{ dataKinds[view.kind] || view.kind }}</dd>
            <template v-if="resource">
              <dt>所属数据源</dt><dd><button class="text-link" type="button" @click="router.push({ path: `/data/sources/${source!.source_id}`, query: { from: route.fullPath } })">{{ source!.title }}</button></dd>
              <template v-if="view.location">
                <template v-for="k in fieldsFor(view.kind)" :key="k"><template v-if="view.location[k]"><dt>{{ locationLabels[k] }}</dt><dd>{{ dataKinds[view.location[k]] && ["object_type", "supply_mode"].includes(k) ? dataKinds[view.location[k]] : view.location[k] }}</dd></template></template>
                <template v-if="view.origins?.length"><dt>上游资源</dt><dd>{{ view.origins.map((o: Json) => o.resource_id + (o.batch_id ? `（${o.batch_id}）` : "")).join("、") }}</dd></template>
              </template>
            </template>
            <template v-else-if="!limited">
              <template v-if="view.host"><dt>主机</dt><dd>{{ view.host }}</dd><dt>端口</dt><dd>{{ view.port }}</dd></template>
              <template v-if="view.credential_ref"><dt>凭据引用</dt><dd>{{ view.credential_ref }}</dd></template>
            </template>
          </dl>
        </section>

        <section v-if="!resource" class="sheet">
          <div class="wb-row wb-tools"><h2 class="wb-grow">数据资源（{{ children.length }}）</h2>
            <button v-if="can('c1.bind') && source!.enabled" class="wb-btn" type="button" @click="router.push({ path: '/data/sources/new', query: { view: { MYSQL: 'tables', NEO4J: 'graphs', DOCUMENT: 'docs' }[source!.kind as string], source: id, from: route.fullPath } })">登记数据资源</button>
          </div>
          <p v-if="!children.length" class="wb-note">该数据源下还没有登记数据资源。</p>
          <table v-else class="table wb-table">
            <thead><tr><th>名称</th><th>标识</th><th>类型</th><th>版本</th></tr></thead>
            <tbody><tr v-for="c in children" :key="c.resource_id">
              <td><button class="text-link" type="button" @click="router.push({ path: `/data/sources/items/${c.resource_id}`, query: { source: id, from: route.fullPath } })">{{ c.title }}</button></td>
              <td>{{ c.resource_id }}</td><td>{{ dataKinds[c.kind] || c.kind }}</td><td>r{{ c.resource_revision }}</td>
            </tr></tbody>
          </table>
        </section>

        <section v-else-if="!limited && view.kind !== 'DOCUMENT'" class="sheet">
          <div class="wb-row wb-tools"><h2 class="wb-grow">数据结构 <small v-if="shape">读取于 {{ when(shape.observed_at) }}</small></h2>
            <template v-if="source!.enabled">
              <button class="wb-btn" type="button" :disabled="shaping" @click="inspect(false)">重新读取</button>
              <button v-if="view.kind === 'RELATIONAL' && can('c1.readiness')" class="wb-btn" type="button" :disabled="shaping" @click="inspect(true)">检查可读性</button>
            </template>
          </div>
          <p v-if="!source!.enabled" class="wb-note">数据源已停用，启用后可读取结构。</p>
          <p v-else-if="shaping" class="wb-note">正在读取结构。</p>
          <p v-else-if="shapeError" class="wb-error">{{ shapeError }}</p>
          <template v-else-if="shape">
            <template v-if="shape.kind === 'RELATIONAL'">
              <p v-if="shape.evidence === 'READINESS'" class="wb-ok">数据可以读取。</p>
              <p class="wb-note">主键：{{ shape.primary_key.join("、") || "无" }}<template v-for="u in shape.unique_keys" :key="u.name">　唯一键 {{ u.name }}：{{ u.columns.map((c: Json) => c.name).join("、") }}</template></p>
              <table class="table wb-table">
                <thead><tr><th>列名</th><th>类型</th><th>可为空</th><th>注释</th></tr></thead>
                <tbody><tr v-for="c in shape.columns" :key="c.name"><td>{{ c.name }}</td><td>{{ c.column_type || c.data_type }}</td><td>{{ c.nullable ? "是" : "否" }}</td><td>{{ c.comment || "—" }}</td></tr></tbody>
              </table>
            </template>
            <template v-else>
              <p class="wb-note">加载批次 {{ shape.load_batch_id }}</p>
              <table class="table wb-table">
                <thead><tr><th>节点标签</th><th>标识属性</th><th>属性</th></tr></thead>
                <tbody><tr v-for="n in shape.nodes" :key="n.label"><td>{{ n.label }}</td><td>{{ n.keys.join("、") }}</td><td>{{ n.properties.join("、") || "—" }}</td></tr></tbody>
              </table>
              <table v-if="shape.edges.length" class="table wb-table">
                <thead><tr><th>关系</th><th>属性</th></tr></thead>
                <tbody><tr v-for="e in shape.edges" :key="e.start + e.relationship + e.end"><td>{{ e.start }} —{{ e.relationship }}→ {{ e.end }}</td><td>{{ e.properties.join("、") || "—" }}</td></tr></tbody>
              </table>
            </template>
          </template>
        </section>
      </template>
    </div>
    <div v-if="flash" class="wb-flash" role="status" :class="{ bad }">{{ flash }}</div>
    <div v-if="asking" class="overlay" @click.self="asking = false">
      <div class="dialog" role="dialog" :aria-label="'确认' + toggle">
        <h2>确认{{ toggle }}数据源</h2>
        <p>{{ source!.title }}</p>
        <p>切换状态会生成新的数据源版本。引用旧版本的数据映射将无法读取，需要重新配置。</p>
        <div class="dialog-actions"><button class="ghost" type="button" @click="asking = false">取消</button><button class="create" type="button" @click="setState">确认{{ toggle }}</button></div>
      </div>
    </div>
  </div>
</template>
