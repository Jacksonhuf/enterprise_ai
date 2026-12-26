"""Explicit P4-1 local exercise. Operator, scoped connection factories and unique run ID required."""

from hashlib import sha256
import json
import os
from pathlib import Path
import re
from secrets import token_hex
from types import SimpleNamespace

from fastapi.testclient import TestClient

from cognitive_platform.abc_provider import AbcConnections, build_abc_providers
from cognitive_platform.c1_workbench import C1WorkbenchDependencies
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.c_resources.c1_mysql import MySQLRepository
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c1_structure import MySQLRelationReader
from cognitive_platform.domains.c_resources.c2_model import Limits
from cognitive_platform.shared.errors import AuthorizationDenied


TABLE = "work_center_shifts"
DATABASES = {"erp": "ontology_demo_database", "facts": "cognitive_platform_data"}
COLUMNS = ["shift_id", "wc_id", "shift_name", "start_time", "end_time", "available_days"]


def unused(*args, **kwargs):
    raise AuthorizationDenied()


def exercise(metadata, readonly, operator, run, phase):
    if not __debug__ or not re.fullmatch(r"p4-test-[0-9a-f]{16}", run):
        raise ValueError("Use a fresh P4 test ID and enable assertions")
    evidence = operator.evidence
    assert operator.authenticate(evidence) is not None
    for role in ("c1", "facts_ro", "erp_ro"):
        with (metadata() if role == "c1" else readonly(role)) as db, db.cursor() as cursor:
            cursor.execute("SELECT DATABASE(),CURRENT_USER(),CURRENT_ROLE(),LEFT(SHA2(@@server_uuid,256),12),"
                           "@@session.transaction_read_only")
            database = DATABASES.get(role.removesuffix("_ro"), "cognitive_platform_metadata")
            assert cursor.fetchone() == (database, f"t04r1_{role}@127.0.0.1", "NONE", "6b9d0cbbf615", int(role != "c1"))

    auth = dict(identity_provider=operator, policy_provider=operator)
    catalog = C1Service(MySQLRepository(metadata), **auth)
    graph_id, graph_resource = "t04-manufacturing-neo4j", "t04-supply-chain-graph"
    operator.allow("c1.read", "c1.metadata", "c1/source/" + graph_id, "c1/resource/" + graph_resource)
    graph = catalog.get_source(evidence, graph_id)
    inventory = catalog.get_resource(evidence, graph_resource, source_ids=(graph_id,))
    assert graph["kind"] == "NEO4J" and graph["enabled"] and inventory["kind"] == "GRAPH"
    assert (graph["host"], graph["port"]) == ("127.0.0.1", 7687)
    docs = "contracts/C1_workbench_provider.md"
    assert Path(docs).is_file()
    sources, resources = {}, {}
    for kind in ("erp", "facts", "graph", "docs"):
        sid = f"{run}-{kind}"
        form = dict(source_id=sid, title="P4 验证 " + kind)
        if kind in DATABASES:
            form.update(kind="MYSQL", host="127.0.0.1", port=3306, credential_ref=f"T04R1.{kind.upper()}_RO")
            location = dict(database=DATABASES[kind], schema=None, object_name=TABLE, object_type="TABLE",
                            supply_mode="REFERENCED", description="班次元数据验证")
        elif kind == "graph":
            form.update({key: graph[key] for key in ("kind", "host", "port", "credential_ref")})
            location = dict(**{k: inventory["location"][k] for k in ("database", "subgraph", "load_batch_id")},
                            supply_mode="HELD", description="图集合登记验证")
        else:
            form.update(kind="DOCUMENT")
            location = dict(storage_key=docs, document_type="接口说明", author="ABC", summary="登记验证")
        sources[kind] = form
        resources[kind] = dict(source_id=sid, source_revision=1, resource_id=sid + "-item",
                               title="P4 资源 " + kind, location=location, origins=[])
    resources["facts"]["origins"] = [dict(resource_id=resources["erp"]["resource_id"], batch_id="v1")]
    sources_scope = [s["source_id"] for s in sources.values()]
    resources_scope = [r["resource_id"] for r in resources.values()]
    scope = {"tenant/" + run, "c1/sources", "c1/resources"}
    for sid in sources_scope:
        scope.add("c1/source/" + sid)
        scope.update(f"c1/source/{sid}/revision/{i}" for i in range(1, 6))
        scope.add("c1/resource/" + sid + "-item")
        scope.update(f"c1/resource/{sid}-item/revision/{i}" for i in (1, 2))
    for form in sources.values():
        if form.get("credential_ref"):
            scope.add("c1/credential/" + form["credential_ref"])
            scope.add(f"c1/endpoint/{form['kind']}/{form['host']}/{form['port']}")
    for resource in resources.values():
        target = {k: v for k, v in resource["location"].items()
                  if k not in ("description", "summary", "author", "document_type")}
        scope.add("c1/location/" + sha256(json.dumps(target, sort_keys=True, separators=(",", ":")).encode()).hexdigest())
    scope.update("c1/database/" + db for db in DATABASES.values())
    for action in ("configure", "physical", "credential.use", "credential.read", "catalog", "read",
                   "tables", "register", "update", "bind", "readiness", "structure.read", "disable", "enable"):
        operator.allow("c1." + action, "c1.metadata", *scope)

    physical = []
    def connect(source, database):
        for kind, name in DATABASES.items():
            if (database == name and source.source_id == sources[kind]["source_id"]
                    and source.credential_ref == sources[kind]["credential_ref"]
                    and (source.host, source.port) == ("127.0.0.1", 3306)):
                physical.append(kind)
                return readonly(kind + "_ro")
        raise AuthorizationDenied()

    events = []
    deps = C1WorkbenchDependencies(lambda _: run, events.append,
                                   lambda _, section: sources_scope if section == "sources" else resources_scope,
                                   MySQLRelationReader(connect), lambda *_: frozenset({TABLE}))
    ports = SimpleNamespace(asset_ids=unused, read=unused, resource=unused, resolve=unused, verify=unused, record=unused)
    providers = build_abc_providers(
        connections=AbcConnections(unused, unused, unused, unused, unused, metadata, unused),
        resource_workbench=deps, reviewer_verifier=ports, discovery_scope=ports, structure_reader=ports,
        resource_readiness=ports, deployment_resolver=ports, confirmation_authority=ports,
        scope_authority=ports, audit_port=ports, c2_limits=Limits(1, 1, 1024, 1, 1), **auth)
    session = token_hex(24)
    host = TrustedHttpRuntime(lambda _: None, lambda value: evidence if value == session else None)
    result = dict(run=run, phase=phase, pid=os.getpid())

    def key(kind, src=1, res=1):
        return dict(source_id=sources[kind]["source_id"], source_revision=src,
                    resource_id=resources[kind]["resource_id"], resource_revision=res)

    with TestClient(compose_api(providers, host)) as client:
        def post(route, body, expected=200):
            response = client.post("/api/c1/workbench/" + route, json=body,
                                   headers={"Authorization": "Bearer " + session})
            data = response.json()
            assert response.status_code == expected, (route, response.status_code, data.get("error"))
            assert response.headers["cache-control"] == "no-store"
            return data

        def inspect(kind, src=1, res=1):
            ref = key(kind, src, res)
            tables = post("sources/tables", dict(source_id=ref["source_id"], source_revision=src,
                                                  database=DATABASES[kind]))
            assert tables["items"] == [dict(object_name=TABLE, object_type="TABLE")]
            observed = post("resources/structure", ref)
            assert [c["name"] for c in observed["columns"]] == COLUMNS and observed["primary_key"] == ["shift_id"]
            assert observed["evidence"] == "STRUCTURE"
            ready = post("resources/readiness", dict(**ref, digest=observed["digest"]))
            assert ready["evidence"] == "READINESS" and ready["native_digest"] == observed["native_digest"]
            with readonly(kind + "_ro") as db, db.cursor() as cursor:
                cursor.execute("SHOW COLUMNS FROM work_center_shifts")
                assert [(r[0], r[1], r[2] == "YES") for r in cursor.fetchall()] == [
                    (c["name"], c["column_type"], c["nullable"]) for c in observed["columns"]]
            result[kind] = dict(shape=observed["native_digest"], selection=observed["digest"])

        src = dict(source_id=sources["facts"]["source_id"], source_revision=1)
        if phase == "register":
            for section in ("sources", "resources"):
                assert post("catalog", dict(section=section))["total"] == 0
            for kind, source in sources.items():
                assert post("sources/check", source)["connectivity"] == "NOT_CHECKED"
                assert post("sources/save", source)["source_revision"] == 1
                assert post("resources/save", resources[kind])["resource_revision"] == 1
            assert not physical
        elif phase == "discover":
            for section in ("sources", "resources"):
                rows = post("catalog", dict(section=section))
                assert rows["total"] == 4 and all(not {"host", "credential_ref", "location"} & row.keys()
                                                  for row in rows["items"])
            for kind, form in resources.items():
                row = post("resources/read", key(kind))
                assert row["origins"] == form["origins"]
                assert all(row["location"][k] == v for k, v in form["location"].items())
            for kind in DATABASES:
                inspect(kind)
            post("resources/structure", key("docs"), 422)
            post("resources/structure", key("graph"), 403)
            post("resources/structure", key("facts") | dict(digest="0" * 64), 409)
            before = len(physical)
            del operator.policy[operator.app][("c1.structure.read", "c1.metadata")]
            post("resources/structure", key("erp"), 403)
            assert len(physical) == before
        elif phase == "edit":
            updated = dict(sources["facts"], title="P4 验证 修订", expected_revision=1)
            assert post("sources/save", updated)["source_revision"] == 2
            post("sources/save", updated, 409)
            old = dict(resources["facts"], expected_revision=1)
            post("resources/save", old, 409)
            edit = dict(old, source_revision=2, title="P4 资源 修订",
                        origins=[dict(resource_id=resources["erp"]["resource_id"], batch_id="v2")])
            assert post("resources/save", edit)["resource_revision"] == 2
            post("resources/save", edit, 409)
            post("resources/structure", key("facts", 2, 1), 409)
        elif phase == "disable":
            assert post("sources/read", dict(src, source_revision=2))["title"] == "P4 验证 修订"
            row = post("resources/read", key("facts", 2, 2))
            assert row["title"] == "P4 资源 修订" and row["origins"][0]["batch_id"] == "v2"
            inspect("facts", 2, 2)
            assert post("sources/state", dict(src, source_revision=2, enabled=False))["source_revision"] == 3
        elif phase == "resume":
            assert not post("resources/read", key("facts", 3, 2))["enabled"]
            denied = post("resources/readiness", key("facts", 3, 2), 409)
            assert denied["error"]["code"] == "SOURCE_DISABLED" and not physical
            assert post("sources/state", dict(src, source_revision=3, enabled=True))["source_revision"] == 4
            post("resources/structure", key("facts", 2, 2), 409)
            inspect("facts", 4, 2)
        elif phase == "stop":
            for item in post("catalog", dict(section="sources"))["items"]:
                if item["enabled"]:
                    post("sources/state", dict(source_id=item["source_id"],
                                               source_revision=item["source_revision"], enabled=False))
        elif phase == "verify":
            assert post("catalog", dict(section="resources"))["total"] == 4
            for kind in resources:
                ref = key(kind, 5, 2) if kind == "facts" else key(kind, 2)
                assert not post("resources/read", ref)["enabled"]
                assert post("resources/structure", ref, 409)["error"]["code"] == "SOURCE_DISABLED"
            assert not physical
        else:
            raise ValueError("Unrecognized phase")
    assert events and all("credential_ref" not in event and "location" not in event for event in events)
    return dict(result, audit_events=len(events), physical_reads=len(physical))
