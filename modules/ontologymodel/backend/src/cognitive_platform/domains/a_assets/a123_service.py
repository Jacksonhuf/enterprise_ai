"""Manage A1 identities, A2 metadata, and A3 responsibility within the A domain.

Calls take trusted evidence and exact asset or professional keys. Updates require
an expected revision. Results include stable IDs, authorized records, or new revisions.
"""

from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
import re
from typing import Protocol
from uuid import uuid4

from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from .a123_model import (
    Actor, Asset, AssetError, AssetKind, B2_TYPES, B3_TYPES, COGNITION_CATEGORIES, DuplicateBinding, Metadata, ProfessionalRef,
    ProfessionalSnapshot, RegistrationPreview, Responsibility, ResponsibilityChange, SubjectRef,
    TECHNICAL_TYPES, text, token,
)
from .a123_sources import ProfessionalReader


class ResponsibilityDirectory(Protocol):
    def eligible(self, evidence: object, subject: SubjectRef) -> bool: ...


class _VerifiedIdentity:
    def __init__(self, evidence, context):
        self._evidence = evidence
        self._context = context

    def authenticate(self, evidence):
        return self._context if evidence is self._evidence else None


def _actor(context):
    try:
        user = sha256(context.user.subject.encode("utf-8")).hexdigest()
        if context.client is None:
            return Actor(user)
        client = sha256(context.client.subject.encode("utf-8")).hexdigest()
    except UnicodeError:
        raise AuthorizationDenied() from None
    return Actor(user, context.client.kind.value, client)


def _asset_scope(asset_id):
    if type(asset_id) is not str or re.fullmatch(r"[a-f0-9]{32}", asset_id) is None:
        raise AuthorizationDenied()
    return f"a1/asset/{asset_id}"


def _ref_scope(ref):
    if type(ref) is not ProfessionalRef:
        raise AuthorizationDenied()
    ref.validate()
    return ref.scope()


def _revision(value, *, minimum=1):
    if type(value) is not int or not minimum <= value < 2**64 - 1:
        raise AssetError("INVALID_REVISION")


def _facet(values, allowed):
    if type(values) is not tuple or len(values) > 16 or not all(token(value) and value in allowed for value in values):
        raise AssetError("INVALID_CLASSIFICATION")
    return tuple(sorted(set(values)))


def _require(asset):
    if asset is None:
        raise AssetError("NOT_FOUND")
    return asset


