"""B3.2 workbench projection. Values are declarations, never execution receipts."""

import re
from typing import Literal

from pydantic import Field, model_validator

from . import b32_model as model
from . import knowledge_drafts as kd
from .b2_model import Digest, Name, Token
from .drafts import DraftError
from .knowledge_reviews import Reviews, digest
from cognitive_platform.shared.errors import AuthorizationDenied
from .workbench_input import Input, Link, Paragraphs, Words

KIND = "B32_METHOD"
SECTIONS = ("objectives", "scenarios", "questions", "applicability", "limitations", "sources", "inputs", "outputs")
RESERVED = {*SECTIONS, "method", "asset", "subject", "perspective", "step"}


def allowed(area, source):
    if area == "sources":
        return source == "B3"
    if area == "subject":
        return source == "B1"
    if source in ("B1", "METRIC"):
        return True
    if area == "scenarios":
        return False
    if source == "RULE":
        return True
    return source == "B3" and area in ("step", "asset", "inputs", "outputs")


class Signature(Input):
    # An optional business role constrains suggestions. Numeric equivalence alone is insufficient.
    role: Token | None = None
    datatype: Token | None = None
    unit: Name | None = None
    grain: Name | None = None


class Result(Signature):
    id: Token
    name: Name
    ref_id: Token | None = None


class Declare(Input):
    result: Result


class Pick(Signature):
    purpose: Name
    row_bindings: dict[Token, Token] | None = Field(default=None, min_length=1, max_length=16,
                                                   exclude_if=lambda v: v is None)
    expected_outcome: Literal["SATISFIED", "UNSATISFIED"] | None = Field(default=None, exclude_if=lambda v: v is None)
    step_id: Token | None = None
    result_id: Token | None = None
    signature: Digest | None = None

    @model_validator(mode="after")
    def pair(self):
        if bool(self.step_id) != bool(self.result_id) or self.signature and not self.step_id:
            raise ValueError("Select a result within one step")
        return self


class Previous(Input):
    prior: Pick


class Before(Input):
    before: Token
    necessity: Literal["REQUIRED", "OPTIONAL"] = "OPTIONAL"
    signature: Digest | None = None


class Runtime(Input):
    # A selected business input. The runtime value never belongs in the method definition.
    runtime: Name


class Step(Input):
    id: Token
    name: str = Field(default="", max_length=160)
    perspective: Token
    description: str = Field(default="", max_length=2000)
    necessity: model.Necessity = "REQUIRED"
    condition: list[Words | Link | Runtime | Previous | Before] = Field(default_factory=list, max_length=96)
    method: list[Words | Link | Runtime | Previous | Before | Declare] = Field(default_factory=list, max_length=192)


class View(Input):
    id: Token
    name: str = Field(default="", max_length=160)
    description: Paragraphs = Field(default_factory=list)
    focus: list[Name] = Field(default_factory=list, max_length=12)
    condition: str = Field(default="", max_length=2000)


def render(parts):
    words = []
    for part in parts:
        if isinstance(part, Words):
            words.append(part.text)
        elif isinstance(part, Link):
            words.append("⟦" + part.ref_id + "⟧")
        elif isinstance(part, Declare):
            words.append("⟦产出 " + part.result.name + "⟧")
        elif isinstance(part, Runtime):
            words.append("⟦本次输入 " + part.runtime + "⟧")
        elif isinstance(part, Before):
            words.append("⟦" + ("参考 " if part.necessity == "OPTIONAL" else "前提 ") + part.before + "⟧")
        else:
            pick = part.prior
            binding = ""
            if pick.row_bindings:
                binding = " 取行 " + ", ".join(f"{k}={v}" for k, v in sorted(pick.row_bindings.items()))
            if pick.expected_outcome:
                binding = " 预期 " + pick.expected_outcome
            words.append(f"⟦{pick.purpose} {pick.step_id or '?'}/{pick.result_id or '?'}{binding}⟧")
    return "".join(words).strip()


def notes(paragraphs):
    return tuple(render(p.segments) for p in paragraphs)


class Content(kd.Content):
    perspectives: list[View] = Field(default_factory=list, max_length=12)
    steps: list[Step] = Field(default_factory=list, max_length=24)

    def anchors(self):
        result = super().anchors()
        for view in self.perspectives:
            result.extend((s.ref_id, view.id, i, j) for i, p in enumerate(view.description)
                          for j, s in enumerate(p.segments) if isinstance(s, Link))
        for step in self.steps:
            for field in ("method", "condition"):
                result.extend((s.ref_id, step.id, field, j) for j, s in enumerate(getattr(step, field))
                              if isinstance(s, Link))
        return result

    def missing(self, kind):
        paths = []
        if not self.definition.strip():
            paths.append("content.definition")
        for key in ("objectives", *self.sections.keys() - {"objectives"}):
            values = notes(self.sections.get(key, []))
            if key == "objectives" and not values or not all(values):
                paths.append("content.sections." + key)
        if not self.perspectives:
            paths.append("content.perspectives")
        for view in self.perspectives:
            if not view.description or not all(notes(view.description)):
                paths.append("content.perspectives." + view.id)
        if not self.steps:
            paths.append("content.steps")
        for step in self.steps:
            path = "content.steps." + step.id
            if not step.name.strip():
                paths.append(path + ".name")
            if not render(step.method):
                paths.append(path + ".method")
            if step.necessity == "CONDITIONAL" and not render(step.condition):
                paths.append(path + ".condition")
        return tuple(paths)


