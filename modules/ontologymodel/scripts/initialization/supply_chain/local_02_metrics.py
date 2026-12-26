"""Explicit LOCAL-02 B2 candidate registration and independent, read-only scenario checks."""

import argparse
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from uuid import uuid4

from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef
from cognitive_platform.domains.b_cognition import b2_model as model, b2_mysql
from cognitive_platform.domains.b_cognition.b1_search import B1Search
from cognitive_platform.domains.b_cognition.b2_service import B2Service
from cognitive_platform.domains.b_cognition.b2_validation import validate_expression
from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from . import local_02_daily as daily, local_02_graph as graph, local_02_mapping as ap
from .initialize import ROOT, digest, json_bytes, load
from .knowledge.payloads import b2_payload
from .local_02_accounts import HOST, METADATA, STORE, account, admin
from .local_02_activation import check_serial, fingerprint, now, persist, read_record, sealed_bytes
from .local_02_dev import Connections, DevelopmentAuthority, native_structure, verify_connection
from .validation import scenarios
from .validation.checks import require
from .validation.local_verify import build_rows, management_layout, query, read_new_rows


METRICS = ("otd", "projected-availability")
RULES = ("cr03", "cert-validity", "contract-allows")
TABLES = ("b2_object", "b2_version")
FACTS = ("metric_results", "customer_orders", "atp_commitments", "inventory", "inventory_inbound")
ERP = ("bom_alternatives", "item_suppliers", "quality_certifications", "customer_contracts")
REVOKED = STORE / "05g-read.revoked"


def inputs():
    manifest = load("package/manifest.json")
    data = {}
    for key in ("knowledge/seeds", "knowledge/order", "metadata/resources", "mappings/catalog",
                "business_data/coverage", "scenarios/scenarios", "scenarios/independent-oracle"):
        path = key + ".json"
        require(digest((ROOT / "package" / path).read_bytes()) == manifest["files"][path], "Package changed")
        data[key] = load("package/" + path)
    entries = data["knowledge/seeds"]["assets"]
    order = data["knowledge/order"]
    require(len(entries) == len(order) == len(set(order)) and {x["id"] for x in entries} == set(order)
            and all(order.index(dep) < order.index(x["id"]) for x in entries for dep in x.get("depends", ())),
            "Invalid knowledge order")
    selected = {x["id"]: x for x in entries if x["id"] in METRICS + RULES}
    require(len(selected) == len(METRICS + RULES) and all(
        x["version"] == "1.0.0" and x["approval"] == "PENDING"
        and x["category"] == ("B2.2" if name in METRICS else "B2.3") for name, x in selected.items()),
        "Candidate selection changed")
    values = {key: b2_payload(x, ap.candidate().b1) for key, x in selected.items()}
    return manifest, data, values


RULE_ORDER = ("alt-equivalent", "cert-validity", "contract-allows", "cr03")


