"""Read B1, C1, and A5 through their public application services.

Given trusted evidence and a logical professional key, return a verified display
title, technical type, and source revision when the source exposes one.
"""

from typing import Protocol

from cognitive_platform.domains.b_cognition.b1_model import B1Error, Model
from cognitive_platform.domains.b_cognition.b2_model import B2Error, Key
from cognitive_platform.domains.b_cognition.b32_model import B32Error
from cognitive_platform.domains.c_resources.c1_model import C1Error
from cognitive_platform.shared.errors import AuthorizationDenied

from .a123_model import AssetError, AssetKind, B2_TYPES, B3_TYPES, ProfessionalRef, ProfessionalSnapshot, text
from .a5_model import A5Error
from .be13_professional import category_service


class ProfessionalReader(Protocol):
    def read(self, evidence: object, ref: ProfessionalRef) -> ProfessionalSnapshot: ...


class ProfessionalSources:
    def __init__(self, *, b1, c1, a5, b2=None, b32=None, b3=None):
        self._b1 = b1
        self._c1 = c1
        self._a5 = a5
        self._b2 = b2
        self._b32 = b32
        self._b3 = b3

    def read(self, evidence, ref):
        ref.validate()
        try:
            if ref.kind is AssetKind.B1_MODEL:
                return self._model(evidence, ref)
            if ref.kind is AssetKind.C1_RESOURCE:
                return self._resource(evidence, ref)
            if ref.kind in B2_TYPES:
                if self._b2 is None:
                    raise AuthorizationDenied()
                key = Key(kind=ref.kind.value[1], object_id=ref.object_id)
                row = self._b2.get(evidence, key)
                if row.key != key:
                    raise AuthorizationDenied()
                return ProfessionalSnapshot(ref, self._title(row.definition.name, ref), B2_TYPES[ref.kind], row.revision)
            if ref.kind in B3_TYPES:
                kind = B3_TYPES[ref.kind]
                row = category_service(self._b3, self._b32, kind).get(evidence, ref.object_id)
                if row.object_id != ref.object_id or getattr(row, "kind", "B3.2") != kind:
                    raise AuthorizationDenied()
                return ProfessionalSnapshot(ref, self._title(row.definition.name, ref), ref.kind.name, row.revision)
            return self._mapping(evidence, ref)
        except (B1Error, B2Error, B32Error, C1Error, A5Error) as failure:
            if failure.code != "STORAGE_ERROR":
                raise AuthorizationDenied() from None
        raise AssetError("SOURCE_UNAVAILABLE")

    @staticmethod
    def _title(value, ref):
        try:
            return text(value, 160)
        except AssetError:
            return ref.object_id

    def _model(self, evidence, ref):
        key = Model(ref.domain, ref.object_id)
        rows = self._b1.catalog(evidence, (key,))
        if len(rows) != 1 or rows[0]["key"] != key:
            raise AuthorizationDenied()
        return ProfessionalSnapshot(ref, self._title(rows[0]["label"], ref), "SEMANTIC_MODEL")

    def _resource(self, evidence, ref):
        row = self._c1.get_resource(evidence, ref.object_id)
        kind = row["kind"]
        if row["resource_id"] != ref.object_id or kind not in ("RELATIONAL", "GRAPH", "DOCUMENT"):
            raise AuthorizationDenied()
        return ProfessionalSnapshot(ref, self._title(row["title"], ref), kind, row["revision"])

    def _mapping(self, evidence, ref):
        snapshot = self._a5.get(evidence, ref.object_id)
        if snapshot.mapping_id != ref.object_id or snapshot.candidate.kind not in ("RELATIONAL", "PROPERTY_GRAPH"):
            raise AuthorizationDenied()
        return ProfessionalSnapshot(ref, self._title(snapshot.candidate.name, ref),
                                    f"{snapshot.candidate.kind}_MAPPING", snapshot.revision)