class Form(kd.Form):
    kind: Literal["B32_METHOD"]
    content: Content = Field(default_factory=Content)

    def validate_positions(self):
        body = self.content
        views = {v.id for v in body.perspectives}
        steps = {s.id for s in body.steps}
        if (len(views) != len(body.perspectives) or len(steps) != len(body.steps)
                or steps & views or (steps | views) & RESERVED or body.sections.keys() - set(SECTIONS)):
            raise DraftError("INVALID_REQUEST")
        anchors = [(i, k) for i, k, *_ in body.anchors()]
        refs = [(r.ref_id, r.position) for r in self.references]
        if (len({i for i, _ in refs}) != len(refs) or sum(p == "subject" for _, p in refs) > 1
                or sorted(anchors) != sorted(pair for pair in refs if pair[1] not in ("asset", "subject"))):
            raise DraftError("UNRESOLVED_REFERENCE")
        for use in self.references:
            if isinstance(use, kd.Hidden):
                continue
            area = "step" if use.position in steps else "perspective" if use.position in views else use.position
            target = use.target
            if (not allowed(area, target.kind if target.source == "B2" else target.source)
                    or target.source == "B1" and not target.iri
                    or area == "subject" and target.kind != "CLASS"
                    or use.usage == "DETERMINISTIC" and target.source != "B2"
                    or (use.necessity == "CONDITIONAL") != bool(use.condition)):
                raise DraftError("UNRESOLVED_REFERENCE")

    def compile(self):
        self.validate_positions()
        body = self.content
        analysis = inspect(self)
        if (body.missing(KIND) or analysis["issues"]
                or any(isinstance(r, kd.Hidden) for r in self.references)):
            raise DraftError("INCOMPLETE_DEFINITION")
        try:
            views = tuple(model.Perspective(id=v.id, name=v.name.strip() or notes(v.description)[0][:160],
                                            description="\n".join(notes(v.description)),
                                            focus=tuple(v.focus), condition=v.condition.strip() or None)
                          for v in body.perspectives)
            steps = tuple(model.Step(id=s.id, order=i, perspective=s.perspective, objective=s.name,
                                     description=s.description.strip() or s.name, necessity=s.necessity,
                                     condition=render(s.condition) or None, method=render(s.method),
                                     prerequisites=tuple(info["prerequisites"]),
                                     inputs=tuple(info["inputs"]), outputs=tuple(r["name"] for r in info["results"]))
                          for i, (s, info) in enumerate(zip(body.steps, analysis["steps"], strict=True), 1))
            references = []
            for ref in self.references:
                use = ref.formal()
                if use.position in {"asset", "subject", *SECTIONS} - {"inputs", "outputs"}:
                    use = use.model_copy(update={"position": "method"})
                references.append(use)
            definition = model.Definition(name=self.name, domain=self.domain, definition=body.definition,
                                          summary=body.summary.strip() or body.definition, aliases=tuple(body.aliases),
                                          perspectives=views, steps=steps, references=tuple(dict.fromkeys(references)),
                                          **{k: notes(body.sections.get(k, [])) for k in SECTIONS})
            model.fingerprint(definition)
            return definition
        except (ValueError, model.B32Error):
            raise DraftError("INCOMPLETE_DEFINITION") from None


class Save(Form, kd.Save):
    pass


class Query(kd.Query):
    kind: Literal["B32_METHOD"]


class Dependencies(kd.Dependencies):
    kind: Literal["B32_METHOD"]


class Semantic(kd.Semantic):
    kind: Literal["B32_METHOD"]


class Release(kd.Release):
    kind: Literal["B32_METHOD"]


def content(doc):
    return Content.model_validate_json(doc.content)


def form_of(doc):
    return Form(name=doc.name, domain=doc.domain, kind=doc.kind, content=content(doc),
                references=[kd.unpack(r) for r in doc.references])


