"""P1-3 provider acceptance. The host and model proposals are deterministic test inputs."""
from types import SimpleNamespace

import pytest

from app import store
from test_d3_method import api, host, metrics, path, published, repair, storage, support
from test_d2_program import DATES, PREFIX, activate, load_package
from backend.tests.contract.test_p12_sets import scenario, runtime
from cognitive_platform.domains.a_assets.a4_model import (
    A4Error, ConsumerContextQuery, ContextReference, DiscoverQuery, ExactReference,
)

pytestmark = pytest.mark.parametrize("published", [support], indirect=True)
TTL = PREFIX + """@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
ex:Park a owl:Class ; rdfs:label "园区"@zh .
ex:Building a owl:Class ; rdfs:label "楼栋"@zh .
ex:Ticket a owl:Class ; rdfs:label "报修单"@zh .
ex:houses a owl:ObjectProperty ; rdfs:domain ex:Park ; rdfs:range ex:Building .
ex:requests a owl:ObjectProperty ; rdfs:domain ex:Building ; rdfs:range ex:Ticket .
""" + "".join(f"ex:{name} a owl:DatatypeProperty, owl:FunctionalProperty ; rdfs:domain ex:{kind} ; "
              f"rdfs:range xsd:{dtype} .\n" for kind, name, dtype in (
                  ("Park", "parkKey", "string"), ("Ticket", "state", "string"), ("Ticket", "ticket", "string"),
                  ("Ticket", "park", "string"), ("Ticket", "due", "date"), ("Ticket", "onTime", "boolean")))


@pytest.fixture
def supply(api):
    model = load_package(api, TTL)
    activate(api, model)
    return model


@pytest.fixture
def catalog(path, api, monkeypatch):
    prepare_catalog(path, api, monkeypatch)
    return path


def prepare_catalog(p, api, monkeypatch):
    records = api.scene.store
    monkeypatch.setattr(records, "list_assets", lambda ids: tuple(records.assets[i] for i in ids), raising=False)
    monkeypatch.setattr(records, "latest_many", lambda ids: {i: records.latest(i) for i in ids}, raising=False)
    service = p.providers.a4._service
    monkeypatch.setattr(service, "_cursor_key", b"q" * 32)
    monkeypatch.setattr(service._projection, "read", lambda ids: {}, raising=False)


def find(p, name, kind):
    hits = p.providers.a4.discover("m:alice", DiscoverQuery(query=name, kind=kind, include_related=False))
    assert not hits["next_cursor"] and not hits["ambiguous"]
    return hits["items"]


def discover(p, name, kind, *, steps=()):
    hit, = find(p, name, kind)
    match, = hit["matches"]
    assert not hit["matches_truncated"] and hit["status"] == "EFFECTIVE"
    exact = ExactReference(**match["reference"])
    ref = ContextReference(hit["asset_id"], exact, steps=steps)
    doc = p.providers.a4.get_context_bundle("m:alice", ConsumerContextQuery((ref,), version=2, depth=0))
    assert doc["execution_readiness"] == "UNKNOWN"
    row, = [r for r in doc["contents"] if r["reference"]["asset_id"] == hit["asset_id"]]
    assert row["untrusted"] and "config_ref" not in str(row)
    return SimpleNamespace(hit=hit, exact=exact, reference=row["reference"], content=row["content"])