def rule_candidates(data, previous):
    """Build pending v2 requirements. Missing Mapping terms stay external evidence requirements."""
    from .knowledge.payloads import semantic

    entries = {x["id"]: x for x in data["knowledge/seeds"]["assets"]}
    require(all(entries[k]["approval"] == "PENDING" and entries[k]["version"] == "1.0.0" for k in RULE_ORDER)
            and entries["cr03"]["depends"] == list(RULE_ORDER[:-1]), "Rule selection changed")
    anchor = ap.candidate().b1
    result = {k: previous[k] for k in METRICS}
    result["alt-equivalent"] = b2_payload(entries["alt-equivalent"], anchor)
    day = model.RuleInput(name="at", datatype="date")
    plant = model.RuleInput(name="plant", datatype="string")
    quantity = dict(datatype="decimal", unit="EA", scale=4)

    def text(name):
        return model.RuleInput(name=name, datatype="string")

    def fact(name, expected, *scope):
        datatype = "boolean" if type(expected) is bool else "string"
        return model.Comparison(name=name, left=model.RuleFact(name=name, datatype=datatype, scope_inputs=scope),
                                operator="EQ", right=model.RuleLiteral(datatype=datatype, value=expected))

    def dates(prefix):
        return tuple(model.Comparison(name=prefix + label,
                                      left=model.RuleFact(name=prefix + label, datatype="date"),
                                      operator=op, right=model.Parameter(name="at"))
                     for label, op in (("-from", "LE"), ("-to-exclusive", "GT")))

    def relation(name, predicate, target, key):
        return model.RelationExists(name=name, relation=semantic(anchor, predicate, "OBJECT_PROPERTY"),
                                    target=semantic(anchor, target, "CLASS"), target_key=key)

    def add(name, params, nodes, applies=None):
        rule = previous[name]
        group = model.Logic(op="AND", name="satisfied", children=tuple(n.name for n in nodes))
        expression = model.EvidenceRule(schema_version=2, subject=rule.references[0], constraint="HARD",
                                        inputs=params, applies=applies, decision=(*nodes, group))
        result[name] = rule.model_copy(update={"expression": expression})

    add("cert-validity", (day, plant, text("qualification"), text("alternate")), (
        relation("qualification-link", "certification_for", "ItemSupplier", "qualification"),
        fact("qualified-item-and-plant", True, "qualification", "alternate", "plant"), fact("qualification-status", "APPROVED"),
        *dates("qualification"), fact("certification-status", "APPROVED"),
        fact("purpose", "SUBSTITUTION"), *dates("certification")))
    add("contract-allows", (day, plant, text("customer"), text("product")), (
        relation("customer-link", "contract_customer", "Customer", "customer"),
        relation("product-link", "contract_item", "Item", "product"),
        fact("unique-applicable-version", True, "customer", "product", "plant", "at"), fact("contract-plant-match", True, "plant"),
        fact("contract-status", "EFFECTIVE"), *dates("contract"), fact("allows-substitution", True)))

    def child(name, key):
        rule = result[name]
        return model.RuleUse(name=name, subject_key=key, reference=reference(name, rule),
                             bindings=tuple((i.name, i.name) for i in rule.expression.inputs))

    status = model.RuleAttribute(datatype="string", field=semantic(anchor, "approval_status", "DATATYPE_PROPERTY"))
    equivalent = model.RuleMetric(reference=reference("alt-equivalent", result["alt-equivalent"]),
                                  scope_inputs=("line", "alternate", "plant", "at"), **quantity)
    add("cr03", (day, plant, text("line"), text("alternate"), text("qualification"), text("certificate"),
                 text("customer"), text("product"), text("contract"), model.RuleInput(name="need", **quantity)), (
        model.Comparison(name="approved", left=status, operator="EQ",
                         right=model.RuleLiteral(datatype="string", value="APPROVED")),
        fact("line-and-plant-match", True, "line", "plant"), relation("alternate-link", "alt_item_ref", "Item", "alternate"),
        *dates("alternative"),
        model.Comparison(name="enough", left=equivalent, operator="GE", right=model.Parameter(name="need")),
        child("cert-validity", "certificate"), child("contract-allows", "contract")),
        applies=(fact("substitution-applicable", True),))
    return result


class Channels(Connections):
    domains = {"b2": (METADATA, dict.fromkeys(TABLES, ("SELECT",))),
               "metrics_ro": ("cognitive_platform_data", dict.fromkeys(FACTS, ("SELECT",)))}