def step_contract(form, step_id, result_id, resolve):
    """Project only reviewed result edges. Text and optional mentions cannot supply a value."""
    steps = {s["id"]: s for s in inspect(form)["steps"]}
    refs = {r.ref_id: r for r in form.references}

    def output(uid, key):
        step = steps.get(uid)
        if not step or step["blocked"]:
            raise DraftError("BINDING_REQUIRED")
        result = next((r for r in step["results"] if r["result_id"] == key), None)
        use = refs.get(result.get("ref_id")) if result else None
        if not isinstance(use, kd.Use) or use.usage != "DETERMINISTIC" or use.position != uid:
            raise DraftError("BINDING_REQUIRED")
        actual = resolve(use.formal())
        if actual.target != use.target:
            raise DraftError("REVISION_CONFLICT")
        return dict(step_id=uid, result_id=key, signature=step["signature"],
                    target=use.target.model_dump(mode="json"), asset_id=actual.asset_id,
                    activation_revision=actual.activation_revision,
                    shape={k: result[k] for k in Signature.model_fields if k in result})

    selected = output(step_id, result_id)
    step = next(s for s in form.content.steps if s.id == step_id)
    if step.necessity == "CONDITIONAL" and not (
            len(step.condition) == 1 and isinstance(step.condition[0], Previous)
            and step.condition[0].prior.expected_outcome):
        raise DraftError("BINDING_REQUIRED")
    sources = []
    for link in steps[step_id]["bindings"]:
        if link["source"] == "RESULT":
            edge = output(link["step_id"], link["result_id"])
            sources.append(dict(edge, purpose=link["purpose"], **{
                k: link[k] for k in ("row_bindings", "expected_outcome") if k in link}))
        elif link["source"] == "STEP" and link["necessity"] == "REQUIRED":
            # A bare prerequisite cannot stand in for a named, verified result.
            raise DraftError("BINDING_REQUIRED")
    return dict(output=selected, sources=sources, necessity=steps[step_id]["necessity"])


class MethodDrafts(kd.KnowledgeDrafts):
    previous_content = staticmethod(content)

    def accepts(self, doc):
        return doc.kind == KIND


class MethodReviews(Reviews):
    kinds = {KIND: "B3.2"}
    form_type = Form
    action, resource, domain_prefix = "b32.review", "b32.method", "b32"

    def matches(self, row, form):
        # BE-13 notes alone do not carry a result's role or datatype.
        with self.repository.for_kind("B3.2").transaction(readonly=True) as store:
            event = store.review(row.object_id, row.revision)
            return event is not None and self.verified(row, event) == form

    def read(self, evidence, object_id, revision, digest):
        with self.repository.for_kind("B3.2").transaction(readonly=True) as store:
            record = store.review(object_id, revision)
            if record:
                row = store.get(object_id, revision)
                if not row or row.digest != digest:
                    raise AuthorizationDenied()
                self.verified(row, record)
                return self.approval(object_id, revision, digest, 1, record[-1])
        return self.previous.read(evidence, object_id, revision, digest)


def _writing(parts):
    value = re.sub(r'"[^"]*"|⟦[^⟧]+⟧', "X", render(parts))
    depth = 0
    for char in value:
        depth += (char == "(") - (char == ")")
        if depth < 0:
            return False
    return not depth and not re.search(r"(?:[=<>!]|\b(?:AND|OR|NOT))\s*$", value, re.I)


