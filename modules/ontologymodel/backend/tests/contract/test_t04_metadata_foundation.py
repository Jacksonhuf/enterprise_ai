import json
from io import StringIO
from unittest.mock import MagicMock

import pytest

from backend.tests.fixtures.abc_val import B1Store, MetadataStore, OWNER, Security
from backend.tests.unit.test_be06_a123_service import MemoryRepository as AssetStore
from backend.tests.unit.test_be07_a6_service import MemoryRepository as LifecycleStore
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a6_service import B1LifecycleAdapter, LifecycleService
from cognitive_platform.domains.b_cognition.b1_model import B1Error, Member, Model, Version
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.c_resources.c1_model import DataSource
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.initialization.supply_chain import local_02_foundation as foundation
from scripts.initialization.supply_chain.initialize import ROOT, load
from scripts.initialization.supply_chain.metadata.calls import c1_graph, c1_relational


def test_default_reports_candidates_without_opening_mysql(monkeypatch, capsys):
    connect = MagicMock(side_effect=AssertionError("dry-run opened MySQL"))
    monkeypatch.setattr(foundation.mysql.connector, "connect", connect)

    assert foundation.main([]) == 0

    result = json.loads(capsys.readouterr().out)
    assert result["b1"]["version"] == "1.2.0"
    assert result["b1"]["package_sha256"] == "00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b"
    assert result["c1"]["relational"]["schema"] == "cognitive_platform_data"
    assert result["c1"]["graph"]["database"] is None
    assert result["b1"]["registration"] == result["c1"]["registration"] == "NOT_RUN"
    assert result["management"]["owning_service_readback"] == "NOT_RUN"
    connect.assert_not_called()


def test_explicit_verification_rejects_noninteractive_credentials(monkeypatch, capsys):
    monkeypatch.setattr(foundation.sys, "stdin", StringIO())
    connect = MagicMock()
    monkeypatch.setattr(foundation.mysql.connector, "connect", connect)

    with pytest.raises(SystemExit) as error:
        foundation.main(["verify-management", "--mysql-user", "local-reader",
                         "--confirm-current-user", "local-reader@localhost"])

    assert error.value.code == 2
    assert "hidden credential entry" in capsys.readouterr().err
    connect.assert_not_called()


@pytest.mark.parametrize(("index", "value"), [
    (0, "ffffffffffff"), (1, 3307), (2, 0), (3, "cognitive_platform_data"), (4, "other@localhost"),
])
def test_schema_read_stops_on_unexpected_target_or_effective_account(monkeypatch, index, value):
    target = foundation.load("validation/LOCAL-01_SCOPE.json")["mysql"]
    actual = [target["expected_historical_uuid_sha256_prefix"], 3306, 1, "cognitive_platform_metadata",
              "inspector@localhost"]
    actual[index] = value
    sql_query = MagicMock(return_value=[tuple(actual)])
    check_schema = MagicMock()
    monkeypatch.setattr(foundation, "query", sql_query)
    monkeypatch.setattr(foundation, "verify_management", check_schema)

    with pytest.raises(ValueError, match="authenticated account differs"):
        foundation.read_management(MagicMock(), target, "inspector@localhost", "")

    assert sql_query.call_count == 1
    check_schema.assert_not_called()


