"""Request-local assembly of effective knowledge and its authorized dependencies."""

from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
import json

from cognitive_platform.domains.b_cognition.b1_model import Model, Version
from cognitive_platform.domains.b_cognition.b2_model import (
    B1Reference, B2Reference, Comparison, EvidenceRule, RuleMetric, RuleUse,
)
from cognitive_platform.domains.b_cognition.b2_rules import RuleContract
from cognitive_platform.domains.b_cognition.b2_validation import expression_references, program_references
from cognitive_platform.domains.b_cognition.drafts import DraftError
from cognitive_platform.domains.b_cognition.b32_model import (
    B32Error, B3Reference, LocalUnit, ReferenceUse, ResourceReference, SemanticReference, local_positions, method_scope,
)
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode

from .a123_model import AssetKind, B2_TYPES, B3_TYPES
from .a4_consumer import project
from . import a4_consumer_v2 as v2
from .a4_model import A4Error, ConsumerContextQuery, ContextLevel, ExactReference, KnowledgeQuery, MAX_LINKS, View
from .be11_professional import b2_version


@dataclass
class _Fragment:
    contents: dict = field(default_factory=dict)
    relations: dict = field(default_factory=dict)
    knowledge: dict = field(default_factory=dict)
    visited: set = field(default_factory=set, compare=False)

    def merge(self, other):
        knowledge = dict(self.knowledge)
        for key, (kind, definition, positions) in other.knowledge.items():
            if key in knowledge:
                positions = positions | knowledge[key][2]
            knowledge[key] = (kind, definition, positions)
        return _Fragment(self.contents | other.contents, self.relations | {
            key: value for key, value in other.relations.items()
            if key not in self.relations or value["included"]
        }, knowledge)


def _reference(key):
    asset_id, exact = key
    return {"asset_id": asset_id, "exact_reference": asdict(exact) if exact is not None else None}


def _selector(version, *, iri=None, kind=None, annotation=None):
    return ExactReference(version.key.version, version.digest, version.lifecycle_revision, iri, kind, annotation)


def _method_scope(definition, ref, *, prerequisites=False):
    try:
        return method_scope(definition, ref.steps if ref else (), ref.perspectives if ref else (),
                            prerequisites=prerequisites)
    except B32Error:
        raise A4Error("INVALID_REQUEST") from None


