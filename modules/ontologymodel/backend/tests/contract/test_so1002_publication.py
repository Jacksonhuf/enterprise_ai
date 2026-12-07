"""Publish and consume the three B2 assets and one B3.2 method for the SO1002 pilot."""

from contextlib import nullcontext
from dataclasses import asdict, replace
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
from rdflib import Graph

from backend.tests.fixtures.int02_provider import KEY, OfflineScene, no_connection
from backend.tests.unit.test_trusted_host import settings
from cognitive_platform import abc_provider
from cognitive_platform.composition import TrustedHttpRuntime
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility, SubjectRef
from cognitive_platform.domains.a_assets.a4_model import ExactReference
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.be11_professional import B2Approval
from cognitive_platform.domains.a_assets.be13_professional import MethodApproval, ResourceEffectivity
from cognitive_platform.domains.b_cognition import b2_model as b2, b32_model as method
from cognitive_platform.domains.b_cognition.b1_model import Limits, Member, Model, Version, package
from cognitive_platform.domains.b_cognition.b1_worker import extract
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.trusted_host import TrustedHostBindings, create_app
from scripts.poc.abc_val.scenario import ASSET, TTL, TTL_DIGEST, VERSION
from scripts.poc.be11.sample import anchor, semantic


class ProfessionalStore:
    def __init__(self, key_for):
        self.rows = {}
        self._key_for = key_for

    def append(self, row):
        self.rows[self._key_for(row)] = row

    def transaction(self, *, readonly=False):
        return nullcontext(self)

    def lock_terms(self):
        pass

    def current(self, kind, domains, after):
        return tuple(row for row in self.rows.values() if row.key.kind == kind)

    def get(self, key, revision=None, *, lock=False):
        row = self.rows.get(key)
        return row if row is not None and revision in (None, row.revision) else None


