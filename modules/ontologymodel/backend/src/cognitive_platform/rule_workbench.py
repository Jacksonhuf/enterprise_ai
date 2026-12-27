"""Opt-in B2.3 workbench. Per-request verification of authorized exact selections."""

import json
from uuid import uuid4

from pydantic import ValidationError

from .domains.a_assets.a123_model import AssetKind, ProfessionalRef
from .domains.a_assets.a6_model import LifecycleStatus
from .domains.a_assets.workbench import Workbench
from .domains.b_cognition.b1_browser import PackageSelector
from .domains.b_cognition.b1_references import ValidateReference
from .domains.b_cognition.b2_model import B1Reference, B2Error, B2Reference, EvidenceRule, fingerprint
from .domains.b_cognition.b2_rules import RuleContract
from .domains.b_cognition.draft_mysql import MySQLRepository
from .domains.b_cognition.drafts import Draft, DraftError, Reference
from .domains.b_cognition.metric_drafts import MetricBase, MetricForm
from .domains.b_cognition.rule_checks import RuleCheck, signature
from .domains.b_cognition.rule_drafts import KIND, InputRole, RuleDrafts, RuleForm, RuleIssue
from .domains.c_resources import rule_collections
from .rule_publication import RulePublication, checked_tasks, pinned, reviewed_form
from .shared.errors import AuthorizationDenied, InternalCallError
from .term_sources import TermSources, page


def _package(ref):
    return ref.model_dump(include={"domain", "model", "version", "digest"})


def _base(doc):
    return MetricBase(asset_id=doc.asset_id, revision=int(doc.base_version), digest=doc.base_digest,
                      lifecycle_revision=doc.base_revision)


