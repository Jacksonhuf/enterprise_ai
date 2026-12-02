from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
from time import monotonic

import pytest

from cognitive_platform.domains.b_cognition import b1_rdf
from cognitive_platform.domains.b_cognition.b1_model import B1Error, Limits, Member, Model, Version, package
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "b1"
SAMPLE = FIXTURES.parents[2] / "resources" / "ontology" / "B1_supply_chain_ontology_v1.1.ttl"
SOURCE = Model("orders", "order-model")
TARGET = Model("supply", "supply-model")
SOURCE_V1, SOURCE_V2, SOURCE_V3 = (Version(SOURCE, str(number)) for number in (1, 2, 3))
TARGET_V1, TARGET_V2 = (Version(TARGET, str(number)) for number in (1, 2))
ORDER = "urn:be03:orders:Order"
SUPPLIER = "urn:be03:supply:Supplier"
EVIDENCE = object()


def members(*names):
    return [Member(name, (FIXTURES / name).read_bytes()) for name in names]


def inspect(source, limits=Limits(), shape=None, key=SOURCE_V1):
    ordered, _, level = package(source, limits)
    return b1_rdf.inspect_version(key, ordered, level, limits, shape)


class _Identity:
    def authenticate(self, evidence):
        if evidence is EVIDENCE:
            return SecurityContext(CallMode.DIRECT, Principal(PrincipalKind.USER, "offline-user"), source="isolated")


class _Policy:
    def grant(self, principal, request):
        return Grant(principal, request.action, request.resource, request.scope)


class _MemoryStore:
    def __init__(self):
        self.models = {}
        self.versions = {}
        self.packages = {}
        self.fail_reference = False

    @contextmanager
    def transaction(self):
        pending = deepcopy(self)
        yield pending
        self.__dict__.update(pending.__dict__)

    def register(self, key, label):
        if any(key.domain == other.domain or key.model == other.model for other in self.models):
            raise B1Error("MODEL_CONFLICT")
        self.models[key] = {"key": key, "label": label}
        return self.models[key]

    def model(self, key, lock=False):
        return self.models.get(key)

    def list_versions(self, key, after, limit):
        return sorted(version.version for version in self.versions
                      if version.model == key and version.version > after)[:limit]

    def version(self, key, lock=False):
        return deepcopy(self.versions.get(key))

    def insert_package(self, key, digest, members, validation, index):
        stored_id = len(self.packages) + 1
        self.versions[key] = {"id": stored_id, "digest": digest, "validation": validation}
        self.packages[stored_id] = ([(member.name, member.content, member.digest) for member in members], index, {}, [], [])
        return stored_id

    def members(self, stored_id):
        return self.packages[stored_id][0]

    def browse(self, stored_id):
        return deepcopy(self.packages[stored_id][1])

    def browse_entity(self, stored_id, iri):
        return next((entity for entity in self.packages[stored_id][1]["entities"] if entity["iri"] == iri), None)

    def browse_page(self, stored_id, after, limit):
        entities = self.packages[stored_id][1]["entities"]
        return sorted((entity for entity in entities if entity["iri"] > after), key=lambda entity: entity["iri"])[:limit]

    def annotate(self, stored_id, iri, data):
        self.entity(stored_id, iri)
        history = self.packages[stored_id][2].setdefault(iri, [])
        revision = {"revision": len(history) + 1, **data}
        history.append(revision)
        return revision

    def annotation_history(self, stored_id, iri):
        return self.packages[stored_id][2].get(iri, [])

    def entity(self, stored_id, iri):
        return next(item for item in self.packages[stored_id][1]["entities"] if item["iri"] == iri)

    def review(self, stored_id, outcome, actors):
        records = self.reviews(stored_id)
        records.append({"revision": len(records) + 1, "outcome": outcome, "actors": actors})
        return records[-1]

    def reviews(self, stored_id):
        return self.packages[stored_id][3]

    def object_versions(self, stored_ids, iri):
        return [stored_id for stored_id in stored_ids if any(item["iri"] == iri and "CLASS" in item["kinds"]
                and not item["external_placeholder"] for item in self.packages[stored_id][1]["entities"])]

    def insert_reference(self, stored_id, source, relation, target, candidates):
        if self.fail_reference:
            raise B1Error("STORAGE_ERROR")
        self.packages[stored_id][4].append((source, relation, target, candidates))

    @staticmethod
    def reference(source, relation, target):
        return {"source_iri": source, "relation_iri": relation, "target_iri": target}

    def outgoing(self, stored_id, targets):
        results = []
        for source, relation, target, candidates in self.packages[stored_id][4]:
            bound = candidates[0] if len(candidates) == 1 and candidates[0] in targets else None
            status = "RESOLVED" if bound else "AMBIGUOUS" if len(candidates) > 1 and set(candidates) <= set(targets) else "UNRESOLVED"
            results.append({**self.reference(source, relation, target), "bound_id": bound, "status": status})
        return results

    def incoming(self, stored_id, iri, sources):
        return [{**self.reference(source, relation, target), "source_version_id": source_id, "status": "RESOLVED"}
                for source_id in sources for source, relation, target, candidates in self.packages[source_id][4]
                if target == iri and candidates == [stored_id]]

    def search(self, stored_ids, query, exact):
        results = []
        for stored_id in stored_ids:
            for item in self.packages[stored_id][1]["entities"]:
                if not self.object_versions((stored_id,), item["iri"]):
                    continue
                history = self.annotation_history(stored_id, item["iri"])
                texts = [item["iri"], *(label[0] for label in item["labels"])]
                if history:
                    texts.extend([history[-1]["name"], *history[-1]["aliases"]])
                if (query == item["iri"]) if exact else any(query in text.casefold() for text in texts):
                    results.append({"version_id": stored_id, **item})
        return results


