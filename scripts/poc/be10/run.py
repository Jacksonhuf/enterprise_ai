"""Fixed synthetic C2 Ontop PoC. The prepare command is fully offline."""

import argparse
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path

from cognitive_platform.domains.a_assets.a5_model import (
    Anchor, Candidate, ClassItem, DataItem, DerivationInput, ObjectItem, RelationStructure, Resource, Snapshot,
)
from cognitive_platform.domains.a_assets.a5_validation import structure_digest
from cognitive_platform.domains.b_cognition.b1_model import Limits as PackageLimits, Member, package
from cognitive_platform.domains.c_resources.c2_dependencies import ConnectionRef, Observation
from cognitive_platform.domains.c_resources.c2_model import (
    Binding, C2Error, Dependencies, Limits, Query, QueryRequest, ResourceRef, RuntimeKey, Scope, digest,
)
from cognitive_platform.domains.c_resources.c2_obda import compile_config
from cognitive_platform.domains.c_resources.c2_ontop import Deployment, OntopAdapter
from cognitive_platform.domains.c_resources.c2_query import compile_query, normalize
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


KEY = RuntimeKey(asset_id="a" * 32, mapping_id="synthetic-mapping")
S1, S2, S3, S4 = tuple(f"urn:test:order/{number}" for number in range(1, 5))
LIMITS = Limits(timeout=5.0, rows=10, response_bytes=65_536, max_offset=20, scope_iris=10)
ENDPOINT = "http://127.0.0.1:18710/sparql"


def specimen():
    resource = Resource(resource_id="orders", source_id="s", revision=1, source_revision=1)
    contents = (
        ("a.ttl", b'@prefix owl: <http://www.w3.org/2002/07/owl#> . <urn:test:Order> a owl:Class . '
                  b'_:same <urn:test:label> "a" . <relative> <urn:test:label> "relative" .'),
        ("b.ttl", b'@prefix owl: <http://www.w3.org/2002/07/owl#> . '
                  b'@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> . '
                  b'@prefix xsd: <http://www.w3.org/2001/XMLSchema#> . '
                  b'<urn:test:flag> a owl:DatatypeProperty ; rdfs:domain <urn:test:Order> ; rdfs:range xsd:boolean . '
                  b'<urn:test:related> a owl:ObjectProperty ; rdfs:domain <urn:test:Order> ; rdfs:range <urn:test:Order> . '
                  b'_:same <urn:test:label> "b" .'),
    )
    package_members, checksum, _ = package([Member(name, data) for name, data in contents], PackageLimits())
    members = tuple((member.name, member.content, member.digest) for member in package_members)
    anchor = Anchor(domain="test", model="order", version="v1", digest=checksum)
    candidate = Candidate(name="Synthetic", kind="RELATIONAL", b1=anchor, resources=(resource,), items=(
        ClassItem(item_id="order", iri="urn:test:Order", resource_id="orders", keys=("id",),
                  template="urn:test:order/{id}"),
        DataItem(item_id="flag", iri="urn:test:flag", subject="order", column="flag",
                 datatype="boolean", conversion="INT01_BOOLEAN", equals=("status", "OPEN")),
        ObjectItem(item_id="related", iri="urn:test:related", subject="order", object="order",
                   via="orders", subject_columns=("id",), object_columns=("parent_id",)),
    ))
    relation = RelationStructure("s", 1, "orders", 1, "ecp_be10_facts", "orders",
                                 (("id", "integer"), ("parent_id", "integer"), ("flag", "integer"),
                                  ("status", "string")))
    structure = structure_digest({relation.resource_id: relation})
    snapshot = Snapshot(mapping_id=KEY.mapping_id, revision=1, candidate=candidate,
                        members=tuple((name, item_hash) for name, _, item_hash in members),
                        user="user", client="client", recorded_at="synthetic",
                        structure_digest=structure, diagnostics=())
    credential_ref = "TEST_CREDENTIAL_REFERENCE"
    dependencies = Dependencies(
        key=KEY, lifecycle_revision=1, review_revision=1, review_ref="review-1",
        model_domain="test", model_id="order", model_version="v1", model_digest=anchor.digest,
        mapping_revision=1, mapping_digest=digest(candidate.model_dump(mode="json")),
        mapping_approval_ref="mapping-1", structure_digest=structure, source_id="s", source_revision=1,
        resources=(ResourceRef(resource_id="orders", revision=1, availability_ref="availability-1"),),
        connection_digest=digest(("127.0.0.1", 3306, credential_ref)),
    )
    connection = ConnectionRef("s", 1, "127.0.0.1", 3306, credential_ref)
    return Observation(dependencies, DerivationInput(snapshot, (relation,), members), connection)


