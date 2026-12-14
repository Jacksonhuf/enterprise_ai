"""DEV_ONLY fixed owner snapshot and a real C2 fact host. No calculation inside the provider."""

import argparse
from datetime import datetime, timedelta
from decimal import Decimal
import json
import re
from time import monotonic
from uuid import uuid4

from cognitive_platform.domains.b_cognition.b2_service import MetricSourceReader
from cognitive_platform.domains.c_resources import c2_fact_evidence as f, c2_model as c
from cognitive_platform.domains.c_resources.c2_fact_ports import FactPortProviders, ReviewedFactPlan
from cognitive_platform.shared.errors import AuthorizationDenied

from .local_02_stock import Stock, STOCK, BATCH, READ, rt, r, mg, k, now, require
from .local_02_supply import Supply, b


FIELDS = {"on_hand": ("inventory", "inventory_id", "on_hand_qty"),
          "reserved": ("inventory", "inventory_id", "reserved_qty"),
          "inbound": ("inventory_inbound", "inbound_id", "quantity")}


def pages(name, rows, call):
    # Keys come from the owner, and each page corresponds to one bounded exact-key lookup.
    cursors = [None, *(f"{call}/{name}/{i}" for i in range(1, len(rows))), None]
    result = []
    for i, row in enumerate(rows or (None,)):
        page = f.FactPage(page_ref=f"page/{call}/{name}/{i}", sequence=i, cursor=cursors[i],
                          next_cursor=cursors[i + 1], first_key=row.key if row else None, last_key=row.key if row else None,
                          truncated=False, rows=(row,) if row else (), page_digest="0" * 64)
        result.append(page.model_copy(update={"page_digest": page.content_digest}))
    return tuple(result)