class RuleWorkbench:
    def __init__(self, deps, models, assets, effective, b2, semantic, lifecycle, metrics, ledger, support,
                 rows=None, **providers):
        self.rows = rows
        self._models, self._assets, self._effective = models, assets, effective
        self._b2, self._semantic = b2, semantic
        self._lifecycle, self.metrics, self.ledger, self.support = lifecycle, metrics, ledger, support
        self._options = dict(tenant_for=deps.tenant_for, **providers)
        self._repository = MySQLRepository(deps.connect)
        self._drafts = self._publisher().drafts if ledger else RuleDrafts(
            activate=None, repository=self._repository, **self._options)
        self.actor, self.audit, self._owner = self._drafts.actor, deps.audit, deps.owner_display

    def _publisher(self):
        return Workbench(self._assets, self._lifecycle, RulePublication(self), draft_repository=self._repository,
                         draft_service=RuleDrafts, **self._options)

    def check_base(self, evidence, doc):
        self._formal(evidence, _base(doc))

    def require_support(self, rule, tasks):
        if not self.support or self.support.supports_rule(rule.expression.model_dump(mode="json"), tasks) is not True:
            raise DraftError("BINDING_REQUIRED")

    def publish(self, evidence, data, *, key, **_):
        item = self._publisher().publish(evidence, data.draft_id, data.expected_draft_revision, key=key, kind=KIND)
        base = MetricBase(asset_id=item.asset_id, revision=int(item.version), digest=item.digest,
                          lifecycle_revision=item.lifecycle_revision)
        return dict(request_id=item.request_id, draft_id=item.id, display_status="EFFECTIVE",
                    base=base.model_dump(), object_id=item.object_id)

    def search(self, evidence, data, **_):
        rows = []
        for version, row in TermSources(self._effective, None, self._b2).current(evidence, "RULE", data.domain):
            if data.query.strip().casefold() not in row.definition.name.casefold():
                continue
            try:
                self._drafts.formal_access(evidence, version.asset_id, row.revision)
            except AuthorizationDenied:
                continue
            base = dict(asset_id=version.asset_id, revision=row.revision, digest=row.digest,
                        lifecycle_revision=version.lifecycle_revision)
            rows.append(dict(name=row.definition.name, domain=data.domain, kind=KIND, object_id=row.key.object_id,
                             display_status="EFFECTIVE", base=base))
        return page(sorted(rows, key=lambda r: (r["name"], r["object_id"])), data)

    def versions(self, evidence, data, **_):
        ref = self._assets.get_asset(evidence, data.asset_id).snapshot.ref
        if ref.kind != AssetKind.B2_RULE:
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
                self._drafts.formal_access(evidence, data.asset_id, base.revision)
                row = self._b2.get(evidence, B2Reference(kind="RULE", object_id=ref.object_id,
                                   revision=base.revision, digest=base.digest).key(), revision=base.revision)
                if row.digest != base.digest or event == head and self._effective.get(evidence, data.asset_id) != version:
                    continue
            except AuthorizationDenied:
                continue
            items.append(dict(base=base.model_dump(), name=row.definition.name, changed_at=event.changed_at.isoformat(),
                              display_status="EFFECTIVE" if event == head else "INACTIVE"))
        return dict(items=items, next_after=events[-1].revision if len(events) == data.limit else None)

    def _result_type(self, evidence, ref, target):
        if self.metrics and self.metrics.ledger:
            source = self.metrics.ledger.pair(evidence, ref)
            if source and source.purpose == "RESULT":
                form = MetricForm.model_validate_json(source.form_json)
                if form.output == "integer" or form.scale is not None:
                    return form.output, target.unit, None if form.output == "integer" else form.scale

    def candidates(self, evidence, data, **_):
        if data.position not in ("subject", "relation", "condition"):
            raise RuleIssue("position")
        return self._models.references(evidence, data, drafts=self._drafts)

    def _visible(self, evidence, domain, position, ref):
        item = Reference("candidate", position, ref.model_dump_json())
        if not self._drafts.reference_visible(evidence, domain, item):
            raise AuthorizationDenied()

    def dependencies(self, evidence, data, **_):
        if data.kind == "RULE" and data.position != "decision":
            raise RuleIssue("position")
        rows = []
        for version, row in TermSources(self._effective, None, self._b2).current(evidence, data.kind, data.domain):
            target = row.definition
            if data.query.strip().casefold() not in target.name.casefold() or fingerprint(target) != row.digest:
                continue
            ref = B2Reference(kind=data.kind, object_id=row.key.object_id, revision=row.revision, digest=row.digest)
            try:
                self._visible(evidence, data.domain, data.position, ref)
                self._drafts.formal_access(evidence, version.asset_id, row.revision)
            except AuthorizationDenied:
                continue
            item = dict(name=target.name, reference=ref.model_dump(), display_status="EFFECTIVE")
            if data.kind == "METRIC":
                try:
                    item.update(unit=target.unit, signature=signature(target) or self._result_type(evidence, ref, target))
                except AuthorizationDenied:
                    continue
            elif isinstance(target.expression, EvidenceRule):
                item.update(constraint=target.expression.constraint)
            if target.expression:
                item["inputs"] = [p.model_dump(exclude_none=True) for p in target.expression.inputs]
            elif data.kind == "METRIC" and target.program:
                item["inputs"] = [p.model_dump() for p in target.program.inputs]
            rows.append(item)
        return page(sorted(rows, key=lambda x: (x["name"], x["reference"]["object_id"])), data)

    def _resolve(self, evidence, domain, ref, position):
        self._visible(evidence, domain, position, ref)
        key = ProfessionalRef(AssetKind["B2_" + ref.kind], ref.object_id)
        version = self._effective.resolve(evidence, key)
        self._drafts.formal_access(evidence, version.asset_id, ref.revision)
        if version.key.ref != key or version.key.version != str(ref.revision) or version.digest != ref.digest:
            raise DraftError("REVISION_CONFLICT")
        row = self._b2.get(evidence, ref.key(), revision=ref.revision)
        if (row.key != ref.key() or row.revision != ref.revision or row.digest != ref.digest
                or row.definition.domain != domain or fingerprint(row.definition) != ref.digest):
            raise AuthorizationDenied()
        return row.definition

    def _inspect(self, evidence, form, original=None):
        checked, resolved, labels = {}, {}, {}
        remaining = 64

        def semantic(path, start, steps, field, many):
            if not form.subject or start.kind != "CLASS" or form.subject.domain != form.domain:
                raise RuleIssue(path, "UNRESOLVED_REFERENCE")
            peers = {s.target.domain: PackageSelector(**_package(s.target)) for s in steps
                     if s.target.domain != start.domain}
            try:
                request = ValidateReference(**_package(start), start=start, steps=steps,
                                            **({"field": field} if field else {}),
                                            peers=list(peers.values()), multiplicity="COLLECTION" if many else "SINGLE",
                                            position="condition" if field else "relation" if steps else "subject")
                key = request.model_dump_json()
                if key not in checked:
                    if len(checked) >= 64:
                        raise RuleIssue(path)
                    checked[key] = self.candidates(evidence, request)
                return checked[key]
            except ValidationError:
                raise RuleIssue(path, "UNRESOLVED_REFERENCE") from None
            except InternalCallError as exc:
                if getattr(exc, "code", None) == "UNRESOLVED_REFERENCE":
                    raise RuleIssue(path, exc.code) from None
                raise

        def resolve(path, ref, position, active=()):
            nonlocal remaining
            if (ref in active or len(active) >= 8 or not remaining
                    or original and ref.kind == "RULE" and ref.object_id == original.object_id):
                raise RuleIssue(path, "UNRESOLVED_REFERENCE")
            remaining -= 1
            if (ref, position) not in resolved:
                resolved[ref, position] = self._resolve(evidence, form.domain, ref, position)
            target = resolved[ref, position]
            for child in self._b2.dependencies(evidence, ref.key(), ref.revision):
                if isinstance(child, B2Reference) and child.kind in ("METRIC", "RULE"):
                    resolve(path, child, position, (*active, ref))
            return target

        def label(ref):
            if ref not in labels:
                labels[ref] = self._semantic.unit_name(evidence, ref)
            return labels[ref]

        return RuleCheck(form, semantic, resolve, label,
                         lambda ref, target: self._result_type(evidence, ref, target)).inspect()

    def _formal(self, evidence, base):
        self._drafts.formal_access(evidence, base.asset_id, base.revision)
        current = self._effective.get(evidence, base.asset_id)
        if current.key.ref.kind != AssetKind.B2_RULE:
            raise DraftError("ASSET_UNAVAILABLE")
        if (current.key.version != str(base.revision) or current.digest != base.digest
                or current.lifecycle_revision != base.lifecycle_revision):
            raise DraftError("REVISION_CONFLICT")
        object_id = current.key.ref.object_id
        ref = B2Reference(kind="RULE", object_id=object_id, revision=base.revision, digest=base.digest)
        row = self._b2.get(evidence, ref.key(), revision=ref.revision)
        rule = row.definition
        if (row.key != ref.key() or row.revision != ref.revision or row.digest != ref.digest
                or fingerprint(rule) != ref.digest):
            raise DraftError("REVISION_CONFLICT")
        for dep in self._b2.dependencies(evidence, ref.key(), ref.revision):
            if isinstance(dep, B1Reference):
                self._visible(evidence, rule.domain, "condition", dep)
                self._semantic.unit(evidence, dep)
            else:
                self._resolve(evidence, rule.domain, dep, "decision")
        asset = self._assets.get_asset(evidence, base.asset_id)
        tenant, user = self.actor(evidence)
        doc = Draft(uuid4().hex, tenant, asset.responsibility.owner.subject, user, rule.name, rule.domain,
                    KIND, "", (), asset_id=base.asset_id, object_id=object_id,
                    base_revision=base.lifecycle_revision, base_version=current.key.version, base_digest=base.digest)
        return doc, rule

    def _review(self, evidence, doc, base):
        ref = B2Reference(kind="RULE", object_id=doc.object_id, revision=base.revision, digest=base.digest)
        return self.ledger.approved(evidence, ref) if self.ledger else None

    def read_collection(self, evidence, binding, call_id):
        return rule_collections.verified(self.rows, evidence, binding, call_id)

    def _template(self, evidence, base, call_id, stack=()):
        base = MetricBase.model_validate(base)
        if base.asset_id in stack or len(stack) >= 8:
            raise DraftError("BINDING_REQUIRED")
        doc, rule = self._formal(evidence, base)
        event = self._review(evidence, doc, base)
        if not event or not isinstance(rule.expression, EvidenceRule):
            raise DraftError("BINDING_REQUIRED")
        form, pins = reviewed_form(event, base)
        checks = self._inspect(evidence, form, doc)
        tasks = checked_tasks(self, evidence, form, checks, call_id, (*stack, base.asset_id))
        if pins != pinned(tasks):
            raise DraftError("REVISION_CONFLICT")
        self.require_support(rule, tasks)
        return dict(base=base.model_dump(), rule=event.grant.reference.model_dump(), review_ref=fingerprint(event),
                    expression=rule.expression.model_dump(mode="json"), metrics=tasks, call_id=call_id)

    def rule_inputs(self, evidence, base, call_id):
        """Only expose business inputs of the approved template, never its source plans."""
        task = self._template(evidence, base, call_id)
        return dict(base=task["base"], inputs=task["expression"]["inputs"])

    def rule_task(self, evidence, base, inputs, call_id):
        task = self._template(evidence, base, call_id)
        contract = RuleContract(B2Reference.model_validate(task["rule"]),
                                EvidenceRule.model_validate_json(json.dumps(task["expression"])), ())
        # FG ParameterMap carries scalars. Only the reviewed contract supplies units and precision.
        specs = {item.name: item for item in contract.expression.inputs}
        if (type(inputs) is not dict or inputs.keys() != specs.keys()
                or any(type(value) not in (str, int, bool) for value in inputs.values())):
            raise B2Error("INVALID_BINDING")
        bound = contract.bind({name: dict(source="VALUE", datatype=spec.datatype, unit=spec.unit,
                                          scale=spec.scale, value=inputs[name]) for name, spec in specs.items()})
        task["inputs"] = {name: value.model_dump(mode="json") for name, value in bound.items()}
        return task

    def check(self, evidence, data, **_):
        return self._inspect(evidence, data)

    def save(self, evidence, data, *, key, rid, **_):
        form = data.form()
        original = self._formal(evidence, data.base)[0] if data.base else None
        if data.draft_id:
            previous = self._drafts.read(evidence, data.draft_id, kind=KIND)
            if previous.asset_id:
                original = self._formal(evidence, _base(previous))[0]
            if previous.revision == data.expected_draft_revision:
                self._inspect(evidence, RuleForm.model_validate_json(previous.content), original)
        checks = self._inspect(evidence, form, original)
        receipt = self._drafts.save_rule(evidence, data, form, original, key, rid)
        return dict(draft_id=receipt.id, draft_revision=receipt.revision, request_id=receipt.client_request_id,
                    display_status="PENDING", allowed_actions=receipt.allowed_actions, **checks)

    def drafts(self, evidence, data, **_):
        return self._drafts.search(evidence, data)

    def read(self, evidence, data, **_):
        if isinstance(data, MetricBase):
            doc, rule = self._formal(evidence, data)
            event = self._review(evidence, doc, data)
            if event:
                form, pins = reviewed_form(event, data)
                checks = self._inspect(evidence, form, doc)
                tasks = checked_tasks(self, evidence, form, checks, doc.id)
                if checks["issues"] or pins != pinned(tasks):
                    raise DraftError("REVISION_CONFLICT")
                self.require_support(rule, tasks)
                checks["executable"] = True
                return dict(display_status="EFFECTIVE", base=data.model_dump(), review_ref=fingerprint(event),
                            metrics={k: v for k, v in pins.items() if ":" not in k},
                            children={k[5:]: v for k, v in pins.items() if k.startswith("RULE:")},
                            form=form.model_dump(exclude_none=True),
                            original=rule.model_dump(mode="json", exclude_none=True), **checks)
            # Historical formal expressions have no editable grouping or relationship paths.
            form = RuleForm(kind=KIND, name=doc.name, domain=doc.domain, definition=rule.definition,
                            source_note=rule.source_note or "")
            if isinstance(rule.expression, EvidenceRule):
                form.subject, form.constraint = rule.expression.subject, rule.expression.constraint
                form.inputs = [InputRole(**p.model_dump(exclude_none=True)) for p in rule.expression.inputs]
            return dict(display_status="EFFECTIVE", base=data.model_dump(), original=rule.model_dump(
                mode="json", exclude_none=True), form=form.model_dump(exclude_none=True),
                check_status="REVIEW_REQUIRED", executable=False, issues=[dict(path="groups", code="REVIEW_REQUIRED")])

        doc = self._drafts.read(evidence, data.draft_id, kind=KIND)
        form = RuleForm.model_validate_json(doc.content)
        result = dict(draft_id=doc.id, draft_revision=doc.revision, display_status="PENDING",
                      allowed_actions=self._drafts.actions(evidence, doc),
                      editor_display=self._owner(evidence, doc.editor))
        try:
            checks = self._inspect(evidence, form, doc)
            if doc.asset_id:
                base = _base(doc)
                rule = self._formal(evidence, base)[1]
                result.update(base=base.model_dump(), original=rule.model_dump(mode="json", exclude_none=True))
        except (AuthorizationDenied, InternalCallError) as exc:
            code = getattr(exc, "code", "")
            if code in ("VERSION_CONFLICT", "REVISION_CONFLICT", "ASSET_UNAVAILABLE", "NOT_FOUND"):
                status = "STALE"
            elif isinstance(exc, AuthorizationDenied) or code in ("UNRESOLVED_REFERENCE", "REFERENCE_UNAVAILABLE"):
                status = "RESTRICTED"
            else:
                raise
            result.update(allowed_actions=("read",), check_status=status, executable=False, redacted=True,
                          issues=[dict(path="form", code=status)], form=form.model_dump(include={"name", "domain", "kind"}))
            return result
        return dict(result, form=form.model_dump(exclude_none=True), **checks)
