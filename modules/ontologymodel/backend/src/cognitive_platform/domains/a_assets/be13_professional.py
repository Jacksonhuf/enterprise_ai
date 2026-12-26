"""Compose B3.2, A6 and C1 through their public read boundaries."""

from dataclasses import dataclass
import re

from cognitive_platform.domains.b_cognition.b1_model import B1Error, Model, Version
from cognitive_platform.domains.b_cognition.b2_model import B1Reference, B2Error, B2Reference, Logic
from cognitive_platform.domains.b_cognition.b32_model import (
    B32Error, B3Reference, ReferenceUse, ResourceReference, SemanticReference, local_positions,
)
from cognitive_platform.domains.b_cognition.b32_service import professional_scope
from cognitive_platform.domains.c_resources.c1_model import C1Error
from cognitive_platform.shared.errors import AuthorizationDenied

from .a123_model import AssetError, AssetKind, B3_TYPES, ProfessionalRef, text
from .be11_professional import ProfessionalApprovals


def binding(target):
    if isinstance(target, (B1Reference, SemanticReference)):
        return ProfessionalRef(AssetKind.B1_MODEL, target.model, target.domain)
    if isinstance(target, B2Reference):
        return ProfessionalRef(AssetKind(("B2", target.kind)), target.object_id)
    if isinstance(target, B3Reference):
        kind = next(kind for kind, category in B3_TYPES.items() if category == target.kind)
        return ProfessionalRef(kind, target.object_id)
    if isinstance(target, ResourceReference):
        return ProfessionalRef(AssetKind.C1_RESOURCE, target.resource_id)
    raise AuthorizationDenied()


def b32_version(key):
    kind, object_id, revision = b3_version(key)
    if kind != "B3.2":
        raise AuthorizationDenied()
    return object_id, revision


def b3_version(key):
    ref = key.ref
    ref.validate()
    if (ref.kind not in B3_TYPES or type(key.version) is not str
            or re.fullmatch(r"[1-9][0-9]{0,18}", key.version) is None or int(key.version) >= 2**63):
        raise AuthorizationDenied()
    return B3_TYPES[ref.kind], ref.object_id, int(key.version)


def category_service(b3, b32, kind):
    if b3 is not None:
        return b3.for_kind(kind)
    if kind == "B3.2" and b32 is not None:
        return b32
    raise AuthorizationDenied()


@dataclass(frozen=True)
class MethodApproval:
    object_id: str
    revision: int
    digest: str
    review_revision: int
    evidence_ref: str


@dataclass(frozen=True)
class B3Approval:
    reference: B3Reference
    review_revision: int
    evidence_ref: str


@dataclass(frozen=True)
class ResourceEffectivity:
    reference: ResourceReference
    activation_revision: int


@dataclass(frozen=True)
class CompatibilityProof:
    declared: object
    effective: object
    evidence_ref: str


def _proof_token(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9._-]{1,128}", value) is not None


def _proof_revision(value):
    return type(value) is int and 0 < value < 2**64