def inspect(form, unavailable=()):
    """One ordered pass. A valid predecessor must already be complete and to the left."""
    body = form.content
    views = {v.id: v for v in body.perspectives}
    refs = {r.ref_id: r for r in form.references}
    issues, rows, pool, prior = [], [], [], {}
    missing = set(body.missing(KIND))
    invalid = {form.references[i].position for i in unavailable}
    invalid.update(r.position for r in form.references if isinstance(r, kd.Hidden))
    shared_invalid = bool(invalid & RESERVED)
    # Display metadata does not change the source. Keep the original empty-field representation.
    shared = body.model_dump(exclude={"steps", "perspectives"})
    shared.update(summary="", aliases=[])
    context = digest([form.domain, body.definition, shared,
                      [r.model_dump() for r in form.references if r.position in RESERVED]])
    for order, step in enumerate(body.steps, 1):
        root = "content.steps." + step.id
        start = len(issues)
        required, soft, inputs, bindings, results = [], [], [], [], []
        signatures = {}

        def fault(path, code):
            issues.append(dict(path=path, code=code))

        if step.perspective not in views:
            fault(root + ".perspective", "UNKNOWN_PERSPECTIVE")
        if step.necessity != "CONDITIONAL" and step.condition:
            fault(root + ".condition", "UNEXPECTED_CONDITION")
        for field in ("condition", "method"):
            parts = getattr(step, field)
            if not _writing(parts):
                fault(root + "." + field, "INCOMPLETE_EXPRESSION")
            for i, part in enumerate(parts):
                path = f"{root}.{field}.{i}"
                if isinstance(part, Words):
                    if "⟦" in part.text or "⟧" in part.text:
                        fault(path, "INVALID_MARKER")
                elif isinstance(part, Runtime):
                    inputs.append(part.runtime)
                    bindings.append(dict(path=path, source="RUNTIME", purpose=part.runtime))
                elif isinstance(part, Declare):
                    value = part.result
                    if any(r["result_id"] == value.id for r in results):
                        fault(path, "DUPLICATE_RESULT")
                    if value.ref_id:
                        ref = refs.get(value.ref_id)
                        if (not isinstance(ref, kd.Use) or ref.position != step.id
                                or ref.usage != "DETERMINISTIC" or
                                not any(isinstance(s, Link) and s.ref_id == value.ref_id for s in step.method)):
                            fault(path, "RESULT_BINDING_REQUIRED")
                    results.append(dict(step_id=step.id, result_id=value.id,
                                        **value.model_dump(exclude={"id"}, exclude_none=True)))
                elif isinstance(part, (Previous, Before)):
                    pick = part.prior if isinstance(part, Previous) else None
                    uid = pick.step_id if pick else part.before
                    sig = pick.signature if pick else part.signature
                    optional = not pick and part.necessity == "OPTIONAL"
                    source = prior.get(uid)
                    binding = dict(path=path, source="RESULT" if pick else "STEP", step_id=uid,
                                   necessity="OPTIONAL" if optional else "REQUIRED")
                    bindings.append(binding)
                    if pick:
                        inputs.append(pick.purpose)
                        if pick.row_bindings or pick.expected_outcome:
                            result = next((r for r in pool if r["step_id"] == uid
                                           and r["result_id"] == pick.result_id), {})
                            use = refs.get(result.get("ref_id"))
                            target = getattr(use, "target", None)
                            if pick.expected_outcome:
                                if (field != "condition" or len(parts) != 1 or pick.row_bindings
                                        or getattr(target, "kind", None) != "RULE"):
                                    fault(path, "INVALID_TRIGGER")
                                binding["expected_outcome"] = pick.expected_outcome
                            elif field != "method" or getattr(target, "kind", None) != "METRIC":
                                fault(path, "INVALID_ROW_BINDING")
                            else:
                                binding["row_bindings"] = pick.row_bindings
                        shape = pick.model_dump(include=set(Signature.model_fields), exclude_none=True)
                        matches = [r for r in pool if all(r.get(k) == v for k, v in shape.items())]
                        binding.update(purpose=pick.purpose, result_id=pick.result_id)
                        if not uid:
                            matches = [r for r in matches if not r["blocked"] and (
                                step.necessity != "REQUIRED" or prior[r["step_id"]]["necessity"] == "REQUIRED")]
                            binding["candidates"] = matches
                            if len(matches) == 1 and pick.role:
                                binding["suggestion"] = matches[0]
                            fault(path, "AMBIGUOUS_SOURCE" if len(matches) > 1 else
                                  "CONFIRM_SOURCE" if matches else "MISSING_SOURCE")
                            continue
                    if not source:
                        fault(path, "NOT_PREVIOUS")
                        continue
                    signatures[uid] = source["signature"]
                    if pick and not any(r["step_id"] == uid and r["result_id"] == pick.result_id for r in matches):
                        fault(path, "RESULT_MISMATCH")
                    elif source["blocked"]:
                        fault(path, "UPSTREAM_INVALID")
                    elif sig != source["signature"]:
                        fault(path, "REVIEW_SOURCE")
                    elif not optional and step.necessity == "REQUIRED" and source["necessity"] != "REQUIRED":
                        fault(path, "CONDITIONAL_SOURCE")
                    else:
                        binding["selection"] = "EXPLICIT"
                    (soft if optional else required).append(uid)
        hard = list(dict.fromkeys(required))
        if set(hard) & set(soft):
            fault(root, "CONFLICTING_DEPENDENCY")
        if max(len(hard), len(results), len(set(inputs))) > 12:
            fault(root, "STEP_LIMIT")
        view = views.get(step.perspective)
        stamp = digest([context, view.model_dump() if view else None, order, step.model_dump(), signatures,
                        [r.model_dump() for r in form.references if r.position in (step.id, step.perspective)]])
        blocked = (shared_invalid or step.id in invalid or step.perspective in invalid or len(issues) > start
                   or "content.perspectives." + step.perspective in missing
                   or any(p.startswith(root + ".") for p in missing))
        for result in results:
            result.update(signature=stamp, blocked=blocked)
        row = dict(id=step.id, order=order, necessity=step.necessity, signature=stamp, blocked=blocked,
                   inputs=list(dict.fromkeys(inputs)), prerequisites=hard, optional=list(dict.fromkeys(soft)),
                   results=results, bindings=bindings)
        rows.append(row)
        prior[step.id] = row
        pool.extend(results[:12])
    return dict(steps=rows, issues=issues)
