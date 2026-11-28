"""DEMO professional definitions using the existing supply-chain TTL vocabulary."""

from scripts.poc.abc_val.scenario import SC, VERSION

from cognitive_platform.domains.b_cognition.b2_model import (
    B1Reference, B2Reference, Condition, FieldReference, Input, Key, LatestPerGrain, Metric,
    MetricExpression, Parameter, Rule, RuleExpression, Term,
)


DOMAIN = "supply-chain"


def semantic(digest, iri, kind):
    return B1Reference(domain=VERSION.model.domain, model=VERSION.model.model, version=VERSION.version,
                       digest=digest, iri=SC + iri, kind=kind)


def anchor(row):
    return B2Reference(kind=row.key.kind, object_id=row.key.object_id, revision=row.revision, digest=row.digest)


def seed(service, evidence, digest):
    def field(name, datatype):
        return FieldReference(field=semantic(digest, name, "DATATYPE_PROPERTY"), datatype=datatype)

    actual = field("actual_delivery_date", "date")
    promised = field("commitment_committed_date", "date")
    tier = field("priority_level", "string")
    order = semantic(digest, "CustomerOrder", "CLASS")
    ka = service.create(evidence, Key(kind="TERM", object_id="be11-ka"), Term(
        name="重点客户", aliases=("KA", "Key Account"), domain=DOMAIN, designation="DEMO",
        definition="本演示中，KA 指客户战略等级为 Key 的客户。",
        references=(tier.field,),
    ))
    otd = service.create(evidence, Key(kind="TERM", object_id="be11-otd"), Term(
        name="订单履约及时率", aliases=("OTD", "On-time delivery"), domain=DOMAIN, designation="DEMO",
        definition="本演示中，OTD 指每个订单选定一条承诺后，按期或提前交付的订单占可判断订单的百分比。",
        references=(order,),
    ))
    metric = service.create(evidence, Key(kind="METRIC", object_id="be11-otd"), Metric(
        name="订单履约及时率", domain=DOMAIN, designation="DEMO", references=(anchor(otd), anchor(ka)),
        definition="按统计周期与客户战略等级计算订单履约及时率。",
        population="当前授权范围内，每个订单选承诺版本最大的一条，平局取承诺 ID 字典序最大。",
        time_basis="选定承诺的承诺交期，统计区间为左闭右开。",
        dimensions=("客户战略等级",), conditions="按等级筛选，缺少实际或承诺日期的订单不进入分母。",
        unit="%", formula="实际交付日不晚于承诺日的订单数 ÷ 可判断订单数 × 100，分母为零无值，保留两位。",
        expression=MetricExpression(
            grain=order, joins=(semantic(digest, "generates", "OBJECT_PROPERTY"),
                               semantic(digest, "customer_ref", "OBJECT_PROPERTY")),
            select_latest=LatestPerGrain(version_order=field("commitment_version", "integer"),
                                        tie_break=field("commitment_id", "string")),
            inputs=(Input(name="tier", datatype="string"), Input(name="period-start", datatype="date"),
                    Input(name="period-end", datatype="date")),
            filters=(Condition(left=tier, operator="EQ", right=Parameter(name="tier")),
                     Condition(left=promised, operator="GE", right=Parameter(name="period-start")),
                     Condition(left=promised, operator="LT", right=Parameter(name="period-end"))),
            period=promised, group_by=(tier,), numerator=Condition(left=actual, operator="LE", right=promised),
            aggregation="PERCENT_OF_ELIGIBLE",
        ),
    ))
    rule = service.create(evidence, Key(kind="RULE", object_id="be11-delivery-exception"), Rule(
        name="交付异常判定", domain=DOMAIN, designation="DEMO", references=(anchor(otd),),
        definition="比较已按与 OTD 相同规则选定的承诺与实际交付日期。",
        applicability="给定订单的选定承诺记录处在所查周期内。",
        decision="实际交付日期晚于承诺交期时为异常。",
        outcomes="超期异常；同日或提前正常；日期缺失无法判断；周期范围外不适用。",
        source_note="BE-11 演示口径",
        expression=RuleExpression(
            inputs=(Input(name="period-start", datatype="date"), Input(name="period-end", datatype="date")),
            applies=(Condition(left=promised, operator="GE", right=Parameter(name="period-start")),
                     Condition(left=promised, operator="LT", right=Parameter(name="period-end"))),
            abnormal_when=Condition(left=actual, operator="GT", right=promised),
        ),
    ))
    return ka, otd, metric, rule