def readonly_channels(active, enroll, channels, prefix, *, rules=False, directory=STORE):
    config = dict(uuid=active.instance, passwords={})
    for domain, (database, tables) in channels.domains.items():
        if rules and domain != "b2":
            continue
        path = directory / (prefix + domain + ".dpapi")
        user = account(domain)
        principal = f"'{user}'@'{HOST}'"
        if enroll and not path.exists():
            check_serial(active.instance)
            require(not admin(f"SELECT Host FROM mysql.user WHERE User='{user}'", "05G login check"),
                    "Existing unbound login")
            require(admin("SELECT @@general_log, @@log_raw, @@mandatory_roles, @@lower_case_table_names;", "settings")
                    == [("0", "0", "", "1")], "Unexpected MySQL settings")
            plugins = admin("SELECT PLUGIN_NAME FROM information_schema.PLUGINS WHERE PLUGIN_TYPE='AUDIT' "
                            "AND PLUGIN_STATUS='ACTIVE';", "audit")
            require({r[0] for r in plugins} <= {"sha2_cache_cleaner", "mysqlx_cache_cleaner"}, "Unknown audit plugin")
            rows = admin(f"CREATE USER {principal} IDENTIFIED BY RANDOM PASSWORD ACCOUNT LOCK", "05G enrollment")
            require(len(rows) == 1 and rows[0][:2] == (user, HOST) and rows[0][2], "Enrollment incomplete")
            persist(path, dict(user=user, instance=fingerprint(active.instance), password=rows[0][2]))
            require(read_record(path)["password"] == rows[0][2], "Missing protected credential")
            for name in tables:
                admin(f"GRANT SELECT ON {database}.{name} TO {principal}", "05G read access")
            admin(f"ALTER USER {principal} ACCOUNT UNLOCK", "05G enrollment completion")
        entry = read_record(path)
        require(entry["user"] == user and entry["instance"] == fingerprint(active.instance), "Different login")
        config["passwords"][domain] = dict(password=entry["password"], staged=False)
    db = channels(config, readonly=True)
    for domain in config["passwords"]:
        verify_connection(db, domain, "")
    return db


def connections(active, enroll, *, rules=False):
    db = readonly_channels(active, enroll, Channels, "05g-", rules=rules)
    layout, _ = management_layout((ROOT / "package/metadata/02-reused-migrations.sql").read_text(encoding="utf8"))
    with db("b2") as conn, conn.cursor() as cursor:
        columns = query(cursor, "SELECT TABLE_NAME,COLUMN_NAME,COLUMN_TYPE FROM information_schema.COLUMNS "
                        "WHERE TABLE_SCHEMA=%s ORDER BY TABLE_NAME,ORDINAL_POSITION", (METADATA,))
        require(columns == [(t, n, k) for t in TABLES for n, k in layout[t]], "Different B2 layout")
    return db


def reference(name, definition):
    return model.B2Reference(kind=definition.kind, object_id=name, revision=1, digest=model.fingerprint(definition))


def identity(ref):
    return ProfessionalRef(AssetKind.B2_METRIC if ref.kind == "METRIC" else AssetKind.B2_RULE, ref.object_id)


