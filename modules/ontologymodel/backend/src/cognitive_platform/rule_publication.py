"""B2 rule publication using the existing workbench/A6 protocol and approved metric slices."""

import json

from .domains.a_assets.a123_model import AssetKind, ProfessionalRef
from .domains.a_assets.a6_model import ProfessionalVersion
from .domains.a_assets.workbench import BindingProof, Candidate, IncompleteDefinition
from .domains.b_cognition.b2_model import Key, fingerprint
from .domains.b_cognition.drafts import DraftError
from .domains.b_cognition.rule_drafts import RuleForm
from .domains.b_cognition.rule_reviews import compile_rule, grouped, review_body
from .domains.c_resources import rule_collections


def pinned(tasks):
    result = {}
    for name, task in tasks.items():
        if name == ":plan":
            result[name] = task["pins"]
        elif name.startswith("RULE:"):
            result[name] = {key: task[key] for key in ("base", "rule", "review_ref")}
        else:
            result[name] = {key: task[key] for key in ("base", "metric", "mode", "review_ref", "requested",
                                                        "datatype", "scale")}
    return result


def checked_tasks(wb, evidence, form, checks, call_id, stack=()):
    tasks = {}
    if checks["issues"]:
        raise DraftError("BINDING_REQUIRED")
    for dep in checks["dependencies"]:
        ref = dep["reference"]
        child = ref["kind"] == "RULE"
        uid = ("RULE:" if child else "") + ref["object_id"]
        if uid in tasks:
            continue
        current = wb._effective.resolve(evidence, ProfessionalRef(AssetKind["B2_" + ref["kind"]], ref["object_id"]))
        base = dict(asset_id=current.asset_id, revision=ref["revision"], digest=ref["digest"],
                    lifecycle_revision=current.lifecycle_revision)
        call = call_id + "." + str(len(tasks))
        if child:
            task = wb._template(evidence, base, call, stack)
        elif wb.metrics and wb.metrics.ledger:
            task = wb.metrics.metric_task(evidence, base, call)
        else:
            raise DraftError("BINDING_REQUIRED")
        if task["rule" if child else "metric"] != ref:
            raise DraftError("REVISION_CONFLICT")
        tasks[uid] = task
    if grouped(form):
        plan = form.model_dump(mode="json", exclude_none=True)
        fields = {p["path"]: p["datatype"] for p in checks["paths"] if p["datatype"]}
        needs_rows = fields or any(g.mode == "COUNT" or g.steps or g.quantifier for g in form.groups)
        needs_rows = needs_rows or any(p["path"] != "subject" for p in checks["paths"])
        binding = None
        if needs_rows:
            if not wb.rows:
                raise DraftError("BINDING_REQUIRED")
            binding = rule_collections.approved(wb.rows, evidence, form, pinned(tasks))
        tasks[":plan"] = dict(form=plan, pins=dict(binding=binding, fields=fields))
    return tasks


class RulePublication:
    def __init__(self, wb):
        self.wb = wb

    def prepare(self, evidence, doc):
        wb = self.wb
        key = Key(kind="RULE", object_id=doc.object_id)
        form = RuleForm.model_validate_json(doc.content)
        saved = wb.ledger.recover(evidence, key, doc, form)
        if not saved:
            if doc.asset_id:
                wb.check_base(evidence, doc)
            checks = wb._inspect(evidence, form, doc)
            if checks["issues"]:
                raise IncompleteDefinition(tuple(i["path"] for i in checks["issues"]))
            tasks = checked_tasks(wb, evidence, form, checks, doc.id)
            rule = compile_rule(form, checks["summary"], tasks)
            wb.require_support(rule, tasks)
            saved = wb.ledger.stage(evidence, wb._b2, key, doc, form, rule, pinned(tasks))
        self.row, self.event = saved
        self.doc, self.form = doc, form
        selector = ProfessionalVersion(ProfessionalRef(AssetKind.B2_RULE, key.object_id), str(self.row.revision))
        return Candidate(selector, self.row.digest, True, (self.event.scope(),))

    def binding(self, evidence, candidate):
        wb = self.wb
        checks = wb._inspect(evidence, self.form, self.doc)
        tasks = checked_tasks(wb, evidence, self.form, checks, self.doc.id)
        if (checks["issues"] or fingerprint(review_body(self.doc, self.form, pinned(tasks))) != self.event.scope()
                or fingerprint(compile_rule(self.form, checks["summary"], tasks)) != candidate.digest):
            raise DraftError("REVISION_CONFLICT")
        wb.require_support(self.row.definition, tasks)
        wb.ledger.verify(evidence, self.row, self.event)
        return BindingProof(candidate, "BASIC_RULE.v2", candidate.dependencies, self.event.grant.expires)


def reviewed_form(event, base):
    data = json.loads(event.form_json)
    if data["lifecycle_revision"] != base.lifecycle_revision:
        raise DraftError("REVISION_CONFLICT")
    return RuleForm.model_validate(data["form"]), data["metrics"]