class _Read:
    def __init__(self, service, observe, query, metadata):
        self.service, self.observe, self.query = service, observe, query
        self.level = query.level
        self.consumer = type(query) is ConsumerContextQuery
        self.metadata = metadata
        self.v2 = self.consumer and query.version == 2
        self.internal = type(query) is KnowledgeQuery or self.v2
        if self.consumer or self.internal:
            if service._identity is None or service._discovery_scope is None:
                raise A4Error("UNAVAILABLE")
            self.identity = self._consumer_identity()
        else:
            try:
                self.identity = service._search_identity(observe) if service._identity is not None else None
            except A4Error:
                observe.finish()
                if metadata:  # Legacy GET hides authentication failures like any access denial.
                    raise AuthorizationDenied() from None
                raise
        scoped = (service._projection is not None and query.view is View.CONSUMER
                  if metadata else service._discovery_scope is not None)
        self.candidates = service._candidate_ids(observe, query.view) if scoped else None
        self.summaries, self.packages, self.professionals, self.resolutions = {}, {}, {}, {}
        self.versions, self.annotations = {}, {}
        self.exact_access, self.relation_access = set(), set()
        self.owners, self.execution = {}, {}
        self.optional, self.primary, self.primary_scope = {}, [], {}
        self.required = _Fragment()
        self.related_window = False
        self.links = None
        self.conditions, self.snapshot = {}, {}
        self.expansions = 0

    def _consumer_identity(self):
        try:
            identity = self.service._search_identity(self.observe)
        except AuthorizationDenied:
            raise A4Error("AUTHENTICATION_REQUIRED") from None
        if identity[0] != CallMode.DELEGATED.value:
            raise A4Error("AUTHENTICATION_REQUIRED")
        return identity

    def _within_scope(self, asset_id):
        if self.candidates is not None and asset_id not in self.candidates:
            raise AuthorizationDenied()

    def _summary(self, asset_id, level):
        self._within_scope(asset_id)
        if level is not ContextLevel.EXECUTION_CONTEXT and (asset_id, ContextLevel.EXECUTION_CONTEXT) in self.summaries:
            return self.summaries[asset_id, ContextLevel.EXECUTION_CONTEXT]
        if level is ContextLevel.SUMMARY and (asset_id, ContextLevel.STANDARD) in self.summaries:
            return self.summaries[asset_id, ContextLevel.STANDARD]
        if (asset_id, level) not in self.summaries:
            event, summary, owner = self.service._summary(self.observe, asset_id, level, self.query.view)
            if any(key == asset_id and other != event for (key, _), (other, _) in self.summaries.items()):
                raise A4Error("UNAVAILABLE")
            self.summaries[asset_id, level] = (event, summary)
            self.owners[asset_id] = owner
        return self.summaries[asset_id, level]

    def _professional(self, version):
        if version.asset_id not in self.professionals:
            service = self.service
            if self.metadata:
                row = service._professional(self.observe, version)
            elif version.key.ref.kind in B3_TYPES:
                row = service._knowledge(self.observe, version)
            elif version.key.ref.kind in B2_TYPES:
                row = service._b2_snapshot(self.observe, version)
            else:
                row = service._professional(self.observe, version)
            self.professionals[version.asset_id] = row
        return self.professionals[version.asset_id]

    def _load(self, asset_id, exact, level, *, dependency=False):
        event, summary = self._summary(asset_id, level)
        if not dependency and level is ContextLevel.SUMMARY and self.query.view is View.GOVERNANCE:
            return (asset_id, None), None, summary, None
        version = event.version
        actual = _selector(version)
        if self.internal:
            prior = self.snapshot.setdefault(version.key.ref, version)
            if version != prior:
                raise A4Error("UNAVAILABLE")
        if exact is not None:
            if (exact.version, exact.digest, exact.activation_revision) != (
                    actual.version, actual.digest, actual.activation_revision):
                raise AuthorizationDenied()
            if not dependency and asset_id not in self.exact_access:
                self.observe.authorize("a4.discover", "a4.catalog", f"a1/asset/{asset_id}")
                self.observe.authorize("a4.projection.read", "a4.asset", f"a1/asset/{asset_id}")
                self.exact_access.add(asset_id)
            if exact.iri is not None and version.key.ref.kind is not AssetKind.B1_MODEL:
                raise AuthorizationDenied()
            actual = exact
        # The original unindexed GET summary requires no B1 content permission.
        minimal = (self.metadata and level is ContextLevel.SUMMARY and exact is None
                   and version.key.ref.kind is AssetKind.B1_MODEL and self.service._search_sources is None)
        professional = None if minimal else self._professional(version)
        if actual.iri is not None:
            sources = self.service._search_sources
            if sources is None:
                raise A4Error("UNAVAILABLE")
            unit = (version, actual.iri, actual.semantic_kind)
            if unit not in self.annotations:
                self.annotations[unit] = self.observe.need(sources.exact_unit, *unit)
            revision = self.annotations[unit]
            if dependency and actual.annotation_revision is None:
                actual = replace(actual, annotation_revision=revision)
            elif revision != actual.annotation_revision:
                raise AuthorizationDenied()
        key = (asset_id, actual)
        return key, version, summary, professional

    def _inputs(self, reader, version, *args):
        if reader is None:
            return None
        base = dict(asset_id=version.asset_id, revision=int(version.key.version), digest=version.digest,
                    lifecycle_revision=version.lifecycle_revision)
        try:
            return self.observe.call(reader, base, *args)
        except DraftError as error:
            if error.code == "BINDING_REQUIRED":
                return None
            raise A4Error("UNAVAILABLE") from None

    def _content(self, key, version, summary, professional, level):
        result = {"reference": _reference(key), "asset": summary}
        if level is ContextLevel.SUMMARY:
            return result
        kind = version.key.ref.kind
        if self.metadata:
            result["professional"] = professional
            self.links = self.service._links(self.observe, version.asset_id)
        elif kind is AssetKind.B1_MODEL:
            ref = version.key.ref
            package = Version(Model(ref.domain, ref.object_id), version.key.version)
            if self.service._search_sources is None:
                raise A4Error("UNAVAILABLE")
            if package not in self.packages:
                self.packages[package] = self.observe.need(self.service._b1.read_search_index, package, version.digest)
            result["professional"] = self.observe.need(
                self.service._search_sources.semantic_context, version, self.packages[package],
                professional["model_label"], key[1],
                **({"paths": True} if self.v2 else {}),
            )
        elif kind in B2_TYPES:
            expression = getattr(professional.definition, "expression", None)
            data = professional.definition.model_dump(mode="json")
            data.pop("references")
            data.pop("origin", None)  # Workbench provenance is not public B2 content.
            if data.get("program"):
                # Execution uses the exact B2 port. Source selectors do not belong in A4 context.
                data["program"].pop("source_json", None)
            result["professional"] = {"source": "B2/definition", "definition": data,
                                      "technical_validation": professional.validation,
                                      "readiness": professional.readiness}
            if self.v2:
                if kind is AssetKind.B2_METRIC:
                    result["professional"]["inputs"] = self._inputs(self.service._metric_inputs, version)
                elif kind is AssetKind.B2_RULE and isinstance(expression, EvidenceRule):
                    result["professional"]["inputs"] = self._inputs(self.service._rule_inputs, version, "a4.describe")
                elif kind is AssetKind.B2_TERM and professional.definition.origin:
                    result["professional"]["target_kind"] = professional.definition.origin.kind
            if self.internal and isinstance(expression, EvidenceRule):
                ref = B2Reference(kind="RULE", object_id=professional.key.object_id,
                                  revision=professional.revision, digest=professional.digest)
                contract = self.observe.need(self.service._b2.rule_contract, ref)
                if contract.reference != ref or contract.expression != expression:
                    raise AuthorizationDenied()
                # B2's static contract includes transitive targets. A4 discloses dependencies
                # exclusively through the separately authorized, depth-bounded relations below.
                projection = project_rule(contract)
                projection.pop("dependencies")
                data.pop("expression")
                result["professional"]["rule_contract"] = projection
        if level is ContextLevel.EXECUTION_CONTEXT:
            if version.asset_id not in self.execution:
                self.execution[version.asset_id] = self.service._execution(self.observe, version)
        return result

    def _resolve(self, use, source, level):
        if self.service._formal_references is None:
            raise A4Error("UNAVAILABLE")
        if (use.target, use.mode) not in self.resolutions:
            self.resolutions[use.target, use.mode] = self.observe.need(
                self.service._formal_references.resolve, use, versions=self.versions,
                **({"require_enabled": True} if self.v2 and isinstance(use.target, ResourceReference) else {}),
            )
        item = self.resolutions[use.target, use.mode]
        scopes = (f"a1/asset/{source[0]}", f"a1/asset/{item.asset_id}",
                  f"a4/link/{source[0]}/PROFESSIONAL_REFERENCE/{item.asset_id}")
        if scopes not in self.relation_access:
            self.observe.authorize("a4.associations.read", "a4.asset", *scopes)
            self.relation_access.add(scopes)
        target = item.target
        if self.internal and target != use.target:
            # A compatibility proof cannot change an immutable version in place.
            coordinate = "version" if isinstance(target, SemanticReference) else "revision"
            if (use.mode != "LATEST_COMPATIBLE" or not item.compatibility_ref
                    or getattr(target, coordinate) == getattr(use.target, coordinate)):
                raise AuthorizationDenied()
        if isinstance(target, ResourceReference):
            self._within_scope(item.asset_id)
            self.service._context_access(self.observe, item.asset_id, level, self.query.view)
            asset = self.observe.need(self.service._assets.get_asset, item.asset_id)
            if (asset.asset_id != item.asset_id or asset.snapshot.ref.kind is not AssetKind.C1_RESOURCE
                    or asset.snapshot.ref.object_id != target.resource_id):
                raise AuthorizationDenied()
            key = (item.asset_id, target.revision, item.activation_revision)
            reference = {"asset_id": item.asset_id, "resource_revision": target.revision,
                         "activation_revision": item.activation_revision}
            return key, reference, {"reference": reference, "professional": item.resource}, None, item.compatibility_ref
        if isinstance(target, (SemanticReference, B1Reference)):
            exact = ExactReference(target.version, target.digest, item.activation_revision,
                                   target.iri, target.kind, getattr(target, "annotation_revision", None))
        else:
            exact = ExactReference(str(target.revision), target.digest, item.activation_revision)
        key, version, summary, row = self._load(item.asset_id, exact, level, dependency=True)
        return key, _reference(key), (version, summary, row), version, item.compatibility_ref

    def _add_dependency(self, fragment, source, use, depth, *, authority, expand=True, ancestors=()):
        if self.internal:
            self.expansions += 1
            if self.expansions > 64:
                raise A4Error("RESPONSE_LIMIT")
        local = use.target.local if isinstance(use.target, B3Reference) else None
        within = expand and depth <= self.query.depth
        level = self.level if within else ContextLevel.STANDARD
        key, reference, data, version, proof = self._resolve(use, source, level)
        condition = None
        if self.internal and use.necessity == "CONDITIONAL":
            if not use.condition:
                raise A4Error("UNAVAILABLE")
            if (source, use) not in self.conditions:
                reader = self.service._condition_reader
                event, _ = self._summary(source[0], self.level)
                decision = None if reader is None else self.observe.need(reader.read, event.version, use)
                if decision is not None and type(decision) is not bool:
                    raise A4Error("UNAVAILABLE")
                self.conditions[source, use] = decision
            condition = {None: "PENDING", True: "REQUIRED", False: "NOT_TRIGGERED"}[self.conditions[source, use]]
            within = within and condition == "REQUIRED"
        if not self.internal and version is not None and version.key.ref.kind in B3_TYPES and key[0] in ancestors:
            raise AuthorizationDenied()
        relation = {"authority": authority, "kind": "PROFESSIONAL_REFERENCE", "source": _reference(source),
                    "target": reference, "position": use.position, "purpose": use.purpose, "necessity": use.necessity,
                    "compatibility_ref": proof, "included": within, "role": "PROFESSIONAL_DEPENDENCY"}
        if self.internal:
            if local:
                relation["target_local"] = local.model_dump(mode="json")
            if use.basis:
                relation["basis"] = use.basis.model_dump(mode="json")
            relation["mode"] = use.mode
            if condition:
                relation["condition_state"] = condition
        if not expand:
            relation["selection"] = "REFERENCE_ONLY"
        if use.condition is not None:
            relation["condition"] = use.condition
        if within or (source, use) not in fragment.relations:
            fragment.relations[source, use] = relation
        if len(fragment.relations) > (self.query.budget.relations if fragment is self.required else 64):
            raise A4Error("RESPONSE_LIMIT")
        if not within:
            return
        if version is None:
            fragment.contents[key] = data
            return
        if key not in fragment.contents:
            fragment.contents[key] = self._content(key, *data, level)
        if len(fragment.contents) > (self.query.budget.units if fragment is self.required else 24):
            raise A4Error("RESPONSE_LIMIT")
        if version.key.ref.kind in B2_TYPES:
            self._walk_b2(fragment, key, version, depth)
        elif version.key.ref.kind in B3_TYPES:
            self._walk_knowledge(fragment, key, version, data[2], depth, ancestors, local=local)

    def _walk_knowledge(self, fragment, key, version, row, depth, ancestors=(), *, local=None):
        visit = (key, depth, local)
        if visit in fragment.visited:
            return
        fragment.visited.add(visit)
        ancestors = (*ancestors, key[0])
        kind = B3_TYPES[version.key.ref.kind]
        definition = row.definition
        if kind == "B3.2":
            if local:
                try:
                    selected = positions = local_positions(definition, local)
                except B32Error:
                    raise AuthorizationDenied() from None
            else:
                scope = self.primary_scope.get(key) if not self.internal or depth == 0 else None
                selected, positions = _method_scope(definition, scope, prerequisites=self.internal)
            eligible = positions | {"method", "inputs", "outputs"}
        else:
            selected, positions = set(), definition.content_fields()
            eligible = positions | {"asset"}
        previous = fragment.knowledge.get(key)
        fragment.knowledge[key] = (kind, definition, positions | previous[2] if previous else positions)
        if self.v2 and kind == "B3.2":
            fragment.contents[key]["method_inputs"] = self._inputs(
                self.service._method_inputs, version, fragment.knowledge[key][2])
        for use in definition.references:
            if not self.internal and (use.basis or isinstance(use.target, B3Reference) and use.target.local):
                raise A4Error("UNAVAILABLE")
            if use.position not in eligible:
                continue
            if use.basis:
                self._add_dependency(fragment, key, use.criterion(), depth + 1, authority=f"{kind}/definition",
                                     ancestors=ancestors)
            if self.internal and use.necessity == "OPTIONAL" and not self.query.include_optional:
                continue
            if use.necessity == "REQUIRED" or (self.internal and use.necessity == "CONDITIONAL"):
                self._add_dependency(fragment, key, use, depth + 1, authority=f"{kind}/definition", ancestors=ancestors)
            elif fragment is self.required:
                spec = (use.necessity == "OPTIONAL" or use.position in selected, depth + 1, kind, ancestors)
                prior = self.optional.get((key, use))
                if prior is None or depth + 1 < prior[1]:
                    self.optional[key, use] = spec

    def _walk_b2(self, fragment, key, version, depth):
        visit = (key, depth)
        if visit in fragment.visited:
            return
        fragment.visited.add(visit)
        obj, revision = b2_version(version.key)
        targets = self.observe.need(self.service._b2.dependencies, obj, revision,
                                    **({"include_program": True} if self.v2 else {}))
        definition = self.professionals[version.asset_id].definition
        if self.internal:
            declared = (*definition.references, *expression_references(getattr(definition, "expression", None)))
            if self.v2:
                declared += program_references(definition)
            if tuple(dict.fromkeys(declared)) != targets:
                raise A4Error("UNAVAILABLE")
        origin = getattr(definition, "origin", None)
        bindings = {}
        if self.v2 and isinstance(getattr(definition, "expression", None), EvidenceRule):
            expression = definition.expression
            for node in (*(expression.applies or ()), *expression.decision):
                for item in ((node.left, node.right) if isinstance(node, Comparison) else (node,)):
                    if isinstance(item, (RuleMetric, RuleUse)):
                        bindings.setdefault(item.reference, []).append(dict(item.bindings))
        for target in targets:
            position = "method"
            if self.v2:
                if origin:
                    if target == definition.references[0]:
                        position = "subject_and_target" if origin.kind == "OBJECT" else "subject"
                    elif len(definition.references) > 1 and target == definition.references[1] and origin.kind != "OBJECT":
                        position = "name_source"
                    else:
                        position = "related"
                elif getattr(definition, "program", None):
                    position = "subject" if target == definition.references[0] else "semantic_input"
            if isinstance(target, B1Reference):
                target = SemanticReference(**target.model_dump())
            use = ReferenceUse(target=target, position=position, purpose="Professional definition or expression", mode="EXACT")
            self._add_dependency(fragment, key, use, depth + 1, authority="B2/definition")
            if isinstance(target, B2Reference) and target in bindings:
                fragment.relations[key, use]["input_bindings"] = bindings[target]
            if (self.v2 and position == "name_source" and origin.kind == "METRIC"
                    and fragment.relations[key, use]["target"]["asset_id"] != origin.metric_asset_id):
                raise AuthorizationDenied()

    def _read_primary(self, ref):
        if self.v2:
            pin = next((pin for pin in self.query.resource_pins if pin[0] == ref.asset_id), None)
            if pin:
                self._within_scope(ref.asset_id)
                service = self.service
                service._context_access(self.observe, ref.asset_id, self.level, self.query.view)
                service._read_access(self.observe, ref.asset_id)
                asset = self.observe.need(service._assets.get_asset, ref.asset_id)
                if (asset.snapshot.ref.kind is not AssetKind.C1_RESOURCE or service._formal_references is None
                        or asset.asset_id != ref.asset_id):
                    raise AuthorizationDenied()
                item = self.observe.need(service._formal_references.current_resource, ref.asset_id,
                                         asset.snapshot.ref.object_id)
                if (item.asset_id, item.target.revision, item.activation_revision) != pin:
                    raise AuthorizationDenied()
                self.primary.append(pin)
                self.required.contents[pin] = dict(reference=dict(asset_id=pin[0], resource_revision=pin[1],
                                                                  activation_revision=pin[2]), professional=item.resource)
                return
        if self.metadata and ref.exact and (self.service._projection is None or self.service._search_sources is None):
            raise A4Error("UNAVAILABLE")
        key, version, summary, professional = self._load(ref.asset_id, ref.exact, self.level)
        if key in self.primary:
            if self.internal and version.key.ref.kind is AssetKind.B32_METHOD:
                prior = self.primary_scope[key]
                # Validate both selections even when a whole-asset root subsumes a local root.
                for selection in (prior, ref):
                    _method_scope(professional.definition, selection)
                if not ref.steps and not ref.perspectives:
                    self.primary_scope[key] = ref
                elif prior.steps or prior.perspectives:
                    self.primary_scope[key] = replace(prior, steps=tuple(dict.fromkeys(prior.steps + ref.steps)),
                                                      perspectives=tuple(dict.fromkeys(prior.perspectives + ref.perspectives)))
            elif ref.steps or ref.perspectives:
                raise A4Error("INVALID_REQUEST")
            return
        self.primary.append(key)
        self.primary_scope[key] = ref
        self.required.contents[key] = self._content(key, version, summary, professional, self.level)
        if self.level is ContextLevel.SUMMARY:
            if ref.steps or ref.perspectives:
                raise A4Error("INVALID_REQUEST")
            return
        if version.key.ref.kind is not AssetKind.B32_METHOD and (ref.steps or ref.perspectives):
            raise A4Error("INVALID_REQUEST")
        if not self.metadata:
            return key, version, professional

    def _auxiliary(self):
        sources = self.service._search_sources
        if not self.query.include_related or self.level is ContextLevel.SUMMARY or sources is None:
            return
        for source in self.primary:
            if len(source) == 3:
                continue
            endpoints = {}

            def resolve(endpoint):
                event, _ = self._summary(endpoint.asset_id, ContextLevel.SUMMARY)
                exact = ExactReference(endpoint.version, endpoint.digest, event.version.lifecycle_revision,
                                       endpoint.iri, endpoint.semantic_kind)
                key, _, _, _ = self._load(endpoint.asset_id, exact, ContextLevel.SUMMARY, dependency=True)
                return key

            def check(edge):
                if (source[1].iri is not None and (edge.source.iri, edge.source.semantic_kind) !=
                        (source[1].iri, source[1].semantic_kind)):
                    raise AuthorizationDenied()
                try:
                    endpoints[edge.association_id] = (resolve(edge.source), resolve(edge.target))
                except A4Error:
                    if self.consumer:
                        raise
                    raise AuthorizationDenied() from None

            try:
                kwargs = {"strict": True} if self.consumer else {}
                edges = self.observe.need(sources.context_associations, source[0], check_target=check, **kwargs)
            except A4Error:
                if self.consumer:
                    raise
                continue
            except AuthorizationDenied:
                continue
            self.related_window |= len(edges) == MAX_LINKS
            for edge in edges:
                origin, target = endpoints[edge.association_id]
                key = (source, edge.association_id)
                self.optional[key] = _Fragment(relations={key: {"authority": "A5/ordinary", "kind": edge.kind,
                    "association_id": edge.association_id, "role": "AUXILIARY_RELATED",
                    "source": _reference(origin), "target": _reference(target), "included": False}})

    def read(self):
        scopes = {}
        roots = []
        for ref in self.query.references:
            scope = (frozenset(ref.steps), frozenset(ref.perspectives))
            if not self.internal and ref.asset_id in scopes and scopes[ref.asset_id] != scope:
                raise A4Error("INVALID_REQUEST")
            scopes[ref.asset_id] = scope
            loaded = self._read_primary(ref)
            if loaded is not None:
                roots.append(loaded)
        for key, version, row in roots:
            if version.key.ref.kind in B3_TYPES:
                self._walk_knowledge(self.required, key, version, row, 0)
            elif version.key.ref.kind in B2_TYPES:
                self._walk_b2(self.required, key, version, 0)
        if len(self.required.contents) > self.query.budget.units or len(self.required.relations) > self.query.budget.relations:
            raise A4Error("RESPONSE_LIMIT")
        grouped = {}
        for (key, use), spec in self.optional.items():
            grouped.setdefault((key, use.position), []).append((use, *spec))
        optional = sorted(grouped.items(), key=lambda item: (
            not any(expand and use.necessity == "CONDITIONAL" for use, expand, *_ in item[1]),
            not any(expand for _, expand, *_ in item[1]), repr(item[0]),
        ))
        self.optional.clear()
        for (key, position), selections in optional:
            fragment = _Fragment()
            try:
                for use, expand, depth, kind, ancestors in selections:
                    self._add_dependency(fragment, key, use, depth, authority=f"{kind}/definition",
                                         expand=expand, ancestors=ancestors)
            except (AuthorizationDenied, A4Error):
                continue
            self.optional[key, position] = fragment
        self._auxiliary()
        return self