class LocalScope:
    """Additional scope for this runner only. The original daily record stays unchanged."""

    def __init__(self, active, values, enroll, *, rules=False):
        auth = self.auth = active.authority
        self.evidence = active.evidence
        self.deadline = None
        self.rules = rules
        self.path = STORE / (("05h-read-" if rules else "05g-read-") + auth.grant_id + ".dpapi")
        self.revocation = STORE / "05h-read.revoked" if rules else REVOKED
        scope = dict(daily=auth.grant_id, instance=fingerprint(active.instance), model=ap.DIGEST,
                     definitions=[reference(k, v).model_dump() for k, v in sorted(values.items())],
                     tables=list(TABLES), facts=[] if rules else list(FACTS), erp=[] if rules else list(ERP))
        require(not self.revocation.exists(), "Supplement revoked")
        if rules and enroll and not self.path.exists():
            daily.confirm("05H · 候选读取",
                          f"本机实例 {scope['instance'][:12]}。沿用登记用户、本期应用及 B2 只读账号，至 {auth.expiry.isoformat()} UTC。\n"
                          f"仅核验 B2 与 A1 存量、候选静态依赖、版本读回及缺权拒绝。\n{', '.join(values)}\n"
                          "不含写入、审核、生效或执行。可用 05h-read.revoked 撤销。")
            persist(self.path, dict(scope=scope, issued=now().isoformat(), expires=auth.expiry.isoformat()))
        if not rules and enroll and not self.path.exists():
            daily.confirm("05G · 独立只读范围及最小账号",
                          f"本机实例 {scope['instance'][:12]} · 仅随本期日常授权有效至 {auth.expiry.isoformat()} UTC\n"
                          f"B2 {', '.join(values)} 候选查重、专业读取、来源候选存证与拒绝验证。\n"
                          f"新建回环 t04r1_b2，仅 SELECT {', '.join(TABLES)}。\n"
                          f"新建回环 t04r1_metrics_ro，仅 SELECT 事实库 {', '.join(FACTS)}。\n"
                          f"复用来源只读账号核对 {', '.join(ERP)}。仅本机 SC-01/02/03 初始化行。\n"
                          "不授权写库、正式审核、生效或执行。可用 05g-read.revoked 撤销。")
            persist(self.path, dict(scope=scope, issued=now().isoformat(), expires=auth.expiry.isoformat()))
        self.seal = sealed_bytes(self.path)
        record = read_record(self.path)
        require(record["scope"] == scope and datetime.fromisoformat(record["issued"]) <= now()
                < datetime.fromisoformat(record["expires"]) == auth.expiry, "Wrong read scope")
        self.access = AccessControl(auth, self)
        self.check_scopes = tuple(("05h/" if rules else "05g/") + name
                                  for name in (TABLES if rules else TABLES + FACTS + ERP))
        auth.allow("b2.local.check", "b2.local", *self.check_scopes)
        for name, value in values.items():
            if not rules and name in RULES:
                continue
            ref = reference(name, value)
            key = ref.key().scope()
            auth.allow("a1.read", "a1.binding", identity(ref).scope())
            auth.allow("b2.read", "b2.definition", key, key + "/version/1", "b2/domain/" + value.domain)
        self.check()

    def grant(self, principal, request):
        if self.revocation.exists() or sealed_bytes(self.path) != self.seal:
            return None
        if request.action == "b2.create":
            if not self.deadline or now() >= self.deadline:
                return None
        elif request.action not in ("b2.read", "b2.local.check", "b2.source.read"):
            return None
        return DevelopmentAuthority.grant(self.auth, principal, request)

    def check(self):
        self.access.authorize(self.evidence, AccessRequest("b2.local.check", "b2.local", frozenset(self.check_scopes)))


def audit_data(active, db, manifest, data):
    """Standalone acceptance only. Never used by the acquisition reader."""
    erp = graph.lineage(active, graph.LABELS, enroll=False)
    seed = build_rows(manifest["observation"])
    records = {r["key"]: r for r in data["metadata/resources"]["resources"]}
    rows = {}
    for channel, domain, names, prefix in ((db, "metrics_ro", FACTS, "facts"), (erp, graph.DOMAIN, ERP, "erp")):
        for name in names:
            record = records[prefix + "." + name]
            native_structure(channel, domain.removesuffix("_ro"), record)
        with channel(domain) as conn, conn.cursor() as cursor:
            conn.start_transaction(consistent_snapshot=True, isolation_level="REPEATABLE READ", readonly=True)
            rows.update(read_new_rows(cursor, channel.domains[domain][0], seed, names))
    requests, oracle = data["scenarios/scenarios"], data["scenarios/independent-oracle"]
    detail = scenarios.delivered_otd(rows, requests["SC-01"])
    result = scenarios.direct_otd(rows["metric_results"], requests["SC-01"], authorized_scope="P-N/STRATEGIC/2026-06")
    require(detail == {k: v for k, v in oracle["SC-01"].items() if k != "detail_reads_for_direct"}
            and result == detail["value"], "SC-01 mismatch")
    stock = requests["SC-02"]
    sets = scenarios.stock_sets(rows, stock)
    actual = scenarios.stock_result(sets, stock["need"])
    fanout = len(sets["inbound"]) * actual["current"] + len(sets["on_hand"]) * actual["inbound"]
    require(dict(actual, invalid_join=fanout) == oracle["SC-02"], "SC-02 mismatch")
    for name, ledger in sets.items():
        checksum = digest("\n".join(f"{k}={v:.4f}" for k, v in sorted(ledger.items())).encode())
        require(dict(keys=sorted(ledger), count=len(ledger), key_value_sha256=checksum)
                == data["business_data/coverage"]["SC-02_collections"][name], "Fixture coverage mismatch")
    four, converted = scenarios.alternative_facts(rows, requests["SC-03"], stock)
    require(four == (True,) * 4 and converted == oracle["SC-03"]["converted_stock"], "SC-03 evidence mismatch")
    print("Independent only", {k: len(v) for k, v in rows.items()}, detail, result, actual, fanout, four, converted)


