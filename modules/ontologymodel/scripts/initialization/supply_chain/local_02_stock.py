"""DEV_ONLY approved stock slot. Keep separate identities, release and deployment."""

import argparse
from datetime import datetime
from decimal import Decimal
import re

from cognitive_platform.domains.c_resources import c2_reviewed as projection

from . import local_02_result as r
from .local_02_supply import Consent, READ, STOCK, TABLES, BATCH, k, mg
from .local_02_activation import check_serial, now
from .validation.checks import require

ap, rt, host = r.ap, r.rt, r.host


class StockChannels(mg.Connections):
    domains = {key + "_stock_ro": (db, dict.fromkeys(TABLES, ("SELECT",)))
               for key, db in (("erp", "ontology_demo_database"), ("facts", "cognitive_platform_data"))}


class Stock(r.Run, Consent):
    mapping_id = STOCK
    required_mappings = {ap.TARGET, ap.GRAPH_TARGET, ap.RESULT_TARGET}
    label, prefix, channel_type = "stock", "05m-", StockChannels
    sources = {key: "t04-" + key + "-stock-source" for key in ("erp", "facts")}
    resource_sets = {table: {key: "t04-" + key + "-" + table.replace("_", "-") for key in ("erp", "facts")}
                     for table in TABLES}
    field_summary = "独立键 inventory_id 与 inbound_id，按库存、在途原语义字段映射，无跨集合联接。"

    def __init__(self):
        Consent.__init__(self)
        self.ids = ["c1/source/" + v for v in self.sources.values()]
        self.ids.extend("c1/resource/" + v for items in self.resource_sets.values() for v in items.values())
        self.range = dict(READ, sources=self.sources, resources=self.resource_sets,
                          accounts=[mg.account(key) for key in StockChannels.domains],
                          catalog=self.manifest["files"]["mappings/catalog.json"])
        require(self.manifest["observation"]["batch"] == BATCH, "Different batch")
        self.auth.allow("c1.read", "c1.metadata", *self.ids)
        self.auth.allow("c1.structure.read", "c1.metadata", *self.ids, *(s + "/revision/1" for s in self.ids))

    def file(self, name):
        # The A6 confirmation and the C2 switch must never share a decision.
        return super().file("stock-activate" if name == "activate" else name)

    def slice_id(self):
        return BATCH

    def verify(self):
        self.ready()
        ap.check_upstream(self.active)

    def prepare_reads(self):
        self.consent("read", self.range, "建立专用回环 t04r1_erp_stock_ro 和 t04r1_facts_stock_ro。"
                     "\n仅各自 inventory 与 inventory_inbound SELECT，原生结构与固定批次独立只读核验。"
                     "\n仅本机 C1、A5、C2 目标范围。\n" + str(READ))
        self.channels = mg.readonly_channels(self.active, True, StockChannels, self.prefix)
        self.ready()
        self.register()

    def mapping(self):
        self.catalog()
        items, resources, structures = [], [], {}
        self.structure = ap.C1StructureReader(self.c1)
        tables = self.data["mappings/catalog"]["stock-and-purchasing"]["tables"]
        for table in TABLES:
            resource = self.relations[table, "facts"]
            fields = tables[table]
            root = ap.ClassItem(item_id=table.replace("_", "-"), resource_id=resource.resource_id,
                                iri=fields["iri"], keys=(fields["key"],), template=fields["template"])
            items.append(root)
            items.extend(ap.DataItem(item_id=root.item_id + "-" + f["column"].replace("_", "-"),
                                     subject=root.item_id, **f) for f in fields["fields"]
                         if f["column"] not in ("storage_location", "source_id"))
            resources.append(resource)
        self.value = ap.Candidate(name="T04 stock facts", kind="RELATIONAL", b1=ap.candidate().b1,
                                  resources=tuple(resources), items=tuple(items))
        self.reader = self.a5(self.mappings)
        self.mapping_scopes = ("a5/mapping/" + STOCK, *("c1/resource/" + x.resource_id for x in resources))
        for action in ("read", "validate", "derive"):
            self.auth.allow("a5." + action, "a5.mapping", *self.mapping_scopes)
        errors = self.reader.validate(self.e, STOCK, self.value)
        require(not errors, f"Invalid mapping {errors}")
        for resource in resources:
            structures[resource.resource_id] = self.structure.read(self.e, resource)
        self.mapping_body = dict(mapping=STOCK, candidate=ap.candidate_digest(self.value),
                                 resources=[r.stamp(x) for x in resources], structure=ap.structure_digest(structures),
                                 model=r.stamp(self.value.b1), asset=ap.ASSET, review=ap.REVIEW_REF,
                                 native={n: v.native_digest for n, v in structures.items()},
                                 template=[tables[t]["template"] for t in TABLES])
        print("candidate", self.mapping_body["candidate"], self.mapping_body["structure"])
        self.inspect_mapping()

    def status_check(self):
        self.runtime()
        pointer = self.c2.get_runtime_pointer(self.e, self.slot)
        if pointer.current is not None:
            self.c2 = self.service(host.adapter(host.LocalDeployment(self.config), rt.LIMITS))
        status = self.status()
        print("status", status.status if status else None, "last", pointer.last_revision)

    def prepare(self):
        self.runtime()
        require(self.status() is None, "Check prior preparation")
        self.consent("prepare", self.prepare_body,
                     f"仅派生 {STOCK} 代1，当前空，候选修订1。临时配置 INSERT、槽 last_revision 更新后回收。"
                     f"\n配置 {self.config.ref.digest}\nOBDA {self.config.obda_digest}\n"
                     "部署私有 Ontop 5.5.0，t04r1_facts_stock_ro。验证本机两资源 M002/M005 范围，激活另批。")
        with self.preparing():
            check_serial(self.active.instance)
            with self.runtime_db.preparation():
                require(self.status() is None, "Slot changed")
                created = self.c2.prepare_runtime_config(self.e, self.slot)
            require(created == self.status() and created.status == "PREPARED" and
                    self.c2.export_candidate(self.e, created.ref) == self.config, "Check candidate")
        self.runtime_db.check()
        print("PREPARED", created.ref.digest, "C2 grants restored")

    def serve(self):
        self.runtime()
        with self.preparing():
            require(self.status().status == "PREPARED" and
                    self.c2.export_candidate(self.e, self.config.ref) == self.config, "Wrong candidate")
        revoked = self.auth.revoked
        self.auth.revoked = lambda: revoked() or any(self.file(n).with_suffix(".revoked").exists()
                                                    for n in ("read", "publish", "prepare", "activate"))
        host.serve(self.config, self.active, connections=self.channels)

    def audit(self):
        """Independent same-transaction source enumeration per DB. No runtime fallback."""
        self.ready()
        result = {}
        for key in self.sources:
            with self.channels(key + "_stock_ro") as conn, conn.cursor(dictionary=True) as cur:
                conn.start_transaction(consistent_snapshot=True, isolation_level="REPEATABLE READ", readonly=True)
                for table in TABLES:
                    fields = self.data["mappings/catalog"]["stock-and-purchasing"]["tables"][table]
                    columns = [f["column"] for f in fields["fields"] if f["column"] not in ("storage_location", "source_id")]
                    require(all(re.fullmatch("[a-z_]+", n) for n in columns), "Invalid owner projection")
                    cur.execute(f"SELECT {','.join(columns)} FROM {table} WHERE plant_id=%s AND item_id IN (%s,%s) "
                                f"ORDER BY {fields['key']} LIMIT 65", (READ["plant"], *READ["items"]))
                    rows = [{n: str(v) for n, v in row.items()} for row in cur.fetchall()]
                    require(len(rows) < 65 and result.setdefault(table, rows) == rows, "Different origin or excessive rows")
        groups = {}
        for item in READ["items"]:
            scope = dict(self.data["scenarios/scenarios"]["SC-02"], item=item)
            require((scope["plant"], scope["observation"], scope["need_date"], scope["unit"]) ==
                    (READ["plant"], READ["observation"], READ["demand"], READ["unit"]), "Changed scope")
            sets = mg.scenarios.stock_sets(result, scope)
            groups[item] = {n: {key: str(amount) for key, amount in ledger.items()} for n, ledger in sets.items()}
        return dict(groups=groups, content=r.checksum(result), rows=result, authorization=self.base,
                    batch=BATCH, scope=self.mapping_body, release=self.release.approval_ref)

    def read_key(self, audit, table, key, timeout):
        resource = self.relations[table, "facts"]
        part, iri, query = projection.fact_projection(self.config, self.value, resource.resource_id, key,
                                                     "plant_id", READ["plant"])
        session = host.session_for(self.config)
        submitted = r.fingerprint(query)
        before = set(host.receipts(session["session"], submitted))
        payload = host.adapter(None, rt.LIMITS, self.config)._fetch(host.endpoint(session), query, timeout)
        sql = host.reformulation(session, submitted, before)
        native = sql.split("\nSELECT ")
        require(len(native) == 2, "No native projection")
        columns, sep, tail = native[1].replace(chr(96), "").partition("\nFROM ")
        pk = part.items[0].keys[0]
        predicates = [f"'{key}' = v1.{pk}", f"'{READ['plant']}' = v1.plant_id"]
        require(sep and not re.search(r"(?i)\b(SELECT|JOIN|UNION|FROM|SUM|AVG|COUNT)\b|;", columns)
                and any(tail == table + " v1\nWHERE (" + " AND ".join(order) + ")\nLIMIT 2"
                        for order in (predicates, reversed(predicates))), "Wrong SQL bounds")
        values = projection.row_values(payload, part, iri)
        expected, = (x for x in audit["rows"][table] if x[pk] == key)
        require(values.keys() == expected.keys(), "Different row shape")
        for field in part.items[1:]:
            actual, wanted = values[field.column], expected[field.column]
            if field.datatype == "decimal":
                require(re.fullmatch(r"-?[0-9]{1,18}(?:\.[0-9]{1,4})?", actual)
                        and Decimal(actual) == Decimal(wanted), "Wrong amount")
            elif field.datatype == "dateTime":
                require(datetime.fromisoformat(actual) == datetime.fromisoformat(wanted), "Different observation")
            else:
                require(actual == wanted, "Wrong value")
        return values, dict(submitted=submitted, sql=r.fingerprint(sql), row=r.checksum(values))

    def validate(self):
        self.runtime()
        require(self.status().status == "PREPARED", "Check status")
        with self.preparing():
            host.check_components()
            session = host.session_for(self.config)
            audit = self.audit()
            proofs = []
            for table, name in zip(TABLES, ("on_hand", "inbound")):
                key = next(iter(audit["groups"]["M002"][name]))
                _, proof = self.read_key(audit, table, key, rt.LIMITS.timeout)
                proofs.append(proof)
                print("probe", table, proof, flush=True)
            require(audit == self.audit() and session == host.session_for(self.config), "Snapshot changed")
            body = dict(config=r.stamp(self.config.ref), session=session["session"], snapshot=r.checksum(audit),
                        probes=[r.checksum(proofs)])
            for file, data in ((self.file("snapshot"), audit), (host.artifact(host.PROOF, self.config), body)):
                if not file.exists():
                    r.persist(file, data)
                require(r.read_record(file) == data, "Deployment probe differs")
            adapter = host.adapter(host.LocalDeployment(self.config), rt.LIMITS)
            check_serial(self.active.instance)
            status = self.service(adapter).validate_runtime_config(self.e, self.config.ref)
            require(status.status == "VALIDATED" and status == self.status(), "Not validated")
            print("VALIDATED", r.checksum(r.stamp(status.binding)))

    def deployed(self):
        self.runtime()
        self.deployment = host.LocalDeployment(self.config)
        self.adapter = host.adapter(self.deployment, rt.LIMITS)
        self.c2 = self.service(self.adapter)
        self.status_row = self.status()
        require(self.status_row.status in ("VALIDATED", "ACTIVE"), "Wrong status")
        self.binding = self.status_row.binding
        self.connection = self.observe(self.e, self.slot).connection
        self.adapter.verify_binding(self.config, self.connection, self.binding)
        self.snapshot = self.record("snapshot")
        require(self.deployment.proof["snapshot"] == r.checksum(self.snapshot) and self.snapshot == self.audit(),
                "Different stock snapshot")
        self.activation_body = dict(self.prepare_body, deployment=r.stamp(self.binding), snapshot=r.checksum(self.snapshot))
        self.confirmation = "local.activate." + r.checksum(self.activation_body)

    def activated(self):
        require(host.enabled(self.config), "Stock deployment withdrawn")
        return super().activated()

    def activate(self):
        self.deployed()
        if self.status_row.status == "VALIDATED":
            body = self.activation_body
            self.confirm("activate", body, f"仅激活独立 {STOCK}，代 1、当前空 → 修订 1。\n"
                         f"配置 {self.config.ref.digest}\n部署 {r.checksum(r.stamp(self.binding))}\n"
                         f"身份 {self.binding.readonly_identity_ref}，已验证库存和在途独立键、工厂范围。\n"
                         "允许本机 C2 激活、记录持久回执和失效控制。无班次切换，正式来源和事实查询另批。")
            with self.policy.window(("c2.activate",), lambda: self.accepted("activate", body, writing=True)):
                check_serial(self.active.instance)
                self.allow("activate")
                require(self.status() == self.status_row, "Current changed")
                self.status_row = self.service(self.adapter).activate_runtime_config(
                    self.e, self.config.ref, expected_current=None, confirmation=self.confirmation)
                require(self.status() == self.status_row, "Activation needs readback")
        self.activated()
        print("ACTIVE", self.status_row.activation_event_ref)




def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare_reads", "register", "publish", "prepare", "serve", "mapping", "status_check", "validate", "activate"))
    parser.add_argument("--confirm-local-development", action="store_true", required=True)
    mode = parser.parse_args().mode
    if mode == "serve":
        Stock().serve()
        return
    with k.daily.serialized():
        getattr(Stock(), mode)()


if __name__ == "__main__":
    main()
