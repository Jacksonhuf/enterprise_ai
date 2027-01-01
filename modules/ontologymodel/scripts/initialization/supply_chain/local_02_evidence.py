"""Local approved graph manifest and an independent four-evidence acceptance client."""

import argparse
from dataclasses import replace
from decimal import Decimal

from cognitive_platform.domains.c_resources.c1_graph_access import C1GraphAccess, GraphRequest

from . import local_02_graph as graph
from .local_02_collections import connect, receipts
from .local_02_supply import Consent, READ, BATCH, k, mg, r, require, now

ap = mg.ap
TARGET = ap.EVIDENCE_TARGET
LINKS = (
    ("alt_item_ref", "ALT-01", "M005"),
    ("certification_for", "CERT-01", "QUAL-01"),
    ("qualification_item", "QUAL-01", "M005"),
    ("qualification_supplier", "QUAL-01", "S01"),
    ("contract_customer", "CV-01", "C01"),
    ("contract_item", "CV-01", "P001"),
)


def slices(data, projection, grant):
    catalog = data["mappings/catalog"]
    scopes = []
    for rel, start, end in LINKS:
        section = catalog["product-structure" if rel == "alt_item_ref" else "constraints"]
        link, = [x for x in section["relationships"] if x["type"] == rel]
        require(link["forward"], "Wrong direction")
        nodes, fields = [], []
        for table, key in ((link["source"], start), (link["target"], end)):
            item, = [n for n in projection["nodes"] if n["source"]["table"] == table and n["source"]["key"] == key]
            spec = next(block["tables"][table] for block in catalog.values() if table in block["tables"]
                        and "label" in block["tables"][table])
            require(spec["label"] in item["labels"] and item["properties"][spec["key"]] == key, "Wrong node")
            nodes.append((item["iri"], spec["label"], spec["key"], key))
            if table in mg.ERP:
                for prop in spec["properties"]:
                    if prop["property"] == spec["key"]:
                        continue
                    kind = prop["candidate_type"].split("(")[0]
                    fields.append((spec["label"], prop["property"],
                                   {"VARCHAR": "string", "DATE": "date", "DECIMAL": "decimal",
                                    "INT": "integer", "TINYINT": "integer"}[kind]))
        edge, = [(x["iri"], x["start"], x["end"]) for x in projection["relationships"]
                 if x["predicate"] == link["iri"] and x["start"] == nodes[0][0] and x["end"] == nodes[1][0]]
        scopes.append(replace(grant, key=replace(grant.key, mapping_id=TARGET), nodes=tuple(nodes), fields=tuple(fields),
                              edges=(edge,), directions=("OUT",), relationship=rel, predicate=link["iri"]))
    return scopes