def inventory(db):
    with db("b2") as conn, conn.cursor() as cursor:
        return dict(((kind, name), revision) for kind, name, revision in
                    query(cursor, "SELECT kind,object_id,current_revision FROM b2_object "
                          "WHERE kind IN ('METRIC','RULE') ORDER BY kind,object_id LIMIT 7"))


def service(active, db, scope, reader=None):
    return B2Service(b2_mysql.MySQLRepository(lambda: db("b2")), access=scope.access,
                     semantic=B1Search(active.b1), metric_source_reader=reader, rule_identities=active.authority)


def inspect(active, db, scope, values):
    scope.check()
    catalog = inventory(db)
    require(catalog.keys() <= {(v.kind, k) for k, v in values.items()} | {("METRIC", "alt-equivalent")}
            and all(rev == 1 for rev in catalog.values()), "Check additional B2 IDs or revisions")
    b2 = service(active, db, scope)
    semantic = B1Search(active.b1)
    missing = []
    for name, value in values.items():
        if not scope.rules and name in RULES:
            continue
        ref = reference(name, value)
        bound = active.assets.find_by_professional_ref(active.evidence, identity(ref))
        require(bound is None or (name == "otd" and bound == "fd4cfb73eb684a2098de8ee6d37f53e1"
                and ref.digest == "d86144c8caa436e78a63cea4755698af47858f7c8c3cbb6da4f1098550a65ee0"),
                "Review existing A1 binding")
        for term in value.references:
            semantic.unit(active.evidence, term)
        if value.expression and not isinstance(value.expression, model.EvidenceRule):
            validate_expression(value.expression, lambda term: semantic.unit(active.evidence, term))
        if (ref.kind, name) in catalog:
            row = b2.get(active.evidence, ref.key(), revision=1)
            require(row.definition == value and row.digest == ref.digest and row.revision == 1, "B2 conflict")
        elif name in (RULE_ORDER if scope.rules else METRICS):
            missing.append(ref)
        elif scope.rules:
            raise ValueError("Existing 05G candidate missing")
        print(name, ref.digest, "stored" if (ref.kind, name) in catalog else "absent", "A1", bound or "unbound")
    scope.check()
    return missing


