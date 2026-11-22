# B2｜供应链业务运营资产提炼

- **文档类型**：B2 业务运营资产（专业内容提炼稿）
- **版本**：V0.1（基于源模型文档提炼，待业务确认）
- **所属能力域**：B｜企业业务认知资产定义与管理
- **所属二级能力**：B2｜业务运营资产管理
- **确认状态**：分类体系 CONFIRMED；本文件中的具体业务内容为 SOURCE-EXTRACTED / PROPOSED，尚未因本次整理而自动成为企业正式运营标准
- **主要来源**：《供应链本体模型设计详细说明.md》V1.0
- **项目基线**：`01_platform_blueprint.md`、`01_capability_catalog.md`、`01_decision_log.md`

---

## 0. 阅读说明与资产记录格式

### 0.1 分类原则

B2 负责沉淀企业运营中的正式术语、指标口径、计算逻辑、条件判断、约束、流程操作规范和制度知识。B2 的业务定义不等于可执行程序；规则引擎、表达式、决策表、函数及其与资产的绑定方式仍属于后续实现设计。

本文件严格沿用项目已确认的五类：

- **B2.1** 业务术语与定义
- **B2.2** 业务指标与计算逻辑
- **B2.3** 业务运营规则
- **B2.4** 业务流程与操作规范
- **B2.5** 运营制度与业务知识

五类资产允许交叉引用，不要求互斥。主分类表示该资产最主要的业务目的；交叉分类用于关联其他专业知识，不代表重复定义。

### 0.2 来源与确认标记

| 标记 | 含义 |
|---|---|
| `SOURCE-EXPLICIT` | 源文档直接给出字段、定义、公式、规则或流程 |
| `SOURCE-EXAMPLE` | 源文档以示例/举例形式给出，不能直接视为企业正式政策 |
| `EXTRACTED` | 从源文档内容提炼形成的独立资产记录 |
| `PROPOSED-ID` | 本次为管理和引用新增的临时提炼编号，不是源文档原编号，也不是平台正式资产ID |
| `OPEN` | 源文档缺少定义、字段、边界或存在歧义，需要业务/技术确认 |
| `CONFIRMED` | 仅用于项目能力分类及边界；不自动代表单条运营规则已获业务批准 |

### 0.3 项目建议格式与本次增补字段

项目 `01_capability_catalog.md` 已提供能力卡片字段：所属能力域、层级、能力定义、业务价值、主要服务对象、能力边界、上游能力依赖、下游能力依赖、优先级、确认状态。项目文件尚未冻结 B2 单条专业资产的完整内容模板。

因此，本文件：
1. 保留项目能力卡片的类别级字段；
2. **增补单条业务资产字段**，以容纳业务内容和可追溯性；
3. 对增补字段明确标注“本次增补”，不声称它们是项目已确认的统一资产数据模型。

单条资产采用以下记录结构：

| 字段 | 用途 | 状态 |
|---|---|---|
| 提炼编号 | 本文件内部引用；临时编号 | 本次增补 |
| 原文编号 | 保留源文档规则编号；没有则填写“无” | 源文档字段 |
| 资产名称 | 业务术语/指标/规则/流程/制度名称 | 源文档或提炼 |
| 主分类 | B2.x | 项目确认分类 |
| 交叉分类 | 关联B2/B3分类 | 本次按交叉分类原则提炼 |
| 业务含义/目的 | 说明解决的业务问题 | 项目能力格式的细化 |
| 定义/内容 | 原始定义、公式、条件或步骤 | 源文档内容 |
| 适用对象/范围 | 涉及的业务对象、属性、场景 | 本次增补，按源文档提取 |
| 输入/依赖 | 使用的对象、字段、参数、政策 | 本次增补 |
| 输出/处理结果 | 计算结果、触发事件、流程结果 | 本次增补 |
| 执行化状态 | 仅定义、可执行实现OPEN等 | 本次增补；不代表已有规则引擎 |
| 来源与状态 | 来源章节、来源标记、待确认项 | 本次增补 |

---

## 1. B2.1｜业务术语与定义

### 1.1 项目能力卡片

- **能力编号**：CAP-010
- **所属能力域**：B / B2 业务运营资产管理
- **层级**：已确认专业类别
- **能力定义**：沉淀和维护业务术语及其正式业务定义。
- **业务价值**：降低部门和应用之间的术语歧义。
- **主要服务对象**：业务专家、业务知识维护者、应用建设者。
- **能力边界**：不代替 B1 的结构化业务对象模型；不承担术语查询的运行执行。
- **上游能力依赖**：B1 语义背景、业务领域约定。
- **下游能力依赖**：A 注册发现、F 意图理解/语义应用。
- **确认状态**：分类及能力边界 CONFIRMED；本节术语内容为提炼稿。

### 1.2 术语资产

以下术语用于供应链 ATP/APS 场景。业务对象类术语应链接 B1 本体中的类定义；本节只维护术语解释，不重复定义对象结构。