class Collections:
    def __init__(self, stock, item):
        self.host = h = stock
        self.item = item
        self.supply = s = Supply(local=h)
        s.setup()
        self.ref = s.refs["projected-availability"]
        self.metric = self.effective(h.e, self.ref)
        _, requested, _ = mg.proposal(self.ref, h.data)
        self.requested = requested.model_copy(update={"arguments": tuple(
            a.model_copy(update={"value": item}) if a.name == "item" else a for a in requested.arguments)})
        self.dims = tuple((a.name, a.value) for a in self.requested.arguments)
        self.selection = b.MetricSourceSelection(mode="FACTS", binding_id="stock-" + item)
        start = requested.observed_at
        self.window = f.FactWindow(start=start, end=start + timedelta(days=1))
        self.plans = []
        declarations = []
        for name, (table, pk, _) in FIELDS.items():
            resource = h.relations[table, "facts"]
            reference = b.MetricResourceRef(source_id=resource.source_id, source_revision=resource.source_revision,
                                             resource_id=resource.resource_id, resource_revision=resource.revision,
                                             mapping_id=STOCK, mapping_revision=h.release.revision)
            ledger = h.snapshot["groups"][item][name]
            rows = [self.row(name, key, amount) for key, amount in sorted(ledger.items())]
            shared = dict(name=name, resource=reference, unit=requested.unit, grain=requested.grain,
                          time_role=requested.date_role)
            declarations.append(b.MetricFactSet(**shared, keys=(pk,), dimensions=tuple(dict(self.dims))))
            content = f.digest([r.stamp(row) for row in rows])
            self.plans.append(f.FactSetPlan(**shared, key_fields=(pk,), dimension_map=tuple((k, k) for k, _ in self.dims),
                                             scope_ref=f"slice/{item}/{name}", coverage_ref=f"coverage/{content}",
                                             scopes=frozenset(row.scope for row in rows) or frozenset({f"empty/{item}/{name}"}),
                                             expected_count=len(rows), expected_keys_digest=f.digest(tuple(row.key for row in rows)),
                                             expected_content_digest=content))
        self.source = b.MetricFactsSource(collections=tuple(declarations))
        self.plan_scope = f"c2/plan/{self.selection.binding_id}/version/1"
        self.scopes = {self.plan_scope, *(scope for p in self.plans for scope in p.scopes)}
        self.root = f"{self.ref.key().scope()}/version/{self.ref.revision}"
        self.calls = 0
        self.recorded = None

    def row(self, name, key, amount):
        pk = FIELDS[name][1]
        value = Decimal(amount)
        require(value.is_finite() and value == value.quantize(Decimal("0.0001")), "Inexact quantity")
        return f.FactRow(key=((pk, key),), dimensions=self.dims, unit=self.requested.unit, grain=self.requested.grain,
                         time_role=self.requested.date_role, effective_at=self.requested.observed_at,
                         business_date=datetime.fromisoformat(READ["demand"]).date(),
                         value=format(value, ".4f"), scope=f"facts/{self.item}/{name}/{key}")

    def effective(self, e, ref):
        s = self.supply
        require(e is s.e and ref == self.ref and s.live(), "Wrong metric")
        asset = s.old.state(ref)[0]
        version = s.versions.get(e, asset)
        require(version.key == s.key(ref) and version.digest == ref.digest and version.lifecycle_revision == 1,
                "Metric changed")
        return b.EffectiveMetric(reference=ref, asset_id=asset, lifecycle_revision=version.lifecycle_revision,
                                 review_revision=version.review_revision, review_ref=version.review_ref)

    def bind(self, issued):
        h = self.host
        proof = r.checksum(h.snapshot)
        self.obs = f.FactObservation(source_id=h.config.dependencies.source_id, source_revision=1, observation_ref=BATCH,
                                     snapshot_ref="stock." + proof, proof_ref="coverage." + h.snapshot["content"],
                                     window=self.window, captured_at=issued)
        policy = b.MetricSlicePolicy(inputs=tuple(b.Input(name=i.name, datatype=i.datatype)
                                                  for i in self.requested.arguments), requires_observation=True,
                                     **self.requested.model_dump(exclude={"arguments", "observed_at"}))
        review = b.ReviewedMetricSource(reference=self.ref, selection=self.selection, policy=policy,
                                        review_ref="stock." + self.item + "." + proof[:40],
                                        valid_from=issued, valid_until=h.auth.expiry, source=self.source)
        self.bound = b.MetricSourceBinding(metric=self.metric, reviewed=review, generations=((STOCK, 1),))
        return dict(binding=r.stamp(self.bound), observation=r.stamp(self.obs),
                    requested=r.stamp(self.requested), config=r.stamp(h.config.ref), release=h.release.approval_ref,
                    plans=[dict(r.stamp(p), scopes=sorted(p.scopes)) for p in self.plans])

    def permit(self, e, context):
        h = self.host
        if (e is not h.e or context != h.auth.authenticate(e) or not self.live()):
            raise AuthorizationDenied()
        r.AccessControl(h.auth, h.policy).authorize(e, r.AccessRequest("c2.fact.read", "c2.fact", frozenset(self.scopes)))

    def coverage(self, e, context, binding, requested):
        self.permit(e, context)
        if binding != self.bound or requested != self.requested:
            raise AuthorizationDenied()
        return b.MetricCoverage(binding_digest=b.fingerprint(binding), requested=requested, user=context.user.subject,
                                client=context.client.subject, client_kind=context.client.kind.value,
                                releases=tuple(dict.fromkeys((p.resource, 1) for p in self.plans)),
                                valid_until=self.host.auth.expiry, observation=BATCH,
                                collections=tuple((p.name, p.expected_content_digest) for p in self.plans))

    def wire(self, live):
        self.live = live
        h = self.host
        for op in ("b2.source.read", "c2.fact.read"):
            h.policy.reads[op] = live
        h.auth.allow("c2.fact.read", "c2.fact", *self.scopes)
        h.auth.allow("b2.source.read", "b2.definition", self.root,
                     f"{self.root}/{self.ref.digest}/FACTS/{self.selection.binding_id}")
        h.allow("query")
        reader = MetricSourceReader(identities=h.auth, policy=h.policy, effective=self.effective, coverage=self.coverage,
                                    store=lambda e, ref: self.bound if e is h.e and ref == self.ref and live() else None,
                                    approved_digest=lambda e, review: b.fingerprint(self.bound)
                                    if e is h.e and review == self.bound.reviewed.review_ref and live() else None)
        self.planner = mg.service(h.active, h.db, self.supply.old, reader)
        ports = FactPortProviders(self, self, Recorder(self)).bind(self.planner)
        self.service = rt.C2Service(rt.MySQLRuntimeRepository(lambda: h.runtime_db("c2")), dependencies=h,
                                    access=r.AccessControl(h.auth, h.policy), identities=h.auth, confirmations=None,
                                    scopes=None, audit=r.Activation(h), limits=rt.LIMITS, ontop=h.adapter, facts=ports)

    def request(self):
        return f.FactRequest(config=self.host.config.ref, call_id=uuid4().hex, plan_ref=self.selection.binding_id,
                             plan_revision=1, window=self.window, dimensions=self.dims)

    def resolve(self, e, context, request):
        h = self.host
        self.permit(e, context)
        if (not re.fullmatch("[a-f0-9]{32}", request.call_id)
                or request != self.request().model_copy(update={"call_id": request.call_id})
                or (h.file("facts-" + request.call_id).exists() and self.recorded != request.call_id)):
            raise AuthorizationDenied()
        require(h.audit() == h.snapshot == h.record("snapshot") and h.activated(), "Source changed")
        approval = f.FactApproval(request_digest=request.request_digest, context_digest=c.result_context_digest(context),
                                  review_ref=self.bound.reviewed.review_ref, mapping_release_ref=h.release.approval_ref,
                                  mapping_digest=h.config.dependencies.mapping_digest, observation=self.obs,
                                  collections=tuple(self.plans), valid_from=self.obs.captured_at, valid_until=h.auth.expiry)
        return ReviewedFactPlan(metric=self.ref, selection=self.selection, metric_slice=self.requested, approval=approval)

    def read(self, e, context, request, approval, binding, *, timeout, limits):
        self.permit(e, context)
        require(not self.host.file("facts-" + request.call_id).exists(), "Duplicate call")
        self.calls += 1
        h = self.host
        require(binding == h.binding and approval.collections == tuple(self.plans), "Wrong deployment or plan")
        end = monotonic() + timeout
        sets, proofs = [], []
        for plan in self.plans:
            table, pk, field = FIELDS[plan.name]
            rows = []
            for key in sorted(h.snapshot["groups"][self.item][plan.name]):
                if monotonic() >= end:
                    raise TimeoutError
                self.permit(e, context)
                actual, proof = h.read_key(h.snapshot, table, key, end - monotonic())
                require(actual[pk] == key and actual["item_id"] == self.item and actual["unit"] == plan.unit,
                        "Wrong key or scope")
                rows.append(self.row(plan.name, key, actual[field]))
                proofs.append(proof)
            sets.append(f.FactSetRead(name=plan.name, resource=plan.resource, observation=self.obs,
                                      scope_ref=plan.scope_ref, coverage_ref=plan.coverage_ref,
                                      pages=pages(plan.name, rows, request.call_id)))
        self.proofs = proofs
        deployment = c.digest((r.stamp(binding), h.config.obda_digest, h.config.ontology_digest,
                               h.config.dependencies.connection_digest))
        return f.FactRead(request_digest=request.request_digest, context_digest=c.result_context_digest(context),
                          deployment_digest=deployment, read_ref="read." + r.checksum(proofs), read_at=now(),
                          collections=tuple(sets))

    def execute(self):
        h = self.host
        plan = self.planner.plan_metric_acquisition(h.e, self.ref, self.selection, self.requested)
        require(plan.source == self.source, "Not the approved FACTS plan")
        print("plan", self.item, b.fingerprint(self.bound), self.obs.snapshot_ref, flush=True)
        for principal in (h.auth.user, h.auth.app):
            policy = h.auth.policy[principal]
            key = ("c2.fact.read", "c2.fact")
            saved = policy[key]
            policy[key] = saved - {sorted(self.plans[0].scopes)[0]}
            try:
                self.service.execute_verified_facts(h.e, self.request())
            except AuthorizationDenied:
                pass
            else:
                raise AssertionError("Missing contribution accepted")
            finally:
                policy[key] = saved
        request = self.request()
        try:
            self.service.execute_verified_facts(h.e, request.model_copy(update={"plan_revision": 2}))
        except AuthorizationDenied:
            pass
        else:
            raise AssertionError("Wrong version")
        require(not self.calls, "Unauthorized read")
        print("denials passed", self.item, "call", request.call_id, flush=True)
        result = self.service.execute_verified_facts(h.e, request)
        require(self.calls == 1, "Unexpected read count")
        print("verified", self.item, result.evidence_ref,
              [(i.name, len(i.rows)) for i in result.collections], len(self.proofs), flush=True)
        return result