class ReferenceReader:
    """Check draft references against the relevant professional authority and caller."""

    def __init__(self, *, b1, semantic, b2, c1, b3_category=None):
        self._b1, self._semantic, self._b2, self._c1 = b1, semantic, b2, c1
        self._b3_category = b3_category

    def resource(self, evidence, target, *, require_enabled=False):
        row = self._c1.describe_resource(evidence, target.resource_id,
                                         **({"require_enabled": True} if require_enabled else {}))
        if (row["resource_id"], row["kind"], row["revision"]) != (target.resource_id, target.kind, target.revision):
            raise AuthorizationDenied()
        return dict(row, title=text(row["title"], 160))

    def check_condition(self, evidence, basis):
        contract = self._b2.rule_contract(evidence, basis.rule)
        expression = contract.expression
        names = {node.name for node in (*(expression.applies or ()), *expression.decision) if not isinstance(node, Logic)}
        if (contract.reference != basis.rule or set(basis.inputs) != {item.name for item in expression.inputs}
                or not set(basis.evidence) <= names):
            raise B32Error("REFERENCE_UNAVAILABLE")

    def check(self, evidence, target):
        try:
            if isinstance(target, SemanticReference):
                unit = target.unit()
                if unit is None:
                    self._b1.read_search_index(evidence, Version(Model(target.domain, target.model), target.version),
                                               target.digest)
                elif target.annotation_revision is None:
                    self._semantic.unit(evidence, unit)
                elif self._semantic.exact_annotation(evidence, unit) != target.annotation_revision:
                    raise AuthorizationDenied()
            elif isinstance(target, B2Reference):
                if self._b2.get(evidence, target.key(), revision=target.revision).digest != target.digest:
                    raise AuthorizationDenied()
            elif isinstance(target, B3Reference):
                if self._b3_category is None:
                    raise AuthorizationDenied()
                row = self._b3_category(target.kind).exact(evidence, target.object_id, target.revision, target.digest)
                if target.local:
                    local_positions(row.definition, target.local)
            elif isinstance(target, ResourceReference):
                self.resource(evidence, target)
            else:
                raise AuthorizationDenied()
        except (B1Error, B2Error, C1Error) as error:
            raise B32Error("STORAGE_ERROR" if error.code == "STORAGE_ERROR" else "REFERENCE_UNAVAILABLE") from None


@dataclass(frozen=True)
class ResolvedReference:
    asset_id: str
    target: object
    activation_revision: int
    compatibility_ref: str | None = None
    resource: dict | None = None


class FormalReferences:
    def __init__(self, assets, effective, reader, *, resource_effectivity=None, compatibility=None):
        self._assets, self._effective, self._reader = assets, effective, reader
        self._resource_effectivity, self._compatibility = resource_effectivity, compatibility

    @property
    def supports_resources(self):
        return self._resource_effectivity is not None

    def current_resource(self, evidence, asset_id, resource_id):
        if not self.supports_resources:
            raise AuthorizationDenied()
        active = self._resource_effectivity.read(evidence, resource_id)
        if (type(active) is not ResourceEffectivity or type(active.reference) is not ResourceReference
                or active.reference.resource_id != resource_id):
            raise AuthorizationDenied()
        current = self.resolve(evidence, ReferenceUse(target=active.reference, mode="EXACT", purpose="A4 context"),
                               require_enabled=True)
        if current.asset_id != asset_id or current.activation_revision != active.activation_revision:
            raise AuthorizationDenied()
        return current

    def resolve(self, evidence, use: ReferenceUse, *, versions=None, require_enabled=False):
        target = use.target
        ref = binding(target)
        if isinstance(target, ResourceReference):
            if self._resource_effectivity is None:
                raise AuthorizationDenied()
            asset_id = self._assets.find_by_professional_ref(evidence, ref)
            if asset_id is None:
                raise AuthorizationDenied()
            active = self._resource_effectivity.read(evidence, target.resource_id)
            if (type(active) is not ResourceEffectivity or not _proof_revision(active.activation_revision)
                    or type(active.reference) is not ResourceReference or active.reference.resource_id != ref.object_id
                    or active.reference.kind != target.kind):
                raise AuthorizationDenied()
            compatibility = self._verify_compatibility(evidence, use, active.reference)
            resource = self._reader.resource(evidence, active.reference,
                                             **({"require_enabled": True} if require_enabled else {}))
            if self._resource_effectivity.read(evidence, target.resource_id) != active:
                raise AuthorizationDenied()
            return ResolvedReference(asset_id, active.reference, active.activation_revision, compatibility, resource)
        if versions is None:
            version = self._effective.resolve(evidence, ref)
        else:
            if ref not in versions:
                versions[ref] = self._effective.resolve(evidence, ref)
            version = versions[ref]
        actual, compatibility = self.match_version(evidence, use, version)
        if isinstance(actual, B3Reference) and actual.local:
            self._reader.check(evidence, actual)
        if isinstance(actual, SemanticReference) and actual.iri is not None:
            self._reader.check(evidence, actual)
        return ResolvedReference(version.asset_id, actual, version.lifecycle_revision, compatibility)

    def match_version(self, evidence, use, version):
        """Match a declaration to an effective version that the caller already verified."""
        target = use.target
        ref = binding(target)
        if version.key.ref != ref:
            raise AuthorizationDenied()
        if ref.kind is AssetKind.B1_MODEL:
            actual = target.model_copy(update={"version": version.key.version, "digest": version.digest})
        else:
            actual = target.model_copy(update={"revision": int(version.key.version), "digest": version.digest})
        return actual, self._verify_compatibility(evidence, use, actual)

    def _verify_compatibility(self, evidence, use, actual):
        if actual == use.target:
            return None
        if use.mode != "LATEST_COMPATIBLE" or self._compatibility is None:
            raise AuthorizationDenied()
        proof = self._compatibility.read(evidence, use.target, actual)
        if (type(proof) is not CompatibilityProof or proof.declared != use.target or proof.effective != actual
                or not _proof_token(proof.evidence_ref)):
            raise AuthorizationDenied()
        return proof.evidence_ref