| 提炼编号 | 术语 | 中文名称 | 业务定义/解释 | 关联B1对象或概念 | 来源状态 |
|---|---|---|---|---|---|
| B2.1-TERM-001 | ATP | ATP承诺场景术语 | 源文档以ATP/ATPCommitment描述可承诺交期与订单承诺场景，但未给出ATP正式英文全称或完整术语定义；本次只记录源文档中的业务用法。 | CustomerOrder、Inventory、ProductionOrder、ATPCommitment | SOURCE-EXPLICIT（定义待补） |
| B2.1-TERM-002 | APS | 计划排产场景术语 | 源文档将APS作为制造业智能计划排产场景的缩写使用，但未给出正式英文全称或完整业务定义；本次不补写源文档未提供的定义。 | WorkCenter、ProductionOrder、Operation、Routing | SOURCE-EXPLICIT（定义待补） |
| B2.1-TERM-003 | MTS | 按库存备货 | Make-to-Stock；源文档说明此类场景可直接从库存承诺，ATP优先查询库存。 | FinishedItem、Inventory | SOURCE-EXPLICIT |
| B2.1-TERM-004 | MTO | 按订单生产 | Make-to-Order；源文档说明此类场景需要触发生产工单并分析工序链。 | CustomerOrder、ProductionOrder、Operation | SOURCE-EXPLICIT |
| B2.1-TERM-005 | ATO | 按订单装配 | Assemble-to-Order；源文档说明此类场景关注半成品备库、装配产能和配件可用性。 | FinishedItem、Inventory、WorkCenter | SOURCE-EXPLICIT |
| B2.1-TERM-006 | MOQ | 最小订购量/最小批量 | 源文档用MOQ表示最小订购量/批量概念，分别定义Supplier.moq及FinishedItem.min_order_quantity；未展开英文全称。 | Supplier、FinishedItem | SOURCE-EXPLICIT |
| B2.1-TERM-007 | BOM | 物料清单 | 源文档用BOM描述成品/父项物料与子项物料之间的层级、用量及版本关系；未展开英文全称。 | BOMLevel、FinishedItem | SOURCE-EXPLICIT |
| B2.1-TERM-008 | WorkCenter | 工作中心 | 生产资源的组织与能力载体，可为Machine、Labor或Mixed类型，具有产能模型、班次、换模和维护信息。 | WorkCenter | SOURCE-EXPLICIT |
| B2.1-TERM-009 | ProductionOrder | 生产工单 | 生产执行任务，关联来源订单（可为空）、生产物料、计划/实际/预测时间及工序。 | ProductionOrder | SOURCE-EXPLICIT |
| B2.1-TERM-010 | Operation | 工序 | 生产工单中的工艺步骤，具有顺序、执行工作中心、时间模型、前置依赖和执行状态。 | Operation | SOURCE-EXPLICIT |
| B2.1-TERM-011 | Inventory | 库存 | 特定物料在工厂及库位上的库存记录，区分现货、在途、预留和可用数量。 | Inventory | SOURCE-EXPLICIT |
| B2.1-TERM-012 | BOMLevel | BOM层级 | 物料清单中的父子物料层级记录，包含BOM版本、层级、单位用量、损耗和生效区间。 | BOMLevel | SOURCE-EXPLICIT |
| B2.1-TERM-013 | Supplier | 供应商 | 为所需物料提供供货的主体，具有供应层级、提前期、MOQ、产能和交付绩效等信息。 | Supplier | SOURCE-EXPLICIT |
| B2.1-TERM-014 | Routing | 工艺路线 | 适用于某成品物料的标准、替代或返工工艺路线，包含工序模板及批量范围。 | Routing | SOURCE-EXPLICIT |
| B2.1-TERM-015 | ATPCommitment | 交期承诺 | 对某客户订单形成的独立承诺记录，包含承诺版本、日期、类型、置信度、风险、原因链和实际交付反馈。 | ATPCommitment | SOURCE-EXPLICIT |
| B2.1-TERM-016 | Critical Path | 关键路径 | 决定生产工单完工时间的最长工序依赖链。 | Operation.precedes、Routing.critical_path_ops | SOURCE-EXPLICIT |
| B2.1-TERM-017 | Bottleneck | 瓶颈资源/瓶颈工作中心 | 当前限制系统产出或排程能力的关键工作中心。 | WorkCenter、Routing.bottleneck_wc | SOURCE-EXPLICIT |
| B2.1-TERM-018 | Lead Time | 提前期 | 完成采购、生产或相关业务过程所需的时间；源文档强调其受负荷和数量影响，不能简单视为固定值。 | Supplier.supply_lead_time、Operation.time_model、Routing | SOURCE-EXPLICIT |
| B2.1-TERM-019 | Hard Constraint | 硬约束 | 物理/法规限制，不可突破；违反时排除对应方案。 | 业务约束概念 | SOURCE-EXPLICIT |
| B2.1-TERM-020 | Soft Constraint | 软约束 | 业务偏好或成本类约束，可突破但需要计算并承担代价。 | 业务约束概念 | SOURCE-EXPLICIT |
| B2.1-TERM-021 | Time Constraint | 时间约束 | 来源于工艺或合同要求，部分可调整，需结合关键路径分析。 | Operation、Routing、ATPCommitment | SOURCE-EXPLICIT |
| B2.1-TERM-022 | Resource Constraint | 资源约束 | 来源于产能或库存限制，可通过加班、采购等方式放松。 | WorkCenter、Inventory、Supplier | SOURCE-EXPLICIT |
| B2.1-TERM-023 | Priority Constraint | 优先级约束 | 来源于客户战略或合同，可动态调整并参与多目标权衡。 | Customer、CustomerOrder | SOURCE-EXPLICIT |
| B2.1-TERM-024 | Alternative Routing | 替代工艺路线 | 主路线受瓶颈限制时可供评估的其他工艺路线。 | Routing.alternative_routings | SOURCE-EXPLICIT |
| B2.1-TERM-025 | Alternative Material | 替代物料/替代料 | BOM中可替代主物料的物料项，具有替代优先级、替代比例和审批状态。 | BOMLevel.alternative_items | SOURCE-EXPLICIT |
| B2.1-TERM-026 | Safety Buffer | 安全缓冲时间 | 用于吸收到货检验等时间风险的缓冲天数；源文档CR-02默认值为2天。 | CR-02、Inventory.in_transit_details | SOURCE-EXPLICIT |

**说明**：B2.1术语编号均为本次临时提炼编号，源文档没有提供这些术语的独立资产编号。术语定义与B1对象模型存在关联，但不取代B1.1业务对象定义。

---

## 2. B2.2｜业务指标与计算逻辑

### 2.1 项目能力卡片

- **能力编号**：CAP-011
- **所属能力域**：B / B2 业务运营资产管理
- **层级**：已确认专业类别
- **能力定义**：定义业务指标的口径、适用条件和必要的计算逻辑。
- **业务价值**：保证同一指标含义明确且可复用。
- **主要服务对象**：指标负责人、分析人员、AI 应用。
- **能力边界**：指标可能在数仓预计算；B不强迫D每次重新计算，也不执行查询；具体程序化定义机制 OPEN。
- **上游能力依赖**：B1业务对象与语义、业务指标约定。
- **下游能力依赖**：A5数据Mapping、D1/D2、E服务、F问数。
- **确认状态**：分类及能力边界 CONFIRMED；公式内容按源文档提炼，存在的公式问题单独标记OPEN。

### 2.2 计算资产

#### B2.2-CALC-001｜工作中心日可用产能计算

- **原文编号**：C-01
- **提炼编号**：B2.2-CALC-001（本次增补，非源文档编号）
- **主分类**：B2.2
- **交叉分类**：B2.3（加班审批/资源约束）；B3.1（效率系数经验）
- **业务目的**：计算工作中心每天可用于生产的有效产能。
- **适用对象**：WorkCenter.capacity_model、班次配置、维护计划。
- **原文公式（原样保留）**：

```text
WorkCenter.daily_available_capacity =
    SUM(shift.duration for shift in active_shifts)
    × standard_capacity
    × efficiency_factor
    - scheduled_maintenance_hours
    - [overtime_capacity if overtime_approved else 0]
```

- **原文说明**：`efficiency_factor`通常取0.75-0.85（含换模、等待等损耗），而非理论上的1.0。
- **输出**：`daily_available_capacity`（派生量；不是源文档WorkCenter初始属性树中的字段）。
- **执行化状态**：仅保留业务计算定义；可执行公式与单位体系 OPEN。
- **待确认**：
  1. 原公式在`overtime_approved=true`时减去`overtime_capacity`，与“加班产能”语义可能不一致；本文件不擅自改成加号。
  2. `standard_capacity`允许“件/小时”或“小时/天”，`scheduled_maintenance_hours`为小时，需统一量纲。
  3. `shift.duration`是否已经包含工作日/班次有效时间，源文档未定义。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.2-CALC-002｜工序实际占用时间计算

