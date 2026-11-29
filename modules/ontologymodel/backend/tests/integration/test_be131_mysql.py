"""Same-schema BE-13 cutover and BE-13-1 fixed scenarios on real isolated MySQL."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import replace
import json
import os
from threading import Barrier
from types import SimpleNamespace

import mysql.connector
import pytest

from cognitive_platform.domains.a_assets import a123_mysql, a5_mysql, a6_mysql
from cognitive_platform.domains.a_assets.a123_model import AssetError, B3_TYPES, ProfessionalRef, Responsibility
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a4_model import (
    A4Error, ContextBudget, ContextLevel, ContextQuery, ContextReference, DiscoverQuery, ExactReference, View,
)
from cognitive_platform.domains.a_assets.a4_search import SearchSources
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.a_assets.a5_associations import AssociationService
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import LifecycleService
from cognitive_platform.domains.a_assets.be11_professional import EffectiveVersions
from cognitive_platform.domains.a_assets.be13_professional import (
    AnalysisApprovals, B3Approval, CompatibilityProof, FormalReferences, ReferenceReader,
)
from cognitive_platform.domains.b_cognition import b3_mysql
from cognitive_platform.domains.b_cognition.b3_model import B3Error
from cognitive_platform.domains.b_cognition.b3_service import B3Service
from cognitive_platform.domains.b_cognition.b32_model import ReferenceUse
from cognitive_platform.domains.b_cognition.b32_service import professional_scope
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import PrincipalKind
from scripts.migrations.b3.copy_b32 import apply_binding_migration, migrate
from scripts.poc.abc_val.scenario import OWNER
from scripts.poc.be11.sample import DOMAIN
from scripts.poc.be13.sample import OBJECT_ID
from scripts.poc.be131.sample import OBJECTS, reference, samples

from test_be13_mysql import connect, observe, state


pytestmark = pytest.mark.skipif(os.environ.get("BE131_MODE") != "upgrade", reason="requires the BE-13-1 upgrade runner")
ASSET_TYPES = {category: kind for kind, category in B3_TYPES.items()}


def _without_time(document):
    return {key: value for key, value in document.items() if key != "observed_at"}


def _interrupted(connect_migration):
    class Cursor:
        def __init__(self, cursor):
            self.cursor = cursor

        def __getattr__(self, name):
            return getattr(self.cursor, name)

        def execute(self, sql):
            self.cursor.execute(sql)
            if sql.startswith("INSERT INTO b3_version"):
                raise RuntimeError("SIMULATED_INTERRUPTION_AFTER_INSERT")

    class Connection:
        def __init__(self):
            self.connection = connect_migration()

        def __getattr__(self, name):
            return getattr(self.connection, name)

        @contextmanager
        def cursor(self):
            with self.connection.cursor() as cursor:
                yield Cursor(cursor)

    return Connection


@pytest.fixture(scope="module")
def upgraded(state):
    ev, security = state.ev, state.security
    row = state.row
    draft = state.methods.edit(ev, OBJECT_ID, row.definition.model_copy(update={"summary": "切换前旧方法草稿"}),
                               expected_revision=1)
    history = state.methods.history(ev, OBJECT_ID)
    event = state.lifecycle.get_lifecycle(ev, state.method_id)
    old_asset = state.assets.get_asset(ev, state.method_id)
    links = state.ordinary.outgoing(ev, state.method_id)
    exact = ExactReference("1", row.digest, 1)
    query = ContextQuery((ContextReference(state.method_id, exact, steps=("S1",)),))
    context = _without_time(state.a4.get_context_bundle(ev, query))
    old_projection = state.projection.read((state.method_id,))
    migration = connect("migration")
    with pytest.raises(RuntimeError, match="B32_MIGRATION_INCOMPLETE"):
        migrate(migration, verify_only=True)
    with pytest.raises(RuntimeError, match="SIMULATED_INTERRUPTION_AFTER_INSERT"):
        migrate(_interrupted(migration))
    with closing(migration()) as db, db.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM b3_version")
        assert cursor.fetchone() == (0,)

    ddl = apply_binding_migration(connect("a1ddl"))
    assert ddl["status"] == "APPLIED"
    assert apply_binding_migration(connect("a1ddl")) == dict(ddl, status="UNCHANGED")
    migrated = migrate(migration)
    assert migrated["legacy_rows"] == migrated["inserted"] == 2
    checked = migrate(migration, verify_only=True)
    assert checked["legacy_rows"] == 2 and checked["inserted"] == checked["new_only_b32_rows"] == checked["other_b3_rows"] == 0
    assert migrated["inventory_sha256"] == checked["inventory_sha256"]
    assert migrate(migration) == checked

    reader = ReferenceReader(b1=state.b1, semantic=state.semantic, b2=state.b2, c1=state.c1,
                             b3_category=lambda kind: b3.for_kind(kind))
    repo = b3_mysql.MySQLRepository(connect("b3"))
    b3 = B3Service(repo, access=state.access, references=reader)
    trusted = dict(identity_provider=security, policy_provider=security)
    active = []

    def notify(asset_id):
        active[0].maintain_projection(asset_id)

    assets = AssetService(a123_mysql.MySQLRepository(connect("a123")),
                          ProfessionalSources(b1=state.b1, c1=state.c1, a5=None, b2=state.b2, b3=b3),
                          directory=security, business_domains=(DOMAIN,), tags=("demo",),
                          projection_changed=notify, **trusted)
    proofs = {}

    class Reviews:
        def read(self, evidence, selector):
            return proofs.get(selector) if security.authenticate(evidence) is not None else None

    def approve(category, snapshot):
        selector = reference(category, snapshot)
        proofs[selector] = B3Approval(selector, snapshot.revision, f"be131-isolated-review-{snapshot.revision}")
        security.builder_scopes.update((
            professional_scope(category, snapshot.object_id),
            professional_scope(category, snapshot.object_id, snapshot.revision),
            f"b3/domain/{DOMAIN}",
        ))

    approvals = AnalysisApprovals(state.legacy, state.b2, b3=b3, b3_reviews=Reviews(),
                                  b32_reviews=security, b2_reviews=security,
                                  formal=lambda evidence, use: formal.resolve(evidence, use))
    lifecycle = LifecycleService(a6_mysql.MySQLRepository(connect("a6")), assets, approvals,
                                 projection_changed=notify, **trusted)
    effective = EffectiveVersions(assets, lifecycle, approvals)
    formal = FormalReferences(assets, effective, reader, resource_effectivity=security)
    ordinary = AssociationService(a5_mysql.MySQLRepository(connect("a5")), access=state.access,
                                  effective_versions=effective, semantic=state.semantic)
    sources = SearchSources(b1=state.semantic, b2=state.b2, effective_versions=effective, access=state.access,
                            ordinary=ordinary, b3=b3, formal=formal)

    def service(projection=state.projection, discovery=security):
        return A4Service(assets, lifecycle, state.b1, approvals, access=state.access, discovery_scope=discovery,
                         associations=sources, b2=state.b2, b3=b3, formal_references=formal, search_sources=sources,
                         projection=projection, projection_evidence=security.evidence_by_asset.get,
                         identity_provider=security, cursor_key=b"be13-isolated-test-cursor-key-only")

    a4 = service()
    active.append(a4)
    category = b3.for_kind("B3.2")
    assert category.history(ev, OBJECT_ID) == history
    assert category.get(ev, OBJECT_ID) == draft and category.exact(ev, OBJECT_ID, 1, row.digest) == row
    assert assets.get_asset(ev, state.method_id) == old_asset
    assert assets.find_by_professional_ref(ev, old_asset.snapshot.ref) == state.method_id
    assert lifecycle.get_lifecycle(ev, state.method_id) == event
    assert ordinary.outgoing(ev, state.method_id) == links and len(links) == 1
    assert approvals.read_approval(ev, event.version.key) == state.approvals.read_approval(ev, event.version.key)
    assert _without_time(a4.get_context_bundle(ev, query)) == context
    assert a4.get_context(ev, state.method_id, exact=exact) == state.a4.get_context(ev, state.method_id, exact=exact)
    assert state.projection.read((state.method_id,)) == old_projection
    print(json.dumps({"copy": migrated, "upgrade": checked, "a1_ddl": ddl, "asset_id": state.method_id,
                      "object_id": OBJECT_ID, "revisions": [[item.revision, item.digest] for item in history[0]],
                      "activation_revision": event.revision, "review_revision": event.version.review_revision,
                      "a5_edges": len(links), "old_bundle_equal": True}), flush=True)
    return SimpleNamespace(**locals())


@pytest.fixture(scope="module")
def catalog(upgraded):
    u = upgraded
    old = u.state
    ev, security = u.ev, u.security
    generator = samples(old.package["digest"], u.row, old.rows["ka"], old.rows["otd"], old.rows["rule"], old.resource)
    rows, ids = {"B3.2": u.row}, {"B3.2": old.method_id}
    kind, definition = next(generator)
    while True:
        methods = u.b3.for_kind(kind)
        row = methods.create(ev, OBJECTS[kind], definition)
        ref = ProfessionalRef(ASSET_TYPES[kind], row.object_id)
        asset_id = u.assets.register_asset(ev, ref, responsibility=Responsibility(OWNER))
        security.add_builder_scope(asset_id)
        security.candidates = (*security.candidates, asset_id)
        assert u.state.projection.read((asset_id,)) == {}
        assert u.a4.discover(ev, DiscoverQuery(kind=ref.kind.name))["items"] == []
        assert u.a4.get_context(ev, asset_id, view=View.GOVERNANCE)["asset"]["status"] == "REGISTERED"
        key = ProfessionalVersion(ref, "1")
        with pytest.raises(AssetError, match="B3_APPROVAL_UNVERIFIED"):
            u.lifecycle.activate(ev, asset_id, key, expected_revision=0, reason="missing proof")
        u.approve(kind, row)
        u.lifecycle.activate(ev, asset_id, key, expected_revision=0, reason="BE-13-1 DEMO")
        assert u.state.projection.read((asset_id,))[asset_id][2]["digest"] == row.digest
        rows[kind], ids[kind] = row, asset_id
        try:
            kind, definition = generator.send(row)
        except StopIteration:
            break
    return SimpleNamespace(u=u, a4=u.a4, ev=ev, rows=rows, ids=ids)


def test_upgrade_append_and_private_tables(upgraded):
    u = upgraded
    new = u.b3.for_kind("B3.2")
    result = new.edit(u.ev, OBJECT_ID, u.draft.definition.model_copy(update={"summary": "切换后新方法草稿"}),
                      expected_revision=2)
    reopened = B3Service(b3_mysql.MySQLRepository(connect("b3")), access=u.state.access, references=u.reader)
    assert reopened.for_kind("B3.2").exact(u.ev, OBJECT_ID, 3, result.digest) == result
    assert u.state.methods.get(u.ev, OBJECT_ID) == u.draft
    checked = migrate(connect("migration"), verify_only=True)
    assert checked["new_only_b32_rows"] == 1 and checked["legacy_rows"] == 2
    print(json.dumps({"post_cutover": checked}), flush=True)
    assert u.a4.get_context(u.ev, u.state.method_id, exact=u.exact)["asset"]["version"]["professional_version"] == "1"
    for role, query in (
        ("b3", "UPDATE b3_version SET revision = 1 WHERE FALSE"),
        ("b3", "SELECT object_id FROM b32_version"),
        ("b3", "SELECT resource_id FROM c1_resource"),
        ("a4", "SELECT object_id FROM b3_version"),
        ("a4", "SELECT resource_id FROM c1_resource"),
    ):
        with closing(connect(role)()) as db, db.cursor() as cursor, pytest.raises(mysql.connector.Error) as failure:
            cursor.execute(query)
        assert failure.value.errno == 1142


@pytest.mark.parametrize(("scene", "kind", "fields"), (
    ("T07", "B3.1", ("background", "insights", "applicability")),
    ("T08", "B3.3", ("evidence_basis", "reasoning", "conclusions")),
    ("T09", "B3.4", ("factors", "evaluation", "principles")),
    ("T10", "B3.5", ("recommendations", "constraints", "risks")),
))
def test_new_category_management_discover_and_single_context(catalog, scene, kind, fields):
    u, ev = catalog.u, catalog.ev
    row, asset_id = catalog.rows[kind], catalog.ids[kind]
    methods = u.b3.for_kind(kind)
    assert methods.validate(ev, row.object_id, row.definition) == row.digest
    assert methods.create(ev, row.object_id, row.definition) == row
    assert methods.list(ev, (DOMAIN,), query=row.definition.name) == ((row,), None)
    assert methods.history(ev, row.object_id) == ((row,), None)
    assert methods.dependencies(ev, row.object_id, 1, row.digest) == row.definition.references
    with pytest.raises(B3Error, match="INVALID_DEFINITION"):
        methods.validate(ev, row.object_id, u.row.definition)
    with pytest.raises(AuthorizationDenied):
        methods.exact(ev, row.object_id, 1, "a" * 64)
    asset = u.assets.get_asset(ev, asset_id)
    assert asset.responsibility.owner == OWNER
    assert asset.metadata.cognition_categories == ("B3",) and asset.snapshot.technical_type == ASSET_TYPES[kind].name
    items = catalog.a4.discover(ev, DiscoverQuery(kind=ASSET_TYPES[kind].name, query=row.definition.name,
                                                 prefer_kinds=(kind,)))["items"]
    assert len(items) == 1 and items[0]["asset_id"] == asset_id and items[0]["type_preferred"]
    exact = ExactReference(**items[0]["exact_reference"])
    assert exact.digest == row.digest
    request = ContextQuery((ContextReference(asset_id, exact),), depth=2 if kind == "B3.3" else 1)
    result = observe(scene, catalog, request)
    body = result["contents"][0]["professional"]
    assert body["source"] == f"{kind}/definition" and all(body["definition"][field] for field in fields)
    assert "references" not in body["definition"] and body["definition"]["sources"]
    if kind == "B3.3":
        assert {edge["authority"] for edge in result["relations"]} >= {"B3.3/definition", "B3.1/definition", "B2/definition"}
    if kind == "B3.5":
        execution = catalog.a4.get_context_bundle(ev, replace(request, level=ContextLevel.EXECUTION_CONTEXT, depth=0))
        assert execution["contents"][0]["execution"] == {"status": "NOT_READY", "references": None}
    assert catalog.a4.get_context(ev, asset_id, level=ContextLevel.STANDARD)["professional"]["title"] == row.definition.name
    with pytest.raises(A4Error, match="INVALID_REQUEST"):
        catalog.a4.get_context_bundle(ev, ContextQuery((ContextReference(asset_id, steps=("S1",)),)))


def test_t11_cross_category_context_deduplicates_and_explains_followup(catalog):
    def use(kind, **kwargs):
        return ContextReference(catalog.ids[kind], **kwargs)

    first = observe("T11-action-depth-1", catalog, ContextQuery((use("B3.5"),)))
    assert {row["reference"]["asset_id"] for row in first["contents"]} >= {catalog.ids[k] for k in ("B3.5", "B3.4")}
    assert any(row["asset_id"] == catalog.ids["B3.3"] for row in first["followup"])
    second = observe("T11-selected-depth-2", catalog, ContextQuery((
        use("B3.3"), use("B3.2", steps=("S1",)), use("B3.5"),
    ), depth=2))
    bodies = {row["reference"]["asset_id"]: row for row in second["contents"]}
    assert set(catalog.ids.values()) <= bodies.keys()
    anchors = [json.dumps(row["reference"], sort_keys=True) for row in second["contents"]]
    assert len(anchors) == len(set(anchors))
    judgment = bodies[catalog.ids["B3.3"]]
    assert judgment["roles"] == ["PRIMARY", "PROFESSIONAL_DEPENDENCY"]
    assert any(edge.get("condition") == "需要系统性梳理分析范围时" for edge in second["relations"])
    assert "execution" not in judgment
    with pytest.raises(A4Error, match="RESPONSE_LIMIT"):
        catalog.a4.get_context_bundle(catalog.ev, ContextQuery((use("B3.5"),), budget=ContextBudget(units=1)))


@pytest.mark.parametrize("kind", tuple(OBJECTS))
def test_new_types_version_activation_and_projection_recovery(catalog, kind):
    u, ev = catalog.u, catalog.ev
    old = catalog.rows[kind]
    asset_id = catalog.ids[kind]
    service = u.b3.for_kind(kind)
    ref = ProfessionalRef(ASSET_TYPES[kind], old.object_id)
    row = service.edit(ev, old.object_id, old.definition.model_copy(update={"summary": "试验：隔离修订摘要"}),
                       expected_revision=1)
    assert service.edit(ev, old.object_id, row.definition, expected_revision=1) == row
    assert u.state.projection.read((asset_id,))[asset_id][2]["digest"] == old.digest
    u.approve(kind, row)
    u.lifecycle.activate(ev, asset_id, ProfessionalVersion(ref, "2"), expected_revision=1, reason="publish revision 2")
    assert u.state.projection.read((asset_id,))[asset_id][2]["digest"] == row.digest
    with pytest.raises(AuthorizationDenied):
        u.a4.get_context(ev, asset_id, exact=ExactReference("1", old.digest, 1))
    u.lifecycle.deactivate(ev, asset_id, expected_revision=2, reason="temporary withdrawal")
    assert u.state.projection.read((asset_id,))[asset_id][2] is None
    with pytest.raises(AuthorizationDenied):
        u.a4.get_context(ev, asset_id)
    u.lifecycle.activate(ev, asset_id, ProfessionalVersion(ref, "1"), expected_revision=3, reason="restore reviewed revision")
    assert u.state.projection.read((asset_id,))[asset_id][2]["digest"] == old.digest
    assert service.exact(ev, old.object_id, 2, row.digest) == row


def test_t12_exact_cross_category_revoke_and_hidden_section(catalog):
    u, ev, security = catalog.u, catalog.ev, catalog.u.security
    action = ContextQuery((ContextReference(catalog.ids["B3.5"]),), depth=2)
    first = observe("T12-authorized", catalog, action)
    assert "implementation" in first["contents"][0]["professional"]["definition"]
    target = catalog.rows["B3.4"]
    selector = reference("B3.4", target)
    proof = u.proofs.pop(selector)
    try:
        with pytest.raises(AuthorizationDenied):
            u.a4.get_context_bundle(ev, action)
    finally:
        u.proofs[selector] = proof
    for principal in (PrincipalKind.USER, PrincipalKind.AGENT):
        denial = (principal, "b3.read", professional_scope("B3.4", target.object_id))
        security.denied.add(denial)
        try:
            with pytest.raises(AuthorizationDenied):
                u.a4.get_context_bundle(ev, action)
        finally:
            security.denied.remove(denial)
    decision_id = catalog.ids["B3.4"]
    ref = ProfessionalRef(ASSET_TYPES["B3.4"], target.object_id)
    current = u.lifecycle.get_lifecycle(ev, decision_id)
    u.lifecycle.activate(ev, decision_id, ProfessionalVersion(ref, "2"), expected_revision=current.revision,
                         reason="test dependent exact version")
    try:
        with pytest.raises(AuthorizationDenied):
            u.a4.get_context_bundle(ev, action)
        v2 = u.b3.for_kind("B3.4").get(ev, target.object_id, revision=2)
        new_reference = reference("B3.4", v2)
        declared = catalog.rows["B3.5"].definition.references[0]

        class TrustedCompatibility:
            def read(self, evidence, previous, effective):
                if evidence is ev and (previous, effective) == (selector, new_reference):
                    return CompatibilityProof(previous, effective, "isolated-b3-compatibility")

        formal = FormalReferences(u.assets, u.effective, u.reader, compatibility=TrustedCompatibility())
        with pytest.raises(AuthorizationDenied):
            formal.resolve(ev, declared)
        compatible = formal.resolve(ev, declared.model_copy(update={"mode": "LATEST_COMPATIBLE"}))
        assert compatible.target == new_reference and compatible.compatibility_ref == "isolated-b3-compatibility"
    finally:
        u.lifecycle.activate(ev, decision_id, ProfessionalVersion(ref, "1"), expected_revision=current.revision + 1,
                             reason="restore dependent compatible identity")
    current = u.lifecycle.get_lifecycle(ev, decision_id)
    u.lifecycle.deactivate(ev, decision_id, expected_revision=current.revision, reason="required knowledge withdrawn")
    try:
        assert u.state.projection.read((decision_id,))[decision_id][2] is None
        with pytest.raises(AuthorizationDenied):
            u.a4.get_context_bundle(ev, action)
    finally:
        u.lifecycle.activate(ev, decision_id, ProfessionalVersion(ref, "1"), expected_revision=current.revision + 1,
                             reason="restore required knowledge")

    class RevokingScope:
        reads = 0

        def asset_ids(self, evidence, view):
            self.reads += 1
            if self.reads == 2:
                u.proofs.pop(selector)
            return security.asset_ids(evidence, view)

    revoking = RevokingScope()
    try:
        with pytest.raises(AuthorizationDenied):
            u.service(discovery=revoking).get_context_bundle(ev, action)
        assert revoking.reads == 2
    finally:
        u.proofs[selector] = proof
    original = security.resource
    security.resource = None
    try:
        hidden = observe("T12-optional-revoked", catalog, action)
        assert "implementation" not in hidden["contents"][0]["professional"]["definition"]
        assert u.state.ids["resource"] not in json.dumps(hidden)
    finally:
        security.resource = original


def test_required_cycle_and_wrong_category_denied(catalog):
    u, ev = catalog.u, catalog.ev
    experience, judgment = catalog.rows["B3.1"], catalog.rows["B3.3"]
    category = u.b3.for_kind("B3.1")
    reference_use = ReferenceUse(target=reference("B3.3", judgment), position="insights", purpose="cycle test")
    identity = ProfessionalRef(ASSET_TYPES["B3.1"], experience.object_id)
    wrong = reference_use.model_copy(update={"target": reference("B3.4", judgment)})
    with pytest.raises(AuthorizationDenied):
        category.validate(ev, experience.object_id, experience.definition.model_copy(update={"references": (wrong,)}))
    cyclic = category.edit(ev, experience.object_id, experience.definition.model_copy(update={"references": (reference_use,)}),
                           expected_revision=2)
    u.approve("B3.1", cyclic)
    asset_id = catalog.ids["B3.1"]
    current = u.lifecycle.get_lifecycle(ev, asset_id)
    with pytest.raises(AuthorizationDenied):
        u.lifecycle.activate(ev, asset_id, ProfessionalVersion(identity, str(cyclic.revision)),
                             expected_revision=current.revision, reason="cyclic required references")
    assert u.lifecycle.get_lifecycle(ev, asset_id) == current
    method = u.b3.for_kind("B3.2")
    draft = method.get(ev, OBJECT_ID)
    experience_use = ReferenceUse(target=reference("B3.1", experience), position="inputs", purpose="采用授权调查经验")
    updated = draft.definition.model_copy(update={"references": (*draft.definition.references, experience_use)})
    newer = method.edit(ev, OBJECT_ID, updated, expected_revision=draft.revision)
    assert method.dependencies(ev, OBJECT_ID, newer.revision, newer.digest)[-1] == experience_use
    assert u.lifecycle.get_lifecycle(ev, u.state.method_id) == u.event


def test_common_repository_conflict_rollback_and_category_identity(catalog):
    u, ev = catalog.u, catalog.ev
    a = catalog.rows["B3.1"]
    j = catalog.rows["B3.3"]
    key = "be131-same-key"
    experience = u.b3.for_kind("B3.1")
    judgment = u.b3.for_kind("B3.3")
    exp = experience.create(ev, key, a.definition)
    other = judgment.create(ev, key, j.definition.model_copy(update={"name": exp.definition.name}))
    assert exp.object_id == other.object_id and exp.definition.name == other.definition.name and exp.digest != other.digest
    bindings = tuple(u.assets.register_asset(ev, ProfessionalRef(ASSET_TYPES[kind], key),
                                             responsibility=Responsibility(OWNER)) for kind in ("B3.1", "B3.3"))
    assert bindings[0] != bindings[1]
    barrier = Barrier(2)

    def edit(index):
        barrier.wait(timeout=5)
        try:
            return experience.edit(ev, key, exp.definition.model_copy(update={"summary": f"concurrent {index}"}),
                                   expected_revision=1)
        except B3Error as failure:
            return failure.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = tuple(pool.map(edit, (1, 2)))
    assert outcomes.count("WRITE_CONFLICT") == 1
    assert [item.revision for item in experience.history(ev, key)[0]] == [1, 2]
    assert judgment.get(ev, key) == other
    with pytest.raises(RuntimeError, match="abort"), u.repo.for_kind("B3.3").transaction() as store:
        store.append(replace(other, object_id="be131-rollback"))
        raise RuntimeError("abort")
    with pytest.raises(AuthorizationDenied):
        judgment.get(ev, "be131-rollback")


def test_new_category_projection_failure_keeps_current_professional_authority(catalog):
    u, ev = catalog.u, catalog.ev
    category = "B3.5"
    row, asset_id = catalog.rows[category], catalog.ids[category]
    methods = u.b3.for_kind(category)
    revised = methods.edit(ev, row.object_id, row.definition.model_copy(update={"summary": "试验：故障后读取最新有效建议"}),
                           expected_revision=2)
    u.approve(category, revised)
    projection = u.state.projection
    old_generation = projection.read((asset_id,))[asset_id][0]

    class BrokenProjection:
        read = projection.read

        def compare_and_set(self, *args):
            raise A4Error("UNAVAILABLE")

    u.active[0] = u.service(projection=BrokenProjection())
    try:
        current = u.lifecycle.get_lifecycle(ev, asset_id)
        ref = ProfessionalRef(ASSET_TYPES[category], row.object_id)
        u.lifecycle.activate(ev, asset_id, ProfessionalVersion(ref, "3"), expected_revision=current.revision,
                             reason="commit even when projection is unavailable")
        assert projection.read((asset_id,))[asset_id][2]["digest"] == row.digest
        search = u.active[0].discover(ev, DiscoverQuery(kind=ref.kind.name, query=row.definition.name))
        assert search["items"][0]["exact_reference"]["digest"] == revised.digest
        assert u.a4.rebuild_projection((asset_id,)) == {asset_id: "REFRESHED"}
        assert u.a4.rebuild_projection((asset_id,)) == {asset_id: "UNCHANGED"}
        assert not projection.compare_and_set(asset_id, old_generation, None, None)
    finally:
        u.active[0] = u.a4


def test_migration_conflicting_destination_is_never_overwritten(upgraded):
    u = upgraded
    key = "be131-copy-conflict"
    legacy = u.state.methods.create(u.ev, key, u.row.definition)
    common = u.b3.for_kind("B3.2")
    different = common.create(u.ev, key, legacy.definition.model_copy(update={"summary": "conflict fixture"}))
    with pytest.raises(RuntimeError, match="B32_MIGRATION_CONFLICT"):
        migrate(connect("migration"))
    assert common.get(u.ev, key) == different and u.state.methods.get(u.ev, key) == legacy
