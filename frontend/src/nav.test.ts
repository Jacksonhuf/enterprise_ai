import assert from "node:assert/strict";
import test from "node:test";
import { assetItems, browseGroup, kindFitsGroup, kindLabels, lifecycleLabel, visibleItems, devItems } from "./nav.ts";
import { catalogTruncatedNotice, filterCatalog, mapCatalogItem, relatedCatalogName } from "./catalog.ts";
import { listPath, readListState, returnTarget } from "./listState.ts";
import { graphLayout, graphPageCount, localName, nearbyEdges, objectAttributes, objectRelations, pageEdges, toggleExpanded, visibleSlice, type OntologyEntity } from "./ontology.ts";
import { accessNotice, APIError, formatError, searchNotice } from "./api.ts";
import { aliasError, kindIcon, kindListSpec, publishBlocked, termSaveError } from "./forms.ts";
import { experienceCreate, experienceSave, legacyPublishBody } from "./workbenchDraft.ts";
import { checkTtlBatch, checkTtlText, classifyTtl } from "./ttl.ts";
import { dataViewOf, defaultMappingType, factMappingError, filterDataItems, mappedResources, mappingReady, mappingTypeChoices, mappingTypeLabel, physicalSources, sourcePort } from "./data.ts";
import { pageSlice, updatedWithin } from "./listPage.ts";
import { assetSearchHit, matchRank, moreFilterCount, queryText, SEARCH_DEBOUNCE_MS } from "./search.ts";
import { checkTtlBytes } from "./ttl.ts";
import { classObjects, fieldNames, fieldRows, mappingProperties, matchTermSource, termNameSources, termSourceLine } from "./semantic.ts";
import type { CatalogItem } from "./catalog.ts";

test("asset navigation has twelve confirmed entries and three visual groups", () => {
  assert.equal(assetItems.length, 12);
  assert.deepEqual([...new Set(assetItems.map((item) => item.group).filter(Boolean))], ["业务语义", "业务运营", "推理与行动"]);
});

test("development entries stay hidden without build permission", () => {
  assert.equal(visibleItems(devItems, "user").length, 0);
  assert.equal(visibleItems(devItems, "engineer").length, 2);
});

test("draft lifecycle is shown as pending and unknown status is not invented", () => {
  assert.equal(lifecycleLabel("DRAFT"), "待生效");
  assert.equal(lifecycleLabel(""), "—");
  assert.equal(lifecycleLabel("已导入"), "已导入");
});

test("catalog mapping and filters use server fields", () => {
  const item = mapCatalogItem({ asset_id: "a1", name: "履约及时率", kind: "B2_TERM", domain: "供应链", status: "EFFECTIVE" });
  assert.equal(item.kindLabel, "业务术语");
  assert.equal(item.status, "已生效");
  assert.equal(browseGroup(item.kind), "operations");
  assert.equal(filterCatalog([item], "semantic", "", "").length, 0);
  assert.equal(filterCatalog([item], "operations", "terms", "已生效").length, 1);
  assert.equal(mapCatalogItem({ asset_id: "c1", name: "订单库", kind: "C1_RESOURCE" }).kind, "data");
});

test("list return restores query and rejects external targets", () => {
  const state = readListState({ q: "库存", group: "operations", pageSize: "10", cursor: "a4:2", owner: "林晓", period: "7", page: "2" });
  assert.equal(listPath("/assets", state), "/assets?q=%E5%BA%93%E5%AD%98&group=operations&owner=%E6%9E%97%E6%99%93&period=7&page=2&pageSize=10&cursor=a4%3A2");
  const scoped = readListState({ domain_ref: "supply-chain", tag: "supply-chain-p2", view: "GOVERNANCE" });
  assert.equal(listPath("/assets", scoped), "/assets?domain_ref=supply-chain&tag=supply-chain-p2&view=GOVERNANCE");
  assert.deepEqual(experienceCreate("大批采购行到货复核经验", "supply-chain", "以单行订购量识别复核", ["下单件数"]), {
    name: "大批采购行到货复核经验",
    domain_id: "supply-chain",
    kind: "B31_EXPERIENCE",
    content: { definition: "以单行订购量识别复核", summary: "", aliases: ["下单件数"], background: [], insights: [], applicability: [], limitations: [], sources: [] },
  });
  assert.equal(experienceCreate("经验", "供应链", "", []), null);
  assert.deepEqual(experienceSave("draft-1", 2, "经验", "supply-chain", "", [])?.references, []);
  assert.deepEqual(legacyPublishBody("draft-1", 2), { draft_id: "draft-1", expected_draft_revision: 2 });
  assert.equal(kindFitsGroup("metrics", "operations"), true);
  assert.equal(kindFitsGroup("metrics", "semantic"), false);
  assert.equal(returnTarget("https://example", "/assets"), "/assets");
  assert.equal(returnTarget("/assets?q=1", "/assets"), "/assets?q=1");
});