- **原文编号**：C-02
- **提炼编号**：B2.2-CALC-002（本次增补）
- **主分类**：B2.2
- **交叉分类**：B2.3（负荷超过85%时的队列时间调整）；B3.2（工序路径分析）
- **业务目的**：计算一项工序在工作中心实际需要占用的时间。
- **适用对象**：Operation.time_model、WorkCenter.setup_matrix、生产数量及工作中心负荷。
- **原文公式（原样保留）**：

```text
Operation.actual_duration =
    setup_time（含换模时间，从WorkCenter.setup_matrix查询）
    + processing_time × quantity
    + queue_time（动态值，随负荷变化：负荷>85%时queue_time系数×1.5）
    + move_time
```

- **输入**：准备时间、单位加工时间、数量、排队时间、转移时间、换模矩阵。
- **输出**：`actual_duration`（派生量；不是Operation初始属性树中的显式字段）。
- **执行化状态**：公式已提炼；具体时间单位及排队时间动态模型 OPEN。
- **待确认**：
  1. `processing_time`源属性单位为小时/件，需确认`quantity`单位与产出单位一致。
  2. `queue_time`在负荷超过85%时乘1.5，与LeadTimeModel负荷调整曲线可能重复调整，需确认是否二选一或分层计算。
  3. 换模时间矩阵的具体结构未定义。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.2-CALC-003｜生产工单最早完工时间（关键路径法）

- **原文编号**：C-03
- **提炼编号**：B2.2-CALC-003（本次增补）
- **主分类**：B2.2
- **交叉分类**：B3.2（关键路径分析方法）
- **业务目的**：根据工序依赖关系计算工单最早完工时间。
- **适用对象**：ProductionOrder、Operation.predecessor_ops、WorkCenter日可用产能。
- **原文步骤/公式（原样保留）**：

```text
对工单的所有工序，按precedes关系构建有向无环图（DAG）

对每个工序节点计算：
    earliest_start(op) =
        MAX(earliest_end(predecessor) for predecessor in op.predecessor_ops)

    earliest_end(op) =
        earliest_start(op)
        + op.actual_duration / WorkCenter.daily_available_capacity

ProductionOrder.earliest_completion =
    MAX(earliest_end(op) for op in critical_path_ops)
```

- **输出**：`ProductionOrder.earliest_completion`（派生量；不是初始ProductionOrder属性树字段）。
- **执行化状态**：方法和公式已提炼；算法边界与单位 OPEN。
- **待确认**：
  1. 无前置工序节点的`earliest_start`初值未定义。
  2. `actual_duration / daily_available_capacity`的量纲与时间单位关系不清楚。
  3. 关键路径节点集合来自Operation还是Routing.critical_path_ops，需要明确实例与模板的关系。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.2-CALC-004｜库存可用数量

- **原文编号**：无（原文在Inventory四维数量模型及CR-01中定义）
- **提炼编号**：B2.2-CALC-004（本次增补）
- **主分类**：B2.2
- **交叉分类**：B2.3（CR-01库存不可重复承诺、CR-02在途时效）
- **业务目的**：计算库存对象的可用数量，避免将已预留库存重复计入可用资源。
- **适用对象**：Inventory.quantity_model。
- **原文公式**：

```text
Inventory.available_qty =
    on_hand_qty + in_transit_qty - reserved_qty
```

- **字段含义**：
  - `on_hand_qty`：现货库存，实际在库，可立即使用。
  - `in_transit_qty`：在途数量，已发货/采购但未到库。
  - `reserved_qty`：已预留数量，被其他订单锁定。
  - `available_qty`：可用数量。
- **待确认**：该通用公式包含全部在途数量；面向具体承诺日期时必须再受CR-02到货时效约束，不能将所有在途量无条件视为当日可用。
- **来源状态**：SOURCE-EXPLICIT。

#### B2.2-CALC-005｜加班额外成本

- **原文编号**：SC-01
- **提炼编号**：B2.2-CALC-005（本次增补）
- **主分类**：B2.2
- **交叉分类**：B2.3（SC-01软约束）；B3.4（加班成本权衡）
- **原文公式**：

```text
cost_penalty += overtime_hours × WorkCenter.overtime_cost_rate
```

- **业务含义**：使用工作中心加班产能时，计算相对于标准方案的额外成本。
- **输出**：加班成本惩罚值/成本增量。
- **待确认**：成本币种、加班小时的计算口径、累计范围及是否包含其他加班费用未定义。
- **来源状态**：SOURCE-EXPLICIT。

#### B2.2-CALC-006｜订单优先级降级风险代价

- **原文编号**：SC-02
- **提炼编号**：B2.2-CALC-006（本次增补）
- **主分类**：B2.2
- **交叉分类**：B2.3（SC-02软约束）；B3.4（优先级调整决策）
- **原文公式**：

```text
risk_penalty += customer.priority_level_weight × delay_days
```

- **原文示例权重**：

| 客户等级 | 权重 |
|---|---:|
| VIP | 10 |
| Standard | 1 |

- **业务含义**：降低订单优先级时，根据客户等级权重及延误天数累计风险代价。
- **待确认**：
  1. `priority_level_weight`未出现在Customer初始属性树中。
  2. Key、Trial客户权重未定义。
  3. “优先级降低1级”的计算是否按每一级线性累计，源文档未进一步说明。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.2-CALC-007｜非线性提前期模型（LeadTimeModel）

- **原文编号**：无（第八章“提前期非线性特性”）
- **提炼编号**：B2.2-CALC-007（本次增补）
- **主分类**：B2.2
- **交叉分类**：B3.1（拥堵经验）；B3.4（均值/P90风险策略）
- **业务目的**：描述提前期随工作中心负荷、生产数量和历史偏差变化的非线性特征。
- **模型结构**：

| 组成 | 字段/参数 | 含义 |
|---|---|---|
| 基础提前期 | `base_lead_time` | 低负荷（源文档写为利用率<70%）下的基础提前期 |
| 负荷调整 | `load_adjustment` | 根据工作中心利用率选择提前期调整系数 |
| 数量调整 | `quantity_adjustment` | 大批量分批生产时的数量调整曲线 |
| 批量阈值 | `large_batch_threshold` | 超过该数量后提前期非线性增加 |
| 历史偏差均值 | `mean_deviation` | 历史平均偏差天数 |
| 历史偏差标准差 | `std_deviation` | 历史偏差标准差 |
| 历史P90偏差 | `p90_deviation` | 历史偏差90%分位值 |

- **原文负荷调整曲线**：

| 工作中心利用率 | 调整系数 | 原文描述 |
|---|---:|---|
| 0%～70% | 1.0 | 标准 |
| 70%～85% | 1.2 | 轻度拥堵，排队时间增加 |
| 85%～95% | 1.5 | 中度拥堵 |
| 95%～100%+ | 2.0+ | 严重拥堵，非线性急剧增加 |

