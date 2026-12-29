<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { onBeforeRouteLeave, useRoute, useRouter } from "vue-router";
import { api, formatError } from "../api";
import { authoring, saveDraft } from "../authoring";
import PageHeader from "../components/PageHeader.vue";
import { loadAllCatalog, type CatalogItem } from "../catalog";
import { defaultMappingType, factMappingError, mappedResources, mappingReady, mappingTypeChoices, mappingTypeLabel, physicalSources, sourcePort, type MappingLink } from "../data";
import { domainChoices } from "../forms";
import { returnTarget } from "../listState";
import { fieldRows, loadModelBundle, mappingProperties, classObjects, type BusinessObject, type FieldRow } from "../semantic";
import type { OntologyEntity } from "../ontology";
import { useSession } from "../stores/session";

const route = useRoute();
const router = useRouter();
const session = useSession();
const mapping = computed(() => route.path.startsWith("/data/mappings"));
const creating = computed(() => route.path.endsWith("/new"));
const id = computed(() => String(route.params.id || ""));
const view = computed(() => (typeof route.query.view === "string" ? route.query.view : "sources"));
const fromDetail = computed(() => typeof route.query.from === "string" && route.query.from.includes("/" + id.value) && !String(route.query.from).endsWith("/edit"));
const name = ref("");
const domain = ref("");
const sourceType = ref("MySQL");
const credentialChoice = ref("");
const credentialRef = ref("");
const host = ref("");
const port = ref("3306");
const sourceId = ref("");
const resourceKind = ref(view.value === "graphs" ? "图集合" : "表");
const schema = ref("");
const physical = ref("");
const customPhysical = ref(false);
const physicalOptions = ref<string[]>([]);
const supply = ref("引用");
const note = ref("");
const mappingType = ref(typeof route.query.type === "string" ? route.query.type : "事实映射");
const modelId = ref("");
const resourceId = ref("");
const objectName = ref("");
const idColumn = ref("");
const iri = ref("");
const links = ref<MappingLink[]>([]);
const metricId = ref("");
const measure = ref("");
const grain = ref("");
const timeRole = ref("");
const rollup = ref("仅原粒度");
const contrib = ref("");
const graphStart = ref("");
const graphEnd = ref("");
const startLabel = ref("");
const endLabel = ref("");
const relationType = ref("");
const direction = ref("起点 → 终点");
const nodeKey = ref("");
const relationAttr = ref("");
const domains = ref<string[]>([]);
const sources = ref<CatalogItem[]>([]);
const credentialRefs = ref<string[]>([]);
const models = ref<CatalogItem[]>([]);
const resources = ref<CatalogItem[]>([]);
const objects = ref<BusinessObject[]>([]);
const properties = ref<{ id: string; name: string; relation: boolean; target: string }[]>([]);
const confirmDims = ref(false);
const dims = ref<string[]>([]);
const stage = ref(0);
const columns = ref<string[]>([]);
const fieldMeta = ref<FieldRow[]>([]);
const modelEntities = ref<OntologyEntity[]>([]);
const metrics = ref<CatalogItem[]>([]);
const runtime = ref("");
const dirty = ref(false);
const error = ref("");
const saved = ref("");
const discover = ref("");
const discoveredFields = ref<FieldRow[]>([]);
const checked = ref("");
const title = computed(() => {
  if (mapping.value) return (creating.value ? "新建" : "编辑") + "数据映射";
  if (view.value === "tables") return (creating.value ? "登记" : "编辑") + "表或视图";
  if (view.value === "graphs") return (creating.value ? "登记" : "编辑") + "图数据";
  return (creating.value ? "新建" : "编辑") + "数据源";
});
const backLabel = computed(() => (creating.value || !fromDetail.value ? "返回列表" : "返回详情"));
const sourceResources = computed(() => resources.value.filter((item) => !sourceId.value || item.subject === sourceId.value || item.id === resourceId.value));
const documentLibrary = computed(() => sourceType.value === "文档库");
const selectedResource = computed(() => resources.value.find((item) => item.id === resourceId.value) || null);
const mappingTypes = computed(() => (selectedResource.value ? mappingTypeChoices(selectedResource.value.resourceType) : ["事实映射", "结果绑定", "图映射"]));
const mappingSteps = computed(() => (mappingType.value === "图映射" ? ["检查映射", "保存候选", "核对版本", "发布映射"] : ["检查映射", "保存候选", "核对版本", "发布映射", "启用关系配置"]));
const effectiveModels = computed(() => models.value.filter((item) => item.status === "已生效"));
const structureMissing = computed(() => Boolean(resourceId.value) && mappingType.value !== "图映射" && !columns.value.length);
const physicalChoices = computed(() => {
  const names = [...physicalOptions.value];
  if (physical.value && !names.includes(physical.value) && physical.value !== "manual") names.unshift(physical.value);
  return names;
});