class AnalysisApprovals(ProfessionalApprovals):
    def __init__(self, legacy, b2, b32=None, *, b32_reviews=None, formal=None, b2_reviews=None, b3=None, b3_reviews=None):
        super().__init__(legacy, b2, b2_reviews=b2_reviews)
        self._b32, self._reviews, self._formal = b32, b32_reviews, formal
        self._b3, self._b3_reviews = b3, b3_reviews

    def _category(self, kind):
        return category_service(self._b3, self._b32, kind)

    def scope(self, key):
        return professional_scope(*b3_version(key)) if key.ref.kind in B3_TYPES else super().scope(key)

    def read_approval(self, evidence, key):
        if key.ref.kind not in B3_TYPES:
            return super().read_approval(evidence, key)
        kind, object_id, revision = b3_version(key)
        row = self._category(kind).get(evidence, object_id, revision=revision)
        return self.knowledge_approval(evidence, kind, row)

    def knowledge_approval(self, evidence, kind, row):
        if getattr(row, "kind", "B3.2") != kind:
            raise AuthorizationDenied()
        if kind == "B3.2":
            return self.method_approval(evidence, row)
        reference = B3Reference(kind=kind, object_id=row.object_id, revision=row.revision, digest=row.digest)
        try:
            proof = self._b3_reviews.read(evidence, reference) if self._b3_reviews else None
        except Exception:
            proof = None
        if (type(proof) is not B3Approval or proof.reference != reference
                or not _proof_revision(proof.review_revision) or not _proof_token(proof.evidence_ref)):
            raise AssetError("B3_APPROVAL_UNVERIFIED")
        return row.digest, proof.review_revision, proof.evidence_ref

    def method_approval(self, evidence, row):
        try:
            proof = self._reviews.read(evidence, row.object_id, row.revision, row.digest) if self._reviews else None
        except Exception:
            proof = None
        if (type(proof) is not MethodApproval or (proof.object_id, proof.revision, proof.digest) !=
                (row.object_id, row.revision, row.digest) or not _proof_revision(proof.review_revision)
                or not _proof_token(proof.evidence_ref)):
            raise AssetError("B32_APPROVAL_UNVERIFIED")
        return row.digest, proof.review_revision, proof.evidence_ref

    def validate_activation(self, evidence, key, digest):
        seen, ancestors, resolved = set(), set(), {}

        def visit(reference):
            identity = (reference.kind, reference.object_id, reference.revision, reference.digest, reference.local)
            if identity in ancestors or len(seen) + len(ancestors) >= 64:
                raise AuthorizationDenied()
            if reference in seen:
                return
            ancestors.add(identity)
            service = self._category(reference.kind)
            kwargs = {"local": reference.local} if reference.local else {}
            for use in service.dependencies(evidence, reference.object_id, reference.revision, reference.digest, **kwargs):
                if use.necessity != "REQUIRED":
                    continue
                if self._formal is None:
                    raise AuthorizationDenied()
                selector = (use.target, use.mode)
                if selector not in resolved:
                    resolved[selector] = self._formal(evidence, use)
                if isinstance(use.target, B3Reference):
                    visit(resolved[selector].target)
            ancestors.remove(identity)
            seen.add(reference)

        kind, object_id, revision = b3_version(key)
        visit(B3Reference(kind=kind, object_id=object_id, revision=revision, digest=digest))
