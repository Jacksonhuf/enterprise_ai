"""Opt-in P4-2 local HTTP exercise. Only independent mappings, no seed modifications or DDL."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
import re
from secrets import token_hex
from types import SimpleNamespace

from fastapi.testclient import TestClient

from cognitive_platform.a5_publish_enable import PublicationConfirmations, PublishIntent, PublishRequest
from cognitive_platform.abc_provider import AbcConnections, build_abc_providers
from cognitive_platform.c1_workbench import C1WorkbenchDependencies
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets.a5_service import C1StructureReader
from cognitive_platform.domains.c_resources.c1_mysql import MySQLRepository
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c1_structure import MySQLRelationReader
from cognitive_platform.domains.c_resources.c2_dependencies import C1Readiness
from cognitive_platform.domains.c_resources.c2_model import AuditReceipt, Scope, digest
from cognitive_platform.mapping_workbench import MappingDependencies
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.initialization.supply_chain import local_02_activation as ac, local_02_mapping as am, local_02_runtime as rt


# Fixed business samples and independent oracle. Never used as a production reader.
CASES = {
    "shift": (am.TARGET, "facts_ro", ("t04-facts-work-center-shifts",),
              (("shift", "shift-name", "SHIFT-WC-N1", "work_center_shifts", "shift_id", "shift_name"),)),
    "stock": (am.STOCK_TARGET, "facts_stock_ro", ("t04-facts-inventory", "t04-facts-inventory-inbound"),
              (("inventory", "inventory-on-hand-qty", "INV-01", "inventory", "inventory_id", "on_hand_qty"),
               ("inventory-inbound", "inventory-inbound-quantity", "IN-01", "inventory_inbound", "inbound_id", "quantity"))),
    "result": (am.RESULT_TARGET, "facts_result_ro", ("t04-facts-metric-results",),
               tuple(("result", "result-" + col.replace("_", "-"), "OTD-JUNE-N", "metric_results", "result_id", col)
                     for col in ("qualified_count", "eligible_count", "value"))),
}


def unused(*_):
    raise AuthorizationDenied()


def exercise(run, name, phase, auth, verifier, readonly, mappings, runtime, channels, host, *, result_check=None):
    prefix = {"result": "p52", "stock": "p53"}.get(name) if result_check else "p42"
    if result_check and name in ("stock", "result") and run.startswith("p62-test-"):
        prefix = "p62"
    if result_check and name == "stock" and run.startswith("p63-test-"):
        prefix = "p63"
    if result_check and name == "stock" and run.startswith("p73-test-"):
        prefix = "p73"
    if not __debug__ or not re.fullmatch(prefix + "-test-[a-f0-9]{8}", run):
        raise ValueError("An independent P4-2 identifier and enabled assertions are required")
    original, role, resources, tests = CASES[name]
    target = run + "-" + name
    key = dict(asset_id=ac.ASSET, mapping_id=target)
    source = {"shift": "t04-facts-mysql", "stock": "t04-facts-stock-source",
              "result": "t04-facts-result-source"}[name]
    evidence = auth.evidence
    context = auth.authenticate(evidence)
    assert context is not None
    auth.allow("b1.read", "b1.model", ac.VERSION.model.scope())
    auth.allow("b1.read", "b1.version", ac.VERSION.scope())
    auth.allow("a1.read", "a1.binding", ac.REF.scope())
    auth.allow("a123.read", "a123.asset", ac.SCOPE)
    auth.allow("a6.read", "a6.lifecycle", ac.SCOPE)
    ids = ["c1/resource/" + r for r in resources]
    scope = ["c1/source/" + source, *ids]
    for action in ("read", "physical", "structure.read"):
        auth.allow("c1." + action, "c1.metadata", "tenant/" + run, *scope, *(i + "/revision/1" for i in scope))
    auth.allow("a5.catalog", "a5.mapping", "tenant/" + run)
    for action in ("validate", "create", "revise", "derive", "publish", "revoke", "read"):
        auth.allow("a5." + action, "a5.mapping", "a5/mapping/" + target, *ids)
    auth.allow("a5.read", "a5.mapping", "a5/mapping/" + original)
    auth.allow("a5.validate", "a5.mapping", "a5/mapping/" + original)
    for action in ("read", "prepare", "validate", "provision", "activate", "query"):
        auth.allow("c2." + action, "c2.runtime", ac.SCOPE, "a5/mapping/" + target)

    def connect(s, db):
        if (s.source_id, s.host, s.port, s.credential_ref, db) != (
                source, "127.0.0.1", 3306, "T04R1." + role.upper(), "cognitive_platform_data"):
            raise AuthorizationDenied()
        return channels[role](role)

    reader = MySQLRelationReader(connect)
    c1 = C1Service(MySQLRepository(lambda: readonly("c1")), identity_provider=auth, policy_provider=auth,
                   relation_reader=reader)
    web_events, intents, allowed = [], {}, {}

    def grant(token, caller, request):
        if (token is not evidence or caller != context or request.config.key.mapping_id != target
                or request.query.field_item not in allowed):
            return None
        return Scope(request, context, "p42." + target, auth.expiry, (allowed[request.query.field_item],))

    def record(token, event):
        assert token is evidence and event.config.key.mapping_id == target
        ref = "audit." + digest(event.model_dump(mode="json"))
        host.receipt(ref, event)
        return AuditReceipt(ref=ref, event=event)

    def authorize(token, consent):
        if token is evidence:
            return intents.get(consent)

    deps = C1WorkbenchDependencies(lambda _: run, web_events.append,
                                   lambda _, section: (source,) if section == "sources" else resources, reader)
    providers = build_abc_providers(
        connections=AbcConnections(lambda: readonly("a123"), unused, lambda: mappings("a5"), lambda: readonly("a6"),
                                   lambda: readonly("b1"), lambda: readonly("c1"), lambda: runtime("c2")),
        identity_provider=auth, policy_provider=auth, reviewer_verifier=verifier,
        discovery_scope=SimpleNamespace(asset_ids=unused), structure_reader=C1StructureReader(c1),
        resource_readiness=C1Readiness(c1), deployment_resolver=host, ontop_transport=host.transport,
        confirmation_authority=PublicationConfirmations(auth), scope_authority=SimpleNamespace(resolve=grant),
        audit_port=SimpleNamespace(record=record), c2_limits=rt.LIMITS, resource_workbench=deps,
        mapping_workbench=MappingDependencies(lambda _: (target,), SimpleNamespace(resolve=authorize), host))
    session = token_hex(24)
    app = compose_api(providers, TrustedHttpRuntime(lambda _: None, lambda value: evidence if value == session else None))
    with TestClient(app) as client:
        def post(route, body, status=200):
            path = "/api/c1/workbench/resources/structure" if route == "structure" else "/api/a5/workbench/" + route
            response = client.post(path, headers={"Authorization": "Bearer " + session}, json=body)
            obj = response.json()
            assert response.status_code == status, (route, response.status_code, obj.get("error"))
            return obj

        if phase == "verify":
            assert post("read", dict(mapping_id=target))["formal"]["status"] == "REVOKED"
            assert post("runtime", key)["before"]["current"] is None
            return dict(name=name, state="REVOKED", current=None)

        seed = post("read", dict(mapping_id=original, revision=1))
        assert seed["formal"]["status"] == "PUBLISHED"
        candidate = seed["candidate"] | dict(name=target)
        assert {ref["resource_id"] for ref in candidate["resources"]} == set(resources)
        selections = {}
        for r in resources:
            result = post("structure", dict(source_id=source, source_revision=1, resource_id=r, resource_revision=1))
            selections[r] = result["digest"]
        form = dict(mapping_id=target, candidate=candidate, selections=selections)
        check = post("check", form)
        assert check["valid"], check["issues"]
        print("checked", name, len(candidate["items"]), flush=True)
        if phase == "check":
            return dict(items=len(candidate["items"]), selected=len(resources))

        items = {i["item_id"]: i for i in candidate["items"]}
        for subject, field, value, table, pk, column in tests:
            assert items[field]["column"] == column and items[subject]["keys"] == [pk]
            allowed[field] = items[subject]["template"].format(**{pk: value})
        host.targets = [(subject, field, allowed[field], value, table) for subject, field, value, table, _, _ in tests]
        host.role = role

        def query(ref, subject, field):
            return dict(config=ref, call_id="call." + token_hex(12), query=dict(object_item=subject, field_item=field))

        def stop():
            current = post("read", dict(mapping_id=target))["formal"]
            if current and current["status"] == "PUBLISHED":
                post("revoke", dict(mapping_id=target, expected_generation=current["generation"]))
            pointer = providers.mapping_workbench.runtime(evidence, rt.RuntimeKey(**key))["before"]
            if pointer["current"]:
                err = post("query", query(pointer["current"], *tests[0][:2]), 409)
                assert err["error"]["code"] in ("MAPPING_UNAVAILABLE", "CONFIG_NOT_ACTIVE")
            assert post("runtime", key)["before"]["current"] is None
            print("no active test config", target, flush=True)

        if phase == "stop":
            stop()
            return dict(name=name, stopped=True)
        assert phase == "run"
        found = post("catalog", {})["items"]
        if not found:
            saved = post("save", form)
        else:
            saved = post("read", dict(mapping_id=target))
            assert saved["candidate"] == candidate
        assert saved["mapping_digest"] == check["mapping_digest"]
        version = dict(key=key, revision=saved["revision"], mapping_digest=saved["mapping_digest"], selections=selections)
        verified = post("verify", version)
        assert verified["structure_digest"] == seed["structure_digest"]

        def execute(action, generation):
            intent = PublishRequest.model_validate(dict(
                key=key, revision=version["revision"], mapping_digest=version["mapping_digest"],
                operation_id=token_hex(16), expected_generation=generation, action=action,
                expires_at=datetime.now(UTC) + timedelta(minutes=5), before=post("runtime", key)["before"]))
            consent = token_hex(20)
            intents[consent] = PublishIntent(intent, context)
            body = dict(intent=intent.model_dump(mode="json"), consent=consent, selections=selections)
            state = post("execute", body)
            print(name, action, state["status"], state["failure_code"], state["operation_id"], flush=True)
            assert state["finished"] and not state["failure_code"], (state["failure_code"], state["read_error"])
            assert post("operation", dict(operation_id=intent.operation_id))["status"] == state["status"]
            assert post("execute", body)["status"] == state["status"]
            return state

        try:
            generation = verified["expected_generation"]
            if name == "shift":
                release = execute("PUBLISH", generation)
                assert release["status"] == "PUBLISHED_NOT_ENABLED" and not post("runtime", key)["current"]
                state = execute("ENABLE", generation + 1)
            else:
                state = execute("PUBLISH_ENABLE", generation)
            assert state["status"] == "ENABLED" and state["formal"]["generation"] == generation + 1
            ref = state["candidate"]["config"]
            values = []
            for subject, field, sample, table, pk, column in tests:
                data = post("query", query(ref, subject, field))
                assert not data["has_more"] and len(data["rows"]) == 1
                row = data["rows"][0]
                assert row["subject"]["value"] == allowed[field]
                # Independent comparison only, never an application fallback.
                with channels[role](role) as db, db.cursor() as cursor:
                    cursor.execute(f"SELECT `{column}` FROM `{table}` WHERE `{pk}`=%s", (sample,))
                    ((expected,),) = cursor.fetchall()
                value = row["value"]["value"]
                assert (value == expected if name == "shift" else Decimal(value) == Decimal(expected))
                values.append(value)
            if name == "result":
                numerator, denominator, rate = map(Decimal, values)
                assert denominator > 0 and numerator * 100 == rate * denominator
            invalid = query(ref, *tests[0][:2])
            invalid["query"]["subject"] = "urn:outside:range"
            post("query", invalid, 403)
            if result_check:
                return result_check(deps, c1, saved, candidate, selections, state, ref)
            return dict(name=name, confirmed=values, revision=ref["revision"], generation=generation + 1)
        finally:
            stop()
