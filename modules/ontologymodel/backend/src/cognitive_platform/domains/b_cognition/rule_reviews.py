"""Compile the directly executable subset of rule forms and retain the reviewed input."""

import json

from pydantic import ValidationError

from cognitive_platform.shared.errors import AuthorizationDenied

from . import b2_model as b
from .drafts import DraftError
from .metric_reviews import Approval, ApprovalBody, DefinitionReviews, checksum
from .rule_drafts import Combination, GroupRef, Logic, MetricValue, Predicate, RuleForm


def grouped(form):
    def nested(node):
        if isinstance(node, Logic):
            return any(map(nested, node.args))
        return node and (not isinstance(node, Predicate) or node.op not in ("EQ", "NE", "GT", "LT", "GE", "LE")
                         or any(getattr(v, "source", None) == "FIELD" for v in (node.left, node.right)))

    return bool(nested(form.applies) or any(g.mode == "COUNT" or g.applies or g.steps or g.quantifier
                                            or nested(g.test) for g in form.groups))


def compile_rule(form, summary, metrics):
    """Lower the editor tree to the existing versioned B2 expression. No predicate evaluation."""
    groups = {group.id: group for group in form.groups}
    plan = grouped(form)
    serial = 0

    def operand(item):
        if isinstance(item, (b.Parameter, b.RuleLiteral)):
            return item
        if isinstance(item, MetricValue) and not item.steps:
            task = metrics[item.reference.object_id]
            if item.bindings and not task.get("program"):
                raise DraftError("BINDING_REQUIRED")
            return b.RuleMetric(reference=item.reference, datatype=task["datatype"],
                                bindings=tuple(sorted(item.bindings.items())),
                                unit=task["requested"]["unit"], scale=task["scale"])
        raise DraftError("BINDING_REQUIRED")

    def clause(root):
        nodes = []

        def add(node, depth=1):
            nonlocal serial
            if depth > 8 or len(nodes) >= 48:
                raise DraftError("BINDING_REQUIRED")
            if isinstance(node, GroupRef):
                return add(groups[node.id].test, depth)
            serial += 1
            name = f"n{serial}"
            if isinstance(node, (Combination, Logic)):
                children = tuple(add(v, depth + 1) for v in node.args)
                nodes.append(b.Logic(name=name, op=node.op, children=children))
            elif isinstance(node, Predicate) and node.op in ("EQ", "NE", "GT", "LT", "GE", "LE"):
                nodes.append(b.Comparison(name=name, left=operand(node.left), right=operand(node.right),
                                          operator="EQ" if node.op == "NE" else node.op))
                if node.op == "NE":
                    nodes.append(b.Logic(name=name + "not", op="NOT", children=(name,)))
            else:
                raise DraftError("BINDING_REQUIRED")
            return nodes[-1].name

        add(root)
        return tuple(nodes)

    try:
        refs = [form.subject]
        if plan:
            # A V2 FACT is a requirement. Bind the complete plan, never a supplied verdict.
            marker = checksum(json.dumps([form.model_dump(mode="json", exclude_none=True), metrics[":plan"]["pins"]],
                                         sort_keys=True, ensure_ascii=False))
            fact = b.RuleFact(name=marker, datatype="boolean")
            decision = (b.Comparison(name="grouped", left=fact, operator="EQ",
                                     right=b.RuleLiteral(datatype="boolean", value=True)),)
            refs.extend(b.B2Reference.model_validate(task["rule" if key.startswith("RULE:") else "metric"])
                        for key, task in metrics.items() if key != ":plan")
        expr = b.EvidenceRule(schema_version=2, subject=form.subject, constraint=form.constraint,
                              inputs=tuple(b.RuleInput(name=p.name, datatype=p.datatype, scale=p.scale, unit=p.unit)
                                           for p in form.inputs),
                              applies=clause(form.applies) if form.applies and not plan else None,
                              decision=decision if plan else clause(form.combination))
        detail = "，".join(g["id"] + " " + g["decision"] for g in summary["groups"])
        return b.Rule(name=form.name, domain=form.domain, definition=form.definition.strip() or form.name,
                      references=tuple(refs), applicability=summary["applicability"],
                      decision=detail + "，组合 " + summary["decision"], outcomes="满足、不满足、未知、不适用",
                      source_note=form.source_note.strip() or None, expression=expr)
    except ValidationError:
        raise DraftError("INVALID_REQUEST") from None


def review_body(doc, form, pins):
    data = dict(form=form.model_dump(exclude_none=True), metrics=pins, lifecycle_revision=doc.base_revision + 1)
    return ApprovalBody(purpose="DEFINITION", draft_key=checksum(doc.tenant + "/" + doc.id),
                        draft_revision=doc.revision,
                        form_json=json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False))


class RuleReviews(DefinitionReviews):
    @staticmethod
    def event(store, row, purpose="DEFINITION"):
        record = store.rule_event(row.key, row.revision)
        if not record:
            return None
        try:
            event = Approval.model_validate_json(record["event_json"])
            if (record["event_digest"] != b.fingerprint(event) or record["version_digest"] != row.digest
                    or event.draft_key != record["draft_key"] or event.draft_revision != record["draft_revision"]
                    or event.purpose != purpose or event.binding or event.proof or event.grant.scope != event.scope()
                    or event.grant.reference.kind != "RULE"):
                raise ValueError
            return event
        except (ValueError, TypeError):
            raise b.B2Error("STORAGE_ERROR") from None

    def approved(self, evidence, ref):
        with self.repository.transaction(readonly=True) as store:
            row = store.get(ref.key(), ref.revision)
            if not row or row.digest != ref.digest or b.fingerprint(row.definition) != ref.digest:
                raise AuthorizationDenied()
            event = self.event(store, row)
        if event:
            self.verify(evidence, row, event)
        return event

    def read_approval(self, evidence, reference):
        if reference.kind == "RULE":
            event = self.approved(evidence, reference)
            if event:
                return self.approval(reference, 1, b.fingerprint(event))
        return self.previous.read_approval(evidence, reference) if self.previous else None

    def recover(self, evidence, key, doc, form):
        with self.repository.transaction(readonly=True) as store:
            revision = store.rule_revision(key, checksum(doc.tenant + "/" + doc.id), doc.revision)
            if not revision:
                return None
            row = store.get(key, revision)
            event = self.event(store, row)
        if not event or RuleForm.model_validate(json.loads(event.form_json)["form"]) != form:
            raise b.B2Error("WRITE_CONFLICT")
        self.verify(evidence, row, event)
        return row, event

    def stage(self, evidence, service, key, doc, form, rule, pins):
        with self.repository.transaction(readonly=True) as store:
            current = store.get(key)
        row = b.Snapshot(key, current.revision + 1 if current else 1, b.fingerprint(rule), rule)
        event = self.issue(evidence, row, review_body(doc, form, pins))
        return service.stage_rule(evidence, key, rule, int(doc.base_version or 0), self, event), event