class AssetService:
    def __init__(self, repository, sources: ProfessionalReader, *, identity_provider=None, policy_provider=None,
                 directory: ResponsibilityDirectory | None = None, business_domains=(), tags=(),
                 projection_changed=None):
        self._repository = repository
        self._sources = sources
        self._identity = identity_provider
        self._policy = policy_provider
        self._directory = directory
        self._domains = frozenset(business_domains)
        self._tags = frozenset(tags)
        self._projection_changed = projection_changed

    def _call(self, evidence, resource):
        try:
            context = self._identity.authenticate(evidence) if self._identity is not None else None
        except Exception:
            context = None
        access = AccessControl(_VerifiedIdentity(evidence, context), self._policy)

        def authorize(action, *scopes):
            access.authorize(evidence, AccessRequest(action, resource, frozenset(scopes)))

        return authorize, context

    def _read_source(self, evidence, ref):
        failure = None
        try:
            snapshot = self._sources.read(evidence, ref)
        except AuthorizationDenied:
            failure = AuthorizationDenied()
        except Exception:
            failure = AssetError("SOURCE_UNAVAILABLE")
        if failure is not None:
            raise failure
        if type(snapshot) is not ProfessionalSnapshot or snapshot.ref != ref:
            raise AuthorizationDenied()
        if ref.kind is AssetKind.B1_MODEL:
            valid = snapshot.technical_type == "SEMANTIC_MODEL" and snapshot.source_revision is None
        else:
            types = {
                AssetKind.C1_RESOURCE: ("RELATIONAL", "GRAPH", "DOCUMENT"),
                AssetKind.A5_MAPPING: ("RELATIONAL_MAPPING", "PROPERTY_GRAPH_MAPPING"),
                **{kind: (kind.name,) for kind in B3_TYPES},
                **{kind: (name,) for kind, name in B2_TYPES.items()},
            }.get(ref.kind, ())
            valid = (snapshot.technical_type in types and type(snapshot.source_revision) is int
                     and 0 < snapshot.source_revision < 2**64)
        if not valid:
            raise AuthorizationDenied()
        return replace(snapshot, title=text(snapshot.title, 160))

    @staticmethod
    def _defaults(snapshot):
        domain = (snapshot.ref.domain,) if snapshot.ref.kind is AssetKind.B1_MODEL else ()
        category = (snapshot.ref.kind.value[0],) if (
            domain or snapshot.ref.kind in B2_TYPES or snapshot.ref.kind in B3_TYPES
        ) else ()
        return Metadata(snapshot.title, business_domains=domain, cognition_categories=category,
                        technical_types=(snapshot.technical_type,))

    def _validate_metadata(self, metadata, ref):
        if type(metadata) is not Metadata:
            raise AssetError("INVALID_INPUT")
        domains = self._domains | {ref.domain} if ref.kind is AssetKind.B1_MODEL else self._domains
        return Metadata(
            text(metadata.name, 160), text(metadata.description, 2000, optional=True),
            _facet(metadata.business_domains, domains), _facet(metadata.cognition_categories, COGNITION_CATEGORIES),
            _facet(metadata.technical_types, TECHNICAL_TYPES), _facet(metadata.tags, self._tags),
        )

    def _validate_responsibility(self, evidence, authorize, scope, responsibility):
        if type(responsibility) is not Responsibility or type(responsibility.owner) is not SubjectRef:
            raise AssetError("INVALID_SUBJECT")
        subjects = (responsibility.owner,)
        if responsibility.maintainer is not None:
            if type(responsibility.maintainer) is not SubjectRef:
                raise AssetError("INVALID_SUBJECT")
            subjects += (responsibility.maintainer,)
        authorize("a3.assign", scope, *(subject.scope() for subject in subjects))
        try:
            eligible = self._directory is not None and all(
                self._directory.eligible(evidence, subject) is True for subject in dict.fromkeys(subjects)
            )
        except Exception:
            eligible = False
        if not eligible:
            raise AuthorizationDenied()

    def _find(self, ref):
        with self._repository.transaction(readonly=True) as store:
            return store.find(ref)

    def _registration_source(self, evidence, authorize, ref):
        scope = _ref_scope(ref)
        authorize("a1.register", scope)
        authorize("a1.read", scope)
        return self._read_source(evidence, ref)

    def prepare_registration(self, evidence, ref):
        authorize, _ = self._call(evidence, "a1.binding")
        snapshot = self._registration_source(evidence, authorize, ref)
        asset_id = self._find(ref)
        return RegistrationPreview(self._defaults(snapshot), asset_id, ("owner",) if asset_id is None else ())

    def register_asset(self, evidence, ref, *, responsibility=None):
        authorize, context = self._call(evidence, "a1.binding")
        snapshot = self._registration_source(evidence, authorize, ref)
        existing = self._find(ref)
        if existing is not None:
            return existing
        if responsibility is None:
            raise AssetError("OWNER_REQUIRED")
        self._validate_responsibility(evidence, authorize, ref.scope(), responsibility)
        now = datetime.now(UTC)
        actor = _actor(context)
        asset = Asset(uuid4().hex, snapshot, now, now, actor, self._defaults(snapshot), responsibility)
        initial = ResponsibilityChange(1, None, responsibility, actor, now, "registration")
        try:
            with self._repository.transaction() as store:
                store.insert(asset, initial)
            return asset.asset_id
        except DuplicateBinding:
            # The failed write has rolled back. Read the winner in a new transaction.
            authorize("a1.read", ref.scope())
            existing = self._find(ref)
            if existing is not None:
                return existing
        raise AssetError("WRITE_CONFLICT")

    def find_by_professional_ref(self, evidence, ref):
        authorize, _ = self._call(evidence, "a1.binding")
        authorize("a1.read", _ref_scope(ref))
        return self._find(ref)

    def get_asset(self, evidence, asset_id):
        authorize, _ = self._call(evidence, "a123.asset")
        authorize("a123.read", _asset_scope(asset_id))
        with self._repository.transaction(readonly=True) as store:
            return _require(store.get(asset_id))

    def list_assets(self, evidence, asset_ids, *, kind=None, business_domain=None, cognition_category=None,
                    technical_type=None, tag=None):
        if type(asset_ids) not in (tuple, list) or not 1 <= len(asset_ids) <= 32:
            raise AuthorizationDenied()
        authorize, _ = self._call(evidence, "a123.asset")
        authorize("a123.read", *(_asset_scope(key) for key in asset_ids))
        if kind is not None and not isinstance(kind, AssetKind):
            raise AssetError("INVALID_CLASSIFICATION")
        if business_domain is not None and not token(business_domain):
            raise AssetError("INVALID_CLASSIFICATION")
        for value, allowed in ((cognition_category, COGNITION_CATEGORIES), (technical_type, TECHNICAL_TYPES),
                               (tag, self._tags)):
            if value is not None:
                _facet((value,), allowed)
        with self._repository.transaction(readonly=True) as store:
            rows = store.list_assets(tuple(dict.fromkeys(asset_ids)))
        return tuple(asset for asset in rows if (
            (kind is None or asset.snapshot.ref.kind is kind)
            and (business_domain is None or business_domain in asset.metadata.business_domains)
            and (cognition_category is None or cognition_category in asset.metadata.cognition_categories)
            and (technical_type is None or technical_type in asset.metadata.technical_types)
            and (tag is None or tag in asset.metadata.tags)
        ))

    def update_metadata(self, evidence, asset_id, metadata, *, expected_revision):
        authorize, _ = self._call(evidence, "a123.asset")
        authorize("a2.update", _asset_scope(asset_id))
        _revision(expected_revision)
        with self._repository.transaction() as store:
            asset = _require(store.get(asset_id))
            value = self._validate_metadata(metadata, asset.snapshot.ref)
            if not store.update_metadata(asset_id, value, expected_revision):
                raise AssetError("WRITE_CONFLICT")
        if self._projection_changed is not None:
            self._projection_changed(asset_id)
        return expected_revision + 1

    def update_responsibility(self, evidence, asset_id, responsibility, *, expected_revision, reason):
        authorize, context = self._call(evidence, "a123.asset")
        scope = _asset_scope(asset_id)
        authorize("a3.update", scope)
        _revision(expected_revision)
        reason = text(reason, 512)
        self._validate_responsibility(evidence, authorize, scope, responsibility)
        actor = _actor(context)
        with self._repository.transaction() as store:
            asset = _require(store.get(asset_id))
            if (asset.responsibility_revision != expected_revision
                    or not store.update_responsibility(asset_id, responsibility, expected_revision)):
                raise AssetError("WRITE_CONFLICT")
            change = ResponsibilityChange(expected_revision + 1, asset.responsibility, responsibility, actor,
                                          datetime.now(UTC), reason)
            store.append_history(asset_id, change)
        return change.revision

    def responsibility_history(self, evidence, asset_id, *, after_revision=0, limit=50):
        authorize, _ = self._call(evidence, "a123.asset")
        authorize("a3.history", _asset_scope(asset_id))
        _revision(after_revision, minimum=0)
        if type(limit) is not int or not 1 <= limit <= 100:
            raise AssetError("INVALID_INPUT")
        with self._repository.transaction(readonly=True) as store:
            return store.history(asset_id, after_revision, limit)

    def refresh_professional_snapshot(self, evidence, asset_id, *, expected_revision):
        authorize, _ = self._call(evidence, "a123.asset")
        authorize("a1.refresh", _asset_scope(asset_id))
        _revision(expected_revision)
        with self._repository.transaction(readonly=True) as store:
            asset = _require(store.get(asset_id))
        if asset.snapshot_revision != expected_revision:
            raise AssetError("WRITE_CONFLICT")
        snapshot = self._read_source(evidence, asset.snapshot.ref)
        with self._repository.transaction() as store:
            if not store.update_snapshot(asset_id, snapshot, datetime.now(UTC), expected_revision):
                raise AssetError("WRITE_CONFLICT")
        return expected_revision + 1