def test_local_b1_package_to_candidate_asset_with_delegated_test_policy():
    release = load("package/manifest.json")
    ontology, manifest = release["ontology"], release["evidence"]["model"]
    model = Model(ontology["domain"], ontology["model"])
    version = Version(model, ontology["version"])
    ref = ProfessionalRef(AssetKind.B1_MODEL, model.model, model.domain)
    name = manifest["member"]
    member = Member(name, (ROOT / "package" / "ontology" / name).read_bytes())
    security = Security()
    evidence = security.evidence["operator"]
    security.allowed_scopes.update({model.scope(), version.scope(), ref.scope()})
    providers = {"identity_provider": security, "policy_provider": security}
    b1 = B1Service(B1Store(), **providers)
    directory = MagicMock()
    directory.eligible.side_effect = lambda supplied, subject: supplied is evidence and subject == OWNER
    assets = AssetService(AssetStore(), ProfessionalSources(b1=b1, c1=None, a5=None),
                          directory=directory, **providers)
    lifecycle = LifecycleService(LifecycleStore(), assets, B1LifecycleAdapter(b1), **providers)

    b1.register(evidence, model, "供应链业务语义候选")
    with pytest.raises(AuthorizationDenied):
        b1.import_package(security.evidence["vip"], version, (member,))
    imported = b1.import_package(evidence, version, (member,))
    assert imported["created"] is True and imported["digest"] == manifest["package_sha256"]
    assert b1.import_package(evidence, version, (member,))["created"] is False
    with pytest.raises(B1Error, match="VERSION_CONFLICT"):
        b1.import_package(evidence, version, (Member(name, member.content + b"\n"),))
    assert b1.read_package(evidence, version)["members"] == [(name, member.content, manifest["member_sha256"])]

    asset_id = assets.register_asset(evidence, ref, responsibility=Responsibility(OWNER))
    assert assets.find_by_professional_ref(evidence, ref) == assets.register_asset(evidence, ref) == asset_id
    security.allowed_scopes.add(f"a1/asset/{asset_id}")
    assert lifecycle.get_lifecycle(evidence, asset_id) is None


def test_local_c1_candidates_keep_declared_origins_and_require_application_grant():
    catalog = {row["key"]: row for row in load("package/metadata/resources.json")["resources"]}
    relation, graph = catalog["facts.work_center_shifts"], catalog["graph.supply-chain"]
    batch = load("package/manifest.json")["observation"]["batch"]
    security = Security()
    evidence = security.evidence["operator"]
    store = MetadataStore()
    c1 = C1Service(store, identity_provider=security, policy_provider=security)
    sources = (DataSource("erp", "MYSQL", "ERP source", "127.0.0.1", 3306),
               DataSource("facts", "MYSQL", "Facts", "127.0.0.1", 3306),
               DataSource("graph", "NEO4J", "Graph", "127.0.0.1", 7687))
    security.allowed_scopes.update(f"c1/source/{source.source_id}" for source in sources)
    for source in sources:
        assert c1.register_source(evidence, source) == c1.get_source(evidence, source.source_id)["revision"] == 1

    origin_keys = set(relation["origins"]) | set(graph["origins"])
    origin_ids = {key: (key.replace(".", "-"), batch) for key in sorted(origin_keys)}
    for key, (resource_id, _) in origin_ids.items():
        origin = c1_relational(catalog[key], resource_id=resource_id, source_id="erp", origins={})
        security.allowed_scopes.add(f"c1/resource/{resource_id}")
        assert c1.register_resource(evidence, origin) == 1
    relational_resource = c1_relational(relation, resource_id="fact-shifts", source_id="facts",
                                        origins={key: origin_ids[key] for key in relation["origins"]})
    graph_resource = c1_graph(graph, resource_id="supply-chain-graph", source_id="graph", database="neo4j",
                              batch=batch, origins={key: origin_ids[key][0] for key in graph["origins"]})
    for resource in (relational_resource, graph_resource):
        security.allowed_scopes.add(f"c1/resource/{resource.resource_id}")
        delegated_grant = (security.app.subject, "c1.register")
        security.denied.add(delegated_grant)
        with pytest.raises(AuthorizationDenied):
            c1.register_resource(evidence, resource)
        security.denied.remove(delegated_grant)
        assert c1.register_resource(evidence, resource) == 1
        row = c1.get_resource(evidence, resource.resource_id, source_ids=(resource.source_id,))
        assert row["kind"] == resource.kind and row["revision"] == 1
        assert {origin["resource_id"] for origin in store.resources[resource.resource_id]["origins"]} == {
            origin.resource_id for origin in resource.origins
        }
