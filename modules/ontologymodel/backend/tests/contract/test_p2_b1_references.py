"""J05: choose and revalidate exact B1 paths through the ABC HTTP provider."""

from base64 import b64encode
import json

from scripts.initialization.supply_chain.business_data.seed import build_rows
from backend.tests.contract.test_p1_draft_mysql import storage
from backend.tests.contract.test_p2_b1_browser import PREFIX, SC, SUPPLY, load_package
from backend.tests.contract.test_p2_b1_workbench import api, call, revision, review


PICK = "reference-candidates"
CHECK = "validate-reference"
TTL = PREFIX + """
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
ex:Book a owl:Class ; rdfs:subClassOf ex:Work .
ex:Work a owl:Class .
ex:Author a owl:Class .
ex:writer a owl:ObjectProperty, owl:FunctionalProperty ; rdfs:domain ex:Work ; rdfs:range ex:Author .
ex:editor a owl:ObjectProperty, owl:InverseFunctionalProperty ; rdfs:domain ex:Book ; rdfs:range ex:Author .
ex:price a owl:DatatypeProperty, owl:FunctionalProperty ; rdfs:domain ex:Book ; rdfs:range xsd:decimal ;
    rdfs:label "价格"@zh .
<urn:other:price> a owl:DatatypeProperty ; rdfs:domain ex:Book ; rdfs:range xsd:integer ; rdfs:label "价格"@zh .
ex:name a owl:DatatypeProperty, owl:FunctionalProperty ; rdfs:domain ex:Author ; rdfs:range xsd:string .
ex:date a owl:DatatypeProperty ; rdfs:domain ex:Book ; rdfs:range xsd:date .
ex:untyped a owl:DatatypeProperty ; rdfs:domain ex:Book .
"""


def activate(api, key, **base):
    tag = key["domain"] + key["version"]
    saved = call(api, "save", dict(key, name=key["domain"], kind="B1_MODEL", **base), "save-" + tag)
    review(api, saved, key)
    return call(api, "publish", revision(saved), "pub-" + tag)


def ref(key, iri, kind="CLASS"):
    return dict(key, source="B1", iri=iri, kind=kind)


def field(key, name):
    return ref(key, "urn:test:" + name, "DATATYPE_PROPERTY")


def test_same_label_position_filters_and_exact_field(api):
    key = load_package(api, TTL)
    activate(api, key)
    data = dict(key, position="measure")
    book = call(api, PICK, dict(data, query="book"))["items"][0]["target"]
    assert book == ref(key, "urn:test:Book")
    assert call(api, PICK, dict(data, query="价格"))["items"][0]["target"] == book
    data["start"] = book
    assert call(api, PICK, dict(data, kind="DATATYPE_PROPERTY"))["total"] == 2
    page = call(api, PICK, dict(data, query="价格", limit=1))
    assert page["total"] == 2 and len(page["items"]) == 1
    other = call(api, PICK, dict(data, limit=1, offset=1, query="价格"))["items"][0]
    assert {page["items"][0]["field"]["iri"], other["field"]["iri"]} == {"urn:test:price", "urn:other:price"}
    price = dict(data, field=field(key, "price"))
    assert call(api, CHECK, price)["valid"]
    assert call(api, CHECK, dict(price, expected_type="integer"))["issues"] == ["TYPE_MISMATCH"]
    assert call(api, CHECK, dict(data, field=field(key, "date")))["issues"] == ["TYPE_MISMATCH", "UNKNOWN_CARDINALITY"]
    assert "UNKNOWN_TYPE" in call(api, CHECK, dict(data, field=field(key, "untyped")))["issues"]
    assert [i["name"] for i in call(api, PICK, dict(data, position="time"))["items"] if "field" in i] == ["urn:test:date"]
    for bad in [field(key, "name"), dict(price["field"], digest="a"*64), book]:
        call(api, CHECK, dict(data, field=bad), status=422)
    call(api, CHECK, dict(price, valid=True), status=400)


def test_filtered_before_paging_without_field_name_leakage(api):
    key = load_package(api, TTL)
    activate(api, key)
    data = dict(key, position="measure", start=ref(key, "urn:test:Book"))
    policy = api.scene.providers["policy_provider"]
    grant = policy.grant.side_effect
    policy.grant.side_effect = lambda actor, req: (
        None if any("urn:other:price" in scope for scope in req.scope) else grant(actor, req))
    result = call(api, PICK, dict(data, kind="DATATYPE_PROPERTY", limit=1))
    assert result["total"] == 1 and result["items"][0]["field"] == field(key, "price")
    assert call(api, PICK, dict(key, position="measure", query="urn:other:price"))["total"] == 0
    hidden = ref(key, "urn:other:price", "DATATYPE_PROPERTY")
    assert "price" not in str(call(api, CHECK, dict(data, field=hidden), status=422))
    call(api, PICK, dict(data, peers=[key]), status=400)
    call(api, PICK, dict(data, limit=True), status=400)
    call(api, PICK, dict(data, position="sql"), status=400)