onBeforeRouteLeave(() => !dirty.value || window.confirm("有未保存的更改，确认离开？"));

function mark() { dirty.value = true; }

function choosePhysical(value: string) {
  customPhysical.value = value === "manual";
  physical.value = customPhysical.value ? "" : value;
  if (!customPhysical.value && value && !name.value.trim()) name.value = value;
  mark();
}

function changeDataSource() {
  const source = sources.value.find((item) => item.id === sourceId.value);
  if (source && !domain.value && source.domain && source.domain !== "—") domain.value = source.domain;
  mark();
}

function changeSourceType() {
  port.value = sourcePort(sourceType.value);
  if (documentLibrary.value) {
    host.value = "";
    port.value = "";
  }
  mark();
}

onMounted(async () => {
  try {
    const page = await loadAllCatalog("");
    domains.value = domainChoices(page.items);
    sources.value = physicalSources(page.items);
    credentialRefs.value = [...new Set(page.items.map((item) => item.credentialRef).filter((item) => item && item !== "无"))];
    models.value = page.items.filter((item) => item.kind === "ontology");
    resources.value = mappedResources(page.items);
    metrics.value = page.items.filter((item) => item.kind === "metrics");
  } catch (cause) {
    error.value = formatError(cause);
  }
  if (creating.value || !id.value) return;
  try {
    const detail = await api<Record<string, unknown>>("/api/v1/cognitive/selectors/assets/" + encodeURIComponent(id.value) + "/context?level=STANDARD");
    name.value = String(detail.name || "");
    domain.value = String(detail.domain || detail.professional_domain || "");
    sourceType.value = String(detail.resource_type || detail.source_type || sourceType.value);
    credentialRef.value = String(detail.credential_ref || "");
    credentialChoice.value = credentialRef.value === "无" ? "无" : credentialRefs.value.includes(credentialRef.value) ? credentialRef.value : credentialRef.value ? "ref" : "";
    host.value = String(detail.host || "");
    port.value = String(detail.port || port.value);
    sourceId.value = String(detail.source_id || "");
    schema.value = String(detail.schema || "");
    physical.value = String(detail.physical_name || "");
    customPhysical.value = physical.value === "manual";
    if (customPhysical.value) physical.value = "";
    supply.value = String(detail.supply || supply.value);
    note.value = String(detail.summary || "");
    mappingType.value = mappingTypeLabel(String(detail.mapping_type || mappingType.value)) || mappingType.value;
    modelId.value = String(detail.model_id || "");
    resourceId.value = String(detail.resource_id || "");
    objectName.value = String(detail.object_name || detail.object || "");
    idColumn.value = String(detail.id_column || "");
    iri.value = String(detail.iri_template || "");
    metricId.value = String(detail.metric_id || "");
    measure.value = String(detail.measure || "");
    grain.value = String(detail.grain || "");
    timeRole.value = String(detail.time_role || "");
    rollup.value = String(detail.rollup || rollup.value);
    contrib.value = String(detail.contrib || "");
    const rawDims = detail.dims || detail.dimensions;
    dims.value = Array.isArray(rawDims) ? rawDims.map(String).filter(Boolean) : typeof rawDims === "string" && rawDims.trim() ? rawDims.split(/[、,，]/).map((item) => item.trim()).filter(Boolean) : [];
    confirmDims.value = Boolean(detail.confirm_dims || detail.confirmDims || dims.value.length);
    graphStart.value = String(detail.graph_start || "");
    graphEnd.value = String(detail.graph_end || "");
    startLabel.value = String(detail.start_label || "");
    endLabel.value = String(detail.end_label || "");
    relationType.value = String(detail.relation_type || "");
    direction.value = String(detail.direction || direction.value);
    nodeKey.value = String(detail.node_key || "");
    relationAttr.value = String(detail.relation_attr || "");
    runtime.value = String(detail.runtime_status || detail.run_status || "");
    const rawLinks = detail.mappings || detail.field_maps || detail.links;
    links.value = Array.isArray(rawLinks)
      ? (rawLinks as Record<string, unknown>[]).map((item) => ({
          property: String(item.property || item.name || ""),
          column: String(item.column || ""),
          target: String(item.target || ""),
          targetKey: String(item.target_key || item.targetKey || ""),
          via: String(item.via || ""),
          cardinality: String(item.cardinality || ""),
        }))
      : [];
    dirty.value = false;
    await loadModelObjects();
    await loadResourceFields();
    if (selectedResource.value) mappingType.value = defaultMappingType(selectedResource.value.resourceType, mappingType.value);
    syncProperties();
  } catch (cause) {
    error.value = formatError(cause);
  }
});

