from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from mysql.connector import Error

from backend.tests.fixtures.int02_provider import KEY, OfflineScene
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a5_associations import AssociationService, Endpoint, OrdinaryAssociation
from cognitive_platform.domains.a_assets.a5_mysql import MySQLRepository
from cognitive_platform.domains.b_cognition.b1_model import Model, Version
from cognitive_platform.domains.g_governance.access_control import AccessControl


ROOT = KEY.asset_id
PEER = "d" * 32
CONTEXT = f"/api/a4/assets/{ROOT}/context"
UNAVAILABLE = {"visibility": "UNAVAILABLE", "items": []}
VISIBLE_EMPTY = {"visibility": "VISIBLE_ONLY", "items": []}


@pytest.fixture
def projection():
    scene = OfflineScene()
    root = scene.assets.assets[ROOT]
    peer_ref = replace(root.snapshot.ref, object_id="association-peer")
    root_key = Version(Model(root.snapshot.ref.domain, root.snapshot.ref.object_id), scene.exact.version)
    peer_key = Version(Model(peer_ref.domain, peer_ref.object_id), scene.exact.version)
    read_model, read_version = scene.b1.model.side_effect, scene.b1.version.side_effect
    scene.b1.model.side_effect = lambda key: (
        {"key": key, "label": "Association peer"} if key == peer_key.model else read_model(key)
    )
    scene.b1.version.side_effect = lambda key, lock=False: (
        dict(read_version(root_key, lock), id=2) if key == peer_key else read_version(key, lock)
    )
    scene.assets.assets[PEER] = replace(root, asset_id=PEER, snapshot=replace(root.snapshot, ref=peer_ref))
    root_event = scene.lifecycle.latest(ROOT)
    peer_version = replace(root_event.version, asset_id=PEER, key=replace(root_event.version.key, ref=peer_ref))
    scene.lifecycle.append(replace(root_event, version=peer_version))
    scene.security.asset_ids_allowed = (ROOT, PEER)

    source = Endpoint(asset_id=ROOT, version=scene.exact.version, digest=scene.exact.digest)
    edge = OrdinaryAssociation(kind="RELATED_TO", source=source, target=source.model_copy(update={"asset_id": PEER}))
    row = (edge.association_id, edge.model_dump_json())
    cursor = Mock()
    cursor.fetchall.return_value = (row,)
    cursor.fetchone.return_value = row
    connection = Mock()
    connection.cursor.return_value = cursor
    connect = Mock(return_value=connection)
    scene.mapping.outgoing_associations = Mock(side_effect=AssertionError("Mapping connection used by A4"))
    providers = scene.build(connections=replace(scene.ports["connections"], a5_associations=connect))
    connect.assert_not_called()
    access = AccessControl(scene.security, scene.security)
    versions = {ROOT: root_event.version, PEER: peer_version}
    ordinary = AssociationService(MySQLRepository(connect), access=access, semantic=None,
                                  effective_versions=SimpleNamespace(get=lambda _, asset: versions[asset]))
    runtime = TrustedHttpRuntime(lambda _: scene.security.first, lambda _: None)
    with TestClient(compose_api(providers, runtime)) as client:
        yield client, scene, edge, ordinary, connect, connection, cursor
    scene.mapping.outgoing_associations.assert_not_called()


def read_standard(client):
    response = client.get(CONTEXT, params={"level": "STANDARD"})
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    return response.json()["associations"]


def test_standard_matches_a5_outgoing_on_dedicated_read_connection(projection):
    client, scene, edge, ordinary, _, connection, cursor = projection
    outgoing = ordinary.outgoing(scene.security.first, ROOT)
    assert outgoing == (edge,)
    assert read_standard(client) == {"visibility": "VISIBLE_ONLY", "items": [
        {"kind": item.kind, "target_asset_id": item.target.asset_id} for item in outgoing
    ]}
    reads = cursor.execute.call_args_list
    assert {call.args[1] for call in reads} == {(ROOT,), (edge.association_id,)}
    assert all(call.args[0].startswith("SELECT ") and "FROM a5_ordinary_association " in call.args[0] for call in reads)
    assert all(call.kwargs["readonly"] is True for call in connection.start_transaction.call_args_list)


@pytest.mark.parametrize("action", ["a4.associations.read", "a5.association.read"])
def test_standard_hides_denied_edge(projection, monkeypatch, action):
    client, scene, edge, ordinary, _, _, _ = projection
    scope = (f"a4/link/{ROOT}/{edge.kind}/{PEER}" if action.startswith("a4.")
             else f"a5/association/{edge.association_id}")
    grant = scene.security.grant

    def deny_edge(principal, request):
        if principal.subject == "offline-app" and request.action == action and scope in request.scope:
            return None
        return grant(principal, request)

    monkeypatch.setattr(scene.security, "grant", deny_edge)
    assert read_standard(client) == VISIBLE_EMPTY
    assert ordinary.outgoing(scene.security.first, ROOT) == ((edge,) if action.startswith("a4.") else ())


def test_standard_hides_target_outside_a4_candidates(projection):
    client, scene, edge, ordinary, _, _, _ = projection
    scene.security.asset_ids_allowed = (ROOT,)
    assert ordinary.outgoing(scene.security.first, ROOT) == (edge,)
    assert read_standard(client) == VISIBLE_EMPTY
    response = client.get(f"/api/a4/assets/{PEER}/context", params={"level": "STANDARD"})
    assert response.status_code == 404


def test_root_association_denial_does_not_open_connection(projection):
    client, scene, _, _, connect, _, _ = projection
    scene.security.denied.add(("offline-app", "a4.associations.read"))
    assert read_standard(client) == UNAVAILABLE
    connect.assert_not_called()


@pytest.mark.parametrize("failure", ["connect", "select", "recheck"])
def test_database_failure_does_not_disclose_an_observed_edge(projection, failure):
    client, _, _, _, connect, connection, cursor = projection
    if failure == "connect":
        connect.side_effect = Error(errno=2003)
    elif failure == "select":
        cursor.execute.side_effect = Error(errno=1142)
    else:
        cursor.execute.side_effect = [None, None, Error(errno=2013)]
    assert read_standard(client) == UNAVAILABLE
    if failure != "connect":
        connection.rollback.assert_called()
