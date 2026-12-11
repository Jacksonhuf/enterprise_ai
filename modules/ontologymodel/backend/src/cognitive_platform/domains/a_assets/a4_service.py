"""Read A4 projections from the public asset, lifecycle, and professional APIs."""

import json
from dataclasses import asdict, replace
from hashlib import sha256
from hmac import compare_digest, digest as sign
import logging
import re
from time import monotonic

from cognitive_platform.domains.b_cognition.b1_model import B1Error, Model
from cognitive_platform.domains.b_cognition.b2_model import B2Error
from cognitive_platform.domains.b_cognition.b32_model import B32Error
from cognitive_platform.domains.c_resources.c1_model import C1Error
from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import SecurityContext

from .a123_model import AssetError, AssetKind, B2_TYPES, B3_TYPES, SubjectRef, text, token
from .a4_bundle import assemble
from .a4_model import (
    A4Error, AssociationKind, ConsumerContextQuery, ContextLevel, ContextQuery, DirectAssociation, DiscoverQuery,
    ExactReference, ExecutionCandidate,
    MAX_CANDIDATES, MAX_LINKS, MAX_RESPONSE_BYTES, OBSERVATION_SECONDS, Status, View, asset_key,
)
from .a4_rank import ambiguous, rank, reference
from .a6_model import ConsumerDependency, LifecycleStatus
from .be11_professional import b2_version
from .be13_professional import b3_version, category_service


def _scope(asset_id):
    return f"a1/asset/{asset_id}"


def _state(event):
    if event is None:
        return Status.REGISTERED
    return Status(event.status.value)


def _facets(values):
    if type(values) is not tuple or len(values) > 16 or not all(token(value) for value in values):
        raise A4Error("UNAVAILABLE")
    return values


def _item(asset, event):
    meta = asset.metadata
    return {
        "asset_id": asset.asset_id,
        "kind": asset.snapshot.ref.kind.name,
        "name": text(meta.name, 160),
        "domains": _facets(meta.business_domains),
        "categories": _facets(meta.cognition_categories),
        "technical_types": _facets(meta.technical_types),
        "tags": _facets(meta.tags),
        "status": _state(event).value,
        "lifecycle_revision": event.revision if event is not None else None,
    }


def _matches(asset, query):
    meta = asset.metadata
    return (
        (query.kind is None or query.kind == asset.snapshot.ref.kind.name)
        and (query.domain is None or query.domain in meta.business_domains)
        and (query.category is None or query.category in meta.cognition_categories)
        and (query.technical_type is None or query.technical_type in meta.technical_types)
        and (query.tag is None or query.tag in meta.tags)
    )