def test_explicit_alternatives_and_reverse_bounds(api):
    key = load_package(api, TTL)
    activate(api, key)
    data = dict(key, position="condition", start=ref(key, "urn:test:Book"))
    choices = call(api, PICK, data)["items"]
    steps = {r["name"]: r["step"] for r in choices if "step" in r}
    assert set(steps) == {"urn:test:writer", "urn:test:editor"}
    writer, editor = steps["urn:test:writer"], steps["urn:test:editor"]
    assert writer["target"] == editor["target"] == ref(key, "urn:test:Author")
    data["field"] = field(key, "name")
    assert call(api, CHECK, dict(data, steps=[writer]))["valid"]
    assert call(api, CHECK, dict(data, steps=[editor]))["issues"] == ["UNKNOWN_CARDINALITY"]
    for bad in (dict(writer, direction="INCOMING"), dict(writer, target=data["start"])):
        call(api, CHECK, dict(data, steps=[bad]), status=422)
    reverse = dict(key, position="relation", start=writer["target"])
    items = call(api, PICK, reverse)["items"]
    assert all(i["step"]["direction"] == "INCOMING" for i in items)
    assert {r["name"]: r["cardinality"] for r in items} == {"urn:test:writer": "UNKNOWN", "urn:test:editor": "SINGLE"}


def test_candidate_must_be_effective_and_current(api):
    key = load_package(api, TTL)
    data = dict(key, position="subject")
    call(api, PICK, data, status=409)
    first = activate(api, key)
    assert call(api, CHECK, dict(data, start=ref(key, "urn:test:Book")))["valid"]
    call(api, PICK, dict(data, digest="f"*64), status=409)
    activate(api, load_package(api, TTL, version="2"), asset_id=first["selector"]["asset_id"],
             expected_lifecycle_revision=1)
    call(api, PICK, data, status=409)
    call(api, CHECK, dict(data, start=ref(key, "urn:test:Book")), status=409)


def test_restrictions_and_collection_intent(api):
    key = load_package(api, TTL + """
        ex:Book rdfs:subClassOf
            [ a owl:Restriction ; owl:onProperty ex:date ; owl:maxCardinality 1 ],
            [ a owl:Restriction ; owl:onProperty ex:writer ; owl:minCardinality 2 ],
            [ a owl:Restriction ; owl:onProperty ex:editor ; owl:maxCardinality 4 ],
            [ a owl:Restriction ; owl:onProperty ex:price ; owl:maxCardinality 0 ],
            [ a owl:Restriction ; owl:onProperty <urn:other:price> ; owl:maxQualifiedCardinality 1 ;
              owl:onDataRange xsd:integer ] .
    """)
    activate(api, key)
    data = dict(key, position="time", start=ref(key, "urn:test:Book"))
    assert call(api, CHECK, dict(data, field=field(key, "date")))["valid"]
    data["position"] = "measure"
    items = {r["name"]: r for r in call(api, PICK, data)["items"]}
    assert items["urn:test:writer"]["issues"] == ["CONFLICT_CARDINALITY"]
    assert items["urn:test:editor"]["issues"] == ["MULTIPLE_CARDINALITY"]
    assert call(api, CHECK, dict(data, field=field(key, "price")))["issues"] == ["FORBIDDEN_CARDINALITY"]
    other = ref(key, "urn:other:price", "DATATYPE_PROPERTY")
    assert call(api, CHECK, dict(data, field=other))["issues"] == ["UNKNOWN_CARDINALITY"]
    assert call(api, CHECK, dict(data, field=other, multiplicity="COLLECTION"))["valid"]


