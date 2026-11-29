"""Four proposed DEMO knowledge assets grounded in the existing fulfilment sample."""

from cognitive_platform.domains.b_cognition.b3_model import Action, Decision, Experience, Judgment
from cognitive_platform.domains.b_cognition.b32_model import B3Reference, ReferenceUse, SemanticReference
from scripts.poc.be11.sample import DOMAIN, anchor, semantic


OBJECTS = {
    "B3.1": "be131-commitment-experience",
    "B3.3": "be131-fulfilment-judgment",
    "B3.4": "be131-priority-decision",
    "B3.5": "be131-customer-response",
}


def reference(kind, row):
    return B3Reference(kind=kind, object_id=row.object_id, revision=row.revision, digest=row.digest)


def samples(digest, method, ka, otd, rule, resource):
    """Yield each definition once its prerequisite draft identity is available."""
    common = {"domain": DOMAIN, "designation": "DEMO", "sources": ("BE-11/BE-13 履约样板及本轮演示设计",)}
    commitment = SemanticReference(**semantic(digest, "ATPCommitment", "CLASS").model_dump())
    experience = yield ("B3.1", Experience(
        **common, name="交期承诺变更分析经验", definition="先核实承诺版本，再做可比履约分析。",
        summary="核实同单多承诺及正式统计口径的经验。",
        background=("同一订单可能有多次交期承诺，统计需核对正式选取口径。",),
        insights=("将承诺历史与正式采用的记录分开核查，再比较日期和订单范围。",),
        applicability=("有可核验承诺历史及交付字段时使用。",),
        limitations=("承诺变更本身不能证明履约变化的原因。",),
        references=(
            ReferenceUse(target=commitment, position="background", purpose="确认承诺语义"),
            ReferenceUse(target=anchor(otd), position="insights", purpose="保持正式口径"),
            ReferenceUse(target=reference("B3.2", method), position="applicability", purpose="补查分析路径",
                         necessity="CONDITIONAL", condition="需要系统性梳理分析范围时"),
        ),
    ))
    judgment = yield ("B3.3", Judgment(
        **common, name="履约下降原因判断方法", definition="使用可比证据核查候选解释及反证。",
        summary="判断承诺变化与履约下降是否存在待验证关联。",
        questions=("异常是否集中在承诺调整的订单中？",),
        scenarios=("已观察到可比较的订单履约指标变化。",),
        evidence_basis=("需要承诺变更历史、交付日期、异常判定及可比范围。",),
        reasoning=("若异常集中于承诺变更订单，列为候选解释，并检查反证和口径变化。",),
        conclusions=("可以提出待验证解释并指出支持或反驳的证据。",),
        limitations=("证据不足时保留不确定性。相关性不能替代因果。",),
        references=(
            ReferenceUse(target=reference("B3.1", experience), position="evidence_basis", purpose="使用经登记的承诺调查经验"),
            ReferenceUse(target=anchor(rule), position="reasoning", purpose="以正式异常判定核对现象"),
        ),
    ))
    decision = yield ("B3.4", Decision(
        **common, name="履约异常处理优先级决策", definition="按影响及可行性权衡处理方案。",
        summary="客户等级、交付偏差、影响与可用资源共同影响处理优先级。",
        questions=("处理资源受限时，先核查或协调哪些履约异常？",),
        scenarios=("出现多项有证据支持的待处理异常。",),
        factors=("客户影响、正式交付偏差、潜在损失、可调资源与处理时效。",),
        evaluation=("比较先核查、协调和暂缓处理的影响及可行性。",),
        principles=("解释优先处理与暂缓的理由，并保留事实不明时的不确定性。",),
        limitations=("缺正式权重时采用定性比较，保留实际审批流程。",),
        references=(
            ReferenceUse(target=reference("B3.3", judgment), position="factors", purpose="核对候选判断依据"),
            ReferenceUse(target=anchor(ka), position="factors", purpose="采用正式客户等级术语"),
        ),
    ))
    yield ("B3.5", Action(
        **common, name="重点客户交付异常应对建议", definition="以核实交期和责任协调支撑异常应对。",
        summary="对已确认的重点客户交付异常提供实施前提、建议和风险提示。",
        situations=("已有正式知识和事实证据显示重点客户订单出现交付异常。",),
        objectives=("澄清交期、责任、可行补救和沟通前提。",),
        recommendations=("核实有效交期，协调负责角色并评估必要客户沟通。",),
        constraints=("使用获准的真实证据，按现有业务流程和角色权限办理。",),
        implementation=("资料可用时先核对交付说明，再按职责与业务流程协调。",),
        risks=("过早作出未确认承诺、披露受限信息或高估可用资源。",),
        limitations=("仅供有权人员参照，实际行动由业务流程确认。",),
        references=(
            ReferenceUse(target=reference("B3.4", decision), position="recommendations", purpose="参考实际的优先级权衡知识",
                         mode="EXACT"),
            ReferenceUse(target=resource, position="implementation", purpose="按需核查已授权的样板资料",
                         necessity="OPTIONAL"),
        ),
    ))
