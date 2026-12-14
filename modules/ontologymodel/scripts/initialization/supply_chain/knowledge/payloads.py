"""Validate candidate professional content with existing B2/B3 contract types."""

import json

from cognitive_platform.domains.b_cognition import b2_model as b2
from cognitive_platform.domains.b_cognition import b32_model as b32
from cognitive_platform.domains.b_cognition.b3_model import DEFINITIONS

from ..ontology.v1_2 import SC


def semantic(anchor, name, kind):
    return b2.B1Reference(domain=anchor.domain, model=anchor.model, version=anchor.version,
                          digest=anchor.digest, iri=str(SC[name]), kind=kind)


def otd_expression(anchor):
    # BE-11 selection and percent semantics are retained. The new slice uses a
    # source-provided customer grade and plant on the order, pending review.
    def field(name, datatype):
        return b2.FieldReference(field=semantic(anchor, name, "DATATYPE_PROPERTY"), datatype=datatype)

    def compare(left, operator, param):
        return b2.Condition(left=left, operator=operator, right=b2.Parameter(name=param))

    promise = field("commitment_committed_date", "date")
    actual = field("actual_delivery_date", "date")
    tier = field("order_customer_grade", "string")
    plant = field("order_plant_key", "string")
    period_inputs = (b2.Input(name="period-start", datatype="date"), b2.Input(name="period-end", datatype="date"))
    period = (compare(promise, "GE", "period-start"), compare(promise, "LT", "period-end"))
    metric = b2.MetricExpression(
        grain=semantic(anchor, "CustomerOrder", "CLASS"),
        joins=(semantic(anchor, "generates", "OBJECT_PROPERTY"),),
        inputs=(b2.Input(name="tier", datatype="string"), b2.Input(name="plant", datatype="string"), *period_inputs),
        select_latest=b2.LatestPerGrain(version_order=field("commitment_version", "integer"),
                                       tie_break=field("commitment_id", "string")),
        filters=(compare(tier, "EQ", "tier"), compare(plant, "EQ", "plant"), *period),
        period=promise, group_by=(plant, tier), numerator=b2.Condition(left=actual, operator="LE", right=promise),
        aggregation="PERCENT_OF_ELIGIBLE",
    )
    rule = b2.RuleExpression(inputs=period_inputs, applies=period,
                            abnormal_when=b2.Condition(left=actual, operator="GT", right=promise))
    return metric, rule


def b2_payload(entry, anchor):
    category = entry["category"]
    if category not in ("B2.1", "B2.2", "B2.3"):
        raise ValueError(f"{category} has no supported B2 write contract")
    common = {"name": entry["name"], "definition": entry["definition"], "domain": anchor.domain,
              "designation": "DEMO", "references": (semantic(anchor, entry["semantic"], "CLASS"),)}
    if category == "B2.1":
        return b2.Term(**common, aliases=tuple(entry["aliases"]))
    if category == "B2.2":
        return b2.Metric(**common, population="授权请求中同粒度且证据完备的业务范围。",
                         time_basis=entry["time"], dimensions=tuple(entry["dimensions"]),
                         conditions=entry["evidence"], unit=entry["unit"], formula=entry["formula"],
                         expression=otd_expression(anchor)[0] if entry["id"] == "otd" else None)
    return b2.Rule(**common, applicability=entry["applicability"], decision=entry["decision"],
                   outcomes=entry["outcomes"],
                   expression=otd_expression(anchor)[1] if entry["id"] == "delivery-exception" else None)


def b3_payload(entry, anchor, dependencies, resolved):
    category = entry["category"]
    reference = b32.SemanticReference(domain=anchor.domain, model=anchor.model, version=anchor.version,
                                      digest=anchor.digest, iri=str(SC[entry["semantic"]]), kind="CLASS")
    references = [b32.ReferenceUse(target=reference, position="method" if category == "B3.2" else "asset",
                                  purpose="约束专业正文的业务语义版本。", mode="EXACT")]
    for link in dependencies:
        if link["from"] == entry["id"]:
            # Exact references come from the professional service results. The asset
            # name or draft version in the seed is insufficient to construct them.
            references.append(b32.ReferenceUse(
                target=resolved[link["to"]], position=link["position"], purpose="业务分析前置或参考依据。",
                necessity=link["necessity"], condition=link.get("condition"), mode="EXACT",
            ))
    common = {"name": entry["name"], "definition": entry["definition"], "domain": anchor.domain,
              "designation": "DEMO", "summary": entry["definition"], "references": tuple(references),
              "limitations": ("同一版本、工厂、观察范围和授权，缺证未就绪。",),
              "sources": ("T04 主设计 §7–8 和同版本场景",)}
    if category == "B3.2":
        steps = tuple(b32.Step.model_validate_json(json.dumps(step)) for step in entry["steps"])
        return b32.Definition(
            **common, objectives=("在证据充足时判断订单物料齐套，保留原因。",),
            scenarios=tuple(entry["scenarios"]), inputs=("订单、BOM 版本、日期和可见证据",),
            outputs=("逐物料需求、可用量、缺口、替代候选和限制",),
            perspectives=(b32.Perspective(id="supply", name="物料供需", description="按工厂、物料及需求日核验。"),),
            steps=steps,
        )
    return DEFINITIONS[category](**common, **{k: tuple(v) for k, v in entry["body"].items()})
