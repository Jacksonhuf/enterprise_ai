"""Supply-chain 1.3 semantic delta. Preserve the 1.2 identifiers and the historical member."""
from rdflib import Graph, Literal, OWL, RDF, RDFS, XSD
from rdflib.namespace import DCTERMS

from .v1_2 import SC
from ..business_data.extension import BINDINGS, NEW, SCHEMA


VERSION = "1.3.0"
MEMBER = f"B1_supply_chain_ontology_v{VERSION}.ttl"

# Single-valued at the identified record, never across snapshots, sites or versions.
FIELDS = {
    "CustomerOrder": {
        "order_customer_grade": ("string", "订单客户等级"),
        "order_plant_key": ("string", "订单工厂编号"),
        "order_customer_key": ("string", "订单客户编号"),
        "order_item_key": ("string", "订购物料编号"),
    },
    "ATPCommitment": {
        "atp_order_key": ("string", "承诺所属订单编号"),
        "commitment_quantity": ("decimal", "承诺数量"),
        "commitment_unit": ("string", "承诺数量单位"),
    },
    "OTDResult": {
        "result_id": ("string", "结果记录键"), "metric_value": ("decimal", "交付达成率结果"),
        "result_metric_revision": ("string", "指标定义修订"), "result_grain": ("string", "结果粒度"),
        "result_eligible_count": ("integer", "合格样本数"), "result_qualified_count": ("integer", "按期交付数"),
        "result_observation_batch": ("string", "结果观察批次"), "result_contributor_scope": ("string", "贡献范围"),
        "result_time_role": ("string", "统计时间角色"), "result_unit": ("string", "指标结果单位"),
        "result_observed_at": ("dateTime", "结果观察时间"), "result_plant_key": ("string", "统计工厂编号"),
        "result_customer_grade": ("string", "统计客户等级"), "period_start": ("date", "统计开始日（含）"),
        "period_end": ("date", "统计截止日（不含）"),
    },
    "Item": {"item_base_unit": ("string", "基本计量单位"),
             "procurement_mode": ("string", "自制或外购方式")},
    "ComponentItem": {"component_safety_stock": ("decimal", "组件安全库存水位")},
    "ProductionOrder": {
        "wo_item_key": ("string", "生产物料编号"), "wo_order_key": ("string", "来源订单编号"),
        "wo_plant_key": ("string", "生产工厂编号"), "wo_unit": ("string", "工单数量单位"),
        "wo_bom_key": ("string", "工单冻结根版本键"), "wo_routing_key": ("string", "采用路线版本键"),
    },
    "Operation": {
        "operation_plan_hours": ("decimal", "计划工时"), "operation_actual_hours": ("decimal", "实际工时"),
        "operation_template_key": ("string", "采用工序模板键"), "operation_wo_key": ("string", "所属工单编号"),
        "operation_center_key": ("string", "实际工作中心编号"),
    },
    "CapacityModel": {
        "calendar_key": ("string", "日历记录键"), "calendar_center_key": ("string", "工作中心编号"),
        "work_date": ("date", "容量业务日期"), "base_hours": ("decimal", "基础工时"),
        "maintenance_hours": ("decimal", "已计维护工时"), "overtime_hours": ("decimal", "审核加班工时"),
    },
    "ShiftDef": {"shift_key": ("string", "班次编号"), "shift_center_key": ("string", "工作中心编号")},
    "MaintenancePlan": {
        "maintenance_key": ("string", "维护记录键"), "maintenance_center_key": ("string", "工作中心编号"),
        "maintenance_start": ("dateTime", "维护开始时间"), "maintenance_end": ("dateTime", "维护结束时间"),
        "maintenance_status": ("string", "维护状态"),
    },
    "Inventory": {
        "inventory_on_hand": ("decimal", "现货"), "inventory_reserved": ("decimal", "预留"),
        "reservation_scope": ("string", "预留归属"), "inventory_unit": ("string", "库存数量单位"),
        "inventory_item_key": ("string", "库存物料编号"),
    },
    "InTransitItem": {
        "inbound_source_type": ("string", "在途来源单据类型"),
        "inbound_status": ("string", "在途状态"), "inbound_unit": ("string", "未到货数量单位"),
        "inbound_key": ("string", "在途明细键"), "inbound_item_key": ("string", "在途物料编号"),
        "inbound_plant_key": ("string", "到货工厂编号"), "inbound_location_key": ("string", "目的库位"),
        "inbound_observed_at": ("dateTime", "在途观察时间"),
    },
    "PurchaseOrder": {
        "purchase_key": ("string", "采购行键"), "purchase_item_key": ("string", "采购物料编号"),
        "purchase_plant_key": ("string", "采购目的工厂编号"), "purchase_unit": ("string", "采购数量单位"),
        "purchase_supplier_key": ("string", "供货商编号"), "purchase_ordered": ("decimal", "采购数量"),
        "purchase_received": ("decimal", "累计已收数量"), "purchase_eta": ("date", "采购预计到货日"),
        "purchase_observed_at": ("dateTime", "采购观察时间"), "purchase_status": ("string", "采购状态"),
        "purchase_location_key": ("string", "采购目的库位"),
    },
    "BOMHeader": {
        "header_key": ("string", "BOM 版本头键"), "header_version": ("string", "清单版号"),
        "header_status": ("string", "清单发布状态"), "header_item_key": ("string", "父项物料编号"),
        "header_plant_key": ("string", "适用工厂编号"),
    },
    "BOMLevel": {"bom_line_key": ("string", "BOM 行键"), "line_unit": ("string", "子项用量单位")},
    "AlternativeItem": {
        "alternative_key": ("string", "替代候选键"), "alternative_unit": ("string", "替代数量单位"),
        "alternative_line_key": ("string", "所属 BOM 行键"),
    },
    "CustomerContract": {
        "contract_version_key": ("string", "合同版本键"), "contract_number": ("string", "合同编号"),
        "contract_version": ("integer", "合同版号"), "contract_status": ("string", "合同状态"),
        "substitution_permission": ("integer", "合同替代许可码"),
    },
    "ItemSupplier": {"qualification_key": ("string", "供货资格键"),
                     "qualification_status": ("string", "供货资格状态")},
    "QualityCertification": {"certificate_key": ("string", "认证键"),
                             "certification_status": ("string", "认证状态"),
                             "certification_purpose": ("string", "认证用途")},
    "Plant": {"plant_id_key": ("string", "工厂编号"), "plant_name": ("string", "工厂名称")},
    "EffectivePeriod": {"valid_from": ("date", "有效起日（含）"),
                        "valid_to_exclusive": ("date", "有效止日（不含）")},
}

