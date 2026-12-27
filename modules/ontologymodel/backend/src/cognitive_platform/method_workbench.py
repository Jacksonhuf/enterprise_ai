"""Analysis authoring. Runtime inputs, conditional branches and results are never evaluated here."""

from .domains.b_cognition import method_drafts as md
from .domains.b_cognition.drafts import DraftError
from .domains.b_cognition.metric_drafts import MetricBase
from .knowledge_workbench import KnowledgeWorkbench
from .shared.errors import InternalCallError


class MethodWorkbench(KnowledgeWorkbench):
    kinds = {md.KIND: "B3.2"}
    draft_service = md.MethodDrafts
    form_of = staticmethod(md.form_of)

    def _reviewed(self, evidence, base):
        base = MetricBase.model_validate(base)
        row, kind, _ = self._base(evidence, base, current=True)
        doc, published = self.docs.formal_document(evidence, base.asset_id, str(base.revision), kind=kind)
        form = self.form_of(doc)
        if ((published.digest, published.lifecycle_revision, doc.object_id)
                != (row.digest, base.lifecycle_revision, row.object_id)
                or self.check(evidence, form)["issues"] or not self.reviews.matches(row, form)):
            raise DraftError("REVISION_CONFLICT")
        return form

    def step_outputs(self, evidence, base, step_id):
        """A4 supplies the selected step. Return local names and IDs, never a readiness grant."""
        form = self._reviewed(evidence, base)
        row = next((s for s in md.inspect(form)["steps"] if s["id"] == step_id), None)
        if row is None or row["blocked"]:
            raise DraftError("BINDING_REQUIRED")
        return dict(step_id=step_id, necessity=row["necessity"], optional=row["optional"],
                    results=[dict(result_id=r["result_id"], name=r["name"], bound=bool(r.get("ref_id")))
                             for r in row["results"]])

    def step_contract(self, evidence, base, step_id, result_id):
        """Trusted in-process port. Resolve one selected output, never a workflow or runtime values."""
        form = self._reviewed(evidence, base)
        return md.step_contract(form, step_id, result_id, lambda use: self.formal.resolve(evidence, use))

    def method_inputs(self, evidence, base, positions):
        """Read the approved form once. A4 still checks disclosure of each selected edge."""
        form = self._reviewed(evidence, base)
        results = {}
        for step in md.inspect(form)["steps"]:
            uid = step["id"]
            if uid not in positions or step["blocked"]:
                continue
            rows = results[uid] = []
            for result in step["results"]:
                item = dict(result_id=result["result_id"], name=result["name"])
                rows.append(item)
                if result.get("ref_id"):
                    try:
                        item.update(md.step_contract(form, uid, result["result_id"],
                                                     lambda use: self.formal.resolve(evidence, use)))
                    except DraftError as error:
                        if error.code != "BINDING_REQUIRED":
                            raise
        return results

    @staticmethod
    def position(data, source):
        if data.position not in md.RESERVED - {"method"} or not md.allowed(data.position, source):
            raise DraftError("UNRESOLVED_REFERENCE")

    def check(self, evidence, data, **_):
        problems = self._reference_issues(evidence, data)
        unavailable = [i for i in range(len(data.references))
                       if any(p["path"] == f"references.{i}" for p in problems)]
        analysis = md.inspect(data, unavailable)
        problems.extend(analysis["issues"])
        if not problems:
            problems.extend(self._binding_issues(evidence, data, analysis["steps"]))
        if not problems:
            try:
                data.compile()
            except DraftError as exc:
                problems.append(dict(path="content", code=exc.code))
        return dict(issues=problems, steps=analysis["steps"],
                    anchors=[dict(ref_id=i, position=k, paragraph=p, segment=s)
                             for i, k, p, s in data.content.anchors()])

    def _binding_issues(self, evidence, data, steps):
        """Keep explicit key names aligned with the professional dependency before activation."""
        targets = {r.ref_id: r.target for r in data.references}
        outputs = {(s["id"], r["result_id"]): targets[r["ref_id"]]
                   for s in steps for r in s["results"] if r.get("ref_id")}
        for step in steps:
            for link in step["bindings"]:
                keys = link.get("row_bindings")
                if not keys:
                    continue
                source = outputs[link["step_id"], link["result_id"]]
                rules = [target for (uid, _), target in outputs.items() if uid == step["id"]
                         and target.kind == "RULE"]
                try:
                    metric = self.b2.metric_definition(evidence, source)
                    if (metric.program and keys.keys() <= set(metric.dimensions)
                            and any(self._matches_keys(evidence, rule, source, keys) for rule in rules)):
                        continue
                except InternalCallError:
                    pass
                yield dict(path=link["path"], code="INVALID_ROW_BINDING")

    def _matches_keys(self, evidence, rule, source, keys):
        expression = self.b2.rule_contract(evidence, rule).expression
        for node in (*(expression.applies or ()), *expression.decision):
            if node.op == "COMPARE":
                for value in (node.left, node.right):
                    if (value.source == "METRIC" and value.reference == source
                            and keys.items() <= dict(value.bindings).items()):
                        return True
        return False

    def save(self, evidence, data, **options):
        # Missing or outdated upstream choices remain editable. Report them before publication.
        analysis = self.check(evidence, data)
        receipt = super().save(evidence, data, **options)
        return dict(receipt, issues=analysis["issues"])