@contextmanager
def candidate_window(active, db, scope, missing):
    check_serial(active.instance)
    original = ap.grants(db, "b2")
    principal = f"'{account('b2')}'@'{HOST}'"
    rights = {"b2_object": "INSERT, UPDATE (object_id)", "b2_version": "INSERT"}
    daily.confirm("05H · 仅登记下列 DEMO 候选" if scope.rules else "05G · 仅登记下列 B2.2 DEMO 候选",
                  f"本机实例 {fingerprint(active.instance)[:12]}，B1 1.2.0，种子 1.0.0\n"
                  + "\n".join(f"{r.object_id}@1  SHA-256 {r.digest}" for r in missing)
                  + "\n确认无其他写者。仅为上述候选向 t04r1_b2 临时授予 b2_object、b2_version INSERT，"
                    "另仅为 FOR UPDATE 锁临时增加 b2_object.UPDATE(object_id)，不执行 UPDATE。最长 30 分钟，结束立即回收。"
                  + ("规则候选 HARD、默认 Strong Kleene，等效量仅为知识候选。"
                     if scope.rules else "另存未审核来源需求。") + "无审核、A1 登记、A6 生效或发布。")
    issued = now()
    deadline = min(issued + timedelta(minutes=30), scope.auth.expiry)
    decision = dict(issued=issued.isoformat(), deadline=deadline.isoformat(), daily=scope.auth.grant_id,
                    instance=fingerprint(active.instance), rights=rights, register=[r.model_dump() for r in missing])
    path = STORE / (("05h-create-" if scope.rules else "05g-create-") + uuid4().hex + ".dpapi")
    persist(path, decision)
    scope.check()
    check_serial(active.instance)
    require(now() < deadline and read_record(path) == decision, "Consent unavailable")
    attempted = []
    try:
        for table in TABLES:
            attempted.append(table)
            admin(f"GRANT {rights[table]} ON {METADATA}.{table} TO {principal}", "05G temporary write")
        expected = {f"GRANT SELECT, {rights[t]} ON {METADATA}.{t} TO {account('b2')}@{HOST}" for t in TABLES}
        expected.add(f"GRANT USAGE ON *.* TO {account('b2')}@{HOST}")
        require(ap.grants(db, "b2") == expected, "Unexpected temporary grants")
        scope.deadline = deadline
        scope.auth.allow("b2.create", "b2.definition", "b2/domain/" + ap.VERSION.model.domain,
                         *(r.key().scope() for r in missing))
        yield Channels(db.config, readonly=False)
    finally:
        scope.deadline = None
        for policy in scope.auth.policy.values():
            policy.pop(("b2.create", "b2.definition"), None)
        restore_grants(db, original, attempted, rights, principal)
        print("B2 original grants restored")


def restore_grants(db, original, attempted, rights, principal):
    # Table and column grants can be removed separately. Check the actual postcondition on a new connection.
    errors = []
    for table in reversed(attempted):
        for permission in rights[table].split(", "):
            try:
                admin(f"REVOKE {permission} ON {METADATA}.{table} FROM {principal};", "B2 cleanup")
            except Exception:
                errors.append((table, permission))
    require(ap.grants(db, "b2") == original, "Check B2 permissions before continuing")
    if errors:
        print("B2 revoke reported errors, original grants independently verified", errors)


def register(active, db, scope, values, missing):
    with candidate_window(active, db, scope, missing) as write:
        with b2_mysql.MySQLRepository(lambda: write("b2")).transaction() as store:
            require(all(store.get(r.key(), lock=True) is None for r in missing), "Existing candidate")
        writer = service(active, write, scope)
        for ref in missing:
            scope.check()
            check_serial(active.instance)
            ap.check_upstream(active)
            require(ref.object_id in (RULE_ORDER if scope.rules else METRICS)
                    and ref.kind == ("RULE" if ref.object_id in RULES else "METRIC")
                    and ref == reference(ref.object_id, values[ref.object_id])
                    and (ref.kind, ref.object_id) not in inventory(db)
                    and active.assets.find_by_professional_ref(active.evidence, identity(ref)) is None,
                    "Inventory changed")
            row = writer.create(active.evidence, ref.key(), values[ref.object_id])
            require(row.key == ref.key() and row.digest == ref.digest and row.revision == 1
                    and service(active, db, scope).get(active.evidence, ref.key(), revision=1) == row,
                    "Inspect stored candidate before retry")
            print("created", ref.object_id, row.revision, row.digest, row.readiness, flush=True)
    verify_connection(db, "b2", "")