COMMENTS = {
    "priority_level": "六月等级 STRATEGIC、STANDARD。四月 VIP、Key、Standard。历史订单按订单等级快照统计。",
    "item_category": "样本分类为 MTO、MTS、ATO、COMPONENT。成品和组件角色可以重叠，自制外购方式独立声明。",
    "approval_status": "候选的批准状态。样本 APPROVED、REJECTED。批准仅为准入检查之一。",
    "operation_status": "实际工序状态。SCHEDULED 表示计划已安排，不能据此认定完成。",
    "order_status": "订单快照状态。六月期后 OPEN、DELIVERED。四月 Confirmed、InProgress。有效承诺及交付日另行选取。",
    "production_order_status": "工单计划状态。六月 RELEASED 表示已释放，四月 InProgress、Planned 不等同于已冻结。",
    "inbound_status": "六月 SHIPPED、CONFIRMED、CANCELLED。四月 DELAYED、PLANNED 不自动计入合格供给。",
    "scrap_factor": "映射为额外损耗率。四月源乘数 1.02 归一为 0.02，展开时只乘一次 1 + 损耗率。",
    "source_reported_available": "四月源报告值已包含快照在途，不得再叠加同笔明细，不表示可以即时承诺。",
    "snapshot_inbound": "库存行的汇总快照。独立在途明细按状态、观察点和截止日判定，禁止与本汇总重复相加。",
    "single_source_code": "供应商源记录的单一来源标志。具体物料仍需核实供货关系及资格。",
    "capacity_limit": "源系统供应能力上限。样本未指定周期，不据此直接计算月产能。",
    "freeze_line_path": "工单、冻结批次内从根开始的 BOM 行键路径。根为 /，按路径核验每一级版本。",
    "eta_expected_arrival_date": "同一采购行在一次观察时的预计到货日。历史日期变化不形成新增供给。",
    "wo_bom_key": "工单引用的根版本。冻结需另核本工单及逐级路径证据，四月推演版本不代表已冻结。",
    "substitution_permission": "合同版本内的许可码，1 为允许，0 为禁止。无证不得推定。",
    "substitution_ratio": "每一替代单位可覆盖的原料数量。",
    "bom_id": "历史 BOM 行记录标识。清单行键与版本头键独立。",
    "active_pos": "目标为采购订单。有效性及适用范围须有独立业务依据。",
}