async function loadModelObjects() {
  objects.value = [];
  properties.value = [];
  const model = models.value.find((item) => item.id === modelId.value);
  if (!model) return;
  try {
    const bundle = await loadModelBundle(model);
    objects.value = classObjects(model, bundle.version, bundle.entities);
    modelEntities.value = bundle.entities;
  } catch (cause) {
    error.value = formatError(cause);
  }
}

async function loadResourceFields() {
  columns.value = [];
  fieldMeta.value = [];
  if (!resourceId.value) return;
  try {
    const detail = await api<Record<string, unknown>>("/api/v1/cognitive/selectors/assets/" + encodeURIComponent(resourceId.value) + "/context?level=STANDARD");
    fieldMeta.value = fieldRows(detail);
    columns.value = fieldMeta.value.map((item) => item.name);
  } catch {
    columns.value = [];
    fieldMeta.value = [];
  }
}

function syncProperties() {
  const selected = objects.value.find((item) => item.id === objectName.value);
  properties.value = selected ? mappingProperties(selected.id, modelEntities.value) : [];
}

function isRelationProperty(property: string) {
  return Boolean(properties.value.find((item) => item.name === property || item.id === property)?.relation);
}

function toggleDim(name: string, on: boolean) {
  dims.value = on ? [...new Set([...dims.value, name])] : dims.value.filter((item) => item !== name);
  confirmDims.value = false;
  mark();
}

function modelLabel(item: CatalogItem) {
  return item.version && item.version !== "—" ? item.name + " · " + item.version : item.name;
}

function changeResource() {
  const resource = selectedResource.value;
  if (resource) mappingType.value = defaultMappingType(resource.resourceType, mappingType.value);
  columns.value = [];
  fieldMeta.value = [];
  confirmDims.value = false;
  dims.value = [];
  stage.value = 0;
  loadResourceFields();
  mark();
}

async function checkConnection() {
  error.value = "";
  saved.value = "";
  if (!documentLibrary.value && (!host.value.trim() || !/^\d+$/.test(port.value) || Number(port.value) <= 0 || Number(port.value) > 65535 || !credentialRef.value)) {
    error.value = "请补齐主机、有效端口和凭据引用。";
    return;
  }
  try {
    await authoring("/resources/check", { host: host.value, port: port.value, credential_ref: credentialRef.value, resource_type: sourceType.value });
    saved.value = "服务端已返回连接检查结果。";
  } catch (cause) {
    error.value = formatError(cause);
  }
}