def _bound(value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(encoded) > MAX_RESPONSE_BYTES:
        raise A4Error("RESPONSE_LIMIT")
    return value


PROJECTION_OBSERVATION_SECONDS = 5.0
MAX_SEARCH_UNITS = 1024
_log = logging.getLogger(__name__)


def _fingerprint(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return sha256(data.encode()).hexdigest()


class _Observation:
    def __init__(self, access, evidence, *, timeout=OBSERVATION_SECONDS):
        self.access = access
        self.evidence = evidence
        self.deadline = monotonic() + timeout

    def call(self, read, *args, **kwargs):
        self.finish()
        try:
            return read(self.evidence, *args, **kwargs)
        finally:
            self.finish()

    def finish(self):
        if monotonic() >= self.deadline:
            raise A4Error("UNAVAILABLE") from None

    def need(self, read, *args, **kwargs):
        try:
            return self.call(read, *args, **kwargs)
        except (A4Error, AuthorizationDenied):
            raise
        except (AssetError, B1Error, B2Error, B32Error, C1Error) as error:
            if error.code in ("NOT_FOUND", "ASSET_UNAVAILABLE", "B1_APPROVAL_REQUIRED", "B1_VALIDATION_REQUIRED",
                              "REVIEWER_AUTH_UNVERIFIED", "B2_APPROVAL_UNVERIFIED", "B32_APPROVAL_UNVERIFIED",
                              "B3_APPROVAL_UNVERIFIED", "REFERENCE_UNAVAILABLE"):
                raise AuthorizationDenied() from None
        except Exception:
            pass
        raise A4Error("UNAVAILABLE")

    def authorize(self, action, resource, *scopes):
        self.call(self.access.authorize, AccessRequest(action, resource, frozenset(scopes)))

    def allows(self, action, resource, *scopes):
        try:
            self.authorize(action, resource, *scopes)
        except AuthorizationDenied:
            return False
        return True


class A4Service:
    def __init__(self, assets, lifecycle, b1, approvals, *, access, discovery_scope=None,
                 associations=None, execution_references=None, compatibility=None, b2=None, search_sources=None,
                 projection=None, projection_evidence=None, identity_provider=None, cursor_key=None,
                 b32=None, formal_references=None, b3=None):
        self._assets = assets
        self._lifecycle = lifecycle
        self._b1 = b1
        self._approvals = approvals
        self._access = access
        self._discovery_scope = discovery_scope
        self._associations = associations
        self._execution_references = execution_references
        self._compatibility = compatibility
        self._b2 = b2
        self._search_sources = search_sources
        self._projection = projection
        self._projection_evidence = projection_evidence
        self._identity = identity_provider
        self._cursor_key = cursor_key
        self._b32, self._formal_references = b32, formal_references
        self._b3 = b3

    @staticmethod
    def _discover_action(view):
        return "a4.discover.governance" if view is View.GOVERNANCE else "a4.discover"

    @staticmethod
    def _read_access(observe, asset_id):
        observe.authorize("a123.read", "a123.asset", _scope(asset_id))
        observe.authorize("a6.read", "a6.lifecycle", _scope(asset_id))

    def _supported(self, kind):
        return (kind is AssetKind.B1_MODEL or kind is AssetKind.C1_RESOURCE
                or self._b2 is not None and kind in B2_TYPES
                or self._b32 is not None and kind is AssetKind.B32_METHOD
                or self._b3 is not None and kind in B3_TYPES)

    def _check_binding(self, asset, event):
        ref = asset.snapshot.ref
        ref.validate()
        if not self._supported(ref.kind):
            raise AuthorizationDenied()
        if event is not None and (event.version.asset_id != asset.asset_id or event.version.key.ref != ref
                                  or type(event.status) is not LifecycleStatus):
            raise A4Error("UNAVAILABLE")

    def discover(self, evidence, query=DiscoverQuery()):
        if type(query) is not DiscoverQuery:
            raise A4Error("INVALID_REQUEST")
        if query.is_search:
            return self._discover_search(evidence, query)
        observe = _Observation(self._access, evidence)
        action = self._discover_action(query.view)
        view_scope = f"a4/catalog/{query.view.value.lower()}"
        observe.authorize(action, "a4.catalog", view_scope)
        candidates = self._candidate_ids(observe, query.view)
        selected = []
        for asset_id in sorted(set(candidates)):
            if query.after is not None and asset_id <= query.after:
                continue
            try:
                observe.authorize(action, "a4.catalog", _scope(asset_id))
                self._read_access(observe, asset_id)
            except AuthorizationDenied:
                continue
            selected.append(asset_id)

        rows = observe.need(self._assets.list_assets, tuple(selected)) if selected else ()
        by_id = {asset.asset_id: asset for asset in rows}
        if len(by_id) != len(rows) or not by_id.keys() <= set(selected):
            raise A4Error("UNAVAILABLE")
        status = Status.EFFECTIVE if query.view is View.CONSUMER else query.status
        visible = []
        for asset_id in selected:
            asset = by_id.get(asset_id)
            if asset is None or not self._supported(asset.snapshot.ref.kind) or not _matches(asset, query):
                continue
            try:
                event = observe.need(self._lifecycle.get_lifecycle, asset_id)
                self._check_binding(asset, event)
                observe.authorize(action, "a4.catalog", _scope(asset_id))
            except AuthorizationDenied:
                continue
            if status is not None and _state(event) != status:
                continue
            # Recheck only authorized matches. Hidden IDs never become page anchors.
            try:
                observe.authorize(action, "a4.catalog", _scope(asset_id))
                if query.view is View.CONSUMER and (
                    asset.snapshot.ref.kind in B2_TYPES or asset.snapshot.ref.kind in B3_TYPES
                    or self._search_sources is not None
                ):
                    self._professional(observe, event.version)
                    self._read_access(observe, asset_id)
                latest = observe.need(self._lifecycle.get_lifecycle, asset_id)
            except AuthorizationDenied:
                continue
            if event == latest:
                visible.append(_item(asset, event))
            if len(visible) > query.limit:
                break
        observe.authorize(action, "a4.catalog", view_scope)
        page = visible[:query.limit]
        return _bound({"items": page, "next_after": page[-1]["asset_id"] if len(visible) > query.limit else None})

    def _candidate_ids(self, observe, view):
        if self._discovery_scope is None:
            raise A4Error("UNAVAILABLE")
        values = observe.need(self._discovery_scope.asset_ids, view)
        if type(values) is not tuple or len(values) > MAX_CANDIDATES or not all(asset_key(value) for value in values):
            raise A4Error("UNAVAILABLE")
        return tuple(sorted(set(values)))

    def _document(self, observe, asset, event, *, require_content=False):
        self._check_binding(asset, event)
        if _state(event) is not Status.EFFECTIVE:
            return None
        professional = self._professional(observe, event.version)
        summary = {
            **_item(asset, event),
            "description": None,
            "professional_ref": {"domain": event.version.key.ref.domain, "object_id": event.version.key.ref.object_id},
            "version": {
                "package_version" if event.version.key.ref.kind is AssetKind.B1_MODEL else "professional_version":
                    event.version.key.version,
                "activation_revision": event.version.lifecycle_revision,
            },
        }
        scope = _scope(asset.asset_id)
        units = []
        if observe.allows("a4.context.summary", "a4.asset", scope):
            summary["description"] = text(asset.metadata.description, 2000, optional=True)
            if observe.allows("a4.projection.read", "a4.asset", scope):
                try:
                    units = observe.need(self._search_sources.contents, event.version, professional, limit=MAX_SEARCH_UNITS)
                except AuthorizationDenied:
                    pass
        if require_content and not units:
            raise AuthorizationDenied()
        if not units:
            summary["professional_ref"] = None
        return {"asset": summary, "units": units, "digest": event.version.digest if units else None,
                "metadata_revision": asset.metadata_revision,
                "professional_name": professional.get("model_label", professional.get("title")) if units else None,
                "professional_domain": (professional.get("professional_domain") or event.version.key.ref.domain)
                if units else None}

    def _search_observation(self, observe, query):
        candidates = tuple(asset_id for asset_id in self._candidate_ids(observe, View.CONSUMER)
                           if observe.allows("a4.discover", "a4.catalog", _scope(asset_id))
                           and observe.allows("a123.read", "a123.asset", _scope(asset_id))
                           and observe.allows("a6.read", "a6.lifecycle", _scope(asset_id)))
        rows = observe.need(self._assets.list_assets, candidates) if candidates else ()
        keys = {asset.asset_id for asset in rows}
        if len(keys) != len(rows) or not keys <= set(candidates):
            raise A4Error("UNAVAILABLE")
        rows = [asset for asset in rows if self._supported(asset.snapshot.ref.kind) and _matches(asset, query)]
        events = observe.need(self._lifecycle.get_lifecycles, tuple(asset.asset_id for asset in rows)) if rows else {}
        docs, versions = {}, {}
        for asset in rows:
            try:
                event = events.get(asset.asset_id)
                document = self._document(observe, asset, event)
            except AuthorizationDenied:
                continue
            if document is None:
                continue
            if query.unit_kind and not any(entry["unit"] and query.unit_kind in entry["unit"]["kinds"]
                                           for entry in document["units"]):
                continue
            docs[asset.asset_id] = document
            if document["units"]:
                versions[asset.asset_id] = event.version
        if sum(len(document["units"]) for document in docs.values()) > MAX_SEARCH_UNITS:
            raise A4Error("UNAVAILABLE")
        edges, semantic_assets = [], ()
        if query.include_related and (query.query or query.clues or query.expanded):
            permitted = {key: docs[key] for key in versions}
            edges = observe.need(self._search_sources.discovery_edges, versions, permitted)
            semantic_assets = tuple(sorted(key for key, event in versions.items()
                                           if event.key.ref.kind is AssetKind.B1_MODEL
                                           and observe.allows("a4.associations.read", "a4.asset", _scope(key))))
        return docs, edges, semantic_assets

    def _search_identity(self, observe):
        context = observe.need(self._identity.authenticate)
        if type(context) is not SecurityContext:
            raise AuthorizationDenied()
        context.__post_init__()
        return (context.mode.value, context.user.subject, context.source,
                (context.client.kind.value, context.client.subject) if context.client is not None else None)

    def _discover_search(self, evidence, query):
        observe = _Observation(self._access, evidence)
        scope = "a4/catalog/consumer"
        observe.authorize("a4.discover", "a4.catalog", scope)
        if (self._projection is None or self._search_sources is None or self._identity is None
                or type(self._cursor_key) is not bytes or len(self._cursor_key) < 32):
            raise A4Error("UNAVAILABLE")
        if query.kind == "C1_RESOURCE":
            raise A4Error("UNAVAILABLE")
        identity = self._search_identity(observe)
        docs, edges, semantic_assets = self._search_observation(observe, query)
        state = _fingerprint((docs, edges, semantic_assets))
        persisted = self._projection.read(tuple(docs))
        for key, document in docs.items():
            stored = persisted.get(key)
            expected = _fingerprint(document)
            if stored is not None and stored[1] == expected and _fingerprint(stored[2]) == expected:
                docs[key] = stored[2]
            elif document["units"] and self._projection_evidence is not None:
                self.maintain_projection(key)
        results = rank(docs, edges, query, semantic_assets=semantic_assets)
        binding = _fingerprint(("BE12-1", identity, asdict(replace(query, cursor=None)), state))

        def cursor_at(offset):
            signature = sign(self._cursor_key, f"{offset}.{binding}".encode(), "sha256").hex()
            return f"{offset}.{signature}"

        start = 0
        if query.cursor:
            start = int(query.cursor.split(".")[0])
            if not 0 < start < len(results) or not compare_digest(query.cursor, cursor_at(start)):
                raise A4Error("CURSOR_STALE")
        observe.authorize("a4.discover", "a4.catalog", scope)
        if self._search_identity(observe) != identity or _fingerprint(self._search_observation(observe, query)) != state:
            raise A4Error("CURSOR_STALE" if query.cursor else "UNAVAILABLE")
        observe.authorize("a4.discover", "a4.catalog", scope)
        end = start + query.limit
        page = results[start:end]
        for item in page:
            asset_id = item["asset_id"]
            observe.authorize("a4.discover", "a4.catalog", _scope(asset_id))
            self._read_access(observe, asset_id)
            if item["exact_reference"] is not None:
                observe.authorize("a4.context.summary", "a4.asset", _scope(asset_id))
                observe.authorize("a4.projection.read", "a4.asset", _scope(asset_id))
        return _bound({"items": page, "next_after": None, "next_cursor": cursor_at(end) if end < len(results) else None,
                       "completeness": "COMPLETE", "status": "MATCHES" if results else "NO_MATCH",
                       "ambiguous": ambiguous(results),
                       "evidence_completeness": "LIMITED" if any(item["matches_truncated"] for item in page)
                       else "COMPLETE"})

    def refresh_projection(self, asset_id):
        """Rebuild one asset using the composition's dedicated, scoped evidence."""
        if not asset_key(asset_id) or self._projection is None or self._projection_evidence is None:
            raise A4Error("UNAVAILABLE")
        observe = _Observation(self._access, self._projection_evidence(asset_id), timeout=PROJECTION_OBSERVATION_SECONDS)
        observe.authorize("a4.projection.read", "a4.asset", _scope(asset_id))
        self._read_access(observe, asset_id)
        for _ in range(3):
            previous = self._projection.read((asset_id,)).get(asset_id)
            event = observe.need(self._lifecycle.get_lifecycle, asset_id)
            if event is None:
                return "DRAFT"
            asset = observe.need(self._assets.get_asset, asset_id)
            if not self._supported(asset.snapshot.ref.kind):
                return "UNSUPPORTED"
            document = self._document(observe, asset, event, require_content=True)
            current_event = observe.need(self._lifecycle.get_lifecycle, asset_id)
            current_asset = observe.need(self._assets.get_asset, asset_id)
            if (event != current_event or asset.metadata_revision != current_asset.metadata_revision
                    or document != self._document(observe, current_asset, current_event, require_content=True)):
                continue
            fingerprint = _fingerprint(document) if document is not None else None
            if previous is not None and previous[1] == fingerprint and _fingerprint(previous[2]) == _fingerprint(document):
                return "UNCHANGED"
            if self._projection.compare_and_set(asset_id, previous[0] if previous else None, fingerprint, document):
                return "REFRESHED" if document is not None else "INVALIDATED"
        raise A4Error("UNAVAILABLE")

    def maintain_projection(self, asset_id):
        """Post-commit callback. Discover independently checks current authorities."""
        try:
            self.refresh_projection(asset_id)
        except Exception:
            _log.warning("A4 projection refresh deferred")

    def rebuild_projection(self, asset_ids):
        if type(asset_ids) is not tuple or len(asset_ids) > MAX_CANDIDATES or not all(map(asset_key, asset_ids)):
            raise A4Error("INVALID_REQUEST")
        return {key: self.refresh_projection(key) for key in sorted(set(asset_ids))}

    @staticmethod
    def _context_access(observe, asset_id, level, view):
        scope = _scope(asset_id)
        observe.authorize("a4.context.summary", "a4.asset", scope)
        if view is View.GOVERNANCE:
            observe.authorize("a4.context.governance", "a4.asset", scope)
        if level is not ContextLevel.SUMMARY:
            observe.authorize("a4.context.standard", "a4.asset", scope)
        if level is ContextLevel.EXECUTION_CONTEXT:
            observe.authorize("a4.context.execution_context", "a4.asset", scope)

    def _summary(self, observe, asset_id, level, view):
        self._context_access(observe, asset_id, level, view)
        self._read_access(observe, asset_id)
        asset = observe.need(self._assets.get_asset, asset_id)
        event = observe.need(self._lifecycle.get_lifecycle, asset_id)
        if asset.asset_id != asset_id:
            raise A4Error("UNAVAILABLE")
        self._check_binding(asset, event)
        if (view is View.CONSUMER or level is not ContextLevel.SUMMARY) and _state(event) is not Status.EFFECTIVE:
            raise AuthorizationDenied()

        owner = asset.responsibility.owner
        projected_owner = None
        if type(owner) is SubjectRef and observe.allows("a4.owner.read", "a4.asset", _scope(asset_id)):
            try:
                owner_scope = owner.scope()
            except AssetError:
                owner_scope = None
            if owner_scope and observe.allows("a4.owner.read", "a4.asset", _scope(asset_id), owner_scope):
                projected_owner = {"kind": owner.kind, "subject": owner.subject}
        ref = asset.snapshot.ref
        summary = {
            **_item(asset, event),
            "description": text(asset.metadata.description, 2000, optional=True),
            "professional_ref": {"domain": ref.domain, "object_id": ref.object_id},
            "version": None,
        }
        if event is not None:
            if not token(event.version.key.version):
                raise A4Error("UNAVAILABLE")
            version_field = "package_version" if ref.kind is AssetKind.B1_MODEL else "professional_version"
            summary["version"] = {
                version_field: event.version.key.version,
                "activation_revision": event.version.lifecycle_revision,
            }
        return event, summary, projected_owner

    def _professional(self, observe, version):
        ref = version.key.ref
        if ref.kind in B3_TYPES:
            row = self._knowledge(observe, version)
            return {"title": row.definition.name, "professional_domain": row.definition.domain,
                    "definition_digest": row.digest, "review_revision": version.review_revision,
                    "technical_validation": "PASSED"}
        if ref.kind in B2_TYPES:
            row = self._b2_snapshot(observe, version)
            return {"title": text(row.definition.name, 160), "professional_domain": row.definition.domain,
                    "definition_digest": row.digest, "review_revision": version.review_revision,
                    "technical_validation": row.validation}
        model = Model(ref.domain, ref.object_id)
        rows = observe.need(self._b1.catalog, (model,))
        if len(rows) != 1 or rows[0].get("key") != model:
            raise AuthorizationDenied()
        approval = observe.need(self._approvals.read_approval, version.key)
        if approval != (version.digest, version.review_revision, version.review_ref):
            raise AuthorizationDenied()
        return {"model_label": text(rows[0].get("label"), 160), "package_digest": version.digest,
                "technical_validation": "PASSED",
                "review_revision": version.review_revision}

    def _b2_snapshot(self, observe, version):
        key, revision = b2_version(version.key)
        row = observe.need(self._b2.get, key, revision=revision)
        approval = observe.need(self._approvals.read_approval, version.key)
        if row.key != key or row.revision != revision or row.digest != version.digest or approval != (
            version.digest, version.review_revision, version.review_ref
        ):
            raise AuthorizationDenied()
        return row

    def _knowledge(self, observe, version):
        kind, object_id, revision = b3_version(version.key)
        source = category_service(self._b3, self._b32, kind)
        row = observe.need(source.exact, object_id, revision, version.digest)
        approval = observe.need(self._approvals.knowledge_approval, kind, row)
        if approval != (version.digest, version.review_revision, version.review_ref):
            raise AuthorizationDenied()
        return row

    def _links(self, observe, asset_id):
        unavailable = {"visibility": "UNAVAILABLE", "items": []}
        if self._associations is None or not observe.allows("a4.associations.read", "a4.asset", _scope(asset_id)):
            return unavailable
        try:
            if self._projection is not None and self._search_sources is not None:
                permitted = self._candidate_ids(observe, View.CONSUMER)
                edges = observe.call(self._search_sources.read_direct, asset_id, limit=MAX_LINKS, target_ids=permitted)
            else:
                edges = observe.call(self._associations.read_direct, asset_id, limit=MAX_LINKS)
        except Exception:
            return unavailable
        if type(edges) is not tuple or len(edges) > MAX_LINKS:
            return unavailable

        visible = set()
        for edge in edges:
            if (type(edge) is not DirectAssociation or edge.source_asset_id != asset_id
                    or not asset_key(edge.target_asset_id) or edge.target_asset_id == asset_id
                    or type(edge.kind) is not AssociationKind):
                continue
            target = edge.target_asset_id
            edge_scope = f"a4/link/{asset_id}/{edge.kind.value}/{target}"
            try:
                observe.authorize("a4.associations.read", "a4.asset", _scope(asset_id), _scope(target), edge_scope)
                observe.authorize("a4.discover", "a4.catalog", _scope(target))
                self._read_access(observe, target)
                asset = observe.need(self._assets.get_asset, target)
                event = observe.need(self._lifecycle.get_lifecycle, target)
                self._check_binding(asset, event)
            except (AuthorizationDenied, A4Error):
                continue
            if asset.asset_id == target and _state(event) is Status.EFFECTIVE:
                try:
                    if (asset.snapshot.ref.kind in B2_TYPES or asset.snapshot.ref.kind in B3_TYPES
                            or self._search_sources is not None):
                        self._professional(observe, event.version)
                    visible.add((edge.kind.value, target))
                except (AuthorizationDenied, A4Error):
                    continue
        return {"visibility": "VISIBLE_ONLY",
                "items": [{"kind": kind, "target_asset_id": target} for kind, target in sorted(visible)]}

    def _execution(self, observe, version):
        if (version.key.ref.kind is not AssetKind.B1_MODEL or self._execution_references is None
                or self._compatibility is None):
            return None
        scope = _scope(version.asset_id)
        try:
            observe.authorize("a4.execution.references", "a4.asset", scope)
            candidate = observe.call(self._execution_references.read, version)
            if type(candidate) is not ExecutionCandidate or candidate.version != version:
                return None
            dep = candidate.dependency
            if (type(dep) is not ConsumerDependency or not dep.valid() or dep.resource != "be08.query"
                    or re.fullmatch(r"[a-f0-9]{64}", dep.revision) is None):
                return None
            dependency_scope = f"a4/dependency/{dep.resource}/{dep.object_id}/{dep.revision}"
            observe.authorize("a4.execution.references", "a4.asset", scope, dependency_scope)
            proof = observe.call(self._compatibility.proof_ref, dep, version)
            if type(proof) is not str or re.fullmatch(r"[A-Za-z0-9._-]{1,128}", proof) is None:
                return None
            call_id = candidate.evidence_id
            if not asset_key(call_id) or not observe.allows(
                "a4.execution.evidence", "a4.asset", scope, dependency_scope, f"be08/evidence/{call_id}",
            ):
                call_id = None
            config_ref = None
            if candidate.config_ref is not None:
                config_ref = {
                    "asset_id": candidate.config_ref.asset_id,
                    "mapping_id": candidate.config_ref.mapping_id,
                    "revision": candidate.config_ref.revision,
                    "digest": candidate.config_ref.digest,
                }
            return {"dependency": {"resource": dep.resource, "object_id": dep.object_id, "revision": dep.revision},
                    "compatibility_ref": proof, "evidence_id": call_id, "config_ref": config_ref}
        except Exception:
            return None

    def _exact_context(self, observe, asset_id, event, expected):
        if self._projection is None or self._search_sources is None:
            raise A4Error("UNAVAILABLE")
        if asset_id not in self._candidate_ids(observe, View.CONSUMER):
            raise AuthorizationDenied()
        observe.authorize("a4.discover", "a4.catalog", _scope(asset_id))
        observe.authorize("a4.projection.read", "a4.asset", _scope(asset_id))
        version = event.version
        if (version.key.version, version.digest, version.lifecycle_revision) != (
                expected.version, expected.digest, expected.activation_revision):
            raise AuthorizationDenied()
        self._professional(observe, version)
        result = asdict(expected)
        if expected.iri is not None:
            if version.key.ref.kind is not AssetKind.B1_MODEL:
                raise AuthorizationDenied()
            revision = observe.need(self._search_sources.exact_unit, version, expected.iri, expected.semantic_kind)
            if revision != expected.annotation_revision:
                raise AuthorizationDenied()
        return result

    def get_context(self, evidence, asset_id, *, level=ContextLevel.SUMMARY, view=View.CONSUMER, exact=None):
        if not asset_key(asset_id):
            raise AuthorizationDenied()
        if type(level) is not ContextLevel or type(view) is not View:
            raise A4Error("INVALID_REQUEST")
        if exact is not None and (type(exact) is not ExactReference or view is not View.CONSUMER):
            raise A4Error("INVALID_REQUEST")
        observe = _Observation(self._access, evidence)
        scoped = self._projection is not None and view is View.CONSUMER
        if scoped and asset_id not in self._candidate_ids(observe, view):
            raise AuthorizationDenied()
        event, summary, owner = self._summary(observe, asset_id, level, view)
        verify_summary = level is ContextLevel.SUMMARY and view is View.CONSUMER and (
            event.version.key.ref.kind in B2_TYPES or event.version.key.ref.kind in B3_TYPES
            or self._search_sources is not None
        )
        if verify_summary:
            professional = self._professional(observe, event.version)
        result = {"level": level.value, "asset": summary}
        if exact is not None:
            result["exact_reference"] = self._exact_context(observe, asset_id, event, exact)
        if level is not ContextLevel.SUMMARY:
            professional = self._professional(observe, event.version)
            links = self._links(observe, asset_id)
            references = self._execution(observe, event.version) if level is ContextLevel.EXECUTION_CONTEXT else None
            current_links = self._links(observe, asset_id)
            if current_links["visibility"] == "VISIBLE_ONLY":
                current_links["items"] = [item for item in current_links["items"] if item in links["items"]]
            if links["visibility"] == "UNAVAILABLE":
                current_links = links
            result.update(professional=professional, associations=current_links)
            if level is ContextLevel.EXECUTION_CONTEXT:
                current_references = self._execution(observe, event.version)
                if (references is None or current_references is None
                        or current_references["dependency"] != references["dependency"]
                        or current_references["compatibility_ref"] != references["compatibility_ref"]
                        or current_references["config_ref"] != references["config_ref"]):
                    references = None
                elif current_references["evidence_id"] != references["evidence_id"]:
                    references["evidence_id"] = None
                result["execution"] = {
                    "status": "COMPATIBLE" if references is not None else "NOT_READY",
                    "references": references,
                    "hint": "Revalidate authorization and exact dependencies at execution.",
                }
            if professional != self._professional(observe, event.version):
                raise A4Error("UNAVAILABLE")
        current_event, current_summary, current_owner = self._summary(observe, asset_id, level, view)
        if event != current_event or summary != current_summary:
            raise A4Error("UNAVAILABLE")
        if verify_summary and professional != self._professional(observe, event.version):
            raise A4Error("UNAVAILABLE")
        if exact is not None:
            self._exact_context(observe, asset_id, current_event, exact)
        if scoped and asset_id not in self._candidate_ids(observe, view):
            raise AuthorizationDenied()
        summary["owner"] = owner if owner == current_owner else None
        self._context_access(observe, asset_id, level, view)
        return _bound(result)

    def get_context_bundle(self, evidence, query):
        if type(query) not in (ContextQuery, ConsumerContextQuery):
            raise A4Error("INVALID_REQUEST")
        return assemble(self, _Observation, evidence, query)

    def search_projection(self, evidence, asset_id, *, after=None, limit=12):
        """Return an authorized source page for BE-12 without indexing caller data."""
        if not asset_key(asset_id):
            raise AuthorizationDenied()
        if (type(limit) is not int or not 1 <= limit <= 32
                or after is not None and (type(after) is not str or len(after) > 1024)):
            raise A4Error("INVALID_REQUEST")
        observe = _Observation(self._access, evidence, timeout=PROJECTION_OBSERVATION_SECONDS)
        scope = _scope(asset_id)
        observe.authorize("a4.projection.read", "a4.asset", scope)
        if self._search_sources is None:
            raise A4Error("UNAVAILABLE")
        event, summary, owner = self._summary(observe, asset_id, ContextLevel.SUMMARY, View.CONSUMER)
        professional = self._professional(observe, event.version)
        if event.version.key.ref.kind in B2_TYPES and after is not None:
            raise A4Error("INVALID_REQUEST")
        page = observe.need(self._search_sources.page, event.version, professional, after=after, limit=limit)
        links = observe.need(self._search_sources.relationships, event.version)
        if page != observe.need(self._search_sources.page, event.version, professional, after=after, limit=limit):
            raise A4Error("UNAVAILABLE")
        current_links = observe.need(self._search_sources.relationships, event.version) if links else ()
        links = [item for item in links if item in current_links]
        current = self._summary(observe, asset_id, ContextLevel.SUMMARY, View.CONSUMER)
        if current[:2] != (event, summary) or self._professional(observe, event.version) != professional:
            raise AuthorizationDenied()
        observe.authorize("a4.projection.read", "a4.asset", scope)
        observe.authorize("a4.context.summary", "a4.asset", scope)
        units, next_after = page
        return _bound({"asset": summary, "owner": owner if owner == current[2] else None,
                       "units": units, "next_after": next_after, "relationships": links})
