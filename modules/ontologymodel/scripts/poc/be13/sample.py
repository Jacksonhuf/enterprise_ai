"""The BE-13 DEMO method reuses the real BE-11 definitions and supply-chain IRIs."""

from cognitive_platform.domains.b_cognition.b32_model import Definition, Perspective, ReferenceUse, SemanticReference, Step
from scripts.poc.be11.sample import DOMAIN, anchor, semantic


OBJECT_ID = "be13-order-fulfilment-analysis"
TITLE = "订单履约及时性分析方法与路径"


def method(digest, ka, otd, metric, rule, resource):
    def unit(iri, kind):
        return SemanticReference(**semantic(digest, iri, kind).model_dump())

    return Definition(
        name=TITLE, domain=DOMAIN, designation="DEMO",
        definition="结合正式术语、指标和证据核实履约表现、异常分布以及可进一步验证的因素。",
        summary="用于核实订单履约变化、检查交期承诺与交付异常、总结证据和限制。",
        aliases=("OTD 原因分析", "订单履约分析", "交付及时性分析"),
        objectives=("澄清口径，确认履约变化，限定可观察的影响范围。",),
        scenarios=("客户或订单履约表现变化", "交期承诺或交付异常调查"),
        questions=("客户群的 OTD 为什么下降？", "如何调查交期承诺变更与履约异常？"),
        applicability=("按已确认客户、订单、统计周期及业务目标准备证据。", "跨期比较要求口径和授权范围可比。"),
        perspectives=(
            Perspective(id="performance", name="总体履约表现", description="核对指标口径、总体变化、对比基准和证据。"),
            Perspective(id="distribution", name="客户与订单结构", description="观察订单分布和异常集中度。"),
            Perspective(id="commitment", name="交期承诺与交付", description="核对选定承诺、日期和异常状态。"),
            Perspective(id="supply", name="生产与供应", description="仅在有业务线索和授权资源时核查相关证据。"),
            Perspective(id="quality", name="数据质量与口径", description="检查日期缺失、版本选择、可比性和证据充分性。"),
        ),
        steps=(
            Step(id="S1", perspective="quality", order=1, necessity="REQUIRED", objective="澄清范围和口径",
                 method="对照正式术语及范围", description="确认时间、客户和订单范围，核对基准是否可比。",
                 inputs=("分析问题和范围",), outputs=("口径及适用范围",)),
            Step(id="S2", perspective="performance", order=2, necessity="REQUIRED", objective="确认履约表现与变化",
                 method="按正式指标核查可判断订单", description="已有可信且可比的证据可以直接使用。",
                 prerequisites=("S1",), outputs=("经证据支持的现象",)),
            Step(id="S3", perspective="distribution", order=3, necessity="CONDITIONAL", objective="定位异常分布",
                 method="按客户或订单结构观察集中范围", description="分布仅用于确定调查范围。",
                 condition="需要定位异常分布时", prerequisites=("S2",), outputs=("异常集中范围",)),
            Step(id="S4", perspective="commitment", order=4, necessity="CONDITIONAL", objective="调查承诺变更与交付异常",
                 method="核对选定承诺与正式异常判定", description="区分历史承诺变化和选定承诺的实际履约状态。",
                 condition="需要调查承诺变更或具体异常订单时", prerequisites=("S2",),
                 outputs=("承诺变化及异常判定证据",)),
            Step(id="S5", perspective="supply", order=5, necessity="OPTIONAL", objective="调查生产或供应相关线索",
                 method="从获准业务资源核对上下游证据", description="证据不足时保留候选解释。",
                 condition="存在业务线索及可用授权资源时", outputs=("候选因素和证据缺口",)),
            Step(id="S6", perspective="quality", order=6, necessity="REQUIRED", objective="总结证据和限制",
                 method="区分事实、相关性和待验证假设", description="记录已验证范围、证据来源及缺口。",
                 outputs=("已验证现象、影响范围与限制",)),
        ),
        inputs=("业务问题、时间范围、客户或订单范围、正式定义、可授权获取的事实及适用对比基准。",),
        outputs=("证据支持的变化与影响范围、待验证因素、证据来源和适用限制。",),
        limitations=("缺少实际或承诺日期时无法判断，不能直接归为迟交。", "相关性不能作为因果证据。"),
        sources=("BE-11 供应链知识样板", "供应链业务语义模型"),
        references=(
            ReferenceUse(target=anchor(ka), position="S1", purpose="核对适用客户等级定义"),
            ReferenceUse(target=anchor(otd), position="S1", purpose="核对履约口径术语"),
            ReferenceUse(target=anchor(metric), position="S2", purpose="取得已审核的正式计算定义"),
            ReferenceUse(target=unit("CustomerOrder", "CLASS"), purpose="核对分析对象"),
            ReferenceUse(target=unit("ATPCommitment", "CLASS"), position="S4", purpose="理解选定承诺和历史变化",
                         necessity="CONDITIONAL"),
            ReferenceUse(target=anchor(rule), position="S4", purpose="核对交付异常判定",
                         necessity="CONDITIONAL"),
            ReferenceUse(target=resource, position="S5", purpose="在有业务线索时识别可使用的订单资源",
                         necessity="OPTIONAL"),
        ),
    )