@pytest.fixture
def application():
    store = _MemoryStore()
    service = B1Service(store, identity_provider=_Identity(), policy_provider=_Policy())
    service.register(EVIDENCE, SOURCE, "Order domain")
    service.register(EVIDENCE, TARGET, "Supply domain")
    return service, store


def test_u01_u02_u04_supply_chain_is_one_package_and_preserves_byte_hash(application):
    service, _ = application
    raw = SAMPLE.read_bytes()
    sample = Member("supply.ttl", raw)
    key = Version(TARGET, "1.1.0")
    validation, index = inspect([sample], key=key)
    assert [item["status"] for item in validation] == ["PASSED"] * 3 + ["NOT_APPLICABLE"]
    assert {"OPEN_EXTERNAL_ENTITY", "OPEN_STRUCTURE", "SQL_ONLY_PROPOSED_OPEN"} <= {
        item[2] for item in index["professional_open"] if item[0] == "MODELING_OPEN"}
    assert not any(item[0] == "VERSION_INFO_OPEN" for item in index["professional_open"])
    assert sample.digest == sha256(raw).hexdigest()
    service.import_package(EVIDENCE, key, [sample])
    assert service.read_package(EVIDENCE, key)["members"] == [(sample.name, raw, sample.digest)]
    assert [item["key"] for item in service.catalog(EVIDENCE, [TARGET, SOURCE])] == [TARGET, SOURCE]
    for duplicate in (Model(TARGET.domain, "other-model"), Model("other-domain", TARGET.model)):
        with pytest.raises(B1Error, match="MODEL_CONFLICT"):
            service.register(EVIDENCE, duplicate, "Duplicate")


