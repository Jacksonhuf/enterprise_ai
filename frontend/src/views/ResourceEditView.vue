<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { onBeforeRouteLeave, useRoute, useRouter } from "vue-router";
import { APIError } from "../api";
import PageHeader from "../components/PageHeader.vue";
import { dataError, findResource, findSource, granted, listSources, unknownOutcome } from "../dataApi";
import { dataKinds, dataTabs, fieldsFor, isRequired, locationLabels, newId, resourceBody, resourceKey, sourceBody, sourceKey, tabOfKind } from "../dataWorkbench";
import { returnTarget } from "../listState";
import { call, loadAccess, type Access } from "../workbench";
import type { Json } from "../workbenchDraft";

const props = defineProps<{ resource?: boolean }>();
const route = useRoute();
const router = useRouter();
const id = String(route.params.id || "");
const tab = dataTabs[String(route.query.view)] ? String(route.query.view) : "sources";
const isResource = props.resource || (!id && tab !== "sources");
const kind = ref(dataTabs[tab].kind || "RELATIONAL");
const access = ref<Access | null>(null);
const form = ref<Json | null>(null);
const revision = ref<number>();
const sources = ref<Json[]>([]);
const tables = ref<Json[] | null>(null);
const tableError = ref("");
const fatal = ref("");
const error = ref("");
const ok = ref("");
const stale = ref(false);
const busy = ref(false);
const snapshot = ref("");
const ports: Record<string, number | string> = { MYSQL: 3306, NEO4J: 7687, DOCUMENT: "" };
const options: Record<string, string[]> = { object_type: ["TABLE", "VIEW"], supply_mode: ["REFERENCED", "HELD"] };

const source = computed(() => sources.value.find((s) => s.source_id === form.value?.source_id));
const allowed = computed(() => granted(access.value, isResource ? "c1.bind" : "c1.configure"));
const noun = computed(() => (!isResource ? "数据源" : ({ RELATIONAL: "表或视图", GRAPH: "图数据", DOCUMENT: "文档" })[kind.value] || "数据资源"));
const back = () => router.push(returnTarget(route.query.from, "/data/sources"));
const dirty = computed(() => Boolean(form.value) && JSON.stringify(form.value) !== snapshot.value);
onBeforeRouteLeave(() => !dirty.value || window.confirm("有未保存的更改，确认离开？"));

async function load() {
  fatal.value = error.value = ok.value = "";
  stale.value = false;
  form.value = null;
  try {
    access.value = await loadAccess();
    if (!isResource) {
      if (id) {
        const v = await call("/resources/sources/read", sourceKey(await findSource(id)));
        revision.value = v.source_revision;
        form.value = { source_id: id, kind: v.kind, title: v.title, host: v.host || "", port: v.port || "", credential_ref: v.credential_ref || "" };
      } else form.value = { source_id: newId("src"), kind: "MYSQL", title: "", host: "", port: 3306, credential_ref: "" };
    } else if (id) {
      const found = await findResource(id, String(route.query.source || ""));
      const v = await call("/resources/resources/read", resourceKey(found.row));
      if (!v.enabled) throw new Error("数据源已停用，请先启用数据源。");
      sources.value = [found.source];
      kind.value = v.kind;
      revision.value = v.resource_revision;
      form.value = { source_id: v.source_id, resource_id: id, title: v.title, location: { ...v.location }, origins: v.origins || [] };
    } else {
      sources.value = (await listSources(dataTabs[tab].source)).items.filter((s) => s.enabled);
      const preset = sources.value.find((s) => s.source_id === route.query.source) || (sources.value.length === 1 ? sources.value[0] : null);
      const location = kind.value === "RELATIONAL" ? { object_type: "TABLE", supply_mode: "REFERENCED" } : kind.value === "GRAPH" ? { database: "neo4j", supply_mode: "HELD" } : {};
      form.value = { source_id: preset?.source_id || "", resource_id: newId("res"), title: "", location, origins: [] };
    }
    snapshot.value = JSON.stringify(form.value);
  } catch (e) {
    fatal.value = dataError(e, "当前账户没有查看该记录连接信息的权限。");
  }
}
onMounted(load);