test("ontology inspector expands one row and keeps the first four items collapsed", () => {
  const object: OntologyEntity = {
    iri: "ex:Order",
    kinds: ["CLASS"],
    labels: [["订单"]],
    comments: [["业务订单"]],
    domains: [],
    ranges: [],
    superclasses: [],
    restrictions: [],
    external_placeholder: false,
  };
  const properties = [1, 2, 3, 4, 5].map((index) => ({
    iri: "ex:p" + index,
    kinds: ["DATATYPE_PROPERTY"],
    labels: [["属性" + index]] as [string],
    comments: [] as [],
    domains: ["ex:Order"],
    ranges: ["xsd:string"],
    superclasses: [],
    restrictions: [],
    external_placeholder: false,
  }));
  const attrs = objectAttributes(object.iri, [object, ...properties]);
  assert.equal(attrs.length, 5);
  assert.equal(visibleSlice(attrs, false).length, 4);
  assert.equal(toggleExpanded("", attrs[0].key), attrs[0].key);
  assert.equal(toggleExpanded(attrs[0].key, attrs[1].key), attrs[1].key);
  assert.equal(toggleExpanded(attrs[1].key, attrs[1].key), "");
  const relations = objectRelations(object.iri, [object], [{ source: "ex:Order", predicate: "ex:contains", target: "ex:Line" }]);
  assert.equal(relations[0].target, "ex:Line");
  const objectProperty = {
    iri: "ex:contains",
    kinds: ["OBJECT_PROPERTY"],
    labels: [["包含"]] as [string],
    comments: [] as [],
    domains: ["ex:Order"],
    ranges: ["ex:Line"],
    superclasses: [],
    restrictions: [],
    external_placeholder: false,
  };
  assert.equal(objectAttributes(object.iri, [object, ...properties, objectProperty]).length, 5);
  assert.equal(objectRelations(object.iri, [object, objectProperty], [])[0].name, "包含");
});

test("term save requires domain, object and bound name source", () => {
  assert.equal(termSaveError({ domain: "", objectId: "o1", source: "s1", name: "履约及时率" }), "请选择业务域。");
  assert.match(termSaveError({ domain: "供应链", objectId: "o1", source: "", name: "" }), /绑定/);
  assert.equal(aliasError("履约及时率", ["OTD"], "otd"), "请填写一个不重复的别名。");
  assert.equal(publishBlocked("processes"), true);
  assert.equal(publishBlocked("terms"), false);
});

test("ttl checks reject empty files and keep batch limits", () => {
  assert.equal(checkTtlText("model.ttl", "", 0).ok, false);
  assert.equal(checkTtlText("model.ttl", "@prefix ex: <http://example.org/> .\nex:Order a ex:Class .", 40).ok, true);
  assert.equal(checkTtlText("hash.ttl", "@prefix ex: <http://example.org/onto#> .\nex:Order a ex:Class .", 80).ok, true);
  assert.equal(checkTtlBatch([{ name: "a.ttl", size: 10 }, { name: "a.ttl", size: 10 }]), "模型包中不能有重名文件。");
  assert.equal(checkTtlBytes("bad.ttl", new Uint8Array([0xff, 0xfe, 0xfd])).issue, "文件不是有效的 UTF-8 编码。");
  assert.equal(checkTtlText("multi.ttl", "@prefix ex: <http://example.org/onto#> .\nex:Order a ex:Class ;\n  ex:name \"订单\" .", 80).ok, true);
  assert.equal(checkTtlText("literal.ttl", "@prefix ex: <http://example.org/> .\nex:Thing ex:label \"Status: open\" .", 90).ok, true);
  assert.equal(checkTtlText("iri.ttl", "<urn:example:Thing> <urn:example:label> \"Thing\" .", 60).ok, true);
  assert.deepEqual(classifyTtl("@prefix ex: <http://example.org/onto#> .\n@prefix owl: <http://www.w3.org/2002/07/owl#> .\nex:Order a owl:Class .\nex:qty a owl:DatatypeProperty .\nex:hasLine a owl:ObjectProperty .").objects, ["ex:Order"]);
  assert.equal(matchRank("Inventory", "inv"), 1);
  assert.equal(matchRank("可用库存", "库"), 2);
});