def publish_so1002():
    """The real service objects use test-only stores and explicitly supplied proof ports."""
    scene = OfflineScene()
    ttl = TTL.read_bytes().replace(b"\r\n", b"\n")
    assert sha256(ttl).hexdigest() == TTL_DIGEST
    member = Member(TTL.name, ttl)
    _, package_digest, _ = package((member,), Limits())
    index = extract(Graph().parse(data=ttl.decode("utf-8"), format="turtle"), VERSION.version)
    scene.b1.model.return_value = {"key": VERSION.model, "label": "供应链业务语义模型"}
    scene.b1.model.side_effect = None
    original_key = Version(Model(scene.version.key.ref.domain, scene.version.key.ref.object_id),
                           scene.version.key.version)
    validated = scene.b1.version(original_key) | {"digest": package_digest}
    scene.b1.version.side_effect = lambda key, lock=False: validated.copy() if key == VERSION else None
    scene.b1.members.return_value = ((member.name, member.content, member.digest),)
    scene.b1.search_index.side_effect = lambda _, iri: tuple(
        row for row in index["entities"] if iri is None or row["iri"] == iri
    )
    scene.b1.browse.return_value = index
    existing = scene.assets.assets[KEY.asset_id]
    scene.assets.assets[KEY.asset_id] = replace(
        existing, snapshot=replace(existing.snapshot, ref=ASSET, title="供应链业务语义模型"),
    )
    scene.version = replace(scene.version, key=ProfessionalVersion(ASSET, VERSION.version), digest=package_digest)
    scene.lifecycle.records[KEY.asset_id][-1] = replace(
        scene.lifecycle.latest(KEY.asset_id), version=scene.version,
    )

    orders = scene.c1.resources.pop("orders")
    resource_id = "abc-customer-orders"
    scene.c1.resources[resource_id] = dict(orders, resource_id=resource_id, title="客户订单",
                                           location=orders["location"] | {"object_name": "customer_orders"})
    scene.c1.resources[resource_id]["supply_mode"] = "REFERENCED"
    list_resources = scene.c1.list_resources
    scene.c1.list_resources = lambda ids, source_ids, **filters: list_resources(
        ids, source_ids or tuple(scene.c1.sources), **filters,
    )
    resource = method.ResourceReference(resource_id=resource_id, revision=orders["revision"], kind="RELATIONAL")
    resource_effectivity = {resource_id: ResourceEffectivity(resource, 1)}
    b2_store = ProfessionalStore(lambda row: row.key)
    b3_store = ProfessionalStore(lambda row: row.object_id)
    review_b2, review_method = {}, {}
    constructed = {}

    def build(name, cls):
        def make(*args, **kwargs):
            constructed[name] = cls(*args, **kwargs)
            return constructed[name]
        return make

    owner = SubjectRef("USER", "so1002-test-steward")
    b2_options = abc_provider.B2Dependencies(
        no_connection, SimpleNamespace(read_approval=lambda _, ref: review_b2.get(ref)),
    )
    b3_options = abc_provider.B3Dependencies(
        no_connection, SimpleNamespace(read=lambda _, obj, rev, digest: review_method.get((obj, rev, digest))),
        SimpleNamespace(read=lambda *_: None),
        resource_effectivity=SimpleNamespace(read=lambda _, key: resource_effectivity.get(key)),
    )
    with (patch.object(abc_provider, "B2Repository", return_value=b2_store),
          patch.object(abc_provider, "B3Repository", return_value=SimpleNamespace(for_kind=lambda _: b3_store)),
          patch.object(abc_provider, "B2Service", side_effect=build("b2", abc_provider.B2Service)),
          patch.object(abc_provider, "B3Service", side_effect=build("b3", abc_provider.B3Service)),
          patch.object(abc_provider, "LifecycleService", side_effect=build("a6", abc_provider.LifecycleService))):
        providers = scene.build(b2=b2_options, b3=b3_options,
                                responsibility_directory=SimpleNamespace(eligible=lambda _, ref: ref == owner))
    evidence = scene.security.first
    a6 = constructed["a6"]

    def register(ref):
        asset_id = providers.assets.register_asset(evidence, ref, responsibility=Responsibility(owner))
        scene.security.asset_ids_allowed += (asset_id,)
        return asset_id

    order = semantic(package_digest, "CustomerOrder", "CLASS")
    ids = {"b1": KEY.asset_id, "resource": register(ProfessionalRef(AssetKind.C1_RESOURCE, resource_id))}
    definitions = (
        b2.Term(name="承诺日", domain="supply-chain", definition="用于向客户确认交付的日期。",
                designation="TEST", references=(order,)),
        b2.Metric(name="物料缺口数量", domain="supply-chain", definition="按订单增量复核芯片缺口数量。",
                  designation="TEST", population="SO1002", conditions="FG_A100 / SO1002", time_basis="按同一库存时点",
                  unit="件", formula="需料量扣除可用量，缺口下限为零。", references=(order,)),
        b2.Rule(name="有缺料时复核承诺日", domain="supply-chain", definition="有缺料时进入承诺复核。",
                designation="TEST", applicability="订单数量上调", decision="交给业务人员复核",
                outcomes="缺少指标事实时无法判定。", references=(order,)),
    )
    references = []
    for name, definition in zip(("term", "metric", "rule"), definitions, strict=True):
        key = b2.Key(kind=definition.kind, object_id=f"demo-so1002-{name}")
        row = constructed["b2"].create(evidence, key, definition)
        selector = anchor(row)
        ref = ProfessionalRef(AssetKind(("B2", key.kind)), key.object_id)
        ids[name] = register(ref)
        review_b2[selector] = B2Approval(selector, 1, f"demo-so1002-{name}-review")
        a6.activate(evidence, ids[name], ProfessionalVersion(ref, "1"), expected_revision=0, reason="SO1002 pilot")
        references.append(method.ReferenceUse(target=selector, purpose="正式定义", mode="EXACT"))

    definition = method.Definition(
        name="订单数量上调后的缺口复核", domain="supply-chain", designation="TEST",
        definition="用于复核 SO1002 从 200 到 350 的缺口。", summary="核对订单，再判断是否复核承诺日。",
        objectives=("复核芯片缺口",), inputs=("SO1002 的订单及获权事实",), outputs=("缺口和复核建议",),
        limitations=("仅适用于本演示场景。",),
        perspectives=(method.Perspective(id="P1", name="交付", description="复核承诺口径"),),
        steps=(
            method.Step(id="S1", perspective="P1", order=1, objective="核对订单", method="读取获权订单",
                        description="只看 SO1002 的数量变化。", necessity="REQUIRED"),
            method.Step(id="S2", perspective="P1", order=2, objective="复核缺口", method="读取指标与规则",
                        description="缺料时复核承诺日。", necessity="REQUIRED", prerequisites=("S1",)),
        ),
        references=(*references, method.ReferenceUse(target=resource, purpose="订单来源", mode="EXACT")),
    )
    row = constructed["b3"].for_kind("B3.2").create(evidence, "demo-so1002-review-method", definition)
    ref = ProfessionalRef(AssetKind.B32_METHOD, row.object_id)
    ids["method"] = register(ref)
    review_method[(row.object_id, row.revision, row.digest)] = MethodApproval(
        row.object_id, row.revision, row.digest, 1, "demo-so1002-method-review",
    )
    key = ProfessionalVersion(ref, "1")
    proof = resource_effectivity.pop(resource_id)
    with pytest.raises(AuthorizationDenied):
        a6.activate(evidence, ids["method"], key, expected_revision=0, reason="missing resource effectivity")
    assert a6.get_lifecycle(evidence, ids["method"]) is None
    resource_effectivity[resource_id] = proof
    event = a6.activate(evidence, ids["method"], key, expected_revision=0, reason="SO1002 pilot")
    assert event.version.digest == row.digest
    return scene, providers, ids, ExactReference("1", row.digest, event.revision)


def test_so1002_publication_reaches_the_trusted_bundle():
    scene, providers, ids, exact = publish_so1002()
    headers = {"Authorization": "Bearer test-so1002"}
    runtime = TrustedHttpRuntime(
        lambda request: scene.security.first if request.headers.get("authorization") == headers["Authorization"]
        else None, lambda _: None,
    )
    app = create_app(settings=settings(), adapter_factory=lambda _: TrustedHostBindings(providers, runtime, lambda: None))
    with TestClient(app) as client:
        discovered = client.get("/api/a4/assets", params={"kind": "B32_METHOD"}, headers=headers)
        assert discovered.status_code == 200
        assert any(row["asset_id"] == ids["method"] for row in discovered.json()["items"])
        response = client.post("/api/a4/context-bundle", headers=headers, json={
            "references": [{"asset_id": ids["b1"]},
                           {"asset_id": ids["method"], "exact": asdict(exact), "steps": ["S1", "S2"]}],
            "depth": 1,
        })
        assert response.status_code == 200, response.text
        actual = {row["asset_kind"]: row for row in response.json()["contents"]}
        assert set(actual) == {"B1_MODEL", "B2_TERM", "B2_METRIC", "B2_RULE", "B32_METHOD", "C1_RESOURCE"}
        assert [s["id"] for s in actual["B32_METHOD"]["content"]["steps"]] == ["S1", "S2"]
        assert actual["C1_RESOURCE"]["reference"]["asset_id"] == ids["resource"]