class Recorder:
    def __init__(self, owner):
        self.owner = owner

    def record(self, e, context, event):
        owner = self.owner
        owner.permit(e, context)
        require(event.read_ref == "read." + r.checksum(owner.proofs), "Read mismatch")
        receipt = make_receipt(event)
        path = owner.host.file("facts-" + event.call_id)
        require(not path.exists(), "Duplicate call")
        record = dict(receipt=r.stamp(receipt), probes=owner.proofs, status="READ_VERIFIED")
        r.persist(path, record)
        require(r.read_record(path) == record, "Lost fact receipt")
        owner.recorded = event.call_id
        return receipt


def make_receipt(event):
    return f.FactReceipt(event=event, ref="facts." + b.fingerprint(event),
                         collections=tuple(f.FactSetReceipt(name=p.name, evidence_ref="set." +
                                           r.checksum([event.call_id, r.stamp(p)])) for p in event.collections))


def receipts(clients):
    h = clients[0].host
    seen = {}
    for path in h.file("facts-*").parent.glob(h.file("facts-*").name):
        data = r.read_record(path)
        receipt = f.FactReceipt.model_validate_json(json.dumps(data["receipt"]))
        event = receipt.event
        client, = [c for c in clients if c.bound.reviewed.review_ref == event.review_ref]
        client.permit(h.e, h.auth.authenticate(h.e))
        expected = client.request().model_copy(update={"call_id": event.call_id})
        require(re.fullmatch("[a-f0-9]{32}", event.call_id) and path == h.file("facts-" + event.call_id)
                and event.config == h.config.ref and event.observation == client.obs
                and event.request_digest == expected.request_digest and receipt == make_receipt(event)
                and event.read_ref == "read." + r.checksum(data["probes"])
                and data["status"] == "READ_VERIFIED" and event.context_digest == h.actor, "Wrong receipt")
        for row, plan in zip(event.collections, client.plans, strict=True):
            require((row.name, row.resource, row.count, row.content_digest, row.keys_digest) ==
                    (plan.name, plan.resource, plan.expected_count, plan.expected_content_digest,
                     plan.expected_keys_digest), "Wrong receipt coverage")
        seen[receipt.ref] = client.item
        print(event.call_id, receipt.ref, [(s.name, s.count) for s in event.collections])
    require(set(seen.values()) == {client.item for client in clients}, "Missing stock receipt")
    return seen