class Evidence:
    def __init__(self, host):
        self.h = h = host
        db, resources, scope, records, projection, data = graph.preflight(h.active)
        self.db, self.projection = db, projection
        self.c1, origins = graph.catalog(h.active, db, resources, scope, records, projection)
        self.old = graph.Publication(h.active, h.mappings, self.c1, origins, scope, projection, data)
        self.old.resolve(h.e, self.old.grant.key)
        self.grants = slices(data, projection, self.old.grant)
        terms = {x["iri"]: x for x in h.active.b1.browse(h.e, ap.VERSION)["entities"]}
        for grant in self.grants:
            term = terms[grant.predicate]
            require(term["kinds"] == ["OBJECT_PROPERTY"] and
                    all(len(constraints) == 1 and constraints[0].endswith("#" + node[1])
                        for constraints, node in zip((term["domains"], term["ranges"]), grant.nodes)),
                    "Different predicate type " + grant.relationship)
        self.manifest = [dict(predicate=v.predicate, nodes=v.nodes, edges=v.edges, fields=v.fields) for v in self.grants]
        base = self.old.value
        imported = base.graph_import.model_copy(update={"source_manifest": "package/mappings/catalog.json"})
        self.candidate = type(base).model_validate(base.model_copy(update={
            "graph_import": imported, "name": "T04 substitution evidence",
            "source_note": "Projection " + graph.PROJECTION + " / typed evidence " + r.checksum(self.manifest)}))
        self.reader = self.service(h.mappings)
        self.scopes = ("a5/mapping/" + TARGET, "c1/resource/" + graph.RESOURCE)
        for op in ("read", "validate"):
            h.auth.allow("a5." + op, "a5.mapping", *self.scopes)
        self.body = dict(target=TARGET, candidate=ap.candidate_digest(self.candidate), revision=1,
                         expected_generation=0, source=graph.GRAPH, resource=graph.RESOURCE, model=ap.DIGEST,
                         manifest=imported.fingerprint, projection=graph.PROJECTION, fields=r.checksum(self.manifest),
                         batch=BATCH, origins=origins)
        print("manifest", TARGET, self.body["candidate"], self.body["fields"], flush=True)

    def service(self, db):
        return ap.A5Service(ap.a5_mysql.MySQLRepository(lambda: db("a5")), b1=self.h.active.b1, c1=self.c1,
                            publication_version=self.old.effective.resolve, **self.h.providers)

    def inventory(self):
        h = self.h
        ids = set(ap.catalog_ids(h.mappings))
        require(ids - {TARGET} == {ap.TARGET, ap.GRAPH_TARGET, ap.RESULT_TARGET, ap.STOCK_TARGET}, "Unknown mapping")
        rows = self.reader.list(h.e, (TARGET,))
        require(len(rows) == int(TARGET in ids) and all(x.mapping_id == TARGET and x.revision == 1 and
                x.candidate == self.candidate and x == self.reader.get(h.e, TARGET, revision=1) for x in rows),
                "Conflicting candidate")
        errors = self.reader.validate(h.e, TARGET, self.candidate)
        require(not errors, f"Invalid graph candidate {errors}")
        release = self.reader.get_formal_revision(h.e, TARGET)
        require(not release or (rows and release.revision == release.generation == 1 and release.status == "PUBLISHED"),
                "Different release")
        return bool(rows), release

    def publish(self):
        h = self.h
        for action in ("create", "publish"):
            exists, release = self.inventory()
            if release or (action == "create" and exists):
                continue
            stage = "evidence-" + action
            tables = ap.TABLES[2:] if exists else ap.TABLES[:2]
            h.consent(stage, self.body, ("专业批准并发布 0 → 1" if exists else "仅登记候选修订 1")
                      + " · " + TARGET + "\n" + graph.RESOURCE + "@1，保留原受控图清单。\n"
                      + str(LINKS) + "\n原生字段仅供 RuleFact，未声明为 B1 属性。\n候选 "
                      + self.body["candidate"] + "\n声明 " + self.body["fields"] + "\n临时 INSERT " + str(tables))
            with h.policy.window(("a5." + action,), lambda: h.auth.graph() and h.accepted(stage, self.body, writing=True)):
                h.auth.allow("a5." + action, "a5.mapping", *self.scopes)
                with r.insert(h.mappings, "a5", tables):
                    require(self.inventory() == (exists, None), "Concurrent change")
                    self.old.resolve(h.e, self.old.grant.key)
                    writer = self.service(ap.MappingConnections(h.mappings.config, readonly=False))
                    if exists:
                        writer.publish(h.e, TARGET, 1, expected_generation=0,
                                       expected_candidate_digest=self.body["candidate"], expected_asset_id=ap.ASSET)
                    else:
                        writer.create(h.e, TARGET, self.candidate)
        print("release", self.release().approval_ref)

    def release(self):
        h = self.h
        h.accepted("evidence-publish", self.body)
        row = self.reader.get(h.e, TARGET, revision=1)
        release = self.reader.get_effective_revision(h.e, TARGET)
        require(row.candidate == self.candidate and release.generation == release.revision == 1, "Graph release unavailable")
        return release

    def observe(self):
        """Independent read-only coverage, never an alternative graph provider."""
        h = self.h
        current = {}
        with self.db(graph.DOMAIN) as conn, conn.cursor() as cur:
            conn.start_transaction(consistent_snapshot=True, isolation_level="REPEATABLE READ", readonly=True)
            for table, sql, args in (
                ("bom_alternatives", "alternative_id=%s", ("ALT-01",)),
                ("item_suppliers", "item_id=%s AND plant_id=%s", ("M005", "P-N")),
                ("quality_certifications", "qualification_id=%s", ("QUAL-01",)),
                ("customer_contracts", "customer_id=%s AND item_id=%s AND plant_id=%s", ("C01", "P001", "P-N")),
            ):
                columns = [c.name for c in graph.TABLES[table].columns]
                rows = mg.query(cur, f"SELECT {','.join(columns)} FROM {table} WHERE {sql} "
                                f"ORDER BY {graph.TABLES[table].key} LIMIT 65", args)
                require(0 < len(rows) < 65, "Unknown evidence coverage")
                current[table] = [{k: str(v) for k, v in zip(columns, row, strict=True)} for row in rows]
        h.scope.check()
        audit = mg.connections(h.active, False)
        with audit("metrics_ro") as conn, conn.cursor() as cur:
            order, = mg.query(cur, "SELECT order_id,customer_id,item_id,plant_id,quantity,unit FROM customer_orders "
                               "WHERE order_id=%s LIMIT 2", ("SO-001",))
            require(order[:4] == ("SO-001", "C01", "P001", "P-N"), "Different order")
            current["order"] = list(map(str, order))
        return current

    def current_rules(self, client):
        s = client.supply
        result = {}
        for name in ("cert-validity", "contract-allows", "alt-equivalent", "cr03"):
            ref = s.refs[name]
            asset, _ = s.old.state(ref)
            version = s.versions.get(s.e, asset)
            require(version.key == s.key(ref) and version.digest == ref.digest, "Ineffective evidence target")
            if ref.kind == "RULE":
                contract = s.b2.rule_contract(s.e, ref)
                require(contract.expression.policy == "STRONG_KLEENE" and contract.expression.constraint == "HARD"
                        and all(s.refs[v.object_id] == v for v in contract.dependencies), "Different rule")
            result[name] = dict(asset=asset, ref=r.stamp(ref), approval=version.review_ref)
        return result

    def live(self):
        return self.h.auth.graph() and self.h.accepted("evidence-source", self.approved) and self.client.live()

    def resolve(self, e, key):
        require(e is self.h.e and key == self.selected.key and self.live() and
                self.release().approval_ref == self.approved["release"], "Unapproved graph scope")
        return replace(self.selected, expires=self.h.auth.expiry, evidence_ref=r.checksum(self.approved))

    def read_graph(self):
        h = self.h
        h.policy.reads["c1.graph.read"] = self.live
        expected = {n["iri"]: n["properties"] for n in self.projection["nodes"]}
        values, proofs = {}, {}
        for grant in (self.old.grant, *self.grants):
            policy = self.old if grant is self.old.grant else self
            self.selected = grant
            h.auth.allow("c1.graph.read", "c1.graph", f"c1/source/{graph.GRAPH}", f"c1/resource/{graph.RESOURCE}",
                         f"c1/source/{graph.GRAPH}/revision/1", f"c1/resource/{graph.RESOURCE}/revision/1",
                         f"a5/mapping/{grant.key.mapping_id}/1/1")
            access = C1GraphAccess(self.c1, identity_provider=h.auth, policy_provider=h.policy,
                                   policy=policy, reader=graph.ContainerReader())
            request = GraphRequest(grant.key, grant.nodes[0][0], grant.predicate, "OUT", 1,
                                   len(grant.nodes), len(grant.edges), grant.response_bytes, grant.timeout)
            result = access.read(h.e, request)
            require(result["complete"] and {(e["iri"], e["start"], e["end"]) for e in result["edges"]} == set(grant.edges),
                    "Unproven relationship")
            proofs[grant.relationship] = result["proof"]
            for node in result["nodes"]:
                actual = values.setdefault(node["key"], {})
                for field, v in node["properties"].items():
                    require(expected[node["iri"]][field] == v and actual.setdefault(field, v) == v, "Graph changed")
            print(grant.relationship, result["proof"], flush=True)
        return values, proofs

    def verify(self, client, issue, *, history=None):
        h = self.h
        self.client = client
        before = self.observe()
        rules = self.current_rules(client)
        self.approved = dict(release=self.release().approval_ref, manifest=self.body, scope=READ,
                             observation=r.checksum(before), stock=r.checksum(h.snapshot), rules=rules,
                             original=self.old.resolve(h.e, self.old.grant.key).evidence_ref)
        if issue:
            h.consent("evidence-source", self.approved, "本人确认 SC-03 来源及原双身份只读。仅 2026-06-10，P-N，SO-001。"
                      "\nBL-02 / ALT-01，M005，S01，QUAL-01 / CERT-01，C01 / P001，CT-01 / CV-01。"
                      "\n仅下列有向关系、原生字段、独立 ERP 唯一性与订单关联、库存事实、受保护回执。"
                      "\n" + str(LINKS) + "\n关系来源 " + r.checksum(before) + "\n库存 " + self.approved["stock"]
                      + "\n固定批次不代表跨源原子事务，无替代操作。")
        require(self.live(), "Missing authority")
        if history is not None:
            found = 0
            for path in h.file("four-*").parent.glob(h.file("four-*").name):
                record = r.read_record(path)
                key = "four-" + r.checksum(record)
                require(path == h.file(key) and record["reference"] == h.base and h.record(key) == record
                        and record["source"] == r.checksum(self.approved) and history[record["stock"]] == "M005"
                        and set(record["graph"]) == {g.relationship for g in (self.old.grant, *self.grants)},
                        "Wrong evidence receipt")
                print("four receipt", key, record["stock"], record["graph"], flush=True)
                found += 1
            require(found and self.live(), "No four-evidence receipt")
            return
        values, proofs = self.read_graph()
        stock = client.execute()
        require(before == self.observe() and rules == self.current_rules(client) and self.live()
                and self.release().approval_ref == self.approved["release"]
                and self.old.resolve(h.e, self.old.grant.key).evidence_ref == self.approved["original"],
                "Evidence changed")
        receipt = dict(source=r.checksum(self.approved), graph=proofs, stock=stock.evidence_ref,
                       facts=values, observed=now().isoformat(), reference=h.base)
        key = "four-" + r.checksum(receipt)
        r.persist(h.file(key), receipt)
        require(h.record(key) == receipt and self.live(), "Missing proof")
        print("four sources", key)
        acceptance(values, before, stock, self.old.data["scenarios/scenarios"]["SC-03"])


