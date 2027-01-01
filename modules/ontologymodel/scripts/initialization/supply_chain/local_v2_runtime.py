"""Explicit local P2 C2 release. Only the three approved revision-one bindings are accepted."""
import argparse
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from cognitive_platform.domains.c_resources.c2_query import compile_query, normalize

from . import initialize as init, local_02_activation as ac, local_02_ontop as ot, local_02_runtime as rt
from . import local_v2_mappings
from .local_v2_assets import STORE, WorkbenchHost
from .validation.checks import require

TARGETS = {
    "stock-and-purchasing": ("inventory", "on_hand_qty", "INV-01", 50),
    "fulfilment": ("metric_results", "value", "OTD-JUNE-N", 75),
    "production-and-capacity": ("production_orders", "quantity", "WO-01", 60),
}


class Release:
    def __init__(self, host, *, bound=None):
        self.host = host
        self.c1, self.editor, self.a5, self.readers, self.resources = bound or local_v2_mappings.release(False, runtime_host=host)
        self.deps = rt.PublicDependencies(a5=self.a5, b1=host.b1, c1=self.c1, a6=host.lifecycle,
                                          approvals=host.reviews, readiness=rt.C1Readiness(self.c1))
        self.configs = {}
        self.deployments = {}
        for name in ("SESSION", "PROOF", "STOP"):
            setattr(ot, name, host.receipt_dir / getattr(ot, name).name)
        ot.STORE = host.receipt_dir

    def resolve(self, configuration, connection):
        return self.deployments[configuration.ref.digest].resolve(configuration, connection)

    def service(self, cfg):
        return rt.C2Service(rt.MySQLRuntimeRepository(lambda: self.host.connect("c2")), dependencies=self.deps,
                            ontop=ot.adapter(self, rt.LIMITS, cfg), access=rt.AccessControl(self.host, self.host),
                            identities=self.host, confirmations=self, scopes=None, audit=self, limits=rt.LIMITS)

    def verify(self, evidence, config, expected, confirmation):
        actor = rt.result_context_digest(self.host.authenticate(evidence))
        require(self.host.writing and expected is None and config == self.approved
                and confirmation == "p2.confirm." + config.digest, "Unapproved activation")
        return rt.ActivationConfirmation(config=config, expected_current=None, actor_ref=actor,
                                         confirmation_ref=confirmation, expires_at=self.host.expiry)

    def record(self, evidence, event):
        require(self.host.writing and event.config == self.approved, "Unexpected audit target")
        ref = "p2.audit." + uuid4().hex
        ac.persist(self.host.receipt_dir / (ref + ".dpapi"), dict(event=event.model_dump(mode="json"),
                   actor=rt.result_context_digest(self.host.authenticate(evidence))))
        return rt.AuditReceipt(ref=ref, event=event)

    def probe(self, cfg, group):
        row = ot.session_for(cfg)
        table, col, key, value = TARGETS[group]
        obj = init.load("package_v2/mappings/catalog.json")[group]["tables"][table]
        iri = obj["template"].format(**{obj["key"]: key})
        query = rt.Query(object_item=table, field_item=table + "." + col)
        request = rt.QueryRequest(config=cfg.ref, call_id="p2-preflight", query=query)
        scope = rt.Scope(request, self.host.authenticate(self.host.evidence), "p2.probe", self.host.expiry, (iri,))
        compiled = compile_query(cfg, query, scope, rt.LIMITS)
        submitted = ac.fingerprint(compiled.sparql)
        before = set(ot.receipts(row["session"], submitted))
        payload = ot.adapter(None, rt.LIMITS, cfg)._fetch(ot.endpoint(row), compiled.sparql, rt.LIMITS.timeout)
        rows = normalize(payload, compiled, edge=False)
        require(len(rows) == 1 and rows[0]["subject"].value == iri
                and Decimal(rows[0]["value"].value) == value, "Wrong business fact")
        sql = ot.reformulation(row, submitted, before)
        require(table in sql and "WHERE" in sql and "'" + key + "'" in sql and "LIMIT" in sql, "Unbounded SQL")
        proof = dict(session=row["session"], config=cfg.ref.model_dump(),
                     probes=[dict(submitted=submitted, sql=ac.fingerprint(sql), key=key, value=value)])
        path = ot.artifact(ot.PROOF, cfg)
        if not path.exists():
            ac.persist(path, proof)
        require(ac.read_record(path) == proof, "Different probe")
        print("Verified", table, col, key, value, flush=True)

    def run(self, mode, group):
        host, e = self.host, self.host.evidence
        key = rt.RuntimeKey(asset_id=host.model_asset, mapping_id="t04-p2-" + group)
        for action in ("read", "provision", "prepare", "validate", "activate") if host.writing else ("read", "provision"):
            host.allow("c2." + action, "c2.runtime", "a1/asset/" + host.model_asset, "a5/mapping/" + key.mapping_id)
        cfg = rt.compile_config(self.deps.observe(e, key), 1)
        self.configs[group] = cfg
        service = self.service(cfg)
        pointer = service.get_runtime_pointer(e, key)
        print(group, cfg.ref.digest, pointer.last_revision, flush=True)
        require(pointer.last_revision in (0, 1) and pointer.current in (None, cfg.ref), "Conflicting runtime")
        if mode == "prepare" and pointer.last_revision == 0:
            require(service.prepare_runtime_config(e, key).ref == cfg.ref, "Different candidate")
        if not pointer.current:
            require(service.export_candidate(e, cfg.ref) == cfg, "Candidate differs")
        if mode == "prepare":
            return
        if mode == "serve":
            require(not pointer.current, "Already active")
            lease = SimpleNamespace(expiry=ac.now() + timedelta(days=30), revoked=host.revoked)
            return ot.serve(cfg, SimpleNamespace(authority=lease), connections=self.readers)
        if mode == "activate" and not pointer.current:
            self.approved = cfg.ref
            self.probe(cfg, group)
        self.deployments[cfg.ref.digest] = ot.LocalDeployment(cfg)
        if mode == "activate" and not pointer.current:
            status = service.get_runtime_status(e, key, ref=cfg.ref)
            if status.status != "VALIDATED":
                status = service.validate_runtime_config(e, cfg.ref)
            require(status.status == "VALIDATED", "Validation failed")
            service.activate_runtime_config(e, cfg.ref, expected_current=None, confirmation="p2.confirm." + cfg.ref.digest)
        status = service.get_runtime_status(e, key)
        require(status.status == "ACTIVE" and status.ref == cfg.ref, "Inactive runtime")
        print(group, "ACTIVE", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "serve", "activate", "verify"))
    parser.add_argument("group", choices=tuple(TARGETS) + ("all",))
    args = parser.parse_args()
    require(args.mode != "serve" or args.group != "all", "One supervisor per deployment")
    release = Release(WorkbenchHost(args.mode in ("prepare", "activate")))
    for name in TARGETS if args.group == "all" else (args.group,):
        release.run(args.mode, name)