def proposal(ref, data):
    # Local validation requests only. No resource, Mapping, generation or receipt is inferred.
    if ref.object_id == METRICS[0]:
        scenario = data["scenarios/scenarios"]["SC-01"]
        selection = model.MetricSourceSelection(mode="RESULT", binding_id="candidate-otd")
        fields = (("plant", "string", scenario["plant"]), ("tier", "string", scenario["grade"]),
                  ("period-start", "date", scenario["start"]), ("period-end", "date", scenario["end"]))
        window = dict(start=date.fromisoformat(scenario["start"]), end=date.fromisoformat(scenario["end"]),
                      grain="PLANT_CUSTOMER_GRADE_PERIOD", date_role="COMMITTED_DATE", unit="%")
        demand = dict(result=scenario["direct"], contribution="REQUIRED", source_unit="PERCENT")
    else:
        require(ref.object_id == METRICS[1], "Not a selected candidate")
        scenario = data["scenarios/scenarios"]["SC-02"]
        selection = model.MetricSourceSelection(mode="FACTS", binding_id="candidate-projected")
        fields = (("plant", "string", scenario["plant"]), ("item", "string", scenario["item"]),
                  ("need-date", "date", scenario["need_date"]))
        observed = datetime.fromisoformat(scenario["observation"])
        # Probe window only, not a professional period or evidence that the source is complete.
        window = dict(start=observed.date(), end=observed.date() + timedelta(days=1), observed_at=observed,
                      grain="ITEM_PLANT", date_role="OBSERVATION", unit=scenario["unit"])
        demand = dict(collections=["on_hand", "reserved", "inbound"], common_observation="REQUIRED",
                      reservations=scenario["reservations"])
    requested = model.MetricSlice(**window, arguments=tuple(model.MetricArgument(name=k, datatype=t, value=v)
                                                            for k, t, v in fields))
    return selection, requested, demand


class LocalSources:
    """Immutable local requests. A draft cannot issue its own approval or authorization."""

    def __init__(self, active, scope, data):
        self.instance = fingerprint(active.instance)
        self.scope, self.data = scope, data

    def _record(self, reference, *, create=False):
        self.scope.check()
        selection, requested, demand = proposal(reference, self.data)
        body = dict(instance=self.instance, reference=reference.model_dump(mode="json"),
                    selection=selection.model_dump(mode="json"), requested=requested.model_dump(mode="json"),
                    requirements=demand, model=ap.DIGEST)
        key = fingerprint(reference.model_dump_json())
        path = STORE / ("05g-source-" + key + ".dpapi")
        require(not path.with_suffix(".revoked").exists(), "Source withdrawn")
        if create and not path.exists():
            persist(path, dict(proposal=body, binding=None))
        record = read_record(path)
        require(record["proposal"] == body and set(record) == {"proposal", "binding"}, "Source proposal changed")
        return record

    def __call__(self, evidence, reference):
        if evidence is not self.scope.evidence:
            raise AuthorizationDenied()
        value = self._record(reference)["binding"]
        if value is None:
            return None
        return model.MetricSourceBinding.model_validate_json(json_bytes(value))