- **原文使用说明**：标准承诺使用`mean_deviation`修正；保守承诺（VIP客户、罚款风险高）使用`p90_deviation`修正。
- **待确认**：
  1. 曲线区间端点70%、85%、95%存在重叠，需定义左闭右开或其他边界。
  2. 95%～100%+的`2.0+`不是确定数值函数。
  3. 数量调整曲线只给出阈值字段，没有具体函数。
  4. 历史偏差的统计样本窗口、分组维度和异常值处理未定义。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.2-CALC-008｜交期/完工偏差指标

- **原文编号**：无（来自ProductionOrder和ATPCommitment属性解释）
- **提炼编号**：B2.2-CALC-008（本次增补）
- **主分类**：B2.2
- **交叉分类**：B3.3（偏差对承诺置信度的判断）；B3.4（风险策略）
- **指标一：预测完工与计划完工偏差**

```text
forecast_end_deviation = forecast_end - planned_end
```

源文档说明：差值为负表示预计提前完工，差值为正表示预计延误；该差值是ATP置信度计算的核心输入。

- **指标二：实际交付与承诺交期偏差**

```text
deviation_days = actual_delivery_date - committed_date
```

源文档说明：负值表示提前交付，正值表示延误。

- **待确认**：日期差以自然日还是工作日计算、时区和日期精度未定义。
- **来源状态**：SOURCE-EXPLICIT。

#### B2.2-CALC-009｜供应商交付绩效指标集合

- **原文编号**：无（Supplier.delivery_performance）
- **提炼编号**：B2.2-CALC-009（本次增补）
- **主分类**：B2.2
- **交叉分类**：B3.3（供应风险判断）
- **指标字段**：
  - `on_time_rate`：准时交货率，源文档统计近12个月。
  - `quality_pass_rate`：来料合格率。
  - `average_delay_days`：平均延误天数。
- **待确认**：三项指标的分子/分母、退货/部分交付处理、统计窗口和供应商分组口径均未定义。
- **来源状态**：SOURCE-EXPLICIT（指标名称及部分窗口）；计算口径 OPEN。

#### B2.2-CALC-010｜承诺置信度与延误风险评分（指标字段）

- **原文编号**：无
- **提炼编号**：B2.2-CALC-010（本次增补）
- **主分类**：B2.2
- **交叉分类**：B3.3、B3.4
- **指标字段**：
  - `ProductionOrder.delay_risk_score`：延误风险评分，源文档标注0-1、由ML计算。
  - `ATPCommitment.confidence_score`：承诺置信度，源文档标注0-100、由ML计算。
- **待确认**：模型、训练数据、校准方式、置信度与风险等级之间的映射均未定义。本条仅登记指标概念，不推断算法。
- **来源状态**：SOURCE-EXPLICIT（字段及范围）；算法 OPEN。

---

## 3. B2.3｜业务运营规则

### 3.1 项目能力卡片

- **能力编号**：CAP-012
- **所属能力域**：B / B2 业务运营资产管理
- **层级**：已确认专业类别
- **能力定义**：定义运营中的条件、判断与约束类业务规则及其业务含义。
- **业务价值**：复用稳定业务判断标准。
- **主要服务对象**：业务运营负责人、规则维护者、应用建设者。
- **能力边界**：不等于规则引擎；与可执行规则表达式/决策表/函数的关联机制仍待设计。
- **上游能力依赖**：运营制度、B2.2指标定义。
- **下游能力依赖**：D1/D2规则匹配与执行、E1封装。
- **确认状态**：分类及能力边界 CONFIRMED；单条规则均待业务确认。

### 3.2 触发规则 T 系列

#### B2.3-RULE-001｜产能超负荷触发重排

- **原文编号**：T-01
- **提炼编号**：B2.3-RULE-001（本次增补）
- **规则名称**：产能超负荷触发重排（Capacity Overload Trigger）
- **主分类**：B2.3
- **交叉分类**：B3.2（资源竞争分析）；B3.4（方案权衡）；B3.5（重排行动建议）
- **适用对象**：WorkCenter及在该工作中心排程的订单。
- **原文触发条件**：

```text
IF WorkCenter.current_load
   > WorkCenter.daily_available_capacity * 1.0
THEN
    trigger: CapacityConflictEvent
```

- **原文要求识别**：受影响工作中心上的所有排程订单，按`order_priority`排序。
- **原文列出的处理选项**：
  1. 低优先级订单顺延；
  2. 启用加班产能（需审批）；
  3. 启用替代工作中心（如有）；
  4. 外协加工（如供应商有能力）。
- **输入/依赖**：`WorkCenter.current_load`、日可用产能、订单优先级、加班审批状态、替代工作中心/供应商能力。
- **输出**：`CapacityConflictEvent`及受影响订单/处理方案候选。
- **待确认**：`current_load`未出现在WorkCenter初始属性树中；负荷与产能单位、统计周期、等于100%时的处理未定义。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.3-RULE-002｜VIP客户订单保护

- **原文编号**：T-02
- **提炼编号**：B2.3-RULE-002（本次增补）
- **规则名称**：VIP客户订单保护规则
- **主分类**：B2.3
- **交叉分类**：B2.5（客户合同/政策）；B3.4（订单保护决策）；B3.5（保护行动）
- **原文触发条件**：

```text
IF CustomerOrder.customer.priority_level = 'VIP'
AND CustomerOrder.status IN ['已确认', '生产中']
AND ATPCommitment.risk_level = 'High'
THEN
    trigger: VIPOrderAlert
```

- **原文动作**：
  1. 锁定该订单的产能资源（不可被其他订单抢占）；
  2. 通知客户经理；
  3. 要求人工审核任何影响该订单的排产调整。
- **输入/依赖**：客户等级、订单状态、交期承诺风险等级、客户经理。
- **输出**：VIPOrderAlert及保护/审核要求。
- **待确认**：
  1. 源文档写作`CustomerOrder.customer.priority_level`，但B1属性结构是`CustomerOrder.customer_ref → Customer.priority_level`，字段路径需要统一。
  2. 产能锁定的资源范围、有效期、解除条件和授权角色未定义。
  3. `risk_level`属性初始枚举未包含Critical，需与T-03统一。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.3-RULE-003｜承诺交期风险预警

- **原文编号**：T-03
- **提炼编号**：B2.3-RULE-003（本次增补）
- **规则名称**：承诺交期风险预警
- **主分类**：B2.3
- **交叉分类**：B2.2（偏差指标）；B3.3（风险判断）；B3.5（风险处理行动）
- **原文触发条件**：

```text
IF (ProductionOrder.forecast_end
    - CustomerOrder.committed_date) > 3 days
THEN
    trigger: DeliveryRiskAlert
```

- **原文风险等级**：