def test_cross_domain_exact_binding_revocation_and_paging(api):
    peer = load_package(api, PREFIX + 'ex:S a owl:Class ; rdfs:label "Vendor" .', "vendors")
    activate(api, peer)
    source = load_package(api, PREFIX + """
        ex:O a owl:Class .
        ex:r a owl:ObjectProperty ; rdfs:domain ex:O ; rdfs:range ex:S .
    """, peers=[peer])
    activate(api, source)
    request = dict(source, position="relation", start=ref(source, "urn:test:O"))
    assert call(api, PICK, request)["total"] == 0
    request["peers"] = [peer]
    step = call(api, PICK, request)["items"][0]["step"]
    assert step["target"] == ref(peer, "urn:test:S")
    assert call(api, CHECK, dict(request, steps=[step]))["valid"]
    reverse = dict(peer, position="relation", peers=[source], start=step["target"])
    back = call(api, PICK, reverse)["items"][0]["step"]
    assert back["direction"] == "INCOMING" and back["target"] == request["start"]
    assert call(api, CHECK, dict(reverse, steps=[back]))["valid"]
    policy = api.scene.providers["policy_provider"]
    grant = policy.grant.side_effect
    policy.grant.side_effect = lambda actor, req: (
        None if req.action == "draft.reference" and "position/relation" in req.scope
        and any("urn:test:S" in scope for scope in req.scope) else grant(actor, req))
    assert call(api, PICK, request)["total"] == 0
    assert call(api, PICK, dict(request, position="reference"))["total"] == 1
    assert "Vendor" not in str(call(api, CHECK, dict(request, steps=[step]), status=422))
    api.scene.blocked.add(("alice", "b1.read"))
    call(api, PICK, request, status=403)


def test_ambiguous_external_iri_is_never_narrowed_by_caller(api):
    peers = [load_package(api, PREFIX + "ex:S a owl:Class .", domain) for domain in ("first", "second")]
    for peer in peers:
        activate(api, peer)
    source = load_package(api, PREFIX + """
        ex:O a owl:Class .
        ex:r a owl:ObjectProperty ; rdfs:domain ex:O ; rdfs:range ex:S .
    """, peers=peers)
    activate(api, source)
    request = dict(source, position="relation", start=ref(source, "urn:test:O"))
    for choices in (peers, peers[:1]):
        assert call(api, PICK, dict(request, peers=choices))["total"] == 0


def test_legacy_index_reparses_verified_source_read_only(api):
    key = load_package(api, TTL)
    activate(api, key)
    members, index, *_ = api.host.b1.packages[1]
    for row in index["entities"]:
        row.pop("functional", None)
        row.pop("inverse_functional", None)
    data = dict(key, position="measure", start=ref(key, "urn:test:Book"), field=field(key, "price"))
    assert call(api, CHECK, data)["valid"]
    members, index, *_ = api.host.b1.packages[1]
    assert all("functional" not in r for r in index["entities"])
    name, raw, digest = members[0]
    members[0] = (name, raw + b" ", digest)
    assert call(api, CHECK, data, status=422)["error"]["code"] == "SOURCE_INTEGRITY_ERROR"


def document(name):
    return json.loads((SUPPLY.parents[1] / (name + ".json")).read_text(encoding="utf-8"))


def test_supply_chain_order_quantity_and_bom_routes(api):
    ontology = document("manifest")["ontology"]
    key = {k: ontology[k] for k in ("domain", "model", "version")}
    member = dict(name=SUPPLY.name, content_base64=b64encode(SUPPLY.read_bytes()).decode())
    key["digest"] = call(api, "import", dict(key, name=key["domain"], members=[member]))["digest"]
    assert key["digest"] == document("ontology/validation")["package_sha256"]
    activate(api, key)
    subjects = call(api, PICK, dict(key, position="subject", limit=100))["items"]
    targets = {row["target"]["iri"] for row in subjects}
    seeds = document("knowledge/seeds")["assets"]
    assert {SC + a["semantic"] for a in seeds if a.get("semantic")} <= targets
    tables = document("mappings/catalog")["production-and-capacity"]["tables"]
    mapped = {r["column"]: r["iri"] for r in tables["production_orders"]["fields"]}
    assert mapped["quantity"] == SC + "planned_amount"
    data = dict(key, position="measure", start=ref(key, SC + "ProductionOrder"))

    def quantity(name):
        return ref(key, SC + name, "DATATYPE_PROPERTY")

    def outgoing():
        return {i["step"]["relation"]["iri"].split("#")[-1]: i["step"]
                for i in call(api, PICK, dict(data, limit=100))["items"]
                if "step" in i and i["step"]["direction"] == "OUTGOING"}

    amount = call(api, CHECK, dict(data, field=quantity("planned_quantity")))
    assert amount["valid"] and amount["datatype"] == "decimal" and amount["bounds"] == ["SINGLE"]
    for wrong in ("planned_amount", "unit", "valid_from"):
        call(api, CHECK, dict(data, field=quantity(wrong)), status=422)
    item = outgoing()["production_order_item_ref"]
    assert item["target"]["iri"] == SC + "FinishedItem"
    data["steps"] = [item]
    routes = outgoing()
    assert {"defined_by", "bom_ref", "has_bom_header"} <= routes.keys()
    data["steps"].append(routes["has_bom_header"])
    assert "applicable_plant" not in outgoing()
    data["steps"].append(outgoing()["contains_bom_line"])
    line = dict(data, field=quantity("quantity_per"))
    assert call(api, CHECK, line)["issues"] == ["UNKNOWN_CARDINALITY"]
    assert call(api, CHECK, dict(line, multiplicity="COLLECTION"))["valid"]
    data["steps"].append(outgoing()["child_item"])
    assert data["steps"][-1]["target"]["iri"] == SC + "Item"
    path = call(api, CHECK, dict(data, position="relation"))
    assert path["bounds"] == ["SINGLE", "UNKNOWN", "UNKNOWN", "SINGLE"]

    orders = dict(key, position="time", start=ref(key, SC + "CustomerOrder"))
    promise = next(i["step"] for i in call(api, PICK, dict(orders, limit=100))["items"]
                   if "step" in i and i["step"]["relation"]["iri"] == SC + "generates")
    dates = dict(orders, steps=[promise], field=quantity("commitment_committed_date"), expected_type="date")
    assert call(api, CHECK, dates)["issues"] == ["UNKNOWN_CARDINALITY"]
    assert call(api, CHECK, dict(dates, multiplicity="COLLECTION"))["bounds"] == ["UNKNOWN", "SINGLE"]