def connect(issue=False):
    h = Stock()
    h.deployed()
    h.activated()
    clients = [Collections(h, item) for item in READ["items"]]
    stage = "stock-source"
    captured = datetime.fromisoformat(h.record(stage)["body"]["captured"]) if h.file(stage).exists() else now()
    body = dict(captured=captured.isoformat(), plans=[client.bind(captured) for client in clients])
    permission = dict(binding=r.checksum(body), scopes=sorted(set.union(*(c.scopes for c in clients))),
                      subject=h.subject, expiry=h.auth.expiry.isoformat())
    if issue:
        if not h.file(stage).exists():
            h.confirm(stage, body, "本人核准库存 FACTS 固定来源。原始与持有表已逐行独立核对。"
                      "\nP-N 2026-06-01 UTC 单日，6月10日需求日，EA，仅其他需求预留，合格在途。"
                      "\nM002 / M005 独立观察，按本次版本封存。\n" + str(h.snapshot["groups"])
                      + "\n来源 " + r.checksum(h.snapshot) + "\n" + str([b.fingerprint(c.bound) for c in clients]))
        h.accepted(stage, body)
        h.consent("stock-read", permission, "仅原双身份，允许重复受控读取、按键分页、整包持久回执和拒绝测试。"
                  "\n" + str(permission["scopes"]) + "\n不批准 D 执行。")
    def live():
        return h.accepted(stage, body) and h.accepted("stock-read", permission)
    live()
    for client in clients:
        client.wire(live)
    return clients


def reconcile(result, oracle):
    ledger = {s.name: {row.key[0][1]: Decimal(row.value) for row in s.rows} for s in result.collections}
    actual = mg.scenarios.stock_result(ledger, 180)
    fanout = len(ledger["inbound"]) * actual["current"] + len(ledger["on_hand"]) * actual["inbound"]
    require(dict(actual, invalid_join=fanout) == oracle, "Different SC-02 outcome")
    print("Independent SC-02", actual, fanout)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("issue", "verify", "receipts"))
    parser.add_argument("--confirm-local-development", action="store_true", required=True)
    mode = parser.parse_args().mode
    with k.daily.serialized():
        clients = connect(mode == "issue")
        if mode == "receipts":
            receipts(clients)
            return
        main, alternate = clients
        reconcile(main.execute(), main.host.data["scenarios/independent-oracle"]["SC-02"])
        alternate.execute()


if __name__ == "__main__":
    main()
