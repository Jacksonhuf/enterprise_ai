"""F05 metric drafts. Revalidate exact B1, C1 and A5 selections on every round trip."""

import json
from uuid import uuid4

from pydantic import ValidationError

from .domains.a_assets.a123_model import AssetKind
from .domains.a_assets.a6_model import LifecycleStatus
from .domains.a_assets.workbench import Workbench
from .domains.b_cognition.b1_browser import PackageSelector
from .domains.b_cognition.b1_references import ValidateReference
from .domains.b_cognition.b2_model import B2Reference, fingerprint
from .domains.b_cognition.draft_mysql import MySQLRepository
from .domains.b_cognition.drafts import Draft, DraftError
from .domains.b_cognition.metric_checks import MetricCheck
from .domains.b_cognition.metric_drafts import (
    KIND, Facts, MetricBase, MetricDrafts, MetricForm, MetricIssue, Result, stored_metric,
)
from .domains.b_cognition.metric_facts import FactProof
from .domains.b_cognition.metric_reviews import definition
from .domains.b_cognition.metric_program import WindowProof
from .domains.c_resources.c2_metric_window import WindowRequest, read_window
from .domains.c_resources.c1_inputs import Selection
from .domains.c_resources.c2_model import ReviewedResultRequest
from .mapping_workbench import Lookup
from .metric_publication import Publication, selection_info
from .metric_sources import SOURCE_MESSAGES, WindowAuthority
from .professional_sources import PlantWindows
from .metric_fact_ports import config, fact_request
from .term_sources import TermSources, page
from .shared.errors import AuthorizationDenied, InternalCallError


def _package(ref):
    return ref.model_dump(include={"domain", "model", "version", "digest"})


def _base(doc):
    return MetricBase(asset_id=doc.asset_id, revision=int(doc.base_version), digest=doc.base_digest,
                      lifecycle_revision=doc.base_revision)