def _method_body(definition, positions, excluded):
    value = definition.model_dump(mode="json")
    value.pop("references")
    if "method" in excluded:
        for name in ("definition", "objectives", "scenarios", "questions", "applicability", "limitations", "sources"):
            value.pop(name)
    for name in ("inputs", "outputs"):
        if name in excluded:
            value.pop(name)
    value["perspectives"] = [row for row in value["perspectives"] if row["id"] in positions - excluded]
    visible_views = {row["id"] for row in value["perspectives"]}
    steps = [row for row in value["steps"] if row["id"] in positions - excluded
             and row["perspective"] in visible_views]
    visible_steps = {row["id"] for row in steps}
    for row in steps:
        row["prerequisites"] = [item for item in row["prerequisites"] if item in visible_steps]
    value["steps"] = sorted(steps, key=lambda row: row["order"])
    return {"source": "B3.2/definition", "definition": value}


def _document(fragment, before, after, observed_at, *, trimmed=False):
    excluded = {key: {use.position for use in definition.references if (key, use) not in fragment.relations}
                for key, (_, definition, _) in fragment.knowledge.items()}
    visible_relations = [edge for (source, _), edge in fragment.relations.items()
                         if (before.internal or edge.get("position") not in excluded.get(source, ()))
                         and (before.internal or "asset" not in excluded.get(source, ()) or edge.get("position") is None)]
    contents = []
    for key in dict.fromkeys((*before.primary, *fragment.contents)):
        row = fragment.contents[key]
        item = dict(row)
        roles = []
        if key in before.primary:
            roles.append("PRIMARY")
        for role in ("PROFESSIONAL_DEPENDENCY", "AUXILIARY_RELATED"):
            if any(edge["target"] == row["reference"] and edge["role"] == role for edge in visible_relations):
                roles.append(role)
        item["roles"] = roles
        if key in fragment.knowledge:
            kind, definition, positions = fragment.knowledge[key]
            if kind == "B3.2":
                item["professional"] = _method_body(definition, positions, excluded[key])
                if before.v2 and row.get("method_inputs"):
                    item["professional"]["results"] = v2.method_results(
                        item["professional"]["definition"]["steps"], row["method_inputs"],
                        [edge for edge in visible_relations if edge["source"] == row["reference"]])
            else:
                hidden = positions if "asset" in excluded[key] else excluded[key]
                value = {name: part for name, part in definition.model_dump(mode="json").items()
                         if name not in hidden and name != "references"}
                item["professional"] = {"source": f"{kind}/definition", "definition": value}
        if "asset" in row:
            owner = before.owners.get(key[0])
            item["asset"] = dict(row["asset"], owner=owner if owner == after.owners.get(key[0]) else None)
        if before.level is ContextLevel.EXECUTION_CONTEXT:
            execution = before.execution.get(key[0])
            if execution != after.execution.get(key[0]):
                execution = None
            item["execution"] = {"status": "COMPATIBLE" if execution else "NOT_READY", "references": execution}
        contents.append(item)
    content_refs = [item["reference"] for item in contents]
    methods = {key[0]: (definition, positions) for key, (kind, definition, positions) in fragment.knowledge.items()
               if kind == "B3.2" and before.internal}
    relations = []
    for edge in visible_relations:
        if edge["kind"] == "PROFESSIONAL_REFERENCE" and edge["target"] in content_refs:
            included = True
            if edge["target"]["asset_id"] in methods:
                definition, positions = methods[edge["target"]["asset_id"]]
                needed = (local_positions(definition, LocalUnit.model_validate(edge["target_local"]))
                          if "target_local" in edge else method_scope(definition)[1])
                included = needed <= positions
            edge = dict(edge, included=included)
        relations.append(edge)
    followup = []
    for edge in relations:
        target = edge["target"]
        if edge.get("condition_state") == "NOT_TRIGGERED":
            continue
        if not edge["included"] and target not in content_refs and target not in followup:
            followup.append(target)
    limits = []
    if before.level is ContextLevel.SUMMARY:
        limits.append("SUMMARY_ONLY")
    elif any(not edge["included"] and edge["kind"] == "PROFESSIONAL_REFERENCE"
             and edge.get("selection") is None and edge.get("condition_state") not in ("PENDING", "NOT_TRIGGERED")
             for edge in relations):
        limits.append("DEPENDENCY_DEPTH")
    if any(edge.get("selection") == "REFERENCE_ONLY" and not edge["included"] for edge in relations):
        limits.append("CONDITIONAL_SCOPE")
    scope = [{"asset_id": ref.asset_id, "steps": list(ref.steps), "perspectives": list(ref.perspectives)}
             for ref in before.query.references if ref.steps or ref.perspectives]
    if scope or any("target_local" in edge for edge in relations):
        limits.append("METHOD_SCOPE")
    if any(item.get("professional", {}).get("local_structure_limited") for item in contents):
        limits.append("LOCAL_STRUCTURE")
    if (before.consumer or before.internal) and before.related_window and after.related_window:
        limits.append("RELATED_WINDOW")
    if trimmed:
        limits.append("BUDGET")
    document = {"status": "OK", "level": before.level.value, "view": before.query.view.value, "observed_at": observed_at,
            "depth": before.query.depth, "scope": scope, "completeness": "LIMITED" if limits or followup else "COMPLETE",
            "limits": limits, "primary": [fragment.contents[key]["reference"] for key in before.primary],
            "contents": contents, "relations": relations, "followup": followup}
    if before.internal:
        _coverage(document, methods)
    if before.v2:
        if before.level is ContextLevel.SUMMARY:
            document["dependency_coverage"] = "NOT_CHECKED"
        if any(excluded[key] & (positions | {"method", "inputs", "outputs", "asset"})
               for key, (_, _, positions) in fragment.knowledge.items()):
            limits.append("RESTRICTED_CONTENT")
            document["completeness"] = "LIMITED"
            document["dependency_coverage"] = "INCOMPLETE"
    return document