async function findTables() {
  tableError.value = "";
  tables.value = null;
  const database = String(form.value!.location.database || "").trim();
  if (!source.value || !database) { tableError.value = "请先选择数据源并填写数据库。"; return; }
  try {
    tables.value = (await call("/resources/sources/tables", { ...sourceKey(source.value), database })).items;
  } catch (e) {
    tableError.value = dataError(e, "当前账户没有浏览该数据库表清单的权限，可直接填写表名。");
  }
}
function pickTable(name: string) {
  const t = tables.value?.find((x) => x.object_name === name);
  if (!t) return;
  Object.assign(form.value!.location, { object_name: t.object_name, object_type: t.object_type });
  if (!form.value!.title) form.value!.title = t.object_name;
}

async function run(work: () => Promise<void>) {
  if (busy.value) return;
  error.value = ok.value = "";
  stale.value = false;
  busy.value = true;
  try { await work(); } catch (e) {
    error.value = dataError(e, isResource ? "当前账户没有登记该物理位置的权限。" : "当前账户没有使用该凭据引用或连接地址的权限。");
    stale.value = Boolean(id) && e instanceof APIError && e.code === "REVISION_CONFLICT";
  } finally { busy.value = false; }
}
const check = () => run(async () => {
  await call("/resources/sources/check", sourceBody(form.value!, revision.value));
  ok.value = "配置格式检查通过。此项检查不连接数据库。";
});
const save = () => run(async () => {
  const body = isResource ? resourceBody(kind.value, form.value!, source.value!, revision.value) : sourceBody(form.value!, revision.value);
  let out: Json;
  try {
    out = await call(isResource ? "/resources/resources/save" : "/resources/sources/save", body);
  } catch (e) {
    if (unknownOutcome(e)) throw new Error("暂时无法确认保存结果。请先返回列表核对，避免重复提交。");
    throw e;
  }
  snapshot.value = JSON.stringify(form.value);
  const from = returnTarget(route.query.from, isResource ? `/data/sources?view=${tabOfKind(kind.value)}` : "/data/sources");
  const path = isResource ? `/data/sources/items/${out.resource_id}` : `/data/sources/${out.source_id}`;
  await router.replace({ path, query: { from: from.split("?")[0] === path ? "/data/sources" : from, ...(isResource ? { source: out.source_id } : {}) } });
});
</script>

