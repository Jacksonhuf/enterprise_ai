"""Trusted ABC-VAL workbench composition over existing application APIs."""

from dataclasses import dataclass
from threading import Lock
from time import monotonic
from uuid import uuid4

from cognitive_platform.be08_a4 import ExecutionEvidenceReferences
from cognitive_platform.be08_integration import IntegrationError
from cognitive_platform.domains.a_assets.a4_model import A4Error, ContextLevel, OBSERVATION_SECONDS
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.c_resources.c2_model import C2Error, Query, QueryRequest, digest
from cognitive_platform.shared.errors import AuthorizationDenied


class WorkbenchError(Exception):
    def __init__(self, code, status=503, reason=None):
        self.code, self.status, self.reason = code, status, reason


@dataclass(frozen=True)
class EvidenceLink:
    snapshot: object
    counts: tuple


class Workbench:
    def __init__(self, run, ref, integration, queries, reader, cases):
        self.run, self.ref, self.integration = run, ref, integration
        self.queries, self.reader, self.cases = queries, reader, dict(cases)
        self.links = {}
        # The test-policy and evidence association are local to this controlled run.
        self.lock = Lock()

    def _case(self, case):
        if case not in self.cases:
            raise AuthorizationDenied()
        return self.cases[case]

    def _runtime(self, evidence):
        state = self.run.c2.get_runtime_status(evidence, self.ref.key)
        if state.ref != self.ref or state.status != "ACTIVE":
            raise WorkbenchError("NOT_READY", reason=state.reason or "CONFIG_CHANGED")
        return state

    def _edge(self, evidence, item, action):
        request = QueryRequest(config=self.ref, call_id=uuid4().hex,
                               query=Query(object_item=item, field_item=action))
        return self.run.c2.execute_semantic_query(evidence, request)

    def _context(self, evidence, level, call_id=None):
        app = A4Service(
            self.run.assets, self.run.lifecycle, self.run.b1, self.run.approval, access=self.run.access,
            compatibility=self.run.compatibility,
            execution_references=ExecutionEvidenceReferences(self.queries, self.reader, call_id),
        )
        start = monotonic()
        result, status = None, "AVAILABLE"
        try:
            result = app.get_context(evidence, self.ref.key.asset_id, level=level)
            if level is ContextLevel.EXECUTION_CONTEXT:
                status = result["execution"]["status"]
                result = result["execution"]
        except AuthorizationDenied:
            status = "DENIED"
        except A4Error:
            status = "TIMEOUT" if monotonic() - start >= OBSERVATION_SECONDS else "UNAVAILABLE"
        return {"status": status, "elapsed_ms": round((monotonic() - start) * 1000, 2), "data": result}

    def status(self, case):
        with self.lock:
            evidence = self._case(case)
            key = self.ref.key
            formal = self.run.a5.get_formal_revision(evidence, key.mapping_id)
            pointer = self.run.c2.get_runtime_pointer(evidence, key).current
            latest = next(reversed(self.links.get(case, {})), None)
            context = {level.value: self._context(evidence, level, latest) for level in ContextLevel}
            summary = context["SUMMARY"]["data"]
            asset = summary["asset"] if summary else None
            standard = context["STANDARD"]["data"]
            professional = standard["professional"] if standard else None
            live, reason = False, None
            try:
                self._runtime(evidence)
                self._edge(evidence, "customer", "places")
                live = True
            except WorkbenchError as failure:
                reason = failure.reason
            except C2Error as failure:
                reason = failure.code
            return {
                "status": "READY" if live else "NOT_READY",
                "model": {"name": professional["model_label"] if professional else asset["name"],
                          "version": asset["version"], "status": asset["status"]} if asset else None,
                "asset": {"id": asset["asset_id"], "lifecycle_revision": asset["lifecycle_revision"]} if asset else None,
                "mapping": {"id": key.mapping_id, "revision": formal.revision if formal else None,
                            "generation": formal.generation if formal else None, "status": formal.status if formal else None},
                "configuration": reflect(pointer),
                "activation": "ACTIVE" if live else "UNVERIFIED" if pointer else "NO_CURRENT_POINTER",
                "ontop": {"available": live, "reason": reason},
                "a4": {name: {"status": item["status"], "elapsed_ms": item["elapsed_ms"]}
                       for name, item in context.items()},
            }

    def query(self, case, operation):
        with self.lock:
            evidence = self._case(case)
            self._runtime(evidence)
            if operation == "count_orders":
                result = self.integration.execute(evidence, self.ref.key.asset_id, self.ref.key.mapping_id)
                require_config(result.snapshot, self.ref)
                self.run.security.allow_evidence(evidence, result.evidence_id)
                link = EvidenceLink(result.snapshot, result.counts)
                receipt = self.reader.read(evidence, result.evidence_id, result.snapshot)
                receipt_view = self._receipt(receipt, link)
                links = self.links.setdefault(case, {})
                links[result.evidence_id] = link
                if len(links) > 64:
                    expired = next(iter(links))
                    del links[expired]
                    self.run.security.forget_evidence(evidence, expired)
                return {"status": "OK", "operation": operation, **receipt_view}

            calls = {}
            for action, item in (("places", "customer"), ("orders", "customer-order")):
                if operation in ("chain", action):
                    result = self._edge(evidence, item, action)
                    if result.config.ref != self.ref:
                        raise WorkbenchError("NOT_READY", reason="CONFIG_CHANGED")
                    calls[action] = {"call_id": result.call_id, "scope_ref": result.scope_ref,
                                     "configuration": reflect(result.config.ref), "has_more": result.has_more,
                                     "rows": [{"subject": row["subject"].value, "value": row["value"].value}
                                              for row in result.rows]}
            if operation == "chain":
                self._runtime(evidence)
                orders = {}
                for row in calls["orders"]["rows"]:
                    orders.setdefault(row["subject"], []).append(row["value"])
                entries = [{"customer": row["subject"], "order": row["value"], "item": target}
                           for row in calls["places"]["rows"] for target in orders.get(row["value"], ())]
            else:
                entries = calls[operation]["rows"]
            return {"status": "OK", "operation": operation, "calls": calls, "rows": entries}

    def evidence(self, case, call_id):
        with self.lock:
            evidence = self._case(case)
            link = self.links.get(case, {}).get(call_id)
            if link is None:
                raise AuthorizationDenied()
            status = self._runtime(evidence)
            current = self.queries.describe_context_snapshot(evidence, link.snapshot.asset)
            if current != link.snapshot or status.ref != self.ref:
                raise WorkbenchError("NOT_READY", reason="EVIDENCE_DEPENDENCY_CHANGED")
            self.reader.read(evidence, call_id, current)
            context = self._context(evidence, ContextLevel.EXECUTION_CONTEXT, call_id)
            observed = self.queries.describe_context_snapshot(evidence, current.asset)
            if observed != current:
                raise WorkbenchError("NOT_READY", reason="EVIDENCE_DEPENDENCY_CHANGED")
            return {**self._receipt(self.reader.read(evidence, call_id, observed), link), "a4": context}

    def _receipt(self, receipt, link):
        if receipt.status != "SUCCEEDED" or receipt.result_digest != digest(link.counts):
            raise IntegrationError("EVIDENCE_MISMATCH")
        return {"evidence_id": receipt.call_id, "call_id": receipt.call_id, "status": receipt.status,
                "counts": list(link.counts), "configuration": reflect(self.ref),
                "scope_ref": receipt.dependencies["data_scope_ref"],
                "authorization_ref": receipt.authorization_ref, "result_digest": receipt.result_digest}


def require_config(snapshot, ref):
    config = snapshot.configuration
    if (config.revision, config.digest) != (str(ref.revision), ref.digest):
        raise WorkbenchError("NOT_READY", reason="CONFIG_CHANGED")


def reflect(ref):
    return {"revision": ref.revision, "digest": ref.digest} if ref is not None else None