def test_u01_u02_u06_multiple_members_extract_real_types_constraints_and_relations():
    parts = members("source.ttl", "relations.ttl")
    assert package(parts, Limits())[1] == package(parts[::-1], Limits())[1]
    assert package(parts, Limits())[1] != package([parts[0], Member(parts[1].name, parts[1].content + b"\r\n")], Limits())[1]
    _, index = inspect(parts)
    entities = {item["iri"]: item for item in index["entities"]}
    assert entities[ORDER]["kinds"] == ["CLASS"]
    assert entities[ORDER]["restrictions"][0][1:] == ["urn:be03:orders:uses", "http://www.w3.org/2002/07/owl#someValuesFrom", f"<{SUPPLIER}>"]
    assert entities["urn:be03:orders:code"]["kinds"] == ["DATATYPE_PROPERTY"]
    assert entities["urn:be03:orders:uses"]["kinds"] == ["OBJECT_PROPERTY"]
    assert [ORDER, "urn:be03:orders:uses", SUPPLIER] in index["external"]


@pytest.mark.parametrize("source,limits,code", [
    ([], Limits(), "MEMBER_COUNT"),
    ([Member("a.ttl", b"a"), Member("b.ttl", b"b")], Limits(members=1), "MEMBER_COUNT"),
    ([Member("a.ttl", b"a"), Member("A.ttl", b"b")], Limits(), "MEMBER_NAME"),
    ([Member("C:/a.ttl", b"a")], Limits(), "MEMBER_NAME"),
    ([Member("/a.ttl", b"a")], Limits(), "MEMBER_NAME"),
    ([Member("../a.ttl", b"a")], Limits(), "MEMBER_NAME"),
    ([Member("some\\a.ttl", b"a")], Limits(), "MEMBER_NAME"),
    ([Member("https://remote.invalid/a.ttl", b"a")], Limits(), "MEMBER_NAME"),
    ([Member("a.rdf", b"a")], Limits(), "MEMBER_NAME"),
    ([Member("a.ttl", b"\xff")], Limits(), "MEMBER_ENCODING"),
    ([Member("a.ttl", b"aa")], Limits(member_bytes=1), "MEMBER_BYTES"),
    ([Member("a.ttl", b"a"), Member("b.ttl", b"b")], Limits(package_bytes=1), "PACKAGE_BYTES"),
])
def test_u03_package_rejections(source, limits, code):
    with pytest.raises(B1Error) as failure:
        package(source, limits)
    assert failure.value.validation[0]["diagnostics"] == [code]


def test_u03_exact_limits_and_worker_triple_ceiling():
    member = Member("one.ttl", b"<urn:b1:s> <urn:b1:p> <urn:b1:o> .")
    length = len(member.content)
    assert inspect([member], Limits(members=1, member_bytes=length, package_bytes=length, triples=1))[1]["triples"] == 1
    with pytest.raises(B1Error) as failure:
        inspect([member, Member("two.ttl", member.content)], Limits(triples=1))
    assert failure.value.validation[1]["diagnostics"] == [["TRIPLE_LIMIT", "two.ttl"]]


def test_u03_prefix_expansion_has_a_separate_memory_budget():
    data = b"@prefix big: <https://example.invalid/" + b"a" * 500_000 + b"> .\n"
    data += b"big:s big:p " + b", ".join(f"big:o{number}".encode() for number in range(10)) + b" ."
    with pytest.raises(B1Error, match="VALIDATION_FAILED") as failure:
        inspect([Member("large-prefix.ttl", data)])
    assert failure.value.validation[1]["diagnostics"] == [["EXPANDED_TERM_BYTES_LIMIT", "large-prefix.ttl"]]


def test_u03_hard_timeout_reaps_a_child_even_before_it_reads_stdin():
    started = monotonic()
    with pytest.raises(TimeoutError):
        b1_rdf.run_worker([sys.executable, "-I", "-B", "-c", "from time import sleep; sleep(60)"], b"x" * 1_048_576, 0.25)
    assert monotonic() - started < 4
    with pytest.raises(B1Error, match="VALIDATION_BLOCKED") as failure:
        inspect(members("target.ttl"), Limits(timeout=0.001))
    assert failure.value.validation[1]["diagnostics"] == ["HARD_TIMEOUT"]


