"""Read exact B1 index entries and independently verified display annotations."""

from cognitive_platform.shared.errors import AuthorizationDenied

from .b1_browser import _name, _text
from .b1_model import B1Error
from .search_content import ContentSection, ProfessionalContent, SemanticUnit


class B1Search:
    def __init__(self, b1, *, annotation_verifier=None):
        self._b1 = b1
        self._annotation_verifier = annotation_verifier

    def unit(self, evidence, ref):
        return self._structure(self._entity(evidence, ref))

    def unit_name(self, evidence, ref):
        return _name(self._entity(evidence, ref))

    def _entity(self, evidence, ref):
        for entity in self._b1.read_search_index(evidence, ref.key(), ref.digest, iri=ref.iri):
            if (entity["iri"] == ref.iri and not entity["external_placeholder"]
                    and ref.kind in entity["kinds"]):
                return entity
        raise AuthorizationDenied()

    def term_labels(self, evidence, subject):
        """Only named classes and their own/directly inherited data properties."""
        root = self._entity(evidence, subject)
        entities = self._b1.read_search_index(evidence, subject.key(), subject.digest)
        scope = {row["iri"] for row in entities if row["iri"] in root["superclasses"]
                 and "CLASS" in row["kinds"] and not row["external_placeholder"]}
        scope.add(subject.iri)
        for row in entities:
            if row["external_placeholder"]:
                continue
            if row["iri"] == subject.iri:
                target = subject
            elif ("DATATYPE_PROPERTY" in row["kinds"] and row["domains"]
                  and set(row["domains"]) <= scope):
                target = subject.model_copy(update={"kind": "DATATYPE_PROPERTY", "iri": row["iri"]})
            else:
                continue
            label = _text(row["labels"]).strip()
            if label and len(label) <= 160:
                yield target, label, _text(row["comments"])[:2000]

    def exact_annotation(self, evidence, ref):
        self.unit(evidence, ref)
        overlay = self._overlay(evidence, ref.key(), ref.digest, ref.iri)
        return overlay["revision"] if overlay else None

    def context(self, evidence, key, digest, entities, *, label, iri=None, kind=None, annotation_revision=None):
        """Describe an authorized package or one exact local semantic unit."""
        local = {row["iri"]: row for row in entities if not row["external_placeholder"]}
        if iri is None:
            entries = tuple(("PACKAGE_MEMBER", "OUTGOING", self._structure(row))
                            for row in tuple(local.values())[:8])
            return self._contents(evidence, key, digest, label, ())[0], entries, len(local) > len(entries)
        row = local.get(iri)
        if row is None or kind not in row["kinds"]:
            raise AuthorizationDenied()
        entry = self._contents(evidence, key, digest, None, (row,), annotations=annotation_revision is not None)[0]
        if entry.annotation_revision != annotation_revision:
            raise AuthorizationDenied()
        neighbors = {(field, "OUTGOING", target) for field in ("domains", "ranges", "superclasses") for target in row[field]
                     if target in local and target != iri}
        neighbors.update((field, "INCOMING", candidate) for candidate, item in local.items() if candidate != iri
                         for field in ("domains", "ranges", "superclasses") if iri in item[field])
        ordered = sorted(neighbors)
        details = tuple((field, direction, self._structure(local[target])) for field, direction, target in ordered[:8])
        return entry, details, len(ordered) > len(details)

    @staticmethod
    def _structure(entity):
        return SemanticUnit(entity["iri"], tuple(entity["kinds"]), tuple(entity["domains"]),
                            tuple(entity["ranges"]), tuple(entity["superclasses"]))

    def _overlay(self, evidence, key, digest, iri):
        if self._annotation_verifier is None:
            return None
        try:
            revision = self._annotation_verifier.effective_revision(evidence, key, digest, iri)
            if type(revision) is not int or revision < 1:
                return None
            history = self._b1.annotation_history(evidence, key, iri)
            overlay = next((item for item in history if item["revision"] == revision), None)
            if self._annotation_verifier.effective_revision(evidence, key, digest, iri) == revision:
                return overlay
        except Exception:
            return None
        return None

    def page(self, evidence, key, digest, *, label, after=None, limit=12):
        if (type(limit) is not int or not 1 <= limit <= 32
                or after is not None and (type(after) is not str or len(after) > 1024)):
            raise B1Error("INVALID_SEARCH")
        entities = self._b1.read_search_index(evidence, key, digest)
        visible = [entity for entity in entities
                   if not entity["external_placeholder"] and (after is None or entity["iri"] > after)]
        remaining = limit - int(after is None)
        # The empty string is the cursor immediately after the package-level item.
        next_after = (visible[remaining - 1]["iri"] if remaining else "") if len(visible) > remaining else None
        return self._contents(evidence, key, digest, label if after is None else None, visible[:remaining]), next_after

    def contents(self, evidence, key, digest, *, label, limit):
        entities = [entity for entity in self._b1.read_search_index(evidence, key, digest)
                    if not entity["external_placeholder"]]
        if len(entities) + 1 > limit:
            raise B1Error("SEARCH_LIMIT")
        return self._contents(evidence, key, digest, label, entities)

    def _contents(self, evidence, key, digest, label, entities, *, annotations=True):
        contents = []
        if label is not None:
            contents.append(ProfessionalContent(
                "B1", key.model.model, key.version, digest, key.model.domain,
                (ContentSection("NAME", label, "B1/model.label"),),
            ))
        for entity in entities:
            sections = [ContentSection(kind, value, f"B1/TTL.{field}", language or None)
                        for field, kind in (("labels", "NAME"), ("comments", "DESCRIPTION"))
                        for value, language, _ in entity[field]]
            overlay = self._overlay(evidence, key, digest, entity["iri"]) if annotations else None
            if overlay is not None:
                sections.extend(ContentSection(kind, value, f"B1/annotation.{field}")
                                for field, kind, values in (("name", "NAME", (overlay["name"],)),
                                                            ("aliases", "ALIAS", overlay["aliases"]),
                                                            ("description", "DESCRIPTION", (overlay["description"],)))
                                for value in values if value)
            contents.append(ProfessionalContent(
                "B1", key.model.model, key.version, digest, key.model.domain, tuple(sections),
                self._structure(entity), overlay["revision"] if overlay else None,
            ))
        return tuple(contents)