| 延误天数 | 风险等级 |
|---|---|
| 1-3天 | Medium |
| 3-7天 | High |
| >7天 | Critical |

- **原文动作**：
  1. 更新`ATPCommitment.risk_level`；
  2. 触发新一轮ATP重新评估；
  3. 置信度降级处理。
- **待确认**：
  1. 触发条件写为大于3天，但等级表包含1-3天Medium；需明确触发阈值和等级映射是否分开。
  2. 3天边界在Medium与High之间重叠。
  3. ATPCommitment初始风险枚举为High/Medium/Low，而本规则增加Critical。
  4. forecast_end为DateTime、committed_date为Date，日期粒度需统一。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

### 3.3 库存约束 CR 系列

#### B2.3-RULE-004｜库存不可重复承诺

- **原文编号**：CR-01
- **提炼编号**：B2.3-RULE-004（本次增补）
- **主分类**：B2.3
- **交叉分类**：B2.2（available_qty计算）
- **原文约束**：

```text
对任何新的CustomerOrder承诺：

SUM(reserved_qty for all committed orders) 不得超过

on_hand_qty
+ SUM(in_transit_qty where expected_arrival <= committed_date)
```

- **相关数量定义**：

```text
Inventory.available_qty =
    on_hand_qty + in_transit_qty - reserved_qty
```

- **业务目的**：任何一份库存资源不得被多个已承诺订单重复占用。
- **适用对象**：CustomerOrder、Inventory、InTransitItem。
- **待确认**：CR-01的在途数量条件没有显式纳入CR-02的`safety_buffer_days`；需确认组合口径、订单间预留计算口径及并发预留一致性。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.3-RULE-005｜在途库存时效约束

- **原文编号**：CR-02
- **提炼编号**：B2.3-RULE-005（本次增补）
- **主分类**：B2.3
- **交叉分类**：B2.2（库存可用数量）；B2.5（到货检验要求）
- **原文约束**：

```text
仅当：
InTransitItem.expected_arrival
    <= CustomerOrder.committed_date - safety_buffer_days

该在途数量才可计入ATP可用资源。
```

- **默认参数**：`safety_buffer_days = 2`，源文档说明用于考虑到货检验时间。
- **业务目的**：避免预计到货时间过晚的在途库存被用于支持较早承诺。
- **待确认**：两天是统一默认值还是可按物料/供应商/检验流程配置；日期采用自然日还是工作日未定义。
- **来源状态**：SOURCE-EXPLICIT。

#### B2.3-RULE-006｜替代料使用约束

- **原文编号**：CR-03
- **提炼编号**：B2.3-RULE-006（本次增补）
- **主分类**：B2.3
- **交叉分类**：B2.5（质量认证、客户合同限制）；B3.3（替代可行性判断）；B3.5（替代料建议）
- **原文约束**：BOMLevel.alternative_items中的替代料，仅当以下条件全部满足时可使用：
  1. `alt_item.approval_status = 'Approved'`；或为`Conditional`且当前场景满足条件；
  2. `alt_item.Inventory.available_qty >= required_quantity * substitution_ratio`；
  3. 使用替代料不影响产品质量认证（需查询认证数据库）；
  4. 客户合同未明确禁止使用替代料。
- **业务目的**：保证替代料使用符合审批、库存、质量认证和客户合同要求。
- **待确认**：
  1. Conditional状态对应的条件未定义。
  2. `required_quantity`与替代比例的乘除关系需业务确认，按源文档原式保留。
  3. 认证数据库、认证适用范围及查询责任未定义。
  4. `alt_item.Inventory.available_qty`的对象路径和库存地点选择未定义。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

### 3.4 硬约束 HC 系列

#### B2.3-RULE-007｜工序不可跳过

- **原文编号**：HC-01
- **提炼编号**：B2.3-RULE-007（本次增补）
- **主分类**：B2.3
- **交叉分类**：B2.4（工序操作规范）
- **原文约束**：

```text
对于Operation where skip_allowed = false，
不得在生产工单中省略该工序（如质检工序）。
```

- **业务目的**：必要工序不得被排程或生产操作跳过。
- **待确认**：`skip_allowed`未出现在Operation初始属性树中；需确认是否作为B1属性补充，或由工艺规范/工序类型决定。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.3-RULE-008｜物料保质期约束

- **原文编号**：HC-02
- **提炼编号**：B2.3-RULE-008（本次增补）
- **主分类**：B2.3
- **交叉分类**：B2.5（质量/物料管理制度）
- **原文约束**：

```text
FinishedItem.shelf_life_days > 0 时：

ATPCommitment.committed_date + delivery_transit_days
    <= production_date + shelf_life_days

否则该承诺方案无效。
```

- **业务目的**：确保承诺交付时物料仍处于允许的保质期内。
- **待确认**：`production_date`、`delivery_transit_days`在11个核心实体初始属性树中没有定义；还需明确保质期起算点、批次差异及日期边界。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.3-RULE-009｜MOQ限制

- **原文编号**：HC-03
- **提炼编号**：B2.3-RULE-009（本次增补）
- **主分类**：B2.3
- **交叉分类**：B2.4（特批操作规范）；B2.5（特批制度）
- **原文约束**：

```text
ProductionOrder.planned_quantity
    >= FinishedItem.min_order_quantity

不允许生产低于最小批量的订单（除非特批）。
```

- **业务目的**：保证生产批量满足物料定义的最小生产批量。
- **待确认**：源文档同时在Supplier中定义`moq`，本规则仅引用FinishedItem.min_order_quantity；供应商采购MOQ是否另设规则未说明。特批权限、条件和流程未定义。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

### 3.5 软约束 SC 系列

#### B2.3-RULE-010｜加班成本约束

- **原文编号**：SC-01
- **提炼编号**：B2.3-RULE-010（本次增补）
- **主分类**：B2.3
- **交叉分类**：B2.2（加班成本计算）；B3.4（方案成本权衡）
- **原文约束**：

```text
使用WorkCenter.overtime_capacity时：
    cost_penalty += overtime_hours × WorkCenter.overtime_cost_rate

优先级：在满足交期的前提下，最小化cost_penalty。
```

- **业务目的**：加班可以作为放松产能约束的手段，但需要考虑额外成本。
- **待确认**：加班审批、可用小时上限、成本累计窗口和交期优先级的确切权重未定义。
- **来源状态**：SOURCE-EXPLICIT。

#### B2.3-RULE-011｜优先级降级代价

- **原文编号**：SC-02
- **提炼编号**：B2.3-RULE-011（本次增补）
- **主分类**：B2.3
- **交叉分类**：B2.2（风险代价计算）；B3.4（订单优先级调整决策）
- **原文约束**：

```text
将CustomerOrder.order_priority降低1级时：
    risk_penalty += customer.priority_level_weight × delay_days

VIP客户的priority_level_weight = 10
Standard客户的priority_level_weight = 1
```