def verify(active, db, scope, values, data, create):
    from cognitive_platform.domains.a_assets.be11_professional import EffectiveVersions, ProfessionalApprovals
    from cognitive_platform.domains.b_cognition.b2_service import MetricSourceReader

    evidence, auth = active.evidence, active.authority
    sources = LocalSources(active, scope, data)
    approvals = ProfessionalApprovals(active.approval, service(active, db, scope))
    versions = EffectiveVersions(active.assets, active.life, approvals)

    def effective(token, ref):
        current = versions.resolve(token, identity(ref))
        if current.key.version != str(ref.revision) or current.digest != ref.digest:
            raise AuthorizationDenied()
        return model.EffectiveMetric(reference=ref, asset_id=current.asset_id,
                                     lifecycle_revision=current.lifecycle_revision,
                                     review_revision=current.review_revision, review_ref=current.review_ref)

    # This legacy draft reader has no issuer. The approved path uses the separate 05I assembly.
    reader = MetricSourceReader(identities=auth, policy=scope, store=sources, effective=effective)
    planner = service(active, db, scope, reader)
    for name in METRICS:
        ref = reference(name, values[name])
        snapshot = planner.get(evidence, ref.key(), revision=ref.revision)
        require(snapshot.digest == ref.digest and snapshot.readiness == "NOT_READY", "Different metric")
        selection, requested, _ = proposal(ref, data)
        root = f"{ref.key().scope()}/version/{ref.revision}"
        action = ("b2.source.read", "b2.definition")
        auth.allow(*action, root, f"{root}/{ref.digest}/{selection.mode}/{selection.binding_id}")
        record = sources._record(ref, create=create)
        require(record["binding"] is None and sources(evidence, ref) is None, "Inspect new binding")
        try:
            effective(evidence, ref)
        except AuthorizationDenied:
            pass
        else:
            raise ValueError("Unexpected effective version")
        try:
            planner.plan_metric_acquisition(evidence, ref, selection, requested)
        except model.B2Error as error:
            require(error.code == "REFERENCE_UNAVAILABLE", "Unexpected rejection")
        else:
            raise ValueError("Unapproved plan")
        for subject in (auth.user, auth.app):
            saved = auth.policy[subject].pop(action)
            try:
                planner.plan_metric_acquisition(evidence, ref, selection, requested)
            except AuthorizationDenied:
                pass
            else:
                raise ValueError("Unexpected source access")
            finally:
                auth.policy[subject][action] = saved
        print("unbound draft", name, digest(json_bytes(record)), "REFERENCE_UNAVAILABLE USER/APPLICATION denied")
    verify_connection(db, "b2", "")


def check_rules(active, db, scope, values):
    from .local_02_dev import denied

    reader = service(active, db, scope)
    for name in RULE_ORDER:
        ref = reference(name, values[name])
        row = reader.get(active.evidence, ref.key(), revision=1)
        require(row.definition == values[name] and row.readiness == "NOT_READY", "Unexpected rule version")
        if ref.kind != "RULE":
            continue
        contract = reader.rule_contract(active.evidence, ref)
        require(contract.expression == row.definition.expression, "Contract mismatch")
        require(set(contract.dependencies) == ({reference(k, values[k]) for k in RULE_ORDER[:-1]}
                                               if name == "cr03" else set()), "Wrong dependency version")
        for subject in (scope.auth.user, scope.auth.app):
            grants = scope.auth.policy[subject]
            right = ("b2.read", "b2.definition")
            saved = grants.pop(right)
            try:
                denied(lambda: reader.rule_contract(active.evidence, ref), db)
            finally:
                grants[right] = saved
        print("static only", name, row.validation, row.readiness, contract.expression.policy,
              len(contract.dependencies), "USER/APPLICATION denied")
    verify_connection(db, "b2", "")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("enroll", "inspect", "audit", "register", "propose", "verify",
                                         "rules-inspect", "rules-register", "rules-verify"))
    parser.add_argument("--confirm-local-development", action="store_true", required=True)
    mode = parser.parse_args().mode
    with daily.serialized():
        manifest, data, values = inputs()
        active, mappings, _ = daily.setup()
        require(set(ap.catalog_ids(mappings)) - {ap.RESULT_TARGET} == {ap.TARGET, ap.GRAPH_TARGET},
                "Check current A5 inventory")
        rules = mode.startswith("rules-")
        if rules:
            values = rule_candidates(data, values)
        scope = LocalScope(active, values, mode in ("enroll", "rules-inspect"), rules=rules)
        db = connections(active, mode == "enroll", rules=rules)
        missing = inspect(active, db, scope, values)
        if mode == "audit":
            audit_data(active, db, manifest, data)
        if mode in ("register", "rules-register") and missing:
            register(active, db, scope, values, missing)
            missing = inspect(active, db, scope, values)
        if mode in ("rules-register", "rules-verify"):
            require(not missing, "Rule candidates missing")
            check_rules(active, db, scope, values)
        if mode in ("register", "propose", "verify"):
            require(not missing, "Candidates missing")
            verify(active, db, scope, values, data, mode != "verify")
        scope.check()


if __name__ == "__main__":
    main()
