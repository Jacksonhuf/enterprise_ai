"""Current workbench inputs. None of the values is a publication or execution receipt."""
from ..ontology.v1_2 import SC


def subject(name, digest):
    return dict(source="B1", domain="supply-chain", model="supply-chain", version="1.3.0",
                digest=digest, kind="CLASS", iri=str(SC[name]))


TERMS = {
    "Inventory": ("库存快照", "在同一物料、工厂、库位、单位和观察时刻记录现货、预留及报告余额。报告可用量可能已经计入在途。"),
    "PurchaseETAObservation": ("采购交期跟踪", "同一采购行在特定时刻记录的预计到货日期。多次观察只描述交期变化，不增加供应量。"),
    "WorkOrderBOMFreeze": ("工单冻结版本", "按工单、冻结批次和自制件路径固定生产依据。回放时逐级使用冻结版本，缺失时停止。"),
    "CustomerOrder": ("客户需求单", "客户在指定工厂对产品数量和需求日提出的要求。数量变更测算不修改正式订单。"),
    "AlternativeItem": ("备选替代料", "一条物料清单行下的替代候选，须同时核实批准、等效数量、供货资格、认证和合同适用性。"),
    "OperationDependency": ("实际工序前置关系", "同一工单中两道实际工序的先后约束，区别于工艺模板的前置关系。"),
    "WorkCenter": ("生产资源中心", "工厂内承担工序的资源单元。名义工时、效率和可用日历分开维护。"),
    "PurchaseOrder": ("采购订单行", "按采购行追踪订购、收货和预计到货。剩余数量随实际收货而减少。"),
    "BOMHeader": ("物料清单版本头", "自制父项在特定工厂和有效区间内适用的物料清单版本。区间含起始日，不含终止日。"),
    "Supplier": ("供方", "供应物料的业务主体。存在供货记录不能单独证明资格有效。"),
    "ProductionOrder": ("制造工单", "生产特定物料的计划和执行载体。计划量不代表已完成量。"),
}


def paragraphs(text):
    return [dict(segments=[dict(text=text)])]


def forms(digest):
    results = {}
    for entity, (alias, definition) in TERMS.items():
        results[entity] = dict(domain="supply-chain", kind="B2_TERM", name_source=dict(kind="OBJECT"),
                               subject=subject(entity, digest), aliases=[alias], definition=definition)

    def knowledge(kind, entity, name, meaning, field, **sections):
        body = {k: paragraphs(v) for k, v in sections.items()}
        body[field][0]["segments"].append(dict(ref_id="subject"))
        results[kind] = dict(domain="supply-chain", kind=kind, name=name,
                             content=dict(definition=meaning, summary=meaning, sections=body),
                             references=[dict(ref_id="subject", position=field, target=subject(entity, digest),
                                              purpose="核对业务对象与来源")])

    knowledge("B31_EXPERIENCE", "PurchaseETAObservation", "采购到货日连续后移风险",
              "同一采购行连续三个日观察的预计到货日严格后移时，提示交期不稳定。", "insights",
              background="一次延迟状态无法证明连续变化。", insights="核对同一采购行、工厂、供应商、物料、库位和单位，按日期比较三次观察。",
              applicability="用于尚未收齐的采购行。缺日或最新观察和采购快照不符时停止。",
              sources="采购行预计到货观察历史与当前快照。", limitations="提示风险不等于认定不能交付。")
    knowledge("B33_JUDGMENT", "Inventory", "物料短缺成因复核",
              "分别检查现货超占、到货时间和物料需求变化，区分已证事实与原因推测。", "evidence_basis",
              questions="为何报告余额为正仍不能立即供料？", scenarios="有占用、延期在途或需求上调的订单。",
              evidence_basis="核对同厂同物料同一观察时刻的现货、预留与报告口径。",
              reasoning="先看现货减占用，再查在途是否已计入、是否按时足量。缺任一项标明未知。",
              conclusions="分别列示已证缺口、可能原因和待确认数量。", sources="库存、采购与需求展开依据。",
              limitations="没有订单级分配证据时不能归因给某张订单。")
    knowledge("B34_DECISION", "AlternativeItem", "替代物料准入与方案比较",
              "先逐候选核实准入，再比较可覆盖量、到货和增量成本。", "factors",
              questions="是否建议采用替代料？", scenarios="原料有缺口且同一清单行存在候选。",
              factors="批准、比例、现货、资格、认证及客户合同应指向同一候选。",
              evaluation="按每替代单位可覆盖的原料量折算。未获许可不得计入正式供应。",
              principles="先排除禁止项，缺证项列待核，合格方案再比较成本和交付。",
              sources="替代行、合格供货关系、证书、合同及净现货。", limitations="替代路线和替代物料分开比较。")
    knowledge("B35_ACTION", "PurchaseOrder", "缺料催交与备料建议",
              "对存在缺口且有未收采购余额的物料，建议复核采购进度并协调备料。", "situations",
              situations="按同一工厂、物料和需求日确认短缺并定位采购行。",
              objectives="确认可到数量并减少重复催交。", recommendations="采购岗复核最新反馈，计划岗核对需求窗口。",
              constraints="不得生成订单、变更采购或直接向客户承诺。", implementation="先查未收余额、延期记录和近期催交，再建议责任岗位。",
              risks="重复占用、重复催交、替代资格缺失。", sources="采购行、在途和观察历史。",
              limitations="缺授权或缺实际到货依据时只列核对清单。")
    results["B32_METHOD"] = dict(domain="supply-chain", kind="B32_METHOD", name="物料缺口与供给证据核查方法",
        content=dict(definition="先核对需求与库存的观察范围，再复核短缺依据及建议边界。",
                     sections=dict(objectives=paragraphs("核对单一需求的物料短缺和待补证据。")),
                     perspectives=[dict(id="supply", name="供需核对", description=paragraphs("同厂、同物料、同单位与同一观察点。"))],
                     steps=[
                         dict(id="scope", perspective="supply", name="确定测算范围", method=[
                             dict(text="识别订单、变化方式、需求日和工厂。查明工单占用，记录可比较的范围。"),
                             dict(result=dict(id="scope", name="核对范围", role="scope"))]),
                         dict(id="check", perspective="supply", name="核实缺口及准入", method=[
                             dict(text="在"), dict(prior=dict(step_id="scope", result_id="scope", role="scope", purpose="供需对齐范围")),
                             dict(text="内对照叶子需求、净现货和已验证在途。未核资格与合同时不得抵扣替代量。"),
                             dict(result=dict(id="findings", name="缺口和待核事项", role="findings"))])]))
    return results