test("catalog truncation notice asks the user to narrow the query", () => {
  assert.match(catalogTruncatedNotice, /未完整显示/);
  assert.match(catalogTruncatedNotice, /缩小检索条件/);
});

test("data catalog views split sources, tables and graphs", () => {
  const source = mapCatalogItem({ asset_id: "s1", name: "供应链 MySQL", kind: "C1_RESOURCE", resource_type: "MySQL" });
  const table = mapCatalogItem({ asset_id: "t1", name: "inventory", kind: "C1_RESOURCE", resource_type: "表" });
  const graph = mapCatalogItem({ asset_id: "g1", name: "物料替代关系图", kind: "C1_RESOURCE", resource_type: "图集合" });
  assert.equal(dataViewOf(source), "sources");
  assert.equal(dataViewOf(table), "tables");
  assert.equal(dataViewOf(graph), "graphs");
  assert.equal(filterDataItems([source, table, graph], "tables", false).length, 1);
  const library = mapCatalogItem({ asset_id: "d1", name: "业务资料库", kind: "C1_RESOURCE", resource_type: "文档库" });
  assert.equal(physicalSources([source, library, table]).map((item) => item.id).join(","), "s1");
  assert.equal(mappedResources([source, library, table, graph]).map((item) => item.id).join(","), "t1,g1");
});

test("list paging and mapping checks stay on confirmed frontend rules", () => {
  assert.deepEqual(pageSlice([1, 2, 3, 4, 5], 2, 2), [3, 4]);
  assert.equal(updatedWithin("", "7"), false);
  assert.equal(sourcePort("Neo4j"), "7687");
  assert.equal(mappingReady({ name: "库存", modelId: "m1", sourceId: "", resourceId: "r1", mappingType: "事实映射" }), false);
  assert.match(factMappingError({ objectName: "Inventory", idColumn: "", iri: "urn:x", links: [{ property: "qty", column: "on_hand_qty" }] }), /物理标识列/);
});

test("permission, login and graph paging stay separate from concatenated errors", () => {
  assert.equal(accessNotice(new APIError(403, "FORBIDDEN", "当前账户没有应用构建权限"), "当前账户没有查看该资产目录的权限。"), "当前账户没有查看该资产目录的权限。");
  assert.equal(accessNotice(new APIError(401, "UNAUTHENTICATED", "未登录"), "当前账户没有查看该资产目录的权限。"), "当前账户未登录或会话已失效。");
  assert.equal(formatError(new APIError(409, "CONFLICT", "请求未完成")), "当前数据已被更新，请刷新后重试。");
  assert.match(formatError(new APIError(409, "CONFLICT", "修订号不匹配", "req-1")), /修订号不匹配/);
  assert.match(searchNotice(new APIError(503, "UPSTREAM", "A4 资产目录未连接"), "无权", "库存"), /搜索失败，请重试/);
  assert.equal(searchNotice(new APIError(403, "FORBIDDEN", "denied"), "当前账户没有查看该资产目录的权限。", "库存"), "当前账户没有查看该资产目录的权限。");
  const edges = [
    { source: "ex:Order", predicate: "ex:a", target: "ex:Line" },
    { source: "ex:Customer", predicate: "ex:b", target: "ex:Order" },
    { source: "ex:Other", predicate: "ex:c", target: "ex:Else" },
  ];
  assert.equal(nearbyEdges("ex:Order", edges).length, 2);
  assert.equal(pageEdges(nearbyEdges("ex:Order", edges), 0, 1).length, 1);
  assert.equal(graphPageCount(5), 2);
});

test("confirmed list columns and ontology graph labels stay on V0.28.8 fields", () => {
  assert.equal(kindListSpec("terms").mid, "相关对象");
  assert.equal(kindListSpec("metrics").extra, "指标值来源");
  assert.equal(kindListSpec("processes").mid, "内容摘要");
  assert.equal(kindIcon("policies"), "policy");
  assert.equal(localName("https://example.org/onto#CustomerOrder"), "CustomerOrder");
  const layout = graphLayout([{ iri: "ex:Order", name: "客户订单" }, { iri: "ex:Customer", name: "客户" }], "ex:Order");
  assert.equal(layout[0].iri, "ex:Order");
  assert.equal(layout[0].x, 320);
});