async function discoverStructure() {
  error.value = "";
  discover.value = "";
  discoveredFields.value = [];
  if (customPhysical.value) {
    discover.value = "暂无结构快照，已保留资源名称。";
    return;
  }
  if (!sourceId.value || !schema.value.trim() || !physical.value.trim()) {
    error.value = "请先指定数据源、数据库和资源。";
    return;
  }
  try {
    const result = await authoring<Record<string, unknown>>("/resources/discover", { source_id: sourceId.value, schema: schema.value, name: physical.value });
    const names = [...((result.resources as unknown[]) || []), ...((result.tables as unknown[]) || [])].map((item) => String(typeof item === "string" ? item : (item as Record<string, unknown>).name || (item as Record<string, unknown>).physical_name || "")).filter(Boolean);
    if (names.length) physicalOptions.value = [...new Set(names)];
    discoveredFields.value = fieldRows(result);
    discover.value = discoveredFields.value.length ? "已载入结构快照。" : "服务端已返回结构发现结果。";
  } catch (cause) {
    error.value = formatError(cause);
  }
}

function checkMapping() {
  error.value = "";
  checked.value = "";
  if (!mappingReady({ name: name.value, modelId: modelId.value, sourceId: sourceId.value, resourceId: resourceId.value, mappingType: mappingType.value })) {
    error.value = "请补齐名称、本体模型、物理数据源和数据资源。";
    return;
  }
  if (mappingType.value === "事实映射") {
    const issue = factMappingError({ objectName: objectName.value, idColumn: idColumn.value, iri: iri.value, links: links.value });
    if (issue) {
      error.value = issue;
      return;
    }
    if (links.value.some((item) => isRelationProperty(item.property) && (!item.target || !item.targetKey || !item.via || !item.cardinality))) {
      error.value = "请补齐关系映射的目标对象、目标键、关联资源和基数。";
      return;
    }
  }
  if (mappingType.value === "图映射" && (!graphStart.value || !graphEnd.value || !startLabel.value || !endLabel.value || !relationType.value)) {
    error.value = "请补齐端点和关系。";
    return;
  }
  if (mappingType.value === "结果绑定" && (!metricId.value || !measure.value.trim() || !timeRole.value.trim() || !grain.value.trim() || !contrib.value.trim() || !confirmDims.value)) {
    error.value = "请补齐指标、维度确认、时间与粒度、贡献依据。";
    return;
  }
  checked.value = "页面必填项已齐。保存候选、核对版本、发布映射和启用关系配置以服务端结果为准。";
}

async function mappingStep(path: string, label: string) {
  error.value = "";
  checked.value = "";
  checkMapping();
  if (error.value) return false;
  try {
    const body = {
      id: id.value,
      name: name.value,
      domain: domain.value,
      mapping_type: mappingType.value,
      model_id: modelId.value,
      source_id: sourceId.value,
      resource_id: resourceId.value,
      object_name: objectName.value,
      id_column: idColumn.value,
      iri_template: iri.value,
      links: links.value,
    };
    const result = await saveDraft(path, body, () => authoring<Record<string, unknown>>(path, body));
    checked.value = result && typeof result === "object" && "message" in result && result.message ? String(result.message) : "服务端已返回" + label + "结果。";
    return true;
  } catch (cause) {
    error.value = formatError(cause);
    return false;
  }
}

async function advanceStage() {
  if (stage.value === 0) {
    checkMapping();
    if (!error.value) stage.value = 1;
    return;
  }
  const paths = ["", "/mappings/save", "/mappings/check-version", "/mappings/publish", "/mappings/activate"];
  const ok = await mappingStep(paths[stage.value], mappingSteps.value[stage.value]);
  if (ok) stage.value += 1;
}