def project_rule(contract: RuleContract, parameters=None):
    """Internal projection of a B2-authorized static contract. No rule evaluation or readiness claim."""
    if type(contract) is not RuleContract or not isinstance(contract.expression, EvidenceRule):
        raise A4Error("UNAVAILABLE")
    expression = contract.expression
    inputs = [item.model_dump(mode="json") for item in expression.inputs]
    for item in inputs:
        if item["datatype"] == "decimal":
            # RuleLiteral accepts up to 26 integral digits. This is the encoding bound, not business precision.
            item["max_precision"] = 26 + item["scale"]
    body = {"reference": contract.reference.model_dump(mode="json"),
            "dependencies": [ref.model_dump(mode="json") for ref in contract.dependencies],
            "expression": expression.model_dump(mode="json"), "inputs": inputs,
            "outcomes": ["SATISFIED", "UNSATISFIED", "NOT_APPLICABLE", "UNKNOWN"],
            "technical_failure": "NO_CONCLUSION"}
    if parameters is not None:
        bound = contract.bind(parameters)
        body["bindings"] = {name: value.model_dump(mode="json") for name, value in bound.items()}
    return body


def _coverage(document, methods=None):
    """Only authorized forward edges may contribute inverse navigation or dependency coverage."""
    graph = {}
    # Each asset has one pinned revision per request. Only traverse the selected target's positions.
    pending = missing = False
    for edge in document["relations"]:
        if edge["role"] != "PROFESSIONAL_DEPENDENCY":
            continue
        state = edge.get("condition_state", edge["necessity"])
        pending |= state == "PENDING"
        if state == "REQUIRED":
            missing |= not edge["included"]
            source, target = edge["source"]["asset_id"], edge["target"]["asset_id"]
            position = edge.get("position") if methods and source in methods else None
            targets = {None}
            if methods and target in methods:
                definition, selected = methods[target]
                local = edge.get("target_local")
                positions = local_positions(definition, LocalUnit.model_validate(local)) if local else selected
                targets = positions | {"method", "inputs", "outputs"}
            graph.setdefault((source, position), set()).update((target, key) for key in targets)
    # A second primary can close a cycle even if each traversal stopped at its depth limit.
    while graph:
        leaves = {key for key, targets in graph.items() if targets.isdisjoint(graph)}
        if not leaves:
            raise A4Error("UNAVAILABLE")
        for key in leaves:
            del graph[key]
    for item in document["contents"]:
        item["incoming"] = [i for i, edge in enumerate(document["relations"]) if edge["target"] == item["reference"]]
    if pending:
        document["limits"].append("CONDITION_PENDING")
        document["completeness"] = "LIMITED"
    document.update(projection="AUTHORIZED_ONLY",
                    dependency_coverage="INCOMPLETE" if missing else "PENDING" if pending else "COVERED",
                    execution_readiness="UNKNOWN")


