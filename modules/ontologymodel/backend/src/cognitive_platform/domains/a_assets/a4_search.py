"""Assemble versioned search content and typed, independently authorized relationships."""

from dataclasses import asdict

from cognitive_platform.domains.b_cognition.b1_model import Model, Version
from cognitive_platform.domains.b_cognition.b2_model import B1Reference, B2Error
from cognitive_platform.domains.b_cognition.b32_model import ResourceReference
from cognitive_platform.domains.b_cognition.search_content import ContentSection, ProfessionalContent
from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from .a123_model import AssetError, AssetKind, B2_TYPES, B3_TYPES, ProfessionalRef, text
from .a4_model import A4Error, AssociationKind, DirectAssociation, MAX_LINKS
from .a4_rank import validated_endpoint
from .a5_model import A5Error
from .be11_professional import b2_version
from .be13_professional import b3_version, binding, category_service


def serialize_content(content):
    try:
        row = asdict(content)
        row["sections"] = [
            {"kind": text(section.kind, 40), "text": text(section.text, 2000),
             "source": text(section.source, 160),
             "language": text(section.language, 64) if section.language else None}
            for section in content.sections if section.text.strip()
        ]
    except AssetError:
        raise A4Error("UNAVAILABLE") from None
    if content.unit is not None:
        row["unit"]["source"] = "B1/TTL"
    return row