def test_u03_external_imports_are_metadata_and_worker_denies_external_io():
    data = (b"@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
            b"<urn:ont> a owl:Ontology ; owl:imports <https://example.invalid/no.ttl>, <file:///Z:/never-read.ttl> .")
    _, index = inspect([Member("imports.ttl", data)])
    assert index["imports"] == ["file:///Z:/never-read.ttl", "https://example.invalid/no.ttl"]
    assert index["triples"] == 3
    command = """import runpy, socket, sys
worker = runpy.run_path(sys.argv[1]); sys.addaudithook(worker['guard'])
for operation in (lambda: open(sys.argv[2], 'rb'), socket.socket):
    try:
        operation()
    except PermissionError as error:
        assert str(error) == 'B1_WORKER_IO_DENIED'
    else:
        raise AssertionError('worker did not deny IO')
print('guard-ok')"""
    worker = Path(b1_rdf.__file__).with_name("b1_worker.py")
    assert b1_rdf.run_worker([sys.executable, "-I", "-B", "-c", command, str(worker), str(FIXTURES / "target.ttl")],
                             b"", 5).strip() == b"guard-ok"


def test_u04_syntax_structural_error_and_version_info_open():
    with pytest.raises(B1Error) as syntax:
        inspect(members("invalid.ttl"))
    assert [item["status"] for item in syntax.value.validation] == ["PASSED", "FAILED", "NOT_RUN", "NOT_APPLICABLE"]
    assert syntax.value.validation[1]["diagnostics"][0][:2] == ["TURTLE_SYNTAX", "invalid.ttl"]
    structure = b"@prefix owl: <http://www.w3.org/2002/07/owl#> . <urn:bad> a owl:ObjectProperty, owl:DatatypeProperty ."
    with pytest.raises(B1Error) as structural:
        inspect([Member("bad.ttl", structure)])
    assert structural.value.validation[2]["diagnostics"] == ["CONFLICTING_PROPERTY_TYPES"]
    metadata = b"@prefix owl: <http://www.w3.org/2002/07/owl#> . <urn:ont> a owl:Ontology ; owl:versionInfo 'other' ."
    assert inspect([Member("meta.ttl", metadata)])[1]["professional_open"] == [["VERSION_INFO_OPEN", "urn:ont", "other"]]


def test_u04_applicable_shape_without_engine_is_blocked(monkeypatch):
    original = b1_rdf.run_worker

    def run_without_shacl(command, payload, timeout):
        wrapper = "import runpy,sys; sys.modules['pyshacl']=None; runpy.run_path(sys.argv[1],run_name='__main__')"
        return original([*command[:-1], "-c", wrapper, command[-1]], payload, timeout)

    monkeypatch.setattr(b1_rdf, "run_worker", run_without_shacl)
    shape = b"@prefix sh: <http://www.w3.org/ns/shacl#> . <urn:shape> a sh:NodeShape ."
    with pytest.raises(B1Error, match="VALIDATION_BLOCKED") as failure:
        inspect(members("target.ttl"), shape=shape)
    assert failure.value.validation[3]["diagnostics"] == ["SHACL_ENGINE_UNAVAILABLE"]
    assert failure.value.validation[3]["shape_digest"] == sha256(shape).hexdigest()


