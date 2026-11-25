"""Read A4 projections from the public asset, lifecycle, and professional APIs."""

import json
import re
from time import monotonic

from cognitive_platform.domains.b_cognition.b1_model import B1Error, Model
from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from .a123_model import AssetError, AssetKind, SubjectRef, text, token
from .a4_model import (
    A4Error, AssociationKind, ContextLevel, DirectAssociation, DiscoverQuery, ExecutionCandidate,
    MAX_CANDIDATES, MAX_LINKS, MAX_RESPONSE_BYTES, OBSERVATION_SECONDS, Status, View, asset_key,
)
from .a6_model import ConsumerDependency, LifecycleStatus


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


class _Observation:
    def __init__(self, access, evidence):
        self.access = access
        self.evidence = evidence
        self.deadline = monotonic() + OBSERVATION_SECONDS

    def call(self, read, *args, **kwargs):
        if monotonic() >= self.deadline:
            raise A4Error("UNAVAILABLE")
        try:
            return read(self.evidence, *args, **kwargs)
        finally:
            if monotonic() >= self.deadline:
                raise A4Error("UNAVAILABLE") from None

    def need(self, read, *args):
        try:
            return self.call(read, *args)
        except (A4Error, AuthorizationDenied):
            raise
        except (AssetError, B1Error) as error:
            if error.code in ("NOT_FOUND", "ASSET_UNAVAILABLE", "B1_APPROVAL_REQUIRED", "B1_VALIDATION_REQUIRED"):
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
                 associations=None, execution_references=None, compatibility=None):
        self._assets = assets
        self._lifecycle = lifecycle
        self._b1 = b1
        self._approvals = approvals
        self._access = access
        self._discovery_scope = discovery_scope
        self._associations = associations
        self._execution_references = execution_references
        self._compatibility = compatibility

    @staticmethod
    def _discover_action(view):
        return "a4.discover.governance" if view is View.GOVERNANCE else "a4.discover"

    @staticmethod
    def _read_access(observe, asset_id):
        observe.authorize("a123.read", "a123.asset", _scope(asset_id))
        observe.authorize("a6.read", "a6.lifecycle", _scope(asset_id))

    @staticmethod
    def _check_binding(asset, event):
        ref = asset.snapshot.ref
        ref.validate()
        if ref.kind is not AssetKind.B1_MODEL:
            raise AuthorizationDenied()
        if event is not None and (event.version.asset_id != asset.asset_id or event.version.key.ref != ref
                                  or type(event.status) is not LifecycleStatus):
            raise A4Error("UNAVAILABLE")

    def discover(self, evidence, query=DiscoverQuery()):
        if type(query) is not DiscoverQuery:
            raise A4Error("INVALID_REQUEST")
        observe = _Observation(self._access, evidence)
        action = self._discover_action(query.view)
        view_scope = f"a4/catalog/{query.view.value.lower()}"
        observe.authorize(action, "a4.catalog", view_scope)
        if self._discovery_scope is None:
            raise A4Error("UNAVAILABLE")
        candidates = observe.need(self._discovery_scope.asset_ids, query.view)
        if (type(candidates) is not tuple or len(candidates) > MAX_CANDIDATES
                or not all(asset_key(value) for value in candidates)):
            raise A4Error("UNAVAILABLE")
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
            if asset is None or asset.snapshot.ref.kind is not AssetKind.B1_MODEL or not _matches(asset, query):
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
            summary["version"] = {
                "package_version": event.version.key.version,
                "activation_revision": event.version.lifecycle_revision,
            }
        return event, summary, projected_owner

    def _professional(self, observe, version):
        ref = version.key.ref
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

    def _links(self, observe, asset_id):
        unavailable = {"visibility": "UNAVAILABLE", "items": []}
        if self._associations is None or not observe.allows("a4.associations.read", "a4.asset", _scope(asset_id)):
            return unavailable
        try:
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
                visible.add((edge.kind.value, target))
        return {"visibility": "VISIBLE_ONLY",
                "items": [{"kind": kind, "target_asset_id": target} for kind, target in sorted(visible)]}

    def _execution(self, observe, version):
        if self._execution_references is None or self._compatibility is None:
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
            return {"dependency": {"resource": dep.resource, "object_id": dep.object_id, "revision": dep.revision},
                    "compatibility_ref": proof, "evidence_id": call_id}
        except Exception:
            return None

    def get_context(self, evidence, asset_id, *, level=ContextLevel.SUMMARY, view=View.CONSUMER):
        if not asset_key(asset_id):
            raise AuthorizationDenied()
        if type(level) is not ContextLevel or type(view) is not View:
            raise A4Error("INVALID_REQUEST")
        observe = _Observation(self._access, evidence)
        event, summary, owner = self._summary(observe, asset_id, level, view)
        result = {"level": level.value, "asset": summary}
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
                        or current_references["compatibility_ref"] != references["compatibility_ref"]):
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
        summary["owner"] = owner if owner == current_owner else None
        self._context_access(observe, asset_id, level, view)
        return _bound(result)
