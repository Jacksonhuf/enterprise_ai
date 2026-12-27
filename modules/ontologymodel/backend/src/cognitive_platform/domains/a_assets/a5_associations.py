"""A5-owned ordinary relations with exact versioned endpoints."""

from hashlib import sha256
import re
from typing import Literal

from cognitive_platform.domains.b_cognition.b1_model import B1Error
from cognitive_platform.domains.b_cognition.b2_model import B1Reference
from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from .a123_model import AssetError, AssetKind
from .a4_model import MAX_DISCOVERY_IDS, asset_key
from .a5_model import A5Error, Digest, IRI, Record, Token


class Endpoint(Record):
    asset_id: Token
    version: Token
    digest: Digest
    iri: IRI | None = None
    semantic_kind: Literal["CLASS", "DATATYPE_PROPERTY", "OBJECT_PROPERTY"] | None = None


class OrdinaryAssociation(Record):
    kind: Literal["RELATED_TO", "SOURCE", "DEPENDS_ON"]
    source: Endpoint
    target: Endpoint

    @property
    def association_id(self):
        return sha256(self.model_dump_json().encode()).hexdigest()


def _asset_scope(asset):
    if not asset_key(asset):
        raise AuthorizationDenied()
    return f"a1/asset/{asset}"


def _scopes(edge):
    return (_asset_scope(edge.source.asset_id), _asset_scope(edge.target.asset_id),
            f"a5/association/{edge.association_id}")


class AssociationService:
    def __init__(self, repository, *, access, effective_versions, semantic):
        self._repository, self._access = repository, access
        self._effective, self._semantic = effective_versions, semantic

    def _allow(self, evidence, action, *scopes):
        self._access.authorize(evidence, AccessRequest(f"a5.association.{action}", "a5.association", frozenset(scopes)))

    def _endpoint(self, evidence, endpoint):
        if (endpoint.iri is None) != (endpoint.semantic_kind is None):
            raise A5Error("INVALID_ENDPOINT")
        try:
            current = self._effective.get(evidence, endpoint.asset_id)
        except AssetError as failure:
            if failure.code != "NOT_FOUND":
                raise A5Error("SOURCE_UNAVAILABLE") from None
            raise AuthorizationDenied() from None
        if (current.key.version, current.digest) != (endpoint.version, endpoint.digest):
            raise AuthorizationDenied()
        if endpoint.iri is not None:
            ref = current.key.ref
            if ref.kind is not AssetKind.B1_MODEL:
                raise A5Error("INVALID_ENDPOINT")
            semantic = B1Reference(domain=ref.domain, model=ref.object_id, version=endpoint.version,
                                   digest=endpoint.digest, iri=endpoint.iri, kind=endpoint.semantic_kind)
            try:
                self._semantic.unit(evidence, semantic)
            except B1Error as failure:
                if failure.code == "NOT_FOUND":
                    raise AuthorizationDenied() from None
                raise A5Error("SOURCE_UNAVAILABLE") from None

    def _check(self, evidence, action, edge):
        scopes = _scopes(edge)
        self._allow(evidence, action, *scopes)
        self._endpoint(evidence, edge.source)
        self._endpoint(evidence, edge.target)
        self._allow(evidence, action, *scopes)

    def add(self, evidence, edge):
        if type(edge) is not OrdinaryAssociation:
            raise A5Error("INVALID_ASSOCIATION")
        try:
            edge = OrdinaryAssociation.model_validate(edge)
        except ValueError:
            raise A5Error("INVALID_ASSOCIATION") from None
        if edge.source == edge.target:
            raise A5Error("INVALID_ASSOCIATION")
        self._check(evidence, "write", edge)
        try:
            with self._repository.transaction() as store:
                store.insert_association(edge)
        except A5Error as failure:
            if failure.code != "ALREADY_EXISTS":
                raise
            with self._repository.transaction(readonly=True) as store:
                if store.get_association(edge.association_id) != edge:
                    raise A5Error("WRITE_CONFLICT") from None
        self._allow(evidence, "write", *_scopes(edge))
        return edge.association_id

    def withdraw(self, evidence, association_id):
        if type(association_id) is not str or re.fullmatch(r"[0-9a-f]{64}", association_id) is None:
            raise AuthorizationDenied()
        self._allow(evidence, "withdraw", f"a5/association/{association_id}")
        with self._repository.transaction() as store:
            edge = store.get_association(association_id)
            if edge is None:
                raise AuthorizationDenied()
            self._allow(evidence, "withdraw", *_scopes(edge))
            store.withdraw_association(association_id)

    def outgoing(self, evidence, asset_id, *, limit=8, target_access=None):
        if type(limit) is not int or not 1 <= limit <= 32:
            raise A5Error("INVALID_INPUT")
        scope = _asset_scope(asset_id)
        self._allow(evidence, "read", scope)
        with self._repository.transaction(readonly=True) as store:
            candidates = store.outgoing_associations(asset_id)
        visible = []
        for edge in candidates:
            try:
                if target_access is not None:
                    target_access(edge)
                self._check(evidence, "read", edge)
            except AuthorizationDenied:
                continue
            visible.append(edge)
            if len(visible) == limit:
                break
        with self._repository.transaction(readonly=True) as store:
            current = tuple(edge for edge in visible if store.get_association(edge.association_id) == edge)
        result = []
        for edge in current:
            try:
                if target_access is not None:
                    target_access(edge)
                self._check(evidence, "read", edge)
            except AuthorizationDenied:
                continue
            result.append(edge)
        self._allow(evidence, "read", scope)
        return tuple(result)

    def active_for_discovery(self, evidence, asset_ids, *, check_access):
        """Return authorized active records. A4 checks exact endpoints against its verified view."""
        if type(asset_ids) is not tuple or len(asset_ids) > MAX_DISCOVERY_IDS or not all(map(asset_key, asset_ids)):
            raise A5Error("INVALID_INPUT")
        allowed = []
        for asset_id in asset_ids:
            try:
                self._allow(evidence, "read", _asset_scope(asset_id))
            except AuthorizationDenied:
                continue
            allowed.append(asset_id)
        if not allowed:
            return ()
        with self._repository.transaction(readonly=True) as store:
            rows = store.active_associations(tuple(allowed), target_ids=asset_ids)
        result = []
        for edge in rows:
            try:
                check_access(edge)
                self._allow(evidence, "read", *_scopes(edge))
            except AuthorizationDenied:
                continue
            result.append(edge)
            if len(result) > 128:
                raise A5Error("READ_LIMIT")
        return tuple(result)