def _fits(document, budget):
    return (len(document["contents"]) <= budget.units and len(document["relations"]) <= budget.relations
            and len(json.dumps(document, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8"))
            <= budget.response_bytes)


def _metadata(before, after):
    """Compatibility view of one root, with no professional dependency expansion."""
    key, = before.primary
    asset_id, _ = key
    row = before.required.contents[key]
    owner = before.owners[asset_id]
    result = {"level": before.level.value, "asset": dict(
        row["asset"], owner=owner if owner == after.owners[asset_id] else None)}
    if before.query.references[0].exact:
        result["exact_reference"] = row["reference"]["exact_reference"]
    if before.level is not ContextLevel.SUMMARY:
        links = after.links
        if before.links["visibility"] == "UNAVAILABLE":
            links = before.links
        elif links["visibility"] == "VISIBLE_ONLY":
            links["items"] = [item for item in links["items"] if item in before.links["items"]]
        result.update(professional=row["professional"], associations=links)
    if before.level is ContextLevel.EXECUTION_CONTEXT:
        refs, current = before.execution[asset_id], after.execution[asset_id]
        if not refs or not current or any(refs[k] != current[k] for k in ("dependency", "compatibility_ref", "config_ref")):
            refs = None
        elif refs["evidence_id"] != current["evidence_id"]:
            refs = dict(refs, evidence_id=None)
        result["execution"] = {"status": "COMPATIBLE" if refs else "NOT_READY", "references": refs,
                               "hint": "Revalidate authorization and exact dependencies at execution."}
    return result


def assemble(service, observation, evidence, query, *, metadata=False):
    observed_at = datetime.now(UTC).isoformat()
    observe = observation(service._access, evidence, timeout=query.budget.seconds)
    before = _Read(service, observe, query, metadata).read()
    after = _Read(service, observe, query, metadata).read()
    if before.primary != after.primary or before.required != after.required or before.identity != after.identity:
        raise A4Error("UNAVAILABLE")

    if metadata:
        if before.summaries != after.summaries or before.professionals != after.professionals:
            raise A4Error("UNAVAILABLE")
        service._context_access(observe, before.primary[0][0], query.level, query.view)
        result = _metadata(before, after)
        if len(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode()) > query.budget.response_bytes:
            raise A4Error("RESPONSE_LIMIT")
        observe.finish()
        return result

    def response(fragment, *, trimmed=False):
        document = _document(fragment, before, after, observed_at, trimmed=trimmed)
        if before.v2:
            return v2.project(document)
        return project(document) if before.consumer else document

    fragment = before.required
    document = response(fragment)
    if not _fits(document, query.budget):
        raise A4Error("RESPONSE_LIMIT")
    trimmed = False
    for key, optional in before.optional.items():
        if optional is None or optional != after.optional.get(key):
            continue
        candidate = fragment.merge(optional)
        if _fits(response(candidate, trimmed=True), query.budget):
            fragment = candidate
            document = response(fragment, trimmed=trimmed)
        else:
            trimmed = True
    if trimmed:
        limited = response(fragment, trimmed=True)
        if _fits(limited, query.budget):
            document = limited
        else:
            raise A4Error("RESPONSE_LIMIT")
    if before.internal:
        if before.expansions > 64 or after.expansions > 64:
            raise A4Error("RESPONSE_LIMIT")
        # Last disclosure gate. No dependency or identity decision is cached across requests.
        if service._candidate_ids(observe, query.view) != after.candidates:
            raise A4Error("UNAVAILABLE")
        for item in document["contents"]:
            service._context_access(observe, item["reference"]["asset_id"], query.level, query.view)
        for edge in document["relations"]:
            if edge["role"] == "PROFESSIONAL_DEPENDENCY":
                source, target = edge["source"]["asset_id"], edge["target"]["asset_id"]
                observe.authorize("a4.associations.read", "a4.asset", f"a1/asset/{source}", f"a1/asset/{target}",
                                  f"a4/link/{source}/PROFESSIONAL_REFERENCE/{target}")
    if (before.consumer or before.internal) and after._consumer_identity() != before.identity:
        raise A4Error("UNAVAILABLE")
    observe.finish()
    return document