<template>
  <div class="form-page">
    <PageHeader back-label="返回" :title="(id ? '编辑' : isResource ? '登记' : '新建') + noun" @back="back" />
    <div class="form-body">
      <p v-if="fatal" class="error">{{ fatal }}　<button class="text-link" type="button" @click="load">重试</button></p>
      <p v-else-if="!form" class="notice">正在读取。</p>
      <template v-else>
        <p v-if="!allowed" class="warn">当前账户没有修改权限。</p>
        <p v-else-if="id && kind !== 'DOCUMENT'" class="warn">保存会生成新版本。引用旧版本的数据映射将无法读取，需要重新配置。</p>
        <p v-if="isResource && !sources.length" class="warn">没有可用的{{ dataKinds[dataTabs[tab].source] }}数据源，请先新建或启用数据源。</p>
        <fieldset class="wb-fieldset" :disabled="!allowed || busy">
          <section v-if="!isResource" class="sheet">
            <h2>数据源信息</h2>
            <div class="pair">
              <label class="field">名称 <em>*</em><input v-model="form.title" maxlength="160" placeholder="如 供应链业务库" /></label>
              <label class="field">标识 <em>*</em><input v-model="form.source_id" maxlength="64" :disabled="Boolean(id)" /></label>
              <label class="field">类型 <em>*</em>
                <select v-model="form.kind" :disabled="Boolean(id)" @change="form.port = ports[form.kind]">
                  <option v-for="k in ['MYSQL', 'NEO4J', 'DOCUMENT']" :key="k" :value="k">{{ dataKinds[k] }}</option>
                </select>
              </label>
              <label class="field">凭据引用 <em v-if="form.kind !== 'DOCUMENT'">*</em><input v-model="form.credential_ref" maxlength="96" autocomplete="off" placeholder="如 SUPPLY.RO" /><small>填写运维登记的凭据名称，不要填写密码。</small></label>
              <label class="field">主机 <em v-if="form.kind !== 'DOCUMENT'">*</em><input v-model="form.host" maxlength="253" placeholder="主机名或 IP 地址" /></label>
              <label class="field">端口 <em v-if="form.kind !== 'DOCUMENT'">*</em><input v-model="form.port" type="number" min="1" max="65535" /></label>
            </div>
          </section>
          <section v-else class="sheet">
            <h2>{{ noun }}信息</h2>
            <div class="pair">
              <label class="field">所属数据源 <em>*</em>
                <select v-model="form.source_id" :disabled="Boolean(id)" @change="tables = null">
                  <option value="">请选择数据源</option><option v-for="s in sources" :key="s.source_id" :value="s.source_id">{{ s.title }}</option>
                </select>
              </label>
              <label class="field">名称 <em>*</em><input v-model="form.title" maxlength="160" /></label>
              <label class="field">标识 <em>*</em><input v-model="form.resource_id" maxlength="64" :disabled="Boolean(id)" /></label>
              <template v-for="k in fieldsFor(kind)" :key="k">
                <label v-if="k === 'description' || k === 'summary'" class="field span-2">{{ locationLabels[k] }}<textarea v-model="form.location[k]" class="wb-short" maxlength="2000" /></label>
                <label v-else-if="options[k]" class="field">{{ locationLabels[k] }} <em v-if="isRequired(kind, k)">*</em>
                  <select v-model="form.location[k]"><option v-if="!isRequired(kind, k)" :value="null">未指定</option><option v-for="o in options[k]" :key="o" :value="o">{{ dataKinds[o] }}</option></select>
                </label>
                <div v-else-if="k === 'database' && kind === 'RELATIONAL' && granted(access, 'c1.tables')" class="field">
                  <label :for="'f-' + k">数据库</label> <em>*</em>
                  <div class="wb-row wb-full">
                    <input :id="'f-' + k" v-model="form.location[k]" class="wb-grow" maxlength="128" @input="tables = null" />
                    <button class="wb-btn" type="button" @click="findTables">查找表</button>
                  </div>
                  <select v-if="tables?.length" aria-label="可用的表" :value="form.location.object_name || ''" @change="pickTable(($event.target as HTMLSelectElement).value)">
                    <option value="">选择表或视图（{{ tables.length }}）</option><option v-for="t in tables" :key="t.object_name" :value="t.object_name">{{ t.object_name }} · {{ dataKinds[t.object_type] }}</option>
                  </select>
                  <small v-else-if="tables">该数据库没有开放登记的表。</small>
                  <p v-if="tableError" class="wb-error">{{ tableError }}</p>
                </div>
                <label v-else class="field">{{ locationLabels[k] }} <em v-if="isRequired(kind, k)">*</em><input v-model="form.location[k]" :maxlength="k === 'storage_key' ? 512 : 128" /></label>
              </template>
            </div>
          </section>
        </fieldset>
      </template>
    </div>
    <div v-if="error || ok" class="wb-flash" role="status" :class="{ bad: error }">{{ error || ok }}<button v-if="stale" class="text-link" type="button" @click="load">放弃修改并重新读取</button></div>
    <footer v-if="form" class="form-foot">
      <span class="spacer"></span>
      <button class="ghost" type="button" @click="back">取消</button>
      <button v-if="!isResource && allowed" class="ghost" type="button" :disabled="busy" @click="check">检查配置</button>
      <button v-if="allowed" class="create" type="button" :disabled="busy || (Boolean(id) && !dirty)" @click="save">保存</button>
    </footer>
  </div>
</template>