class SearchSources:
    def __init__(self, *, b1, b2, effective_versions, access, ordinary=None, b32=None, formal=None, b3=None):
        self._b1, self._b2, self._effective, self._access = b1, b2, effective_versions, access
        self._ordinary = ordinary
        self._b32, self._formal = b32, formal
        self._b3 = b3

    def page(self, evidence, version, professional, *, after, limit):
        ref = version.key.ref
        if ref.kind is AssetKind.B1_MODEL:
            key = Version(Model(ref.domain, ref.object_id), version.key.version)
            contents, cursor = self._b1.page(evidence, key, version.digest, label=professional["model_label"],
                                             after=after, limit=limit)
            expected_type, domain = "B1", ref.domain
        elif ref.kind in B3_TYPES:
            if after is not None:
                raise A4Error("INVALID_REQUEST")
            expected_type, object_id, revision = b3_version(version.key)
            service = category_service(self._b3, self._b32, expected_type)
            row = service.exact(evidence, object_id, revision, version.digest)
            definition = row.definition
            protected = {use.position for use in definition.references}
            fields = [("NAME", definition.name, "name"), ("DESCRIPTION", definition.summary, "summary")]
            fields.extend(("ALIAS", value, "aliases") for value in definition.aliases)
            if expected_type == "B3.2":
                if "method" not in protected:
                    fields.append(("DEFINITION", definition.definition, "definition"))
                    for name in ("objectives", "scenarios", "questions"):
                        fields.extend((name.upper(), value, name) for value in getattr(definition, name))
                fields.extend(("PERSPECTIVE", item.name, "perspectives") for item in definition.perspectives
                              if item.id not in protected)
                fields.extend(("METHOD", item.method, "steps") for item in definition.steps
                              if item.id not in protected and item.perspective not in protected)
            elif "asset" not in protected:
                for name in sorted(definition.content_fields() - protected):
                    value = getattr(definition, name)
                    fields.extend((name.upper(), part, name) for part in (value if isinstance(value, tuple) else (value,)))
            domain = definition.domain
            contents, cursor = (ProfessionalContent(expected_type, object_id, str(revision), row.digest, domain,
                                                     tuple(ContentSection(kind, value, f"{expected_type}/{field}")
                                                           for kind, value, field in fields)),), None
        else:
            key, revision = b2_version(version.key)
            contents, cursor = (self._b2.content(evidence, key, revision),), None
            expected_type, domain = f"B2.{key.kind}", professional["professional_domain"]
        return self._serialize(version, contents, domain, expected_type), cursor

    @staticmethod
    def _serialize(version, contents, domain, expected_type):
        ref = version.key.ref
        for content in contents:
            if (content.object_id, content.version, content.digest, content.domain, content.professional_type) != (
                ref.object_id, version.key.version, version.digest, domain, expected_type
            ):
                raise A4Error("UNAVAILABLE")
        return [serialize_content(content) for content in contents]

    def contents(self, evidence, version, professional, *, limit):
        ref = version.key.ref
        if ref.kind is not AssetKind.B1_MODEL:
            return self.page(evidence, version, professional, after=None, limit=1)[0]
        key = Version(Model(ref.domain, ref.object_id), version.key.version)
        contents = self._b1.contents(evidence, key, version.digest, label=professional["model_label"], limit=limit)
        return self._serialize(version, contents, ref.domain, "B1")

    def exact_unit(self, evidence, version, iri, kind):
        ref = version.key.ref
        return self._b1.exact_annotation(evidence, B1Reference(
            domain=ref.domain, model=ref.object_id, version=version.key.version, digest=version.digest,
            iri=iri, kind=kind,
        ))

    def semantic_context(self, evidence, version, entities, label, exact, *, paths=False):
        ref = version.key.ref
        key = Version(Model(ref.domain, ref.object_id), version.key.version)
        content, neighbors, limited = self._b1.context(
            evidence, key, version.digest, entities, label=label, iri=exact.iri, kind=exact.semantic_kind,
            annotation_revision=exact.annotation_revision,
        )
        result = {"definition": serialize_content(content),
                "local_structure": [{"source": "B1/TTL", "kind": field, "direction": direction, "unit": asdict(unit)}
                                    for field, direction, unit in neighbors], "local_structure_limited": limited}
        if paths:
            from cognitive_platform.domains.b_cognition.b1_references import property_bounds
            local = {row["iri"]: row for row in entities if not row["external_placeholder"]}
            result["paths"] = []
            if exact.semantic_kind == "CLASS":
                owner = local[exact.iri]
                owners = [owner, *(local[p] for p in owner["superclasses"] if p in local)]
                for field, _, unit in neighbors:
                    prop = local[unit.iri]
                    if field == "domains" and set(unit.kinds) & {"DATATYPE_PROPERTY", "OBJECT_PROPERTY"}:
                        result["paths"].append(dict(iri=unit.iri, direction="OUTGOING",
                                                    cardinality=property_bounds(prop, owners)))
                    elif field == "ranges" and "OBJECT_PROPERTY" in unit.kinds:
                        result["paths"].append(dict(iri=unit.iri, direction="INCOMING",
                                                    cardinality="SINGLE" if prop.get("inverse_functional") else "UNKNOWN"))
        return result

    def _relation_access(self, evidence, source, target=None):
        scopes = [f"a1/asset/{source}"]
        if target is not None:
            scopes.append(f"a1/asset/{target}")
            self._access.authorize(evidence, AccessRequest("a4.discover", "a4.catalog", frozenset((scopes[-1],))))
        self._access.authorize(evidence, AccessRequest("a4.associations.read", "a4.asset", frozenset(scopes)))

    def _ordinary_edges(self, evidence, asset_id, limit, *, target_ids=None, check_target=None, strict=False):
        if self._ordinary is None:
            return ()
        try:
            def target_access(edge):
                target = edge.target.asset_id
                if target_ids is not None and target not in target_ids:
                    raise AuthorizationDenied()
                self._relation_access(evidence, asset_id, target)
                scope = f"a4/link/{asset_id}/{edge.kind}/{target}"
                self._access.authorize(evidence, AccessRequest("a4.associations.read", "a4.asset", frozenset((scope,))))
                if check_target is not None:
                    check_target(edge)

            return self._ordinary.outgoing(evidence, asset_id, limit=limit, target_access=target_access)
        except AuthorizationDenied:
            return ()
        except (A5Error, AssetError):
            if target_ids is not None or strict:
                raise
            return ()

    def discovery_edges(self, evidence, versions, documents):
        def check(edge):
            source, target = edge.source.asset_id, edge.target.asset_id
            self._relation_access(evidence, source, target)
            scope = f"a4/link/{source}/{edge.kind}/{target}"
            self._access.authorize(evidence, AccessRequest("a4.associations.read", "a4.asset", frozenset((scope,))))
            if not all(validated_endpoint(documents, endpoint.model_dump(mode="json"))
                       for endpoint in (edge.source, edge.target)):
                raise AuthorizationDenied()

        ordinary = self._ordinary.active_for_discovery(evidence, tuple(sorted(documents)), check_access=check) \
            if self._ordinary is not None else ()
        edges = [{"authority": "A5/ordinary", "association_id": edge.association_id,
                  **edge.model_dump(mode="json")} for edge in ordinary]
        by_binding = {(item["asset"]["professional_ref"]["domain"], item["asset"]["professional_ref"]["object_id"],
                       item["asset"]["kind"]): asset_id for asset_id, item in documents.items()}
        current = {versions[asset_id].key.ref: versions[asset_id] for asset_id in documents}
        for source, version in sorted(versions.items()):
            if version.key.ref.kind in B3_TYPES:
                for edge in self._knowledge_edges(evidence, version, current):
                    target = edge["target"]
                    if validated_endpoint(documents, target) and (target["annotation_revision"] is None or any(
                        row["unit"] and row["unit"]["iri"] == target["iri"]
                        and row["annotation_revision"] == target["annotation_revision"]
                        for row in documents[target["asset_id"]]["units"]
                    )):
                        edges.append(edge)
                continue
            if version.key.ref.kind not in B2_TYPES:
                continue
            key, revision = b2_version(version.key)
            try:
                self._relation_access(evidence, source)
                refs = self._b2.dependencies(evidence, key, revision, include_program=True)
            except AuthorizationDenied:
                continue
            for ref in refs:
                semantic = type(ref) is B1Reference
                binding = ((ref.domain, ref.model, "B1_MODEL") if semantic
                           else ("", ref.object_id, f"B2_{ref.kind}"))
                target = by_binding.get(binding)
                if target is None:
                    continue
                endpoint = {"asset_id": target, "version": ref.version if semantic else str(ref.revision),
                            "digest": ref.digest, "iri": ref.iri if semantic else None,
                            "semantic_kind": ref.kind if semantic else None}
                if not validated_endpoint(documents, endpoint):
                    continue
                try:
                    self._relation_access(evidence, source, target)
                except AuthorizationDenied:
                    continue
                edges.append({
                    "authority": "B2/definition", "kind": "PROFESSIONAL_REFERENCE",
                    "source": {"asset_id": source, "version": version.key.version, "digest": version.digest},
                    "target": endpoint,
                })
        return edges

    def _knowledge_edges(self, evidence, version, current=None):
        if self._formal is None:
            return
        source = version.asset_id
        try:
            self._relation_access(evidence, source)
            category, object_id, revision = b3_version(version.key)
            service = category_service(self._b3, self._b32, category)
            uses = service.dependencies(evidence, object_id, revision, version.digest)
        except AuthorizationDenied:
            return
        resolved, versions = {}, {}
        for use in uses:
            if isinstance(use.target, ResourceReference):
                continue
            ref = binding(use.target)
            if current is not None and ref not in current:
                continue
            try:
                if (use.target, use.mode) not in resolved:
                    if current is None:
                        item = self._formal.resolve(evidence, use, versions=versions)
                        target_id, target = item.asset_id, item.target
                    else:
                        target_version = current[ref]
                        target, _ = self._formal.match_version(evidence, use, target_version)
                        target_id = target_version.asset_id
                    self._relation_access(evidence, source, target_id)
                    scope = f"a4/link/{source}/PROFESSIONAL_REFERENCE/{target_id}"
                    self._access.authorize(evidence, AccessRequest("a4.associations.read", "a4.asset", frozenset((scope,))))
                    resolved[use.target, use.mode] = target_id, target
                target_id, target = resolved[use.target, use.mode]
            except AuthorizationDenied:
                continue
            semantic = ref.kind is AssetKind.B1_MODEL
            yield {"authority": f"{category}/definition", "kind": "PROFESSIONAL_REFERENCE",
                   "source": {"asset_id": source, "version": version.key.version, "digest": version.digest},
                   "target": {"asset_id": target_id, "version": target.version if semantic else str(target.revision),
                              "digest": target.digest, "iri": target.iri if semantic else None,
                              "semantic_kind": target.kind if semantic else None,
                              "annotation_revision": getattr(target, "annotation_revision", None)}}

    def read_direct(self, evidence, asset_id, *, limit, target_ids=None):
        return tuple(DirectAssociation(asset_id, AssociationKind(edge.kind), edge.target.asset_id)
                     for edge in self._ordinary_edges(evidence, asset_id, limit, target_ids=target_ids))

    def context_associations(self, evidence, asset_id, *, check_target, strict=False):
        return self._ordinary_edges(evidence, asset_id, MAX_LINKS, check_target=check_target, strict=strict)

    def _dependency(self, evidence, source, ref, targets):
        if type(ref) is B1Reference:
            binding = ProfessionalRef(AssetKind.B1_MODEL, ref.model, ref.domain)
            revision = ref.version
            iri = ref.iri
        else:
            binding = ProfessionalRef(AssetKind(("B2", ref.kind)), ref.object_id)
            revision = str(ref.revision)
            iri = None
        if binding not in targets:
            try:
                target = self._effective.resolve(evidence, binding)
                self._relation_access(evidence, source, target.asset_id)
            except (AuthorizationDenied, AssetError):
                target = None
            targets[binding] = target
        target = targets[binding]
        if target is None or (target.key.version, target.digest) != (revision, ref.digest):
            raise AuthorizationDenied()
        return {"source": "B2/definition", "kind": "PROFESSIONAL_REFERENCE", "target_asset_id": target.asset_id,
                "target_version": revision, "target_digest": ref.digest, "target_iri": iri}

    def relationships(self, evidence, version):
        source = version.asset_id
        try:
            self._relation_access(evidence, source)
        except AuthorizationDenied:
            return []
        result = []
        for edge in self._ordinary_edges(evidence, source, MAX_LINKS):
            result.append({"authority": "A5/ordinary", "association_id": edge.association_id,
                           **edge.model_dump(mode="json")})
        if version.key.ref.kind in B2_TYPES:
            key, revision = b2_version(version.key)
            try:
                refs = self._b2.dependencies(evidence, key, revision, include_program=True)
            except (AuthorizationDenied, B2Error):
                refs = ()
            targets = {}
            for ref in refs:
                try:
                    result.append(self._dependency(evidence, source, ref, targets))
                except (AuthorizationDenied, AssetError):
                    continue
                if len(result) >= MAX_LINKS * 2:
                    break
        elif version.key.ref.kind in B3_TYPES:
            for edge in self._knowledge_edges(evidence, version):
                result.append(edge)
                if len(result) >= MAX_LINKS * 2:
                    break
        return result