test("asset search prefers name hits and more-filter count stays on applied conditions", () => {
  assert.equal(assetSearchHit({ name: "履约及时率", aliases: ["OTD"] }, "履约")?.nameHit, true);
  assert.equal(assetSearchHit({ name: "履约及时率", aliases: ["OTD"] }, "otd")?.field, "别名");
  assert.equal(assetSearchHit({ name: "库存", id: "Inventory" }, "inv")?.field, "标识");
  assert.equal(moreFilterCount("林晓", "7"), 2);
  assert.equal(moreFilterCount("", ""), 0);
  assert.equal(queryText("  库存  "), "库存");
  assert.equal(SEARCH_DEBOUNCE_MS, 300);
});

test("asset browse keeps confirmed asset kinds and drops data records", () => {
  const rows = [
    mapCatalogItem({ asset_id: "m1", name: "供应链本体模型", kind: "B1_MODEL", domain: "供应链", status: "EFFECTIVE" }),
    mapCatalogItem({ asset_id: "t1", name: "库存", kind: "B2_TERM", domain: "供应链", status: "EFFECTIVE" }),
    mapCatalogItem({ asset_id: "d1", name: "供应链 MySQL", kind: "C1_RESOURCE", domain: "供应链", status: "EFFECTIVE" }),
    mapCatalogItem({ asset_id: "a1", name: "库存映射", kind: "A5_MAPPING", domain: "供应链", status: "EFFECTIVE" }),
  ];
  assert.deepEqual(rows.filter((item) => Boolean(kindLabels[item.kind])).map((item) => item.name), ["供应链本体模型", "库存"]);
});

test("term name sources and mapping objects come from the selected model", () => {
  const object: OntologyEntity = {
    iri: "ex:Inventory",
    kinds: ["CLASS"],
    labels: [["库存"]],
    comments: [["特定物料在工厂/库位上的库存对象。"]],
    domains: [],
    ranges: [],
    superclasses: [],
    restrictions: [],
    external_placeholder: false,
  };
  const qty: OntologyEntity = {
    ...object,
    iri: "ex:onHand",
    kinds: ["DATATYPE_PROPERTY"],
    labels: [["库存数量"]],
    comments: [["在手数量。"]],
    domains: ["ex:Inventory"],
    ranges: ["xsd:decimal"],
  };
  const model = mapCatalogItem({ asset_id: "supply", name: "供应链本体模型", kind: "B1_MODEL", domain: "供应链", version: "1.2.0" });
  const metric = mapCatalogItem({ asset_id: "m-otd", name: "预计可用", kind: "B2_METRIC", domain: "供应链", status: "已生效", subject: "库存", version: "1.2.0" }) as CatalogItem;
  const objects = classObjects(model, "1.2.0", [object, qty]);
  assert.equal(objects[0].name, "库存");
  assert.equal(objects[0].hint, "Inventory");
  const sources = termNameSources(objects[0], [object, qty], [metric]);
  assert.deepEqual(sources.map((item) => item.group), ["对象", "属性", "指标"]);
  assert.equal(termSourceLine(matchTermSource(sources, "ex:Inventory")), "对象 · 库存 · Inventory · 1.2.0");
  assert.equal(termSourceLine(matchTermSource(sources, "onHand")), "属性 · 库存数量 · onHand · 1.2.0");
  assert.equal(mappingProperties("ex:Inventory", [object, qty])[0].name, "库存数量");
  assert.equal(mappingProperties("ex:Inventory", [object, qty])[0].relation, false);
  assert.deepEqual(fieldNames({ fields: [{ name: "on_hand_qty" }, { field: "item_id" }] }), ["on_hand_qty", "item_id"]);
  assert.equal(fieldRows({ fields: [{ name: "on_hand_qty", description: "在手数量" }] })[0].description, "在手数量");
});

test("mapping type follows the selected resource and inspector keeps local identifiers", () => {
  assert.deepEqual(mappingTypeChoices("图集合"), ["图映射"]);
  assert.deepEqual(mappingTypeChoices("表"), ["事实映射", "结果绑定"]);
  assert.equal(defaultMappingType("图集合", "事实映射"), "图映射");
  assert.equal(defaultMappingType("表", "结果绑定"), "结果绑定");
  assert.equal(mappingTypeLabel("FACT_MAPPING"), "事实映射");
  assert.equal(mappingTypeLabel("graph"), "图映射");
  assert.equal(relatedCatalogName([mapCatalogItem({ asset_id: "src-mysql", name: "供应链 MySQL", kind: "C1_RESOURCE" })], "src-mysql"), "供应链 MySQL");
  assert.equal(localName("urn:enterprise-cognitive-platform:supply-chain#committed_date"), "committed_date");
});