class MetricWorkbench:
    def __init__(self, deps, models, resources, mappings, assets, effective, b2, *, lifecycle=None, ledger=None,
                 fact_support=None, program_support=None, window_ports=None, **providers):
        self._models, self._resources, self._mappings = models, resources, mappings
        self._assets, self._effective, self._b2 = assets, effective, b2
        self._lifecycle, self.ledger = lifecycle, ledger
        self.sources = ledger.authority if ledger and isinstance(ledger.authority, WindowAuthority) else None
        if self.sources and (not program_support or not window_ports):
            raise ValueError("Reviewed source catalog requires V3 execution and C2 window ports")
        self._options = dict(tenant_for=deps.tenant_for, **providers)
        self._repository = MySQLRepository(deps.connect)
        self._drafts = self._publisher().drafts if ledger else MetricDrafts(
            activate=None, repository=self._repository, **self._options)
        self.actor, self.audit, self._owner = self._drafts.actor, deps.audit, deps.owner_display
        self.fact_support = fact_support
        self.program_support, self.window_ports = program_support, window_ports
        self._drafts.facts_enabled = fact_support is not None or program_support is not None

    def require_support(self, metric):
        if metric.program:
            if (not self.program_support or not self.window_ports
                    or self.program_support.supports(metric.program.model_dump(mode="json")) is not True):
                raise DraftError("BINDING_REQUIRED")
            return
        if (self.fact_support is None or metric.calculation is None
                or self.fact_support.supports(metric.calculation.model_dump(mode="json")) is not True):
            raise DraftError("BINDING_REQUIRED")

    def fact_task(self, evidence, base, call_id):
        """Trusted D port. No client-supplied expression, rows, coverage, or physical selectors."""
        base = MetricBase.model_validate(base)
        current = self._effective.get(evidence, base.asset_id)
        if (current.key.ref.kind != AssetKind.B2_METRIC or current.key.version != str(base.revision)
                or current.digest != base.digest or current.lifecycle_revision != base.lifecycle_revision):
            raise DraftError("REVISION_CONFLICT")
        ref = B2Reference(kind="METRIC", object_id=current.key.ref.object_id,
                          revision=base.revision, digest=base.digest)
        row = self._b2.metric_definition(evidence, ref)
        self.require_support(row)
        event = self.ledger.pair(evidence, ref)
        if not event or not isinstance(event.proof, FactProof):
            raise DraftError("BINDING_REQUIRED")
        source = event.binding.reviewed
        plan = self._b2.plan_metric_acquisition(evidence, ref, source.selection, event.proof.requested)
        return dict(metric=ref.model_dump(), base=base.model_dump(), calculation=row.calculation.model_dump(mode="json"),
                    requested=event.proof.requested.model_dump(mode="json"), review_ref=plan.review_ref,
                    observation=event.proof.observation, request=fact_request(event, call_id),
                    collections=[dict(name=p.declaration.name, keys=p.declaration.keys, count=p.count,
                                      coverage=p.coverage) for p in event.proof.collections])

    def metric_task(self, evidence, base, call_id):
        """Resolve a reviewed slice. D never chooses a table, formula or source by name."""
        base = MetricBase.model_validate(base)
        current = self._effective.get(evidence, base.asset_id)
        if (not self.ledger or current.key.ref.kind != AssetKind.B2_METRIC
                or current.key.version != str(base.revision) or current.digest != base.digest
                or current.lifecycle_revision != base.lifecycle_revision):
            raise DraftError("REVISION_CONFLICT")
        ref = B2Reference(kind="METRIC", object_id=current.key.ref.object_id,
                          revision=base.revision, digest=base.digest)
        event = self.ledger.pair(evidence, ref)
        if not event:
            raise DraftError("BINDING_REQUIRED")
        if isinstance(event.proof, WindowProof):
            form = MetricForm.model_validate_json(event.form_json)
            model = self._b2.metric_definition(evidence, ref)
            self.require_support(model)
            # Execution is pinned to the recorded proof. Candidate discovery is for authoring only.
            checks = self._inspect(evidence, form)
            if (model != definition(form) or event.binding.metric.lifecycle_revision != base.lifecycle_revision
                    or checks["issues"]):
                raise DraftError("REVISION_CONFLICT")
            source = event.binding.reviewed
            proof = event.proof
            plan = self._b2.plan_metric_acquisition(evidence, ref, source.selection, proof.requested)
            request = WindowRequest(config=config(event), call_id=call_id, review_ref=plan.review_ref,
                                    batch=proof.batch, observation=proof.observation, metric_digest=ref.digest)
            from .metric_publication import mapping_of
            active = self._mappings.runtime(evidence, request.config.key)["current"]
            mapping = mapping_of(form)
            if (not active or active["status"] != "ACTIVE" or active["config"] != request.config.model_dump()
                    or active["mapping_revision"] != mapping.revision
                    or active["approval_ref"] != f"a5.release.{mapping.mapping_id}.{mapping.generation}"
                    or active["mapping_digest"] != mapping.mapping_digest):
                raise DraftError("REVISION_CONFLICT")
            window = proof.model_dump(mode="json", exclude={"valid_until", "collections"})
            if isinstance(self.window_ports, PlantWindows):
                window["fixed_dimensions"] = self.window_ports.fixed_dimensions(
                    evidence, request, proof, form.source.dimensions)
            return dict(mode=proof.mode, base=base.model_dump(), metric=ref.model_dump(), request=request,
                        program=model.program.model_dump(mode="json"), datatype=form.output, scale=model.program.scale,
                        requested=proof.requested.model_dump(mode="json"), review_ref=plan.review_ref,
                        batch=proof.batch, observation=proof.observation,
                        window=window,
                        layout=[dict(name=p.name, fields=p.fields, keys=list(p.keys)) for p in proof.collections],
                        types={f["path"]: f["datatype"] for f in checks["fields"]})
        if event.purpose == "FACTS":
            task = self.fact_task(evidence, base, call_id)
            return dict(task, mode="FACTS", datatype="decimal", scale=task["calculation"]["scale"])
        form = MetricForm.model_validate_json(event.form_json)
        source = event.binding.reviewed
        plan = self._b2.plan_metric_acquisition(evidence, ref, source.selection, event.proof.requested)
        request = ReviewedResultRequest(config=config(event), call_id=call_id, metric=ref,
                                        binding_id=source.selection.binding_id, requested_slice=plan.requested_slice)
        return dict(mode="RESULT", metric=ref.model_dump(), base=base.model_dump(), request=request,
                    review_ref=plan.review_ref, requested=plan.requested_slice.model_dump(mode="json"),
                    datatype=form.output, scale=form.scale if form.output == "decimal" else None,
                    result_key=event.proof.result_key, batch=event.proof.batch)

    def metric_inputs(self, evidence, base):
        """Describe the reviewed window without returning physical selectors or reading facts."""
        task = self.metric_task(evidence, base, "a4.describe")
        scope = task["requested"]
        window = task.get("window")
        axes = []
        period = "FIXED"
        if window:
            source = json.loads(task["program"]["source_json"])
            period = window["period"] if task["mode"] == "RESULT" else "DAY" if source.get("date_field") else "WHOLE"
            for i, _ in enumerate(source["dimensions"]):
                key = f"d{i}"
                axes.append(dict(key=key, label=window["labels"].get(key),
                                 datatype=task["types"].get(f"source.dimensions.{i}", "string")))
        return dict(output=task["datatype"], scale=task["scale"], window=dict(
            mode=task["mode"], grain=scope["grain"], date_role=scope["date_role"],
            start=scope["start"], end=scope["end"], observed_at=scope.get("observed_at"),
            fixed_parameters=[] if window else [
                dict(name=arg["name"], datatype=arg["datatype"]) for arg in scope["arguments"]],
            period=period, dimensions=axes, groups=window["groups"] if window else [],
            filters=window["filters"] if window else [], operators=["eq", "in"] if window and window["filters"] else []))

    def read_window(self, evidence, base, request, query_digest):
        task = self.metric_task(evidence, base, request.call_id)
        if task["request"] != request or not task.get("program"):
            raise DraftError("REVISION_CONFLICT")
        event = self.ledger.pair(evidence, B2Reference.model_validate(task["metric"]))
        rows, receipt = read_window(self.window_ports, evidence, request, event.proof, query_digest,
                                    scoped=isinstance(self.window_ports, PlantWindows))
        if self.metric_task(evidence, base, request.call_id) != task:
            raise DraftError("REVISION_CONFLICT")
        return rows, receipt

    def _publisher(self):
        return Workbench(self._assets, self._lifecycle, Publication(self), draft_repository=self._repository,
                         draft_service=MetricDrafts, **self._options)

    def publish(self, evidence, data, *, key, **_):
        published = self._publisher().publish(evidence, data.draft_id, data.expected_draft_revision, key=key, kind=KIND)
        base = MetricBase(asset_id=published.asset_id, revision=int(published.version),
                          lifecycle_revision=published.lifecycle_revision, digest=published.digest)
        return dict(request_id=published.request_id, draft_id=published.id, display_status="EFFECTIVE",
                    base=base.model_dump(), object_id=published.object_id)

    def search(self, evidence, data, **_):
        rows = []
        for version, row in TermSources(self._effective, None, self._b2).current(evidence, "METRIC", data.domain):
            if data.query.strip().casefold() not in row.definition.name.casefold():
                continue
            base = MetricBase(asset_id=version.asset_id, revision=row.revision, digest=row.digest,
                              lifecycle_revision=version.lifecycle_revision)
            try:
                self._drafts.formal_access(evidence, base)
            except AuthorizationDenied:
                continue
            rows.append(dict(base=base.model_dump(), name=row.definition.name, domain=data.domain,
                             kind=KIND, object_id=row.key.object_id, unit=row.definition.unit,
                             display_status="EFFECTIVE"))
        return page(sorted(rows, key=lambda item: (item["name"], item["object_id"])), data)

    def versions(self, evidence, data, **_):
        ref = self._assets.get_asset(evidence, data.asset_id).snapshot.ref
        if ref.kind != AssetKind.B2_METRIC:
            raise DraftError("ASSET_UNAVAILABLE")
        events = self._lifecycle.history(evidence, data.asset_id, after_revision=data.after_revision, limit=data.limit)
        head = self._lifecycle.get_lifecycle(evidence, data.asset_id)
        if not head:
            raise DraftError("STATUS_UNAVAILABLE")
        items = []
        for event in events:
            if event.status != LifecycleStatus.EFFECTIVE:
                continue
            version = event.version
            if version.key.ref != ref or version.asset_id != data.asset_id:
                raise DraftError("STATUS_UNAVAILABLE")
            base = MetricBase(asset_id=data.asset_id, revision=int(version.key.version), digest=version.digest,
                              lifecycle_revision=event.revision)
            try:
                self._drafts.formal_access(evidence, base)
                metric = self._b2.metric_definition(evidence, B2Reference(
                    kind="METRIC", object_id=ref.object_id, revision=base.revision, digest=base.digest))
                if event == head and self._effective.get(evidence, data.asset_id) != version:
                    continue
            except AuthorizationDenied:
                continue
            items.append(dict(base=base.model_dump(), name=metric.name, unit=metric.unit,
                              definition=metric.definition, changed_at=event.changed_at.isoformat(),
                              display_status="EFFECTIVE" if event == head else "INACTIVE"))
        return dict(items=items, next_after=events[-1].revision if len(events) == data.limit else None)

    def _formal(self, evidence, base):
        self._drafts.formal_access(evidence, base)
        current = self._effective.get(evidence, base.asset_id)
        if current.key.ref.kind != AssetKind.B2_METRIC:
            raise DraftError("ASSET_UNAVAILABLE")
        if (current.key.version != str(base.revision) or current.digest != base.digest
                or current.lifecycle_revision != base.lifecycle_revision):
            raise DraftError("REVISION_CONFLICT")
        ref = B2Reference(kind="METRIC", object_id=current.key.ref.object_id,
                          revision=base.revision, digest=base.digest)
        metric = self._b2.metric_definition(evidence, ref)
        asset = self._assets.get_asset(evidence, base.asset_id)
        tenant, user = self.actor(evidence)
        doc = Draft(uuid4().hex, tenant, asset.responsibility.owner.subject, user, metric.name, metric.domain,
                    KIND, "", (), asset_id=base.asset_id, object_id=ref.object_id,
                    base_revision=base.lifecycle_revision, base_version=current.key.version, base_digest=base.digest)
        return doc, metric

    def candidates(self, evidence, data, **_):
        return self._models.references(evidence, data, drafts=self._drafts)

    def _check_resource_actor(self, evidence):
        if self._resources.actor(evidence) != self.actor(evidence):
            raise AuthorizationDenied()

    def _mapping_candidate(self, evidence, form, selected):
        if not self._mappings:
            raise DraftError("UNAVAILABLE")
        self._check_resource_actor(evidence)
        row = self._mappings.read(evidence, Lookup(mapping_id=selected.mapping_id, revision=selected.revision))
        candidate = row["candidate"]
        if (row["mapping_digest"] != selected.mapping_digest or row["formal"] != dict(
                mapping_id=selected.mapping_id, revision=selected.revision,
                generation=selected.generation, status="PUBLISHED")):
            raise DraftError("REVISION_CONFLICT")
        if (candidate["kind"] != "RELATIONAL" or not form.subject or candidate["b1"] != _package(form.subject)):
            raise DraftError("UNRESOLVED_REFERENCE")
        return candidate

    def _mapping(self, evidence, form, selected, *, collections=(), window=None, candidate=None):
        if candidate is None:
            candidate = self._mapping_candidate(evidence, form, selected)
        if isinstance(form.source, Result):
            r = form.source.resource
            if not r or dict(resource_id=r.resource_id, revision=r.resource_revision, source_id=r.source_id,
                             source_revision=r.source_revision) not in candidate["resources"]:
                raise MetricIssue("source.resource", "UNRESOLVED_REFERENCE")
            roots = {i["item_id"]: i for i in candidate["items"]
                     if i["kind"] == "CLASS" and i["resource_id"] == r.resource_id}
            for root, item in roots.items():
                cols = {i["column"] for i in candidate["items"]
                        if i["kind"] == "DATA_PROPERTY" and i["subject"] == root}
                if (form.source.measure is None or form.source.measure in cols) and (
                        not form.source.row_key or form.source.row_key == list(item["keys"])):
                    return cols.union(item["keys"])
            raise MetricIssue("source.mapping", "UNRESOLVED_REFERENCE")
        if window:
            for part in window.collections:
                r = part.resource
                if dict(source_id=r.source_id, source_revision=r.source_revision, resource_id=r.resource_id,
                        revision=r.resource_revision) not in candidate["resources"]:
                    raise MetricIssue("source.mappings", "BINDING_REQUIRED")
        for part in collections:
            resource = part.declaration.resource
            if (dict(source_id=resource.source_id, source_revision=resource.source_revision,
                     resource_id=resource.resource_id, revision=resource.resource_revision) not in candidate["resources"]
                    or not any(item["kind"] == "CLASS" and item["resource_id"] == resource.resource_id
                               and tuple(item["keys"]) == part.declaration.keys
                               and any(field["kind"] == "DATA_PROPERTY" and field["subject"] == item["item_id"]
                                       and field["item_id"] == part.item_id for field in candidate["items"])
                               for item in candidate["items"])):
                raise MetricIssue("source.mappings", "BINDING_REQUIRED")
        return candidate["items"]

    def _inspect(self, evidence, form, *, candidate=None, structure=None):
        start = form.subject
        checked = {}
        mapped = {}

        def resolve(item, role, many, path):
            if not start or start.domain != form.domain:
                raise MetricIssue(path, "UNRESOLVED_REFERENCE")
            peers = {}
            args = {}
            if item:
                args["steps"] = item.steps
                if item.field:
                    args["field"] = item.field
                elif role == "dimension" and item.steps:
                    # Object-valued dimensions identify the endpoint of a checked path.
                    role = "relation"
                for step in item.steps:
                    if step.target.domain != start.domain:
                        peers[step.target.domain] = PackageSelector(**_package(step.target))
            try:
                request = ValidateReference(**_package(start), start=start, position=role,
                                            multiplicity="COLLECTION" if many else "SINGLE",
                                            peers=list(peers.values()), **args)
            except ValidationError:
                raise MetricIssue(path, "UNRESOLVED_REFERENCE") from None
            key = request.model_dump_json()
            if key not in checked:
                if len(checked) >= 64:
                    raise DraftError("INVALID_REQUEST")
                try:
                    checked[key] = self.candidates(evidence, request)
                except InternalCallError as exc:
                    if getattr(exc, "code", None) in ("UNRESOLVED_REFERENCE", "VERSION_CONFLICT"):
                        raise MetricIssue(path, exc.code) from None
                    raise
            result = checked[key]
            if item and item.field and _package(item.field) == _package(start):
                owner = item.steps[-1].target if item.steps else start
                return dict(result, mapping_candidates=mapped.get((owner.iri, item.field.iri), []))
            return result

        if start:
            resolve(None, "subject", False, "subject")
        source = form.source
        columns = {}
        if isinstance(source, Result):
            if source.resource:
                if not self._resources:
                    raise DraftError("UNAVAILABLE")
                self._check_resource_actor(evidence)
                if structure is None:
                    structure = self._resources.structure(evidence, Selection(**source.resource.model_dump()))
                if structure["kind"] != "RELATIONAL":
                    raise DraftError("UNRESOLVED_REFERENCE")
                columns = {c["name"]: c["data_type"].lower() for c in structure["columns"]}
            if source.mapping:
                available = self._mapping(evidence, form, source.mapping, candidate=candidate)
                columns = {col: typ for col, typ in columns.items() if col in available}
        if isinstance(source, Facts):
            if len({m.mapping_id for m in source.mappings}) != len(source.mappings):
                raise DraftError("INVALID_REQUEST")
            for mapping in source.mappings:
                items = self._mapping(evidence, form, mapping, candidate=candidate)
                classes = {item["item_id"]: item for item in items if item["kind"] == "CLASS"}
                for item in items:
                    if item["kind"] == "DATA_PROPERTY":
                        owner = classes[item["subject"]]
                        mapped.setdefault((owner["iri"], item["iri"]), []).append(dict(
                            mapping_id=mapping.mapping_id, resource_id=owner["resource_id"],
                            item_id=item["item_id"], column=item["column"]))
        checks = MetricCheck(resolve).inspect(form, columns)
        if form.execution_version == 3 and isinstance(source, Result) and not checks["issues"]:
            kinds = dict(int="integer", bigint="integer", smallint="integer", decimal="decimal", date="date",
                         char="string", varchar="string", text="string")
            for i, column in enumerate(source.dimensions):
                checks["fields"].append(dict(path=f"source.dimensions.{i}", datatype=kinds.get(columns[column])))
            if (any(not f["datatype"] for f in checks["fields"])
                    or source.date_column and columns[source.date_column] != "date"):
                checks.update(check_status="INCOMPLETE", issues=[dict(path="source", code="TYPE_MISMATCH")])
        if form.execution_version == 3 and isinstance(source, Facts) and not checks["issues"]:
            if len(source.mappings) != 1 or any(
                    f["path"] == "source.date_field" and f["datatype"] != "date" or not f["mapping_candidates"]
                    for f in checks["fields"]):
                checks.update(check_status="INCOMPLETE", issues=[dict(path="source", code="BINDING_REQUIRED")])
        if (form.execution_version == 3 or self.fact_support and isinstance(source, Facts)) and not checks["issues"]:
            try:
                metric = definition(form)
                self.require_support(metric)
                checks["definition_preview"] = metric.definition
            except (ValidationError, DraftError) as exc:
                checks.update(check_status="INCOMPLETE", issues=[dict(
                    path=getattr(exc, "path", "source.expression"), code="UNSUPPORTED_CALCULATION")])
        if self.ledger and isinstance(source, Result) and not checks["issues"]:
            try:
                checks["definition_preview"] = definition(form).definition
            except ValidationError:
                checks.update(check_status="INCOMPLETE", issues=[dict(path="source", code="INVALID_DEFINITION")])
        return checks

    def _prepare(self, evidence, form, *, snapshot=None):
        source = form.source
        ready = (isinstance(source, Facts) and source.expression or
                 isinstance(source, Result) and source.resource and source.measure and source.dimensions is not None)
        if snapshot and not self.sources:
            raise DraftError("UNAVAILABLE")
        if self.sources and form.subject and ready:
            try:
                resolved, checks, proof = self.sources.resolve(self, evidence, form)
                if snapshot and proof and fingerprint(proof) != snapshot:
                    raise MetricIssue("source", "SOURCE_CHANGED")
                return resolved, checks, proof
            except MetricIssue as exc:
                if exc.code not in SOURCE_MESSAGES:
                    raise
                # A failed match must never bypass the usual access and redaction checks.
                self._inspect(evidence, form)
                return form, dict(check_status="INCOMPLETE", executable=False, parameters={}, fields=[],
                                  issues=[dict(path=exc.path, code=exc.code, message=SOURCE_MESSAGES[exc.code])]), None
        checks = self._inspect(evidence, form)
        if self.sources:
            # Unit is inferred once the business selection is complete.
            checks["issues"] = [issue for issue in checks["issues"] if issue["path"] != "unit"]
        return form, checks, None

    def check(self, evidence, data, **_):
        return self._prepare(evidence, data)[1]

    def save(self, evidence, data, *, key, rid, **_):
        form, checks, proof = self._prepare(evidence, data.form())
        if data.draft_id:
            previous = self._drafts.read(evidence, data.draft_id, kind=KIND)
            # A redacted read must never turn into a full replacement of inaccessible fields.
            if previous.revision == data.expected_draft_revision:
                prior, _ = stored_metric(previous.content)
                try:
                    self._inspect(evidence, prior)
                except InternalCallError as exc:
                    if getattr(exc, "code", "") not in ("REVISION_CONFLICT", "VERSION_CONFLICT", "STRUCTURE_CHANGED",
                                                       "WRITE_CONFLICT", "NOT_FOUND", "SOURCE_DISABLED"):
                        raise
                    if not form.subject or not form.source:
                        raise DraftError("REVISION_CONFLICT") from None
                if previous.asset_id:
                    self._formal(evidence, _base(previous))
        receipt = self._drafts.save_metric(evidence, data, form, self._formal, key, rid,
                                          snapshot=fingerprint(proof) if proof else None)
        return dict(draft_id=receipt.id, draft_revision=receipt.revision, request_id=receipt.client_request_id,
                    display_status="PENDING", allowed_actions=self._drafts.supported(receipt.allowed_actions, form),
                    **checks)

    def drafts(self, evidence, data, **_):
        return self._drafts.search(evidence, data)

    def read(self, evidence, data, **_):
        if isinstance(data, MetricBase):
            doc, metric = self._formal(evidence, data)
            if self.ledger:
                ref = B2Reference(kind="METRIC", object_id=doc.object_id, revision=data.revision, digest=data.digest)
                event = self.ledger.pair(evidence, ref)
                if event:
                    form = MetricForm.model_validate_json(event.form_json)
                    checks = self._inspect(evidence, form)
                    self.ledger.authorize_source(evidence, event.binding.reviewed)
                    self._b2.plan_metric_acquisition(
                        evidence, ref, event.binding.reviewed.selection, event.proof.requested)
                    if isinstance(event.proof, (FactProof, WindowProof)):
                        self.require_support(metric)
                    checks["executable"] = not checks["issues"]
                    return dict(display_status="EFFECTIVE", base=data.model_dump(), binding=selection_info(event),
                                form=form.model_dump(exclude_none=True), original=metric.model_dump(
                                    mode="json", exclude_none=True), **checks)
            # Older definitions have no lossless editing projection. Retain the exact original separately.
            form = MetricForm(kind=KIND, name=doc.name, domain=doc.domain, unit=metric.unit,
                              definition=metric.definition)
            return dict(display_status="EFFECTIVE", base=data.model_dump(), form=form.model_dump(exclude_none=True),
                        original=metric.model_dump(mode="json", exclude_none=True), **self._inspect(evidence, form))

        doc = self._drafts.read(evidence, data.draft_id, kind=KIND)
        form, snapshot = stored_metric(doc.content)
        result = dict(draft_id=doc.id, draft_revision=doc.revision, display_status="PENDING",
                      allowed_actions=self._drafts.actions(evidence, doc),
                      editor_display=self._owner(evidence, doc.editor))
        try:
            _, checks, _ = self._prepare(evidence, form, snapshot=snapshot)
            if doc.asset_id:
                base = _base(doc)
                original = self._formal(evidence, base)[1]
                result.update(base=base.model_dump(), original=original.model_dump(mode="json", exclude_none=True))
        except (AuthorizationDenied, InternalCallError) as error:
            code = getattr(error, "code", "")
            if code in ("REVISION_CONFLICT", "STRUCTURE_CHANGED", "VERSION_CONFLICT", "SOURCE_DISABLED",
                        "WRITE_CONFLICT", "NOT_FOUND", "ASSET_UNAVAILABLE"):
                status = "STALE"
            elif isinstance(error, AuthorizationDenied) or code in ("UNRESOLVED_REFERENCE", "REFERENCE_UNAVAILABLE"):
                status = "RESTRICTED"
            else:
                raise
            if status == "RESTRICTED":
                result["allowed_actions"] = ("read",)
            return dict(result, form=form.model_dump(include={"name", "kind", "domain", "definition"}),
                        check_status=status, issues=[dict(path="form", code=status)], executable=False,
                        redacted=True)
        return dict(result, form=form.model_dump(exclude_none=True), **checks)
