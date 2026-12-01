"""A1/B1 HTTP adapter. The host supplies verified request evidence."""

from base64 import b64decode
from dataclasses import dataclass
import json
from typing import Annotated, Callable, Literal

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from cognitive_platform.domains.a_assets.a123_model import AssetError, AssetKind, ProfessionalRef, Responsibility, SubjectRef
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.b_cognition.b1_model import B1Error, Limits, Member, Model, Version
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.shared.errors import AuthorizationDenied

router = APIRouter(tags=["A1", "B1"])
MAX_BODY = 3 * 1024 * 1024
LIMITS = Limits()


@dataclass(frozen=True, repr=False)
class AuthoringRequest:
    assets: AssetService
    models: B1Service
    evidence: object
    model_scope: Callable[[object], tuple[Model, ...]] | None = None


def authoring_request() -> AuthoringRequest | None:
    """The trusted host binds A1/B1 services and per-request evidence here."""
    return None


def bind_authoring(app: FastAPI, *, assets: AssetService, models: B1Service, verify_bearer, model_scope=None):
    """Use the host verifier to construct evidence accepted by the domain services."""
    def trusted(request: Request) -> AuthoringRequest:
        values = request.headers.getlist("authorization")
        if len(values) != 1 or not values[0].startswith("Bearer ") or not values[0][7:]:
            return AuthoringRequest(assets, models, None)
        try:
            evidence = verify_bearer(values[0][7:])
        except AuthorizationDenied:
            evidence = None
        return AuthoringRequest(assets, models, evidence, model_scope)

    app.dependency_overrides[authoring_request] = trusted


Trusted = Annotated[AuthoringRequest | None, Depends(authoring_request)]


class StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Reference(StrictBody):
    kind: str = Field(max_length=20)
    object_id: str = Field(min_length=1, max_length=64)
    domain: str = Field(default="", max_length=64)


class Owner(StrictBody):
    kind: str = Field(pattern=r"^(USER|GROUP)$")
    subject: str = Field(min_length=1, max_length=160)


class Registration(StrictBody):
    professional_ref: Reference
    owner: Owner