def cases():
    yield "rows-a", Query(object_item="order"), (S1, S2), (), ((S1,), (S2,))
    yield "rows-b", Query(object_item="order"), (S3, S4), (), ((S3,), (S4,))
    yield "flag-a", Query(object_item="order", field_item="flag"), (S1, S2), (), ((S1, "true"), (S2, "false"))
    yield "edge-a", Query(object_item="order", field_item="related"), (S1, S2), (S2,), ((S1, S2),)
    yield "count-b", Query(object_item="order", operation="COUNT"), (S3, S4), (), (("2",),)


def compiled_cases(config):
    for name, query, subjects, objects, expected in cases():
        context = SecurityContext(CallMode.DELEGATED, Principal(PrincipalKind.USER, f"fixture-{name}"),
                                  Principal(PrincipalKind.APPLICATION, "fixture"), "fixture")
        scope = Scope(QueryRequest(config=config.ref, call_id=name, query=query), context, "synthetic-scope",
                      datetime.now(UTC) + timedelta(minutes=1), subjects, objects)
        yield name, compile_query(config, query, scope, LIMITS), query.field_item == "related", expected


def prepare(directory, config):
    directory.mkdir()
    (directory / "mapping.obda").write_bytes(config.obda.encode())
    (directory / "ontology.ttl").write_bytes(config.ontology)
    (directory / "manifest.json").write_text(json.dumps({
        "kind": "SYNTHETIC_FIXTURE", "config": config.ref.model_dump(mode="json"),
        "obda_sha256": config.obda_digest, "ontology_sha256": config.ontology_digest,
    }, indent=2), encoding="utf-8")
    for name, query, _, _ in compiled_cases(config):
        (directory / f"{name}.rq").write_bytes((query.sparql + "\n").encode())


def probe(directory, config, connection, loaded_digest, ontop_version, instance_ref):
    if (loaded_digest != config.ref.digest
            or sha256((directory / "mapping.obda").read_bytes()).hexdigest() != config.obda_digest
            or sha256((directory / "ontology.ttl").read_bytes()).hexdigest() != config.ontology_digest):
        raise C2Error("POC_ARTIFACT_MISMATCH")
    # This resolver is local to the isolated synthetic experiment.
    binding = Binding(config=config.ref, validation_ref="synthetic-probe", instance_ref=instance_ref,
                      ontop_version=ontop_version, readonly_identity_ref="ecp_be10_ontop_ro",
                      scope_proof_ref="synthetic-scope-experiment")

    class FixtureDeployment:
        def resolve(self, actual, source):
            if actual.ref == config.ref and source == connection:
                return Deployment(binding, ENDPOINT, config.obda_digest, config.ontology_digest,
                                  config.dependencies.connection_digest)
            return None

    adapter = OntopAdapter(FixtureDeployment(), LIMITS)
    if adapter.validate(config, connection) != binding:
        raise C2Error("POC_BINDING_MISMATCH")
    counts = {}
    for name, query, edge, expected in compiled_cases(config):
        rows = normalize(adapter.execute(config, connection, binding, query, timeout=LIMITS.timeout), query, edge=edge)
        actual = tuple(tuple(row[column].value for column in query.columns) for row in rows)
        if actual != expected:
            raise C2Error(f"POC_RESULT_MISMATCH_{name}")
        counts[name] = len(rows)
    print(json.dumps({"status": "COMPONENT_RESULTS_MATCHED", "scope": "SYNTHETIC_FIXTURE",
                      "binding": binding.model_dump(mode="json"), "counts": counts}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare").add_argument("directory", type=Path)
    runner = commands.add_parser("probe")
    runner.add_argument("directory", type=Path)
    runner.add_argument("--loaded-bundle-digest", required=True)
    runner.add_argument("--ontop-version", required=True)
    runner.add_argument("--instance-ref", required=True)
    runner.add_argument("--approved-isolated-run", action="store_true", required=True)
    args = parser.parse_args()
    observation = specimen()
    config = compile_config(observation, 1)
    try:
        if args.command == "prepare":
            prepare(args.directory, config)
        else:
            probe(args.directory, config, observation.connection, args.loaded_bundle_digest,
                  args.ontop_version, args.instance_ref)
    except C2Error as exc:
        raise SystemExit(exc.code) from None


if __name__ == "__main__":
    main()