async function save() {
  error.value = "";
  saved.value = "";
  if (!name.value.trim() || !domain.value) {
    error.value = "请填写名称并选择业务域。";
    return;
  }
  const body = {
    name: name.value,
    domain: domain.value,
    kind: mapping.value ? "A5_MAPPING" : "C1_RESOURCE",
    resource_type: mapping.value ? mappingType.value : view.value === "sources" ? sourceType.value : resourceKind.value,
    credential_ref: credentialRef.value,
    host: host.value,
    port: port.value,
    source_id: sourceId.value,
    schema: schema.value,
    physical_name: physical.value,
    supply: supply.value,
    summary: note.value,
    model_id: modelId.value,
    resource_id: resourceId.value,
    object_name: objectName.value,
    id_column: idColumn.value,
    iri_template: iri.value,
    links: links.value,
    metric_id: metricId.value,
    measure: measure.value,
    grain: grain.value,
    time_role: timeRole.value,
    rollup: rollup.value,
    contrib: contrib.value,
    dims: dims.value,
    confirm_dims: confirmDims.value,
    graph_start: graphStart.value,
    graph_end: graphEnd.value,
    start_label: startLabel.value,
    end_label: endLabel.value,
    relation_type: relationType.value,
    direction: direction.value,
    node_key: nodeKey.value,
    relation_attr: relationAttr.value,
  };
  try {
    await saveDraft(mapping.value ? "/mappings/save" : "/resources/save", body, () => authoring(mapping.value ? "/mappings" : "/resources", body));
    dirty.value = false;
    saved.value = "已保存。最终状态以服务端回读为准。";
  } catch (cause) {
    error.value = formatError(cause);
  }
}

function goBack() {
  const fallback = creating.value
    ? mapping.value ? "/data/mappings" : "/data/sources?view=" + view.value
    : fromDetail.value
      ? (mapping.value ? "/data/mappings/" : "/data/sources/") + id.value
      : mapping.value ? "/data/mappings" : "/data/sources?view=" + view.value;
  router.push(returnTarget(route.query.from, fallback));
}
</script>