- **业务目的**：将客户等级及延期影响纳入订单优先级调整的代价评估。
- **待确认**：`priority_level_weight`未在Customer初始属性树中定义；Key、Trial客户权重缺失；降级一级的计算方式未定义。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

### 3.6 未编号运营规则（源文档明确描述，但没有独立规则编号）

以下条目没有原文编号。新增提炼编号只用于本文件内部引用，不代表原文编号或正式资产ID。

#### B2.3-EXT-001｜按物料类别选择ATP处理方式

- **原文编号**：无
- **提炼编号**：B2.3-EXT-001（临时提炼编号）
- **主分类**：B2.3
- **交叉分类**：B2.4（对应处理流程）
- **规则内容**：
  - MTS：可以直接从库存承诺，ATP计算优先查库存。
  - MTO：必须触发生产工单，ATP计算需要完整工序链分析。
  - ATO：考虑半成品备库，接单后关注装配产能和配件可用性。
- **来源状态**：SOURCE-EXPLICIT。

#### B2.3-EXT-002｜工作中心目标利用率预警

- **原文编号**：无
- **提炼编号**：B2.3-EXT-002（临时提炼编号）
- **主分类**：B2.3
- **交叉分类**：B2.2（利用率指标）
- **规则内容**：WorkCenter.utilization_target描述目标利用率；源文档说明超出目标时触发预警。
- **待确认**：利用率计算公式、统计窗口、比较边界、预警事件名称和后续动作未定义。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.3-EXT-003｜SAP计划与MES实际数据对齐

- **原文编号**：DataAlignment Rule（源文档名称，无编号）
- **提炼编号**：B2.3-EXT-003（临时提炼编号）
- **主分类**：B2.3
- **交叉分类**：B2.4（数据偏差事件处理）
- **原文规则**：

```text
当MES.actual_start与SAP.planned_start偏差 > 4小时：
    以MES实际数据为准更新本体状态；
    如实际晚于计划，生成OperationDelay事件；
    如实际早于计划，生成OperationAcceleration事件。
```

- **待确认**：偏差是绝对值还是仅比较晚于计划；“更新本体状态”的具体字段及权威性范围未定义；SAP/MES冲突处理是否适用于全部工序字段需确认。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

---

## 4. B2.4｜业务流程与操作规范

### 4.1 项目能力卡片

- **能力编号**：CAP-013
- **所属能力域**：B / B2 业务运营资产管理
- **层级**：已确认专业类别
- **能力定义**：管理业务流程知识、操作步骤和工作规范等可供认知使用的内容。
- **业务价值**：将企业操作经验固化为可查询知识。
- **主要服务对象**：业务运营人员、培训/知识维护人、AI应用。
- **能力边界**：是流程/规范知识资产，不是工作流运行引擎，也不扩展为F的复杂Workflow。
- **上游能力依赖**：业务制度与作业实践。
- **下游能力依赖**：A统一管理、F知识问答/业务辅助。
- **确认状态**：分类及能力边界 CONFIRMED；流程内容待业务确认。

### 4.2 流程与规范资产

#### B2.4-PROC-001｜客户订单状态流转

- **原文编号**：无
- **提炼编号**：B2.4-PROC-001（临时提炼编号）
- **主分类**：B2.4
- **交叉分类**：B1（CustomerOrder.status及状态值）；B2.3（状态相关规则）
- **源文档状态序列**：

```text
新建 → 已确认 → 生产中 → 完工 → 发货 → 关闭
```

源文档状态图还包含：
- 暂挂；
- 取消；
- 生产暂停时回退到暂挂的说明。

- **业务含义**：订单从创建、确认、生产、完工、发货到关闭的状态流转；暂停和取消是额外状态。
- **待确认**：源文档状态图中“暂挂”与主流程的箭头/回退路径排版不清，不能据此确定全部合法转换；需业务方提供正式状态转换表（起始状态、目标状态、触发条件、角色/权限）。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.4-PROC-002｜生产工序依赖与执行组织规范

- **原文编号**：无
- **提炼编号**：B2.4-PROC-002（临时提炼编号）
- **主分类**：B2.4
- **交叉分类**：B1（Operation.precedes关系）；B2.3（部分完工触发条件）；B3.2（关键路径分析）
- **源文档给出的四种工序拓扑结构**：

1. **线性链**：工序10（备料）→工序20（加工）→工序30（检验）→工序40（包装）。
2. **并行工序**：工序10（主体加工）和工序20（配件加工）可并行，二者完成后工序30（总装）开始。
3. **部分完工触发（overlap）**：工序10完成50%后，工序20可以开始；源文档提出新增`overlap_percentage`属性。
4. **跨工单依赖**：半成品工单A完工后，触发总装工单B的工序10开始；源文档提出`ProductionOrder.predecessor_orders`。

- **业务含义**：工序组织不只是一条线性链，还可能并行、部分重叠和跨工单依赖。
- **待确认**：
  1. `overlap_percentage`和`predecessor_orders`在源文档中是特殊情况段落提出的增补，并未进入初始实体属性树；本文件不将其视为已确认B1属性。
  2. 并行、重叠和跨工单依赖的具体工艺适用条件、完成判定及异常处理未定义。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.4-PROC-003｜供应链事件处理目录

- **原文编号**：无（第九章事件类型表）
- **提炼编号**：B2.4-PROC-003（临时提炼编号）
- **主分类**：B2.4
- **交叉分类**：B2.3（触发条件）；B3.5（行动知识）
- **源文档事件目录**：

| 事件类型 | 触发源 | 影响范围 | 源文档描述的AI响应 |
|---|---|---|---|
| DemandChange（需求变更） | 客户/销售 | 相关订单及其工单 | 重新评估受影响订单的ATP |
| CapacityOverload（产能超负荷） | 优化引擎计算 | 工作中心及排程订单 | 生成优先级重排建议 |
| MaterialShortage（物料短缺） | 库存监控 | 相关工单及订单 | 触发采购建议或替代料评估 |
| OperationDelay（工序延误） | MES实时数据 | 下游工序及交期承诺 | 更新预测完工时间，评估承诺风险 |
| EquipmentFailure（设备故障） | MES告警 | 工作中心产能 | 紧急重排，评估外协可行性 |
| SupplierDelay（供应商延误） | 采购更新 | 在途物料及相关工单 | 更新库存预测，评估替代供应 |
| QualityHold（质量暂停） | MES/质量系统 | 在制工单 | 计算质量暂停影响的交期变化 |
| PriorityEscalation（优先级升级） | 客户/管理层 | 目标订单及竞争订单 | 重新排程，评估对其他订单影响 |

- **业务含义**：形成事件类别、触发来源、影响范围和响应方式的业务操作知识目录。
- **待确认**：事件类是否进入B1正式业务对象模型；源文档事件类型表不等于已经定义了每个事件的详细触发规则或执行流程。事件对象未计入本次11个核心实体。
- **来源状态**：SOURCE-EXPLICIT + OPEN。