def test_supply_chain_seed_scopes_against_independent_oracle():
    scenario = document("scenarios/scenarios")
    oracle = document("scenarios/independent-oracle")
    rows = build_rows(document("manifest")["observation"])
    stock, bom = scenario["SC-02"], scenario["SC-04"]
    order, = [r for r in rows["production_orders"] if r["prod_order_id"] == "WO-01"]
    assert (order["item_id"], order["plant_id"], order["quantity"], order["unit"]) == (
        bom["item"], bom["plant"], bom["quantity"], bom["unit"])

    def header(item, at):
        row, = [h for h in rows["bom_headers"] if h["item_id"] == item and h["plant_id"] == bom["plant"]
                and h["status"] == "RELEASED" and h["effective_from"] <= at < h["effective_to"]]
        return row["bom_id"]

    assert header("P001", "2026-05-31") == "BH-OLD"
    assert header("P001", "2026-06-01") == header(bom["item"], bom["at"]) == order["bom_id"] == "BH-01"
    assert header("M001", bom["at"]) == "BH-02"
    # Independent fixed two-level example. No generic expansion algorithm in B1.
    usage = {(r["bom_id"], r["component_item_id"]): r["quantity_per"] for r in rows["bom_items"]
             if r["unit"] == bom["unit"] and r["scrap_rate"] == 0}
    root = order["quantity"]
    sub = root * usage["BH-01", "M001"]
    leaves = dict(M002=root * usage["BH-01", "M002"], M003=sub * usage["BH-02", "M003"],
                  M004=root * usage["BH-01", "M004"] + sub * usage["BH-02", "M004"])
    assert leaves == oracle["SC-04"]["leaves"]
    assert leaves[stock["item"]] == stock["need"]
    stamp = stock["observation"].removesuffix("Z").replace("T", " ")

    def matches(row):
        return (row["item_id"], row["plant_id"], row["unit"]) == (stock["item"], stock["plant"], stock["unit"])

    inventory = [r for r in rows["inventory"] if matches(r) and r["last_updated"] == stamp
                 and r["reservation_scope"] == "OTHER_DEMANDS"]
    inbound = [r for r in rows["inventory_inbound"] if matches(r) and r["observed_at"] == stamp
               and r["status"] in ("CONFIRMED", "SHIPPED") and r["expected_arrival_date"] <= stock["need_date"]]
    expected = oracle["SC-02"]
    assert sorted(r["inventory_id"] for r in inventory) == expected["on_hand_keys"] == expected["reserved_keys"]
    assert sorted(r["inbound_id"] for r in inbound) == expected["inbound_keys"]
    available = sum(r["on_hand_qty"] - r["reserved_qty"] for r in inventory) + sum(r["quantity"] for r in inbound)
    assert available == expected["projected"]
    assert stock["need"] - available == expected["short"] == oracle["SC-04"]["short"]["M002"]