def test_first_page_cannot_resolve_a_cross_domain_homonym(catalog, api, supply, monkeypatch):
    other = load_package(api, PREFIX + 'ex:Campus a owl:Class ; rdfs:label "园区"@zh .', domain="other")
    activate(api, other)
    a4 = catalog.providers.a4
    criteria = dict(query="园区", kind="B1_MODEL", include_related=False, limit=1)
    first = a4.discover("m:alice", DiscoverQuery(**criteria))
    assert first["ambiguous"] and first["next_cursor"]
    second = a4.discover("m:alice", DiscoverQuery(**criteria, cursor=first["next_cursor"]))
    assert second["ambiguous"] and not second["next_cursor"]
    assert len({page["items"][0]["asset_id"] for page in (first, second)}) == 2
    chosen = a4.discover("m:alice", DiscoverQuery(**criteria, domain=supply["domain"]))
    assert not chosen["ambiguous"] and not chosen["next_cursor"]
    assert chosen["items"][0]["matches"][0]["reference"]["digest"] == supply["digest"]
    ids = tuple(f"{i:032x}" for i in range(33))
    monkeypatch.setattr(a4._service, "_discovery_scope", SimpleNamespace(asset_ids=lambda *args: ids))
    with pytest.raises(A4Error, match="UNAVAILABLE"):
        a4.discover("m:alice", DiscoverQuery(**criteria))


def property_of(owner, kind, target):
    paths = {p["iri"] for p in owner.content["paths"]
             if p["direction"] == "OUTGOING" and p["cardinality"] not in ("FORBIDDEN", "CONFLICT")}
    match, = [u for rel in owner.content["local_structure"] for u in [rel["unit"]]
              if kind in u["kinds"] and owner.exact.iri in u["domains"] and u["iri"] in paths
              and target in u["ranges"]]
    return match["iri"]


@pytest.fixture
def selected(catalog, scenario, supply, host, api):
    from cognitive_platform.domains.a_assets.a5_model import Anchor
    from cognitive_platform.domains.b_cognition.b1_model import Member
    from test_p12_semantic import providers

    p = catalog
    park, building, ticket = [discover(p, name, "B1_MODEL") for name in ("园区", "楼栋", "报修单")]
    assert park.exact.digest == building.exact.digest == ticket.exact.digest == supply["digest"]
    published = SimpleNamespace(member=Member("orders.ttl", TTL.encode()), anchor=Anchor(**supply),
                                asset_id=park.hit["asset_id"], revision=park.exact.activation_revision)
    rt = scenario({"Park": ["N", "S"], "Building": ["H1", "H2"], "Ticket": ["T1", "T2", "T3"]},
                  {"parkKey": ("Park", dict(N="甲", S="乙")),
                   "state": ("Ticket", dict(T1="OPEN", T2="OPEN", T3="CLOSED"))},
                  {"houses": ("Park", "Building", [("N", "H1"), ("S", "H2")]),
                   "requests": ("Building", "Ticket", [("H1", "T1"), ("H2", "T2"), ("H2", "T3")])},
                  iri=lambda name: "urn:test:" + name, published=published)
    rt.identity.authenticate.side_effect = api.scene.providers["identity_provider"].authenticate
    # The trusted fixture supplies C2 readiness separately from the public knowledge response.
    def context(evidence, uid, level):
        assert uid == published.asset_id and level == "EXECUTION_CONTEXT"
        latest = discover(p, "园区", "B1_MODEL")
        assert latest.reference == park.reference
        return dict(asset=dict(kind="B1_MODEL"), professional_content=dict(
            package_digest=latest.exact.digest, activation_revision=latest.exact.activation_revision),
            execution_readiness="READY", execution=dict(config_ref=rt.active.ref.model_dump())), latest.exact.version

    links = [property_of(park, "OBJECT_PROPERTY", building.exact.iri),
             property_of(building, "OBJECT_PROPERTY", ticket.exact.iri)]
    key = property_of(park, "DATATYPE_PROPERTY", "http://www.w3.org/2001/XMLSchema#string")
    state = next(u["unit"]["iri"] for u in ticket.content["local_structure"]
                 if u["unit"]["iri"] == "urn:test:state" and ticket.exact.iri in u["unit"]["domains"])
    query = dict(query_version=2, object_item=park.exact.iri, select=[dict(name="park", property=key)],
                 where=dict(op="EXISTS", path=links, where=dict(op="TEST", property=state, operator="eq", value="OPEN")))
    result, code = host(providers(rt), SimpleNamespace(context=context), "m:alice", "RELATIONAL_SEMANTIC_QUERY",
                        dict(asset_id=published.asset_id, asset_version=park.exact.version),
                        dict(query_ir=dict(query=query, config=rt.active.ref.model_dump(), call_id="semantic")))
    assert code == 200 and result["status"] == "SUCCESS", result
    assert result["data"]["c2"]["page"]["grain"] == "SUBJECT"
    assert len(rt.queries) == 5 and not p.reads
    return result


