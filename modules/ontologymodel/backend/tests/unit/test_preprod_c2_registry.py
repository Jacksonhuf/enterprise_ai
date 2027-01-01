import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from cognitive_platform.domains.c_resources.c2_model import Query, QueryRequest
from cognitive_platform.domains.a_assets.a6_model import ConsumerDependency
from cognitive_platform.domains.g_governance.access_control import AccessControl, Grant
from cognitive_platform.preprod_c2 import PreprodC2ConfigurationError
from cognitive_platform.preprod_c2_registry import PreprodC2Registry
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext

from backend.tests.unit.test_preprod_c2 import manifest_payload


def test_registry_does_not_merge_app_or_config_authority(tmp_path):
    orders = manifest_payload(tmp_path)
    inbound = deepcopy(orders)
    inbound["asset_id"] = inbound["config"]["key"]["asset_id"] = "b" * 32
    inbound["mapping_id"] = inbound["config"]["key"]["mapping_id"] = "inbound"
    inbound["count_object_item"] = "inbound"
    inbound["binding"]["config"] = inbound["config"]
    inbound["scope"]["applications"] = ["3/inbound-app"]
    inbound["scope"]["subject_iris"] = ["urn:fixture:inbound/1"]
    inbound["scope"]["queries"] = [{"object_item": "inbound", "operation": "COUNT",
                                   "subjects": inbound["scope"]["subject_iris"]}]
    files = []
    for name, payload in (("orders", orders), ("inbound", inbound)):
        file = tmp_path / name
        file.write_text(json.dumps(payload), encoding="utf-8")
        files.append(file)
    registry = PreprodC2Registry.load(files, lambda: pytest.fail("no database required"))
    user = Principal(PrincipalKind.USER, "3/fixture-user")
    def ctx(app):
        return SecurityContext(CallMode.DELEGATED, user, Principal(PrincipalKind.APPLICATION, "3/" + app), "turn")

    o = QueryRequest(config=orders["config"], call_id="orders", query=Query(object_item="customer-order", operation="COUNT"))
    i = QueryRequest(config=inbound["config"], call_id="inbound", query=Query(object_item="inbound", operation="COUNT"))
    assert registry.scope_authority.resolve(object(), ctx("fixture-app"), o).subjects == ("urn:fixture:customer-order/1",)
    assert registry.scope_authority.resolve(object(), ctx("inbound-app"), i).subjects == ("urn:fixture:inbound/1",)
    assert registry.scope_authority.resolve(object(), ctx("fixture-app"), i) is None
    assert registry.scope_authority.resolve(object(), ctx("inbound-app"), o) is None
    forged = i.model_copy(update={"config": i.config.model_copy(update={"digest": "2" * 64})})
    assert registry.scope_authority.resolve(object(), ctx("inbound-app"), forged) is None
    assert registry.deployment_resolver.resolve(SimpleNamespace(ref=forged.config), None) is None
    with pytest.raises(PreprodC2ConfigurationError, match="distinct"):
        PreprodC2Registry.load([files[0], files[0]], lambda: None)


def test_three_mappings_for_one_model_require_exact_config_and_dependency(tmp_path):
    files = []
    for i, group in enumerate(("stock", "fulfilment", "production"), start=1):
        row = manifest_payload(tmp_path)
        row["mapping_id"] = row["config"]["key"]["mapping_id"] = group
        row["binding"]["config"] = row["config"]
        row["query_id"] = group
        row["dependency_revision"] = str(i) * 64
        row["scope"]["applications"] = ["3/" + group]
        file = tmp_path / group
        file.write_text(json.dumps(row), encoding="utf-8")
        files.append(file)
    registry = PreprodC2Registry.load(files, lambda: pytest.fail("no database required"))
    version = SimpleNamespace(asset_id=row["asset_id"])
    assert registry.execution_references.read(object(), version) is None
    user = Principal(PrincipalKind.USER, "3/fixture-user")
    for port in registry._ports:
        group = port.manifest.mapping_id
        ctx = SecurityContext(CallMode.DELEGATED, user, Principal(PrincipalKind.APPLICATION, "3/" + group), "test")
        for other in registry._ports:
            request = QueryRequest(config=other.manifest.config, call_id="call",
                                   query=Query(object_item="customer-order", operation="COUNT"))
            scope = registry.scope_authority.resolve(object(), ctx, request)
            assert (scope is not None) == (other is port)
        port.proof_ref = lambda *args, name=group: name
    dep = ConsumerDependency("be08.query", "fulfilment", "2" * 64)
    assert registry.proof_ref(object(), dep, version) == "fulfilment"
    stale = ConsumerDependency("be08.query", "fulfilment", "1" * 64)
    assert registry.proof_ref(object(), stale, version) is None
    # The caller cannot choose a runtime just by supplying an asset ID.
    client = Principal(PrincipalKind.APPLICATION, "3/stock")
    identity = SimpleNamespace(authenticate=lambda _: SecurityContext(CallMode.DELEGATED, user, client, "test"))
    allowed = {user: {"stock", "fulfilment"}, client: {"stock", "production"}}

    def grant(principal, request):
        if any("a5/mapping/" + mid in request.scope for mid in allowed[principal]):
            return Grant(principal, request.action, request.resource, request.scope)

    access = AccessControl(identity, SimpleNamespace(grant=grant))
    scoped = PreprodC2Registry(registry._ports, access=access)
    for port in scoped._ports:
        port.read_execution_references = lambda *args, mid=port.manifest.mapping_id: mid
    assert scoped.execution_references.read(object(), version) == "stock"
    allowed[client].add("fulfilment")
    assert scoped.execution_references.read(object(), version) is None
    allowed[client].clear()
    assert scoped.execution_references.read(object(), version) is None
    with pytest.raises(PreprodC2ConfigurationError, match="distinct"):
        PreprodC2Registry.load(files + files[:1], lambda: None)