def rules(digest):
    """Only compare typed inputs. Source evidence and approval scope stay explicit prerequisites."""
    definitions = {
        "coverage": ("Inventory", "同口径可用量满足需求", "经核准的同厂、同料、同日可用量不低于需求量。",
                     "decimal", ("available", "合格可用量"), "GE", ("required", "需求量")),
        "reserve": ("Inventory", "库存占用未超现货", "同一库存快照的现货数量不低于已占用数量。",
                    "decimal", ("on_hand", "在库量"), "GE", ("reserved", "占用量")),
        "safety": ("FinishedItem", "成品安全库存保护", "本次分配后的成品净余额不低于成品安全库存。",
                   "decimal", ("after_allocation", "分配后净余额"), "GE", ("floor", "成品安全库存")),
        "arrival": ("PurchaseOrder", "预计到货未晚于需求日", "同一采购行的预计到达日期不晚于需求日，仅判断时间条件。",
                    "date", ("eta", "预计到货日"), "LE", ("need_date", "需求日")),
        "delay": ("PurchaseETAObservation", "采购预计到货日后移", "同一采购行相邻两次日观察，最新预计到货日晚于前次。",
                  "date", ("current_eta", "最新预计到货日"), "GT", ("prior_eta", "上次预计到货日")),
        "promise": ("CustomerOrder", "模拟交期满足客户要求", "已验证的方案交付日不晚于订单要求日，仅用于方案比较。",
                    "date", ("planned_date", "模拟方案交付日"), "LE", ("requested_date", "客户要求日")),
        "batch": ("Routing", "路线单批数量未超上限", "单批计划量不超过路线最大批量。最小批量、可用性和排程另核。",
                  "decimal", ("lot", "计划批量"), "LE", ("ceiling", "路线批量上限")),
        "receipt": ("PurchaseOrder", "累计收货不超过订购量", "同一采购行的累计收货量不大于订单量。",
                    "decimal", ("received", "已收数量"), "LE", ("ordered", "采购数量")),
    }
    result = {}
    for code, (entity, name, meaning, dtype, left, op, right) in definitions.items():
        fields = dict(datatype=dtype)
        if dtype == "decimal":
            fields.update(scale=4, unit="EA")
        result[code] = dict(kind="B2_RULE", domain="supply-chain", name=name, definition=meaning,
            subject=subject(entity, digest), constraint="HARD",
            source_note="参数比较。调用前核对主体、时间、单位和证据，缺失不代入默认值，不自动承诺。",
            inputs=[dict(name=key, purpose=label, **fields) for key, label in (left, right)],
            groups=[dict(id="compare", test=dict(op=op, left=dict(source="INPUT", name=left[0]),
                                                right=dict(source="INPUT", name=right[0])))],
            combination=dict(op="GROUP", id="compare"))
    return result
