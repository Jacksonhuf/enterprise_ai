"""Build the V1.2 review candidate from the exact V1.1 RDF graph."""

from rdflib import Graph, Literal, Namespace, OWL, RDF, RDFS, XSD

SC = Namespace("urn:enterprise-cognitive-platform:supply-chain#")
DOMAIN_CHANGES = ("item_id", "item_description", "item_category")
RANGE_CHANGES = ("inventory_item_ref", "parent_item", "child_item", "alt_item_ref")


def build_ontology(baseline):
    original = Graph().parse(baseline, format="turtle")
    graph = Graph()
    for prefix, iri in original.namespaces():
        graph.bind(prefix, iri)
    graph += original
    graph.set((SC.SupplyChainOntology, OWL.versionInfo, Literal("1.2.0")))
    graph.set((SC.SupplyChainOntology, Namespace("http://purl.org/dc/terms/").modified,
               Literal("2026-12-11", datatype=XSD.date)))
    graph.add((SC.SupplyChainOntology, RDFS.comment, Literal("V1.2 审阅候选，沿用既有 IRI", lang="zh")))
    extensions = """
    @prefix sc: <urn:enterprise-cognitive-platform:supply-chain#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    @prefix owl: <http://www.w3.org/2002/07/owl#> .
    @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

    sc:Item a owl:Class ; rdfs:label "物料"@zh .
    sc:FinishedItem rdfs:subClassOf sc:Item .
    sc:ComponentItem a owl:Class ; rdfs:subClassOf sc:Item ; rdfs:label "组件物料"@zh .
    sc:BOMHeader a owl:Class ; rdfs:label "BOM 版本头"@zh .
    sc:PurchaseOrder a owl:Class ; rdfs:label "采购订单"@zh .
    sc:ItemSupplier a owl:Class ; rdfs:label "物料供货资格"@zh .
    sc:QualityCertification a owl:Class ; rdfs:label "质量认证"@zh .
    sc:CustomerContract a owl:Class ; rdfs:label "客户合同版本"@zh .
    sc:Plant a owl:Class ; rdfs:label "工厂"@zh .
    sc:StorageLocation a owl:Class ; rdfs:label "库存库位"@zh .
    sc:RoutingTemplateDependency a owl:Class ; rdfs:label "工艺模板依赖"@zh .
    sc:RoutingAlternative a owl:Class ; rdfs:label "替代工艺记录"@zh .
    sc:OTDResult a owl:Class ; rdfs:label "审核候选的交付统计结果"@zh .

    sc:item_base_unit a owl:DatatypeProperty ; rdfs:domain sc:Item ; rdfs:range xsd:string .
    sc:observed_at a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:dateTime .
    sc:valid_from a owl:DatatypeProperty ; rdfs:range xsd:date .
    sc:valid_to_exclusive a owl:DatatypeProperty ; rdfs:range xsd:date .
    sc:fact_unit a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:string .
    sc:plant_key a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:string .
    sc:record_key a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:string .
    sc:fact_status a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:string .
    sc:customer_grade a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:string .
    sc:order_customer_grade a owl:DatatypeProperty ; rdfs:domain sc:CustomerOrder ; rdfs:range xsd:string .
    sc:order_plant_key a owl:DatatypeProperty ; rdfs:domain sc:CustomerOrder ; rdfs:range xsd:string .
    sc:due_date a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:date .
    sc:planned_amount a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:decimal .
    sc:actual_amount a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:decimal .
    sc:fact_item_key a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:string .
    sc:fact_reference_key a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:string .
    sc:fact_location_key a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:string .
    sc:fact_center_key a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:string .
    sc:inventory_on_hand a owl:DatatypeProperty ; rdfs:domain sc:Inventory ; rdfs:range xsd:decimal .
    sc:inventory_reserved a owl:DatatypeProperty ; rdfs:domain sc:Inventory ; rdfs:range xsd:decimal .
    sc:fact_scope a owl:DatatypeProperty ; rdfs:domain owl:Thing ; rdfs:range xsd:string .
    sc:period_start a owl:DatatypeProperty ; rdfs:domain sc:OTDResult ; rdfs:range xsd:date .
    sc:period_end a owl:DatatypeProperty ; rdfs:domain sc:OTDResult ; rdfs:range xsd:date .
    sc:metric_value a owl:DatatypeProperty ; rdfs:domain sc:OTDResult ; rdfs:range xsd:decimal .
    sc:result_metric_revision a owl:DatatypeProperty ; rdfs:domain sc:OTDResult ; rdfs:range xsd:string .
    sc:result_eligible_count a owl:DatatypeProperty ; rdfs:domain sc:OTDResult ; rdfs:range xsd:integer .
    sc:result_qualified_count a owl:DatatypeProperty ; rdfs:domain sc:OTDResult ; rdfs:range xsd:integer .
    sc:result_observation_batch a owl:DatatypeProperty ; rdfs:domain sc:OTDResult ; rdfs:range xsd:string .
    sc:result_contributor_scope a owl:DatatypeProperty ; rdfs:domain sc:OTDResult ; rdfs:range xsd:string .
    sc:result_time_role a owl:DatatypeProperty ; rdfs:domain sc:OTDResult ; rdfs:range xsd:string .
    sc:result_grain a owl:DatatypeProperty ; rdfs:domain sc:OTDResult ; rdfs:range xsd:string .

    sc:inbound_item a owl:ObjectProperty ; rdfs:domain sc:InTransitItem ; rdfs:range sc:Item .
    sc:purchase_reference a owl:ObjectProperty ; rdfs:domain sc:InTransitItem ; rdfs:range sc:PurchaseOrder .
    sc:destination_plant a owl:ObjectProperty ; rdfs:domain sc:InTransitItem ; rdfs:range sc:Plant .
    sc:contains_bom_line a owl:ObjectProperty ; rdfs:domain sc:BOMHeader ; rdfs:range sc:BOMLevel .
    sc:has_bom_header a owl:ObjectProperty ; rdfs:domain sc:Item ; rdfs:range sc:BOMHeader .
    sc:has_line_alternative a owl:ObjectProperty ; rdfs:domain sc:BOMLevel ; rdfs:range sc:AlternativeItem .
    sc:qualification_supplier a owl:ObjectProperty ; rdfs:domain sc:ItemSupplier ; rdfs:range sc:Supplier .
    sc:qualification_item a owl:ObjectProperty ; rdfs:domain sc:ItemSupplier ; rdfs:range sc:Item .
    sc:certification_for a owl:ObjectProperty ; rdfs:domain sc:QualityCertification ; rdfs:range sc:ItemSupplier .
    sc:contract_customer a owl:ObjectProperty ; rdfs:domain sc:CustomerContract ; rdfs:range sc:Customer .
    sc:contract_item a owl:ObjectProperty ; rdfs:domain sc:CustomerContract ; rdfs:range sc:Item .
    sc:applicable_plant a owl:ObjectProperty ; rdfs:range sc:Plant .
    sc:template_resource a owl:ObjectProperty ; rdfs:domain sc:OperationTemplate ; rdfs:range sc:WorkCenter .
    sc:routing_item a owl:ObjectProperty ; rdfs:domain sc:Routing ; rdfs:range sc:Item .
    sc:storage_plant a owl:ObjectProperty ; rdfs:domain sc:StorageLocation ; rdfs:range sc:Plant .
    sc:template_dependency_route a owl:ObjectProperty ; rdfs:domain sc:RoutingTemplateDependency ; rdfs:range sc:Routing .
    sc:template_predecessor a owl:ObjectProperty ; rdfs:domain sc:RoutingTemplateDependency ; rdfs:range sc:OperationTemplate .
    sc:template_successor a owl:ObjectProperty ; rdfs:domain sc:RoutingTemplateDependency ; rdfs:range sc:OperationTemplate .
    sc:main_route a owl:ObjectProperty ; rdfs:domain sc:RoutingAlternative ; rdfs:range sc:Routing .
    sc:alternative_route a owl:ObjectProperty ; rdfs:domain sc:RoutingAlternative ; rdfs:range sc:Routing .
    sc:setup_from_item a owl:ObjectProperty ; rdfs:domain sc:SetupTimeMatrix ; rdfs:range sc:Item .
    sc:setup_to_item a owl:ObjectProperty ; rdfs:domain sc:SetupTimeMatrix ; rdfs:range sc:Item .
    """
    graph.parse(data=extensions, format="turtle")
    for name in DOMAIN_CHANGES:
        graph.set((SC[name], RDFS.domain, SC.Item))
    for name in RANGE_CHANGES:
        graph.set((SC[name], RDFS.range, SC.Item))
        graph.remove((SC[name], SC.modelingStatus, Literal("OPEN_EXTERNAL_ENTITY")))
        graph.set((SC[name], RDFS.comment, Literal("统一引用物料身份；成品和组件是可重叠的角色。", lang="zh")))
    return original, graph


def canonical_turtle(graph):
    # N-Triples without blank nodes is also valid Turtle. Sorting fixes the package bytes.
    return "".join(sorted(graph.serialize(format="nt").splitlines(keepends=True))).encode("utf-8")