def test_u05_u06_idempotence_annotation_review_and_logical_rollback(application):
    service, store = application
    original = members("target.ttl")
    first = service.import_package(EVIDENCE, TARGET_V1, original)
    service.annotate(EVIDENCE, TARGET_V1, SUPPLIER, "Supplier standard", ["Vendor"], "Description")
    service.annotate(EVIDENCE, TARGET_V1, SUPPLIER, "Supplier v2", ["Partner"], "New description")
    service.record_review(EVIDENCE, TARGET_V1, "CHANGES_REQUESTED")
    repeated = service.import_package(EVIDENCE, TARGET_V1, original)
    assert repeated == {**first, "created": False}
    with pytest.raises(B1Error, match="VERSION_CONFLICT"):
        service.import_package(EVIDENCE, TARGET_V1, [Member(original[0].name, original[0].content + b"\n")])
    assert [item["revision"] for item in service.annotation_history(EVIDENCE, TARGET_V1, SUPPLIER)] == [1, 2]
    result = service.read_package(EVIDENCE, TARGET_V1)
    assert result["members"][0][1] == original[0].content
    assert result["technical_status"] == "CANDIDATE" and result["reviews"][0]["outcome"] == "CHANGES_REQUESTED"
    assert result["reviews"][0]["actors"] == {"user": sha256(b"offline-user").hexdigest()}
    source = members("source.ttl")
    service.import_package(EVIDENCE, SOURCE_V1, source)
    property_iri = "urn:be03:orders:code"
    service.annotate(EVIDENCE, SOURCE_V1, property_iri, "Order code", ["Code"], "Identifier")
    assert service.annotation_history(EVIDENCE, SOURCE_V1, property_iri)[0]["description"] == "Identifier"
    store.fail_reference = True
    with pytest.raises(B1Error, match="STORAGE_ERROR"):
        service.import_package(EVIDENCE, SOURCE_V2, members("source.ttl", "relations.ttl"), targets=(TARGET_V1,))
    with pytest.raises(B1Error, match="NOT_FOUND"):
        service.read_package(EVIDENCE, SOURCE_V2)
    assert service.read_package(EVIDENCE, SOURCE_V1)["members"][0][1] == source[0].content


def test_u07_u08_search_version_pinned_resolution_and_ambiguity(application):
    service, _ = application
    service.import_package(EVIDENCE, TARGET_V1, members("target.ttl"))
    service.import_package(EVIDENCE, SOURCE_V1, members("source.ttl"))
    assert service.outgoing(EVIDENCE, SOURCE_V1, targets=(TARGET_V1,)) == []
    parts = members("source.ttl", "relations.ttl")
    service.import_package(EVIDENCE, SOURCE_V2, parts, targets=(TARGET_V1,))
    service.import_package(EVIDENCE, TARGET_V2, members("target.ttl"))
    service.annotate(EVIDENCE, TARGET_V1, SUPPLIER, "Supplier", ["Vendor"], "Description")
    assert not service.annotation_history(EVIDENCE, TARGET_V2, SUPPLIER)
    assert [result["key"] for result in service.search(EVIDENCE, (SOURCE_V2, TARGET_V1, TARGET_V2), text="veNDoR")] == [TARGET_V1]
    assert [result["key"] for result in service.search(EVIDENCE, (SOURCE_V2, TARGET_V1, TARGET_V2), iri=SUPPLIER)] == [TARGET_V1, TARGET_V2]
    assert not service.import_package(EVIDENCE, SOURCE_V2, parts[::-1], targets=(TARGET_V2,))["created"]
    outgoing = service.outgoing(EVIDENCE, SOURCE_V2, targets=(TARGET_V1, TARGET_V2))
    assert {(item["target_iri"], item["target"], item["status"]) for item in outgoing} == {
        (SUPPLIER, TARGET_V1, "RESOLVED"), ("urn:be03:supply:Unknown", None, "UNRESOLVED")}
    assert {item["status"] for item in service.outgoing(EVIDENCE, SOURCE_V2, targets=(TARGET_V2,))} == {"UNRESOLVED"}
    assert service.incoming(EVIDENCE, TARGET_V1, SUPPLIER, sources=(SOURCE_V1, SOURCE_V2))[0]["source"] == SOURCE_V2
    assert not service.incoming(EVIDENCE, TARGET_V2, SUPPLIER, sources=(SOURCE_V2,))
    service.import_package(EVIDENCE, SOURCE_V3, parts, targets=(TARGET_V1, TARGET_V2))
    assert "AMBIGUOUS" in {item["status"] for item in service.outgoing(EVIDENCE, SOURCE_V3, targets=(TARGET_V1, TARGET_V2))}
    assert "AMBIGUOUS" not in {item["status"] for item in service.outgoing(EVIDENCE, SOURCE_V3, targets=(TARGET_V1,))}
