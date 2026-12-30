import assert from "node:assert/strict";
import test from "node:test";
import { facetChoices, mapCatalogItem } from "./catalog.ts";
import {
  defaultStem, edgeChoices, emptyMapping, fits, intentFor, keyChoices, mappingBody, readMapping, receiptText, releaseActions, releaseLabel,
  resourceBody, sourceBody,
} from "./dataWorkbench.ts";

const digest = "a".repeat(64);
const b1 = { domain: "supply", model: "m", version: "1.0", digest };
const col = (name: string, data_type: string, nullable = false) => ({ name, data_type, nullable });
const shape = {
  source_id: "s", source_revision: 2, resource_id: "t", resource_revision: 3, digest,
  columns: [col("id", "int"), col("flag", "tinyint"), col("note", "varchar", true)],
  primary_key: ["id"], unique_keys: [{ name: "u", columns: [{ name: "note", prefix: null }] }],
};

test("catalog keeps facets and server match evidence", () => {
  const item = mapCatalogItem({ asset_id: "x", status: "REGISTERED", domains: ["a", "b"], tags: ["t"], matches: [{ evidence: [{ field: "ALIAS" }] }] });
  assert.deepEqual([item.status, item.domains, item.tags, item.match], ["已登记", ["a", "b"], ["t"], "别名"]);
  assert.equal(mapCatalogItem({ match_kind: "RELATED" }).match, "关联资产");
  assert.deepEqual(facetChoices(["b"], [["a", "b"]], "c"), ["a", "b", "c"]);
});

test("source and resource bodies follow the C1 contract", () => {
  const form = { source_id: "s", kind: "MYSQL", title: " 库 ", host: "db", port: "3306", credential_ref: "DB.RO" };
  assert.deepEqual(sourceBody(form, 2), { source_id: "s", kind: "MYSQL", title: "库", host: "db", port: 3306, credential_ref: "DB.RO", expected_revision: 2 });
  assert.throws(() => sourceBody({ ...form, credential_ref: "hunter2" }), /密码/);
  assert.throws(() => sourceBody({ ...form, host: "mysql://db" }), /主机/);
  assert.deepEqual(sourceBody({ source_id: "d", kind: "DOCUMENT", title: "文档", host: "", port: "" }), { source_id: "d", kind: "DOCUMENT", title: "文档" });
  const body = resourceBody("RELATIONAL", { resource_id: "t", title: "表", location: { database: "db", object_name: "t", object_type: "TABLE", supply_mode: "HELD", schema: null } }, { source_id: "s", source_revision: 1, title: "x" });
  assert.deepEqual(body.origins, []);
  assert.equal("schema" in body.location, false);
  assert.throws(() => resourceBody("GRAPH", { resource_id: "g", title: "g", location: { database: "neo4j" } }, { source_id: "s", source_revision: 1 }), /子图/);
});

test("relational mapping round-trips and keeps fields the editor does not show", () => {
  assert.deepEqual(keyChoices(shape), [["id"]]);
  assert.equal(defaultStem("urn:x:Order"), "urn:x/order/");
  assert.equal(defaultStem("https://ex.com/o#Order"), "https://ex.com/id/order/");
  assert.ok(fits("boolean", shape.columns[1]) && !fits("date", shape.columns[1]));
  const candidate = {
    name: "m", description: "", kind: "RELATIONAL", b1, resources: [{ resource_id: "t", source_id: "s", revision: 3, source_revision: 2 }],
    associations: [], source_note: "keep", review_note: "", graph_import: null,
    items: [
      { item_id: "o", iri: "urn:x:O", source_note: "", kind: "CLASS", resource_id: "t", keys: ["id"], template: "urn:x/o/{id}" },
      { item_id: "f", iri: "urn:x:f", source_note: "n", kind: "DATA_PROPERTY", subject: "o", column: "flag", datatype: "boolean", conversion: "INT01_BOOLEAN", equals: ["note", "A"] },
    ],
  };
  const body = mappingBody(readMapping("m1", candidate), { t: shape }, 4);
  assert.deepEqual(body, { mapping_id: "m1", candidate, selections: { t: digest }, expected_revision: 4 });
  assert.throws(() => mappingBody({ ...emptyMapping("RELATIONAL"), name: "x", b1 }, {}), /业务对象/);
});

test("graph mapping takes keys and manifest from the structure", () => {
  const manifest = { source_id: "s", source_revision: 1, resource_id: "g", resource_revision: 1, digest, load_batch_id: "b",
    nodes: [{ label: "A", keys: ["a"], properties: [] }, { label: "B", keys: ["b"], properties: [] }], edges: [{ start: "A", relationship: "R", end: "B", properties: ["w"] }] };
  const form = { ...emptyMapping("PROPERTY_GRAPH"), name: "g", b1 };
  Object.assign(form.graph, { resource: "g", start: "urn:B", end: "urn:A", predicate: "urn:r", edge: edgeChoices(manifest)[1].key, fields: [{ owner: "EDGE", name: "w", datatype: "integer", iri: "" }] });
  const { candidate } = mappingBody(form, { g: manifest });
  assert.deepEqual([candidate.graph.direction, candidate.graph.start.label, candidate.graph.start.keys, candidate.graph.fields[0].iri], ["IN", "B", ["b"], null]);
  assert.deepEqual(mappingBody(readMapping(form.id, candidate), { g: manifest }).candidate, candidate);
});

test("release actions and receipts", () => {
  const all = () => true;
  const row = { revision: 2, mapping_digest: digest, candidate: { kind: "RELATIONAL" }, formal: { revision: 1, generation: 1, status: "PUBLISHED" } };
  const idle = { before: { current: null, last_revision: 0 }, current: null };
  assert.equal(releaseLabel(row), "已发布 v1");
  assert.deepEqual(releaseActions(row, idle, all), ["PUBLISH_ENABLE", "PUBLISH", "REVOKE"]);
  assert.deepEqual(releaseActions(row, idle, () => false), []);
  const live = { ...row, revision: 1 };
  assert.deepEqual(releaseActions(live, idle, all), ["ENABLE", "REVOKE"]);
  assert.deepEqual(releaseActions(live, { current: { status: "ACTIVE", mapping_revision: 1 } }, all), ["REVOKE"]);
  const intent = intentFor("PUBLISH_GRAPH", {}, row, 0, idle.before);
  assert.match(intent.operation_id, /^[0-9a-f]{32}$/);
  assert.equal(intent.expected_generation, 0);
  assert.equal("before" in intent, false);
  assert.ok(receiptText("PUBLISH", { status: "PUBLISHED_NOT_ENABLED" }).ok);
  assert.ok(!receiptText("PUBLISH_ENABLE", { status: "PUBLISHED_NOT_ENABLED", failure_code: "ONTOP_UNAVAILABLE" }).ok);
});