def build_ontology(baseline):
    graph = Graph().parse(data=baseline, format="turtle")
    if set(graph.objects(SC.SupplyChainOntology, OWL.versionInfo)) != {Literal("1.2.0")}:
        raise ValueError("Expected the 1.2.0 baseline")
    graph.set((SC.SupplyChainOntology, OWL.versionInfo, Literal(VERSION)))
    graph.set((SC.SupplyChainOntology, DCTERMS.modified, Literal("2026-12-26", datatype=XSD.date)))
    graph.set((SC.SupplyChainOntology, RDFS.comment, Literal("供应链 P2 演示候选 1.3.0", lang="zh")))
    for parent, title, children in (
        ("PlantScoped", "工厂适用对象", ("BOMHeader", "AlternativeItem", "CustomerContract",
                                     "ItemSupplier", "Routing", "WorkCenter")),
        ("EffectivePeriod", "有效期记录", ("BOMHeader", "AlternativeItem", "CustomerContract",
                                        "ItemSupplier", "Routing", "QualityCertification")),
    ):
        graph.add((SC[parent], RDF.type, OWL.Class))
        graph.add((SC[parent], RDFS.label, Literal(title, lang="zh")))
        for child in children:
            graph.add((SC[child], RDFS.subClassOf, SC[parent]))
    graph.set((SC.applicable_plant, RDFS.domain, SC.PlantScoped))
    graph.set((SC.active_pos, RDFS.range, SC.PurchaseOrder))
    graph.remove((SC.active_pos, SC.modelingStatus, None))
    for name, owner, target, title in (
        ("freeze_order", "WorkOrderBOMFreeze", "ProductionOrder", "冻结记录所属工单"),
        ("eta_purchase", "PurchaseETAObservation", "PurchaseOrder", "预计到货观察所属采购行"),
    ):
        graph.add((SC[name], RDF.type, OWL.ObjectProperty))
        graph.add((SC[name], RDF.type, OWL.FunctionalProperty))
        graph.add((SC[name], RDFS.domain, SC[owner]))
        graph.add((SC[name], RDFS.range, SC[target]))
        graph.add((SC[name], RDFS.label, Literal(title, lang="zh")))
    # Each version header, line and candidate has a single parent via its non-null foreign key.
    for predicate in (SC.has_bom_header, SC.contains_bom_line, SC.has_line_alternative):
        graph.add((predicate, RDF.type, OWL.InverseFunctionalProperty))
    for predicate in (SC.applicable_plant, SC.qualification_supplier, SC.qualification_item,
                      SC.certification_for, SC.contract_customer, SC.contract_item, SC.purchase_reference):
        graph.add((predicate, RDF.type, OWL.FunctionalProperty))
    for name, (owner, _) in BINDINGS.items():
        if name in NEW:
            graph.add((SC[owner], RDF.type, OWL.Class))
            graph.add((SC[owner], RDFS.label, Literal(SCHEMA[name].comment, lang="zh")))
    for owner, fields in FIELDS.items():
        for name, (datatype, label) in fields.items():
            graph.add((SC[name], RDF.type, OWL.DatatypeProperty))
            graph.add((SC[name], RDF.type, OWL.FunctionalProperty))
            graph.set((SC[name], RDFS.domain, SC[owner]))
            graph.set((SC[name], RDFS.range, XSD[datatype]))
            graph.set((SC[name], RDFS.label, Literal(label, lang="zh")))
    for table, (owner, properties) in BINDINGS.items():
        for column in SCHEMA[table].columns:
            if column.name not in properties:
                continue
            term = SC[properties[column.name]]
            kind = {"VARCHAR": "string", "DATE": "date", "DATETIME": "dateTime", "TINYINT": "integer",
                    "INT": "integer", "DECIMAL": "decimal"}[column.sql_type.split("(")[0]]
            graph.add((term, RDF.type, OWL.DatatypeProperty))
            graph.add((term, RDF.type, OWL.FunctionalProperty))
            graph.set((term, RDFS.domain, SC[owner]))
            graph.set((term, RDFS.range, XSD[kind]))
            if not graph.value(term, RDFS.label):
                graph.add((term, RDFS.label, Literal(column.comment, lang="zh")))
    for name, label in {
        "applicable_plant": "适用工厂", "has_bom_header": "物料的清单版本", "contains_bom_line": "包含清单行",
        "has_line_alternative": "清单行替代候选", "qualification_supplier": "资格对应供应商",
        "qualification_item": "资格对应物料", "certification_for": "认证对应资格",
        "contract_customer": "合同客户", "contract_item": "合同产品", "purchase_reference": "来源采购行",
    }.items():
        graph.set((SC[name], RDFS.label, Literal(label, lang="zh")))
    for name, comment in COMMENTS.items():
        graph.set((SC[name], RDFS.comment, Literal(comment, lang="zh")))
    return graph