def acceptance(values, before, stock, scenario):
    """Independent test client only. Never called by B2, C1, C2, or the approval provider."""
    day = scenario["at"]
    a, q, cert, contract = (values[k] for k in ("ALT-01", "QUAL-01", "CERT-01", "CV-01"))
    # C1 separates each authorized business key from projected properties.
    for table, key, target in (("bom_alternatives", "alternative_id", "ALT-01"),
                               ("item_suppliers", "qualification_id", "QUAL-01"),
                               ("quality_certifications", "cert_id", "CERT-01"),
                               ("customer_contracts", "contract_version_id", "CV-01")):
        row = values[target]
        item, = [x for x in before[table] if x[key] == target]
        for field, value in row.items():
            require((Decimal(item[field]) == Decimal(value) if field == "substitution_ratio"
                     else str(value) == item[field]), "Unconfirmed native field")
    order, customer, product, plant, _, _ = before["order"]
    require((order, plant) == (scenario["order"], scenario["plant"]), "Wrong order scope")
    amounts = {s.name: {row.key[0][1]: Decimal(row.value) for row in s.rows} for s in stock.collections}
    require(amounts == {"on_hand": {"INV-07": 48}, "reserved": {"INV-07": 0}, "inbound": {}} and
            all(row.unit == a["unit"] == "EA" and dict(row.dimensions)["item"] == a["alternate_item_id"]
                and dict(row.dimensions)["need-date"] == day for s in stock.collections for row in s.rows), "Wrong stock")
    # execute_verified_facts attests even a zero-row terminal page for each collection.
    require(len(stock.collections) == 3 and stock.evidence_ref
            and all(part.evidence_ref for part in stock.collections), "Missing stock coverage")
    projected = mg.scenarios.stock_result(amounts, 0, complete_empty_as_zero=True)["projected"]
    converted = projected * Decimal(a["substitution_ratio"])
    applicable = [x for x in before["customer_contracts"] if x["status"] == "EFFECTIVE"
                  and x["valid_from"] <= day < x["valid_to"]]
    facts = (a["status"] == "APPROVED" and a["bom_line_id"] == scenario["line"] and a["plant_id"] == plant
             and a["effective_from"] <= day < a["effective_to"] and a["alternate_item_id"] == "M005",
             converted >= scenario["need"],
             q["supplier_id"] == "S01" and q["item_id"] == a["alternate_item_id"] and q["plant_id"] == plant
             and cert["qualification_id"] == "QUAL-01" and cert["purpose"] == "SUBSTITUTION"
             and all(x["status"] == "APPROVED" and x["valid_from"] <= day < x["valid_to"] for x in (q, cert)),
             len(applicable) == 1 and applicable[0]["contract_version_id"] == "CV-01"
             and contract["customer_id"] == customer and contract["item_id"] == product and contract["plant_id"] == plant
             and contract["contract_id"] == "CT-01" and contract["version"] == 1 and contract["allows_substitution"] == 1)
    require(facts == (True,) * 4 and converted == 24, "Independent evidence mismatch")
    print("Independent SC-03", facts, converted, mg.scenarios.evaluate_alternative(facts), "no execution")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("inspect", "publish", "verify", "issue", "receipts"))
    parser.add_argument("--confirm-local-development", action="store_true", required=True)
    mode = parser.parse_args().mode
    with k.daily.serialized():
        if mode in ("inspect", "publish"):
            obj = Evidence(Consent())
            print("inventory", obj.inventory())
            if mode == "publish":
                obj.publish()
        else:
            clients = connect()
            client = clients[1]
            Evidence(client.host).verify(client, mode == "issue",
                                         history=receipts(clients) if mode == "receipts" else None)


if __name__ == "__main__":
    main()