class PackageMember(StrictBody):
    name: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]*\.ttl$")
    content_base64: str = Field(min_length=1, max_length=4 * ((LIMITS.member_bytes + 2) // 3))


class VersionSelector(StrictBody):
    domain: str = Field(min_length=1, max_length=64)
    model: str = Field(min_length=1, max_length=64)
    version: str = Field(min_length=1, max_length=64)

    def key(self):
        return Version(Model(self.domain, self.model), self.version)


class ModelImport(StrictBody):
    domain: str = Field(min_length=1, max_length=64)
    model: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=160)
    version: str = Field(min_length=1, max_length=64)
    members: list[PackageMember] = Field(min_length=1, max_length=LIMITS.members)
    targets: list[VersionSelector] = Field(default_factory=list, max_length=31)


def respond(body, status=200):
    return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


def register(services, data):
    raw = data.professional_ref
    try:
        ref = ProfessionalRef(AssetKind[raw.kind], raw.object_id, raw.domain)
    except KeyError:
        raise ValueError("invalid asset kind") from None
    owner = Responsibility(SubjectRef(data.owner.kind, data.owner.subject))
    return {"asset_id": services.assets.register_asset(services.evidence, ref, responsibility=owner)}


def import_model(services, data):
    model = Model(data.domain, data.model)
    version = Version(model, data.version)
    members = [Member(member.name, b64decode(member.content_base64, validate=True)) for member in data.members]
    if not version.valid() or any(len(m.content) > LIMITS.member_bytes for m in members) or (
        sum(len(m.content) for m in members) > LIMITS.package_bytes
    ):
        raise ValueError("invalid package limits")
    targets = tuple(target.key() for target in data.targets)
    if any(not key.valid() or key.model.domain == model.domain for key in targets):
        raise ValueError("invalid reference target")
    label = data.name.strip()
    if not label:
        raise ValueError("missing model name")
    try:
        services.models.register(services.evidence, model, label)
    except B1Error as error:
        if error.code != "MODEL_CONFLICT" or services.models.catalog(services.evidence, (model,)) != [
            {"key": model, "label": label}
        ]:
            raise
    imported = services.models.import_package(services.evidence, version, members, targets=targets)
    return {"domain": model.domain, "model": model.model, "version": version.version, "created": imported["created"],
            "digest": imported["digest"], "validation": imported["validation"], "technical_status": "CANDIDATE"}


async def dispatch(request, trusted, schema, operation):
    if trusted is None:
        return respond({"error": {"code": "UNAVAILABLE"}}, 503)
    if trusted.evidence is None:
        return respond({"error": {"code": "AUTHENTICATION_REQUIRED"}}, 401)
    try:
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_BODY:
                return respond({"error": {"code": "PAYLOAD_TOO_LARGE"}}, 413)
            raw.extend(chunk)
        data = schema.model_validate(json.loads(raw))
        return respond(await run_in_threadpool(operation, trusted, data))
    except (ValidationError, ValueError):
        return respond({"error": {"code": "INVALID_REQUEST"}}, 400)
    except AuthorizationDenied:
        return respond({"error": {"code": "AUTHORIZATION_DENIED"}}, 403)
    except (AssetError, B1Error) as error:
        code = error.code
        status = (503 if code in {"STORAGE_ERROR", "SOURCE_UNAVAILABLE", "UNAVAILABLE"} else
                  409 if code.endswith("CONFLICT") else 404 if code.endswith("NOT_FOUND") else 422)
        details = {"validation": error.validation} if isinstance(error, B1Error) and error.validation else {}
        return respond({"error": {"code": code}, **details}, status)


@router.post("/api/a1/assets")
async def register_asset(request: Request, trusted: Trusted):
    return await dispatch(request, trusted, Registration, register)


@router.post("/api/b1/model-imports")
async def import_ontology(request: Request, trusted: Trusted):
    return await dispatch(request, trusted, ModelImport, import_model)

class VersionLookup(VersionSelector):
    after: str = Field(default="", max_length=1024)
    iri: str | None = Field(default=None, min_length=1, max_length=1024)


def browse_version(services, data):
    key = data.key()
    if data.iri is not None:
        if data.after:
            raise ValueError("entity and pagination are mutually exclusive")
        return {"entity": services.models.browse_entity(services.evidence, key, data.iri)}
    page = services.models.browse_page(services.evidence, key, after=data.after)
    return {**page, "technical_status": "CANDIDATE"}


@router.post("/api/b1/version-browser")
async def browse_ontology(request: Request, trusted: Trusted):
    return await dispatch(request, trusted, VersionLookup, browse_version)


class ModelVersions(StrictBody):
    domain: str = Field(min_length=1, max_length=64)
    model: str = Field(min_length=1, max_length=64)
    after: str = Field(default="", max_length=64)


def list_versions(services, data):
    return services.models.list_versions(services.evidence, Model(data.domain, data.model), after=data.after)


@router.post("/api/b1/model-versions")
async def list_model_versions(request: Request, trusted: Trusted):
    return await dispatch(request, trusted, ModelVersions, list_versions)

class ReferenceLookup(VersionSelector):
    direction: Literal["outgoing", "incoming"]
    other: VersionSelector | None = None
    iri: str | None = Field(default=None, min_length=1, max_length=1024)


def version_reference(key):
    return {"domain": key.model.domain, "model": key.model.model, "version": key.version} if key else None


def browse_references(services, data):
    key = data.key()
    other = data.other.key() if data.other else None
    if data.direction == "incoming":
        if other is None or data.iri is None:
            raise ValueError("incoming references require source version and target IRI")
        rows = services.models.incoming(services.evidence, key, data.iri, sources=(other,))
    else:
        rows = services.models.outgoing(services.evidence, key, targets=(other,) if other else ())
        if data.iri:
            rows = [row for row in rows if row["source_iri"] == data.iri]
    return {"items": [{**row, "source": version_reference(row["source"]),
                       "target": version_reference(row["target"])} for row in rows[:100]],
            "truncated": len(rows) > 100}


@router.post("/api/b1/version-references")
async def get_version_references(request: Request, trusted: Trusted):
    return await dispatch(request, trusted, ReferenceLookup, browse_references)


class GraphLookup(VersionSelector):
    query: str = Field(default="", max_length=160)


def graph_overview(services, data):
    graph = services.models.browse(services.evidence, data.key())
    classes = {row["iri"]: row for row in graph["entities"] if "CLASS" in row["kinds"]}
    query = data.query.strip().casefold()
    matches = []
    for iri, row in classes.items():
        name = (row.get("annotation") or {}).get("name") or next((label[0] for label in row["labels"]), iri)
        if query in iri.casefold() or query in name.casefold():
            matches.append({"iri": iri, "name": name[:160], "external": row["external_placeholder"]})
    nodes = matches[:60]
    visible = {node["iri"] for node in nodes}
    edges = {(iri, "rdfs:subClassOf", parent, "DECLARED")
             for iri in visible for parent in classes[iri]["superclasses"] if parent in visible}
    properties = {row["iri"]: row for row in graph["entities"] if "OBJECT_PROPERTY" in row["kinds"]}
    for source, relation, target in graph["relations"]:
        prop = properties.get(relation)
        if (source in visible and target in visible and prop
                and len(prop["domains"]) == 1 and len(prop["ranges"]) == 1):
            edges.add((source, relation, target, "PROJECTION"))
    connections = [{"source": source, "predicate": predicate, "target": target, "kind": kind}
                   for source, predicate, target, kind in sorted(edges)[:120]]
    return {"nodes": nodes, "edges": connections, "total_classes": len(classes),
            "matched_classes": len(matches), "matched_edges": len(edges)}


@router.post("/api/b1/version-graph")
async def get_version_graph(request: Request, trusted: Trusted):
    return await dispatch(request, trusted, GraphLookup, graph_overview)

class ModelDiscovery(StrictBody):
    query: str = Field(default="", max_length=160)
    after: str = Field(default="", max_length=64)


def discover_models(services, data):
    if services.model_scope is None:
        raise B1Error("UNAVAILABLE")
    try:
        candidates = services.model_scope(services.evidence)
    except AuthorizationDenied:
        raise
    except Exception:
        raise B1Error("UNAVAILABLE") from None
    return services.models.discover_models(services.evidence, candidates, query=data.query, after=data.after)


@router.post("/api/b1/model-discovery")
async def discover_ontology_models(request: Request, trusted: Trusted):
    return await dispatch(request, trusted, ModelDiscovery, discover_models)


class VersionComparison(VersionSelector):
    compare_to: str = Field(min_length=1, max_length=64)
    export_batch: bool = False
    action: Literal["", "ADDED", "REMOVED", "CHANGED"] = ""
    change_type: Literal["", "ENTITY", "RELATION"] = ""
    query: str = Field(default="", max_length=160)
    iri: str | None = Field(default=None, min_length=1, max_length=1024)
    offset: int = Field(default=0, ge=0, le=100_000)


def compare_ontology_versions(services, data):
    baseline = data.key()
    target = Version(baseline.model, data.compare_to)
    return services.models.compare_versions(services.evidence, baseline, target, offset=data.offset, iri=data.iri,
                                            action=data.action, query=data.query, change_type=data.change_type,
                                            export_batch=data.export_batch)


@router.post("/api/b1/version-comparison")
async def get_version_comparison(request: Request, trusted: Trusted):
    return await dispatch(request, trusted, VersionComparison, compare_ontology_versions)