#### B2.4-PROC-004｜需求变更处理流程（流程知识交叉项）

- **原文编号**：无（第九章DemandChange处理流程）
- **提炼编号**：B2.4-PROC-004（临时提炼编号）
- **主分类**：B3.2（分析方法与路径）
- **交叉分类**：B2.4（操作步骤知识）；B3.4（方案决策）；B3.5（承诺结果行动）
- **说明**：该流程的主要专业内容是影响分析路径，故主归B3.2；本节只登记其流程化表达，完整步骤见B3文件`B3.2-ANA-001`。
- **源文档步骤**：影响范围识别 → 资源竞争分析 → 可行方案枚举 → AI推理与权衡 → 承诺写入。
- **来源状态**：SOURCE-EXPLICIT。

---

## 5. B2.5｜运营制度与业务知识

### 5.1 项目能力卡片

- **能力编号**：CAP-014
- **所属能力域**：B / B2 业务运营资产管理
- **层级**：已确认专业类别
- **能力定义**：管理企业制度、政策性业务说明和其他运营知识。
- **业务价值**：支持制度检索、知识问答及依据引用。
- **主要服务对象**：制度责任人、知识维护人员、企业员工。
- **能力边界**：原始文档/Chunk存储归C1；专业知识定义归B，资产登记归A。
- **上游能力依赖**：制度文档、企业运营知识。
- **下游能力依赖**：C1检索、A资产注册、F知识问答。
- **确认状态**：分类及能力边界 CONFIRMED；下列制度主题来自源文档提炼，正式制度文本/批准主体未提供。

### 5.2 制度/政策知识资产

以下条目在源文档中没有独立资产编号，提炼编号为本次临时编号。

#### B2.5-POL-001｜客户合同交期罚款条款

- **原文编号**：无
- **提炼编号**：B2.5-POL-001（临时提炼编号）
- **主分类**：B2.5
- **交叉分类**：B1（Customer.contract_terms字段结构）；B2.3（罚款触发判断）；B2.2（罚款金额计算/指标口径）；B3.4（交期风险权衡）
- **源文档内容**：
  - `penalty_threshold_days`：延误超过N天触发罚款；
  - `penalty_rate`：罚款比率（占订单金额%）；
  - `max_penalty_cap`：最高罚款上限。
- **业务含义**：客户合同约定的交期违约经济责任。
- **待确认**：未提供具体合同文本、不同客户条款差异、工作日/自然日口径、罚款基数和例外处理。
- **来源状态**：SOURCE-EXPLICIT（字段定义）；具体制度内容 OPEN。

#### B2.5-POL-002｜不可抗力条款

- **原文编号**：无
- **提炼编号**：B2.5-POL-002（临时提炼编号）
- **主分类**：B2.5
- **交叉分类**：B2.3（约束适用/例外判断）
- **源文档内容**：`force_majeure_clause`表示客户合同是否包含不可抗力条款。
- **业务含义**：记录合同中是否约定不可抗力相关条款。
- **待确认**：条款文本、适用条件、审批和法律解释流程未提供。
- **来源状态**：SOURCE-EXPLICIT（字段）；具体制度 OPEN。

#### B2.5-POL-003｜替代料合同限制

- **原文编号**：无
- **提炼编号**：B2.5-POL-003（临时提炼编号）
- **主分类**：B2.5
- **交叉分类**：B2.3（CR-03替代料使用约束）；B3.5（替代料建议）
- **源文档内容**：客户合同未明确禁止使用替代料，是替代料可使用的必要条件之一。
- **业务含义**：替代料使用需符合客户合同约定。
- **待确认**：合同条款分类、禁止/限制/需客户批准等状态及授权依据未提供。
- **来源状态**：SOURCE-EXPLICIT（约束条件）；合同条款细节 OPEN。

#### B2.5-POL-004｜产品质量认证要求

- **原文编号**：无
- **提炼编号**：B2.5-POL-004（临时提炼编号）
- **主分类**：B2.5
- **交叉分类**：B2.3（CR-03替代料使用约束）；B3.3（替代可行性判断）
- **源文档内容**：使用替代料不得影响产品质量认证，需要查询认证数据库。
- **业务含义**：替代料选择必须满足产品质量认证要求。
- **待确认**：认证数据库、认证对象/范围、有效期、查询字段、质量审批责任未提供。
- **来源状态**：SOURCE-EXPLICIT（原则）；制度与数据细节 OPEN。

#### B2.5-POL-005｜加班产能审批要求

- **原文编号**：无
- **提炼编号**：B2.5-POL-005（临时提炼编号）
- **主分类**：B2.5
- **交叉分类**：B2.3（T-01、SC-01）；B3.5（加班方案行动）
- **源文档内容**：WorkCenter.overtime_capacity为加班最大产能，需审批；T-01也明确启用加班产能需审批。
- **业务含义**：加班产能不是无条件可用资源，启用前需要审批。
- **待确认**：审批角色、审批时限、可批准的产能上限、成本授权和审批记录字段未提供。
- **来源状态**：SOURCE-EXPLICIT（需审批原则）；具体制度 OPEN。

#### B2.5-POL-006｜低于MOQ的特批制度

- **原文编号**：无
- **提炼编号**：B2.5-POL-006（临时提炼编号）
- **主分类**：B2.5
- **交叉分类**：B2.3（HC-03）；B2.4（特批操作规范）
- **源文档内容**：低于FinishedItem.min_order_quantity的生产不允许，除非特批。
- **业务含义**：对最小生产批量设置例外审批机制。
- **待确认**：特批条件、批准角色、授权额度、审批记录及例外后的成本/交期影响未提供。
- **来源状态**：SOURCE-EXPLICIT（存在特批例外）；具体制度 OPEN。

---

## 6. B2与B3的交叉分类索引

| B2资产 | B2主分类 | 关联B3类别 | 关联原因 |
|---|---|---|---|
| C-01工作中心日可用产能 | B2.2 | B3.1 | 效率系数0.75-0.85是源文档给出的经验范围 |
| C-02工序实际占用时间 | B2.2 | B3.2 | 作为工序依赖和关键路径分析的输入 |
| C-03最早完工时间 | B2.2 | B3.2 | 关键路径分析方法 |
| T-01产能超负荷重排 | B2.3 | B3.2/B3.4/B3.5 | 分析竞争、比较方案、形成行动 |
| T-02 VIP订单保护 | B2.3 | B3.4/B3.5 | 订单保护决策及行动 |
| T-03交期风险预警 | B2.3 | B3.3/B3.5 | 风险判断及预警后行动 |
| CR-01库存不可重复承诺 | B2.3 | — | 确定性库存约束 |
| CR-02在途库存时效 | B2.3 | B2.5 | 到货检验缓冲的业务依据 |
| CR-03替代料使用 | B2.3 | B2.5/B3.3/B3.5 | 合同/认证政策、可行性判断和行动建议 |
| HC-01工序不可跳过 | B2.3 | B2.4 | 工序操作规范 |
| HC-02物料保质期 | B2.3 | B2.5 | 物料/质量制度依据 |
| HC-03 MOQ限制 | B2.3 | B2.4/B2.5 | 特批操作和制度 |
| SC-01加班成本 | B2.3 | B2.2/B3.4 | 成本计算与方案权衡 |
| SC-02优先级降级代价 | B2.3 | B2.2/B3.4 | 风险计算与优先级决策 |
| DemandChange流程 | B3.2 | B2.4/B3.4/B3.5 | 分析方法与流程步骤/决策/行动的交叉引用 |