def test_semantic_selection_to_approved_method(catalog, selected, host):
    p = catalog
    assert [r["park"] for r in selected["data"]["rows"]] == ["甲", "乙"]
    metric = discover(p, "报修按时完成率", "B2_METRIC")
    gate = discover(p, "按时门槛", "B2_RULE")
    method = discover(p, "质量复核", "B32_METHOD", steps=("review",))
    assert method.hit["asset_id"] == p.method_base["asset_id"]
    assert all(x.content["input_status"] == "DESCRIBED" for x in (metric, gate))
    declarations = {s["id"]: s["results"][0] for s in method.content["steps"]}
    assert declarations["check"]["sources"][0]["row_bindings"] == {"d0": "park"}
    assert declarations["review"]["sources"][0]["expected_outcome"] == "UNSATISFIED"
    window = metric.content["window"]
    assert window["mode"] == "FACTS" and window["period"] == "DAY" and metric.content["dimensions"] == ["d0"]

    # Simulated host, restricted to this question's full period and one named group.
    def admit(proposal):
        names = {x["name"] for x in metric.content["parameters"]}
        return (proposal.keys() == names | {"group"} and
                [proposal["group"]] in window["groups"] and
                all(proposal[name] == window[name] for name in names))

    proposal = dict(DATES, group="d0")
    assert admit(proposal)
    for extra in (dict(config_ref="invented"), dict(value="100"), dict(group="unknown"),
                  dict(start="2026-05-01"), dict(sql="SELECT 1")):
        assert not admit(proposal | extra)
    assert not p.reads

    def run(step, **params):
        declaration = declarations[step]
        target = metric if step == "rate" else gate
        assert declaration["target"] == target.reference
        assert {x["name"] for x in target.content["parameters"]} == params.keys()
        sources = [evidence[item["step_id"]] for item in declaration["sources"]]
        selection = dict(base=p.method_base, run_id="authorized-run", step_id=step,
                         result_id=declaration["result_id"], evidence=sources)
        payload = dict(parameters=params, dimensions=[proposal["group"]]) if step == "rate" else dict(inputs=params)
        result, code = host(p.providers, p.reader, "m:alice", "BASIC_METRIC" if step == "rate" else "BASIC_RULE",
                            dict(asset_id=target.hit["asset_id"], asset_version=target.exact.version),
                            payload, step=selection)
        assert code == 200, result
        evidence[step] = result["evidence_ref"]
        return result["data"]

    evidence = {}
    period = {k: proposal[k] for k in ("start", "end")}
    rates = run("rate", **period)
    assert {r["dimensions"]["d0"]: r["value"] for r in rates["rows"]} == {"甲": "50.00", "乙": "100.00"}
    outcomes, reviews = {}, []
    allowed = {"甲", "乙"}
    for row in selected["data"]["rows"]:
        park = row["park"]
        assert park in allowed
        # Explicit approved park input. The query page itself has no method result binding.
        outcomes[park] = run("check", park=park, **period)["outcome"]
        if outcomes[park] == declarations["review"]["sources"][0]["expected_outcome"]:
            run("review", park=park, **period)
            reviews.append(park)
    assert outcomes == {"甲": "UNSATISFIED", "乙": "SATISFIED"} and reviews == ["甲"]
    assert len(p.reads) == 1
    assert store.get_evidence(evidence["review"])["upstream"]["receipt"]["dependencies"][0][
        "prior_evidence_id"] == evidence["rate"]
    p.call("check", [selected["evidence_ref"]], run="authorized-run", ok=False)
    assert len(p.reads) == 1