<template>
  <div class="form-page">
    <PageHeader :back-label="backLabel" :title="title" :owner="session.user?.name || ''" @back="goBack" />
    <div class="form-body">
      <section class="sheet">
        <h2>基本信息</h2>
        <div class="pair">
          <label class="field">{{ mapping ? "数据映射名称" : view === "tables" ? "表或视图名称" : view === "graphs" ? "图数据名称" : "数据源名称" }} <em>*</em>
            <input v-model="name" :placeholder="mapping ? '请输入数据映射名称' : view === 'tables' ? '请输入表或视图名称' : view === 'graphs' ? '请输入图数据名称' : '请输入数据源名称'" @input="mark" />
          </label>
          <label class="field">业务域 <em>*</em>
            <p v-if="mapping && !creating && domain" class="locked-value">{{ domain }}</p>
            <select v-else v-model="domain" @change="mark"><option value="">请选择业务域</option><option v-for="item in domains" :key="item" :value="item">{{ item }}</option></select>
          </label>
        </div>
      </section>
      <section v-if="!mapping && view === 'sources'" class="sheet">
        <h2>数据源连接</h2>
        <div class="pair">
          <label class="field">数据源类型
            <select v-model="sourceType" @change="changeSourceType"><option>MySQL</option><option>Neo4j</option><option>文档库</option></select>
          </label>
          <label class="field">凭据引用
            <select v-model="credentialChoice" @change="credentialRef = credentialChoice === '无' ? '无' : credentialChoice === 'ref' ? credentialRef : credentialChoice; mark()">
              <option value="">选择安全引用</option>
              <option value="无">无</option>
              <option v-for="item in credentialRefs" :key="item" :value="item">{{ item }}</option>
              <option value="ref">填写安全引用标识</option>
            </select>
          </label>
          <label v-if="credentialChoice === 'ref'" class="field">安全引用标识
            <input v-model="credentialRef" placeholder="只填写 credential_ref，不填写明文秘密" @input="mark" />
          </label>
          <label v-if="!documentLibrary" class="field">主机<input v-model="host" placeholder="输入主机名" @input="mark" /></label>
          <label v-if="!documentLibrary" class="field">端口<input v-model="port" @input="mark" /></label>
        </div>
        <button class="ghost" type="button" @click="checkConnection">检查连接配置</button>
      </section>
      <section v-else-if="!mapping" class="sheet">
        <h2>物理资源</h2>
        <div class="pair">
          <label class="field">所属数据源
            <select v-model="sourceId" @change="changeDataSource"><option value="">请选择数据源</option><option v-for="item in sources" :key="item.id" :value="item.id">{{ item.name }}</option></select>
          </label>
          <label class="field">资源类型
            <select v-model="resourceKind" @change="mark">
              <option v-if="view === 'tables'">表</option>
              <option v-if="view === 'tables'">视图</option>
              <option v-if="view === 'graphs'">图集合</option>
            </select>
          </label>
          <label class="field">数据库 / Schema<input v-model="schema" @input="mark" /></label>
          <label v-if="view === 'graphs'" class="field">图集合名称<input v-model="physical" @input="mark" /></label>
          <label v-else class="field">选择表或视图
            <select :value="customPhysical ? 'manual' : physical" @change="choosePhysical(($event.target as HTMLSelectElement).value)">
              <option value="">请选择</option>
              <option v-for="item in physicalChoices" :key="item" :value="item">{{ item }}</option>
              <option value="manual">自定义资源（无快照）</option>
            </select>
          </label>
          <label v-if="customPhysical" class="field">物理表或视图名<input v-model="physical" placeholder="输入物理表或视图名" @input="mark" /></label>
        </div>
        <label class="field">供给方式
          <select v-model="supply" @change="mark"><option>引用</option><option>持有</option></select>
        </label>
        <label class="field">说明<textarea v-model="note" @input="mark" /></label>
        <button class="create" type="button" @click="discoverStructure">发现结构</button>
        <p v-if="!sourceId || !physical" class="warn-inline">选择来源和资源后进行结构发现。</p>
        <p v-if="discover" class="notice">{{ discover }}</p>
        <h2 v-if="discoveredFields.length">结构快照</h2>
        <table v-if="discoveredFields.length" class="table">
          <thead><tr><th>{{ view === 'graphs' ? '节点标签' : '字段' }}</th><th>{{ view === 'graphs' ? '关系类型' : '字段类型' }}</th><th>{{ view === 'graphs' ? '终点' : '业务说明' }}</th></tr></thead>
          <tbody>
            <tr v-for="item in discoveredFields" :key="item.name">
              <td>{{ item.name }}</td>
              <td>{{ item.type || "—" }}</td>
              <td>{{ item.description || "—" }}</td>
            </tr>
          </tbody>
        </table>
        <button class="text-link" type="button" @click="router.push({ path: '/data/mappings', query: { from: route.fullPath } })">配置数据映射</button>
      </section>
      <template v-else>
        <section class="sheet">
          <h2>映射上下文</h2>
          <div class="pair">
            <label class="field">本体模型
              <select v-model="modelId" @change="objectName = ''; graphStart = ''; graphEnd = ''; links = []; stage = 0; loadModelObjects(); mark()"><option value="">请选择</option><option v-for="item in effectiveModels" :key="item.id" :value="item.id">{{ modelLabel(item) }}</option></select>
            </label>
            <label class="field">物理数据源
              <select v-model="sourceId" @change="resourceId = ''; columns = []; fieldMeta = []; stage = 0; mark()"><option value="">请选择</option><option v-for="item in sources" :key="item.id" :value="item.id">{{ item.name }}</option></select>
            </label>
            <label class="field">数据资源
              <select v-model="resourceId" @change="changeResource"><option value="">请选择</option><option v-for="item in sourceResources" :key="item.id" :value="item.id">{{ item.name }}</option></select>
            </label>
            <label class="field">映射类型
              <select v-model="mappingType" @change="stage = 0; mark()"><option v-for="item in mappingTypes" :key="item" :value="item">{{ item }}</option></select>
            </label>
          </div>
        </section>
        <p v-if="!sourceId || !resourceId" class="warn">先选择物理数据源和资源。</p>
        <p v-else-if="structureMissing" class="warn">请先登记可识别的结构。</p>
        <section v-else-if="mappingType === '事实映射'" class="sheet">
          <h2>对象与字段映射</h2>
          <div class="pair">
            <label class="field">语义对象
              <select v-model="objectName" @change="links = []; syncProperties(); mark()"><option value="">选择业务对象</option><option v-for="item in objects" :key="item.id" :value="item.id">{{ item.name }} · {{ item.hint }}</option></select>
            </label>
            <label class="field">物理标识列
              <select v-if="columns.length" v-model="idColumn" @change="mark"><option value="">请选择</option><option v-for="item in columns" :key="item" :value="item">{{ item }}</option></select>
              <input v-else v-model="idColumn" placeholder="服务端结构未返回时手工填写" @input="mark" />
            </label>
          </div>
          <label class="field">业务标识模板<input v-model="iri" placeholder="例如 urn:example:item/{item_id}" @input="mark" /></label>
          <article v-for="(item, index) in links" :key="index" class="map-card">
            <div class="map-card-head">
              <strong>映射项 {{ index + 1 }}</strong>
              <button class="text-link" type="button" @click="links.splice(index, 1); mark()">删除</button>
            </div>
            <div class="pair">
              <label class="field">对象属性或关系
                <select v-if="properties.length" v-model="item.property" @change="mark"><option value="">请选择</option><option v-for="entry in properties" :key="entry.id" :value="entry.name">{{ entry.name }}</option></select>
                <input v-else v-model="item.property" @input="mark" />
              </label>
              <label class="field">{{ isRelationProperty(item.property) ? "关联键" : "物理列" }}
                <select v-if="columns.length" v-model="item.column" @change="mark"><option value="">请选择</option><option v-for="entry in columns" :key="entry" :value="entry">{{ entry }}</option></select>
                <input v-else v-model="item.column" @input="mark" />
              </label>
            </div>
            <div v-if="isRelationProperty(item.property)" class="pair">
              <label class="field">目标对象
                <select v-model="item.target" @change="mark"><option value="">选择业务对象</option><option v-for="entry in objects" :key="entry.id" :value="entry.id">{{ entry.name }} · {{ entry.hint }}</option></select>
              </label>
              <label class="field">目标键<input v-model="item.targetKey" @input="mark" /></label>
              <label class="field">关联资源
                <select v-model="item.via" @change="mark"><option value="">请选择</option><option v-for="entry in resources" :key="entry.id" :value="entry.id">{{ entry.name }}</option></select>
              </label>
              <label class="field">基数
                <select v-model="item.cardinality" @change="mark"><option value="">请选择</option><option>待确认</option><option>一对一</option><option>一对多</option><option>多对多</option></select>
              </label>
            </div>
          </article>
          <button class="text-link" type="button" @click="links.push({ property: '', column: '' }); mark()">＋ 添加映射项</button>
        </section>
        <section v-else-if="mappingType === '结果绑定'" class="sheet">
          <h2>逐度量结果绑定</h2>
          <label class="field">业务指标
            <select v-model="metricId" @change="mark"><option value="">选择指标</option><option v-for="item in metrics" :key="item.id" :value="item.id">{{ item.name }}</option></select>
          </label>
          <div class="pair">
            <label class="field">结果行键
              <select v-if="columns.length" v-model="idColumn" @change="mark"><option value="">请选择</option><option v-for="item in columns" :key="item" :value="item">{{ item }}</option></select>
              <input v-else v-model="idColumn" @input="mark" />
            </label>
            <label class="field">取哪个度量值
              <select v-if="columns.length" v-model="measure" @change="confirmDims = false; dims = []; mark()"><option value="">请选择度量字段</option><option v-for="item in columns" :key="item" :value="item">{{ item }}</option></select>
              <input v-else v-model="measure" @input="confirmDims = false; dims = []; mark()" />
            </label>
          </div>
          <table v-if="fieldMeta.length" class="table dim-table">
            <thead><tr><th>物理字段</th><th>说明</th><th>建议用途</th><th>参与本指标</th></tr></thead>
            <tbody>
              <tr v-for="item in fieldMeta" :key="item.name">
                <td><code>{{ item.name }}</code></td>
                <td>{{ item.description || item.type || "—" }}</td>
                <td>{{ item.name === measure ? "指标值" : /period|month|date|time/.test(item.name) ? "时间维度" : "维度候选" }}</td>
                <td>
                  <span v-if="item.name === measure">当前度量</span>
                  <label v-else-if="measure"><input type="checkbox" :checked="dims.includes(item.name)" @change="toggleDim(item.name, ($event.target as HTMLInputElement).checked)" /> 维度</label>
                  <span v-else>—</span>
                </td>
              </tr>
            </tbody>
          </table>
          <button class="ghost" type="button" :disabled="!measure" @click="confirmDims = true; mark()">{{ confirmDims ? "维度已确认" : "确认本度量的维度" }}</button>
          <p class="notice">当前维度　{{ dims.join("、") || (measure ? "未指定" : "请先选择度量") }}。仅定义可用维度，查询时再选范围与分组。</p>
          <div class="pair">
            <label class="field">完整结果粒度<input v-model="grain" @input="mark" /></label>
            <label class="field">时间角色与粒度<input v-model="timeRole" @input="mark" /></label>
            <label class="field">合并策略
              <select v-model="rollup" @change="mark"><option>仅原粒度</option><option>合并分子分母</option><option>可加总量</option><option>禁止合并</option></select>
            </label>
          </div>
          <label class="field">贡献字段或范围证明说明<textarea v-model="contrib" @input="mark" /></label>
        </section>
        <section v-else class="sheet">
          <h2>图结构对应关系</h2>
          <div class="pair">
            <label class="field">起点业务对象
              <select v-model="graphStart" @change="mark"><option value="">选择业务对象</option><option v-for="item in objects" :key="item.id" :value="item.id">{{ item.name }} · {{ item.hint }}</option></select>
            </label>
            <label class="field">终点业务对象
              <select v-model="graphEnd" @change="mark"><option value="">选择业务对象</option><option v-for="item in objects" :key="item.id" :value="item.id">{{ item.name }} · {{ item.hint }}</option></select>
            </label>
            <label class="field">起点标签<input v-model="startLabel" @input="mark" /></label>
            <label class="field">终点标签<input v-model="endLabel" @input="mark" /></label>
            <label class="field">关系类型<input v-model="relationType" @input="mark" /></label>
            <label class="field">关系方向
              <select v-model="direction" @change="mark"><option>起点 → 终点</option><option>终点 → 起点</option></select>
            </label>
            <label class="field">节点业务键<input v-model="nodeKey" @input="mark" /></label>
            <label class="field">关系属性<input v-model="relationAttr" @input="mark" /></label>
          </div>
          <p class="notice">图映射无需启用关系型配置。</p>
        </section>
        <section class="sheet">
          <h2>检查与发布</h2>
          <div class="step-row">
            <button
              v-for="(item, index) in mappingSteps"
              :key="item"
              :class="index === stage ? 'create' : 'stage-pill'"
              type="button"
              :disabled="index !== stage"
              @click="advanceStage"
            >{{ index < stage ? "✓ " + item : item }}</button>
          </div>
          <p v-if="checked" class="notice">{{ checked }}</p>
        </section>
        <section class="sheet">
          <h2>运行状态</h2>
          <div class="chips">
            <span class="chip">关系型虚拟访问</span>
            <span class="chip">{{ runtime || "未连接运行服务" }}</span>
          </div>
        </section>
      </template>
      <p v-if="error" class="error">{{ error }}</p>
      <p v-if="saved" class="notice">{{ saved }}</p>
    </div>
    <footer class="form-foot">
      <span class="spacer"></span>
      <button class="ghost" type="button" @click="goBack">取消</button>
      <button class="create" type="button" @click="save">保存</button>
    </footer>
  </div>
</template>