---

## 7. OPEN与待确认事项

以下问题均来自源文档字段缺失、公式不完整或内部口径不一致；本文件不自行修正。

| 编号 | 待确认问题 | 涉及资产 | 影响 |
|---|---|---|---|
| B2-OPEN-001 | C-01加班产能公式使用减号，需确认是否符合业务含义 | C-01 | 产能计算 |
| B2-OPEN-002 | C-01标准产能、班次时长、维护时长的单位需统一 | C-01 | 量纲正确性 |
| B2-OPEN-003 | C-02排队时间在负荷>85%乘1.5，是否与LeadTimeModel重复调整 | C-02、LeadTimeModel | 提前期计算 |
| B2-OPEN-004 | C-03工时/日产能的单位关系、首工序起始时间、关键路径来源需明确 | C-03 | 最早完工时间 |
| B2-OPEN-005 | 负荷曲线70%、85%、95%端点存在区间重叠 | LeadTimeModel | 区间匹配 |
| B2-OPEN-006 | 95%～100%+区间的2.0+未定义具体函数 | LeadTimeModel | 计算执行 |
| B2-OPEN-007 | 大批量数量调整曲线仅有阈值字段，无具体曲线 | LeadTimeModel | 数量调整 |
| B2-OPEN-008 | 历史偏差统计窗口、样本分组和异常值处理未定义 | LeadTimeModel | 历史偏差指标 |
| B2-OPEN-009 | 供应商交付绩效三项指标的分子/分母及口径未定义 | DeliveryKPI | 指标一致性 |
| B2-OPEN-010 | T-01引用的WorkCenter.current_load未在初始属性树中定义 | T-01 | 规则输入 |
| B2-OPEN-011 | T-02字段路径CustomerOrder.customer.priority_level与customer_ref不一致 | T-02 | 规则匹配 |
| B2-OPEN-012 | T-03触发阈值与Medium/High区间边界重叠，且Critical不在初始枚举内 | T-03 | 风险等级 |
| B2-OPEN-013 | CR-01与CR-02在途库存计算的安全缓冲组合方式未定义 | CR-01/02 | 库存承诺 |
| B2-OPEN-014 | CR-03 Conditional审批条件、required_quantity口径、质量认证数据来源未定义 | CR-03 | 替代料使用 |
| B2-OPEN-015 | HC-01引用的Operation.skip_allowed未在初始属性树中定义 | HC-01 | 工序约束 |
| B2-OPEN-016 | HC-02引用的production_date、delivery_transit_days未定义 | HC-02 | 保质期约束 |
| B2-OPEN-017 | HC-03特批条件与审批流程未定义；Supplier.moq与FinishedItem.min_order_quantity的适用边界未明确 | HC-03 | MOQ约束 |
| B2-OPEN-018 | SC-02引用的Customer.priority_level_weight未定义，且Key/Trial权重缺失 | SC-02 | 风险代价 |
| B2-OPEN-019 | DataAlignment Rule的偏差方向、字段覆盖范围和数据权威性需确认 | DataAlignment | 数据对齐 |
| B2-OPEN-020 | 客户订单状态图中暂挂/取消的转换箭头不清晰 | B2.4-PROC-001 | 状态流转 |
| B2-OPEN-021 | 部分完工和跨工单依赖所需的overlap_percentage、predecessor_orders是否正式进入B1待确认 | B2.4-PROC-002 | 语义模型扩展 |
| B2-OPEN-022 | SupplyChainEvent/DemandChange等事件对象是否纳入B1扩展模型待确认；不属于本次11个核心实体 | B2.4-PROC-003 | 事件语义 |
| B2-OPEN-023 | 订单/客户/供应商合同制度原文未提供，当前仅有字段和原则级摘要 | B2.5 | 制度资产完整性 |
| B2-OPEN-024 | 规则资产与可执行表达式/决策表/函数之间的绑定方式仍OPEN | 全部B2.2/B2.3 | D1/D2执行对接 |
| B2-OPEN-025 | `Operation.actual_start`在第十章SAP/MES字段映射中出现，但未列入第三章Operation初始属性树；需确认是否作为B1属性正式纳入 | DataAlignment、Operation | 数据对齐及B1属性完整性 |

---

## 8. 本文件明确不包含的内容

1. 不把业务规则、公式、触发条件、状态转换和约束写入B1 TTL。
2. 不将自然语言业务规则自动视为已可执行程序；项目已确认执行实现关联必须存在，但表达语言、执行定义存放位置和版本机制仍OPEN。
3. 不把B2.4流程知识扩展成流程引擎或复杂Workflow。
4. 不把B2.5原始制度文档/Chunk的存储职责转移到B；原始文档/Chunk存储归C1，专业业务含义归B。
5. 不把数据源到本体字段的SAP/MES Mapping归入B2；Mapping定义归A5，C2/D按职责使用。
6. 不把B2规则执行、自然语言意图理解或场景分析规划归给D；D只执行明确、可校验、可匹配的确定性部分。

---

## 9. 来源覆盖与复核记录

- 已覆盖源文档第七章：C-01、C-02、C-03、T-01、T-02、T-03、CR-01、CR-02、CR-03。
- 已覆盖源文档第八章：硬约束HC-01～HC-03、软约束SC-01～SC-02、五类约束术语、LeadTimeModel。
- 已覆盖源文档第二至六章中适合B2的术语、指标口径、业务状态/工序操作知识及合同/审批/质量政策内容。
- 已覆盖源文档第九章事件类型目录、DemandChange流程中的流程知识部分。
- 已排除源文档第十章SAP/MES字段Mapping（归A5），不重复写入B2。
- 已排除源文档第十一章本体演进与质量评估策略（不属于本次供应链B2运营资产）。
- **原文编号统计**：显式编号C/T/CR/HC/SC共14项，其中B2.2收录C-01～C-03及SC-01/SC-02的计算口径交叉部分；B2.3收录T/CR/HC/SC的规则定义。原文编号在各资产记录中均保留。
- **编号原则**：凡源文档无独立编号的条目，均标注“原文编号：无”并使用“临时提炼编号”，未将临时编号伪装成源文档编号或正式平台资产ID。
