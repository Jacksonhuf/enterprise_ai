"""Authorized name choices and exact, current B1/B2 bindings for B2.1."""

from pydantic import TypeAdapter

from .domains.a_assets.a123_model import AssetKind, ProfessionalRef
from .domains.b_cognition.b1_model import B1Error
from .domains.b_cognition.b2_model import B2Reference, Reference as Target
from .domains.b_cognition.drafts import Reference
from .domains.b_cognition.term_drafts import TermIssue, validate_words
from .shared.errors import AuthorizationDenied


_TARGET = TypeAdapter(Target)


def target(ref):
    return _TARGET.validate_json(ref.target)


def page(items, query):
    return dict(total=len(items), offset=query.offset, limit=query.limit,
                items=items[query.offset:query.offset + query.limit])


class TermSources:
    def __init__(self, effective, semantic, b2):
        self.effective, self.semantic, self.b2 = effective, semantic, b2

    def current(self, evidence, kind, domain):
        """Enumerate identities first. Never filter by text from an unactivated head."""
        after = None
        while True:
            heads, after = self.b2.list(evidence, kind, (domain,), after=after)
            for head in heads:
                ref = ProfessionalRef(AssetKind["B2_" + kind], head.key.object_id)
                try:
                    version = self.effective.resolve(evidence, ref)
                    row = self.b2.get(evidence, head.key, revision=int(version.key.version))
                except AuthorizationDenied:
                    continue
                if row.digest == version.digest and row.definition.domain == domain:
                    yield version, row
            if not after:
                break

    def check(self, evidence, domain, ref):
        item = target(ref)
        if isinstance(item, B2Reference):
            if ref.position == "related":
                if self.b2.get(evidence, item.key(), revision=item.revision).digest != item.digest:
                    raise AuthorizationDenied()
                return
            if item.kind != "METRIC" or ref.position != "name_source":
                raise AuthorizationDenied()
            version = self.effective.resolve(evidence, ProfessionalRef(AssetKind.B2_METRIC, item.object_id))
            if version.key.version != str(item.revision) or version.digest != item.digest:
                raise AuthorizationDenied()
            return
        if ref.position == "subject" and item.kind != "CLASS":
            raise AuthorizationDenied()
        try:
            self.semantic.unit(evidence, item)
            if ref.position == "related":
                return
            version = self.effective.resolve(evidence, ProfessionalRef(AssetKind.B1_MODEL, item.model, item.domain))
        except B1Error:
            raise AuthorizationDenied() from None
        if version.key.version != item.version or version.digest != item.digest:
            raise AuthorizationDenied()

    def choices(self, evidence, drafts, domain, subject, selected=None):
        def visible(position, item):
            ref = Reference(position, position, item.model_dump_json())
            return drafts.reference_visible(evidence, domain, ref)

        if subject.kind != "CLASS" or not visible("subject", subject):
            raise TermIssue("subject", "UNRESOLVED_REFERENCE")
        if not selected or selected["kind"] != "METRIC":
            for item, name, description in self.semantic.term_labels(evidence, subject):
                source = (dict(kind="OBJECT") if item == subject
                          else dict(kind="PROPERTY", target=item.model_dump()))
                if selected and source != selected:
                    continue
                if item != subject and not visible("name_source", item):
                    continue
                try:
                    validate_words(name, (), description)
                except TermIssue:
                    continue
                yield dict(display_name=name, name_source=source, domain=item.domain, version=item.version,
                           source_description=description)
        if not selected or selected["kind"] == "METRIC":
            for version, row in self.current(evidence, "METRIC", domain):
                metric = row.definition
                if subject not in metric.references and getattr(metric.expression, "grain", None) != subject:
                    continue
                item = B2Reference(kind="METRIC", object_id=row.key.object_id,
                                   revision=row.revision, digest=row.digest)
                source = dict(kind="METRIC", asset_id=version.asset_id, target=item.model_dump())
                if (not selected or source == selected) and visible("name_source", item):
                    yield dict(display_name=metric.name, name_source=source, domain=metric.domain,
                               version=row.revision, source_description=metric.definition)

    def resolve(self, evidence, drafts, domain, subject, source):
        choice = next(self.choices(evidence, drafts, domain, subject, source), None)
        if choice is None:
            raise TermIssue("name_source", "UNRESOLVED_REFERENCE")
        return choice

    def stored(self, evidence, drafts, doc, content):
        refs = {r.position: r for r in doc.references if r.position != "related"}
        if not content.source_kind or "subject" not in refs or any(r.redacted for r in refs.values()):
            raise TermIssue("name_source", "UNRESOLVED_REFERENCE")
        subject = target(refs["subject"])
        source = dict(kind=content.source_kind)
        if content.source_kind != "OBJECT":
            if "name_source" not in refs:
                raise TermIssue("name_source", "UNRESOLVED_REFERENCE")
            source["target"] = target(refs["name_source"]).model_dump()
        if content.metric_asset_id:
            source["asset_id"] = content.metric_asset_id
        choice = self.resolve(evidence, drafts, doc.domain, subject, source)
        if choice["display_name"] != doc.name:
            raise TermIssue("name_source", "UNRESOLVED_REFERENCE")
        return choice
