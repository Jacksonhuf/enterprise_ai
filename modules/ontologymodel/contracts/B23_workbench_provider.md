# B2.3 规则工作台 · P6-1 至 P6-3 ABC 提供方协议

[阶段记录](../docs/07-optimization/workbench-v0.14/P6.md#p6-1-实施记录) · [严格输入](../backend/src/cognitive_platform/domains/b_cognition/rule_drafts.py) · [可复测请求](../backend/tests/contract/test_p61_rule_workbench.py)

## 启用与职责

ABC 在已有 model_workbench 和 b2 上显式启用 rule_workbench=True，调用 compose_api。仅编写时保留原六项操作。要发布再同时装配 rule_authority（grant_for、authorized）及 rule_support（supports_rule），预先完成[审核表迁移](../scripts/migrations/b2/005_rule_review_event.sql)。绑定指标需要相应的正式审核、来源及 C2 受控读取能力。保存写 B 工作稿，发布写 B 专业版本与审核记录，经 A1 注册、A6 切换。无自动迁移，不写业务事实。

统一 POST /api/b2/workbench/rules 加下表后缀。仅接受 JSON 对象，不传查询串，省略空缺字段。Authorization 使用受信 Bearer，须能核实同租户用户与应用委托。X-Request-ID 可选，保存和发布各自必传 Idempotency-Key。同一次操作重试保持正文及键不变。所有响应 no-store，按工作台统一方式审计。根 0.14.0 的五项操作和 B3.1 输入保持原范围。

| 操作 | 输入 | 输出与限制 |
|---|---|---|
| /reference-candidates | 按 [B1 Candidates](../backend/src/cognitive_platform/domains/b_cognition/b1_references.py#L41) 传 domain、model、version、digest、position。可传 start、steps、peers、kind、query、offset、limit | subject 选主体，condition 选属性，relation 选路径。按所处步骤返回 target、field 或 step。路径携带 relation、direction 和 target，禁止从名称推断 |
| /dependencies | domain、kind 为 METRIC 或 RULE、position 为 applies 或 decision。可带 query、offset、limit | 同域授权生效精确引用、名称、可提取的输入及指标单位和类型签名或子规则强度。适用位置不接受 RULE。候选仍须按实际主体和输入检查 |
| /check | RuleForm | 静态诊断和业务预览，无存储写入，不表示已就绪 |
| /save | RuleForm 加可选基准或稿号 | 返回 draft_id、draft_revision、request_id、display_status=PENDING、allowed_actions 及检查信息。新建省略选择器。编辑稿传 draft_id 和 expected_draft_revision。从正式版编辑传 base，二者互斥 |
| /read | draft_id 或直接传正式基准四个字段 | 返回 form 和诊断。正式版返回 original 和 base，旧结构缺少无损分组时仅提取可证明的基本信息，标记 REVIEW_REQUIRED。基于正式版的稿件保留原文回读 |
| /drafts | domain，可带 query、offset、limit | 仅返回当前租户有权查看的规则工作稿摘要及 can_create。默认每页 20，最多 100 |
| /publish | draft_id、expected_draft_revision | 一次请求分别检查发布、审核及激活权限。成功返回 request_id、draft_id、object_id、base、display_status=EFFECTIVE。重试沿用原键和正文 |
| /versions | asset_id，可带 after_revision、limit | items 含 name、base、changed_at、display_status，按 A6 历史分页，游标 next_after。被替代版 INACTIVE |
| /search | domain，可带 query、offset、limit | 按名称检索可见的生效版本，返回正式基准和对象标识。历史及在编版本分别查 /versions、/drafts |

正式基准为 asset_id、revision、digest、lifecycle_revision。B1 精确引用由 source=B1、domain、model、version、digest、iri、kind 组成。B2 引用由 source=B2、kind、object_id、revision、digest 组成。只使用实际候选返回的引用。候选不等于已具备执行绑定。

## 表单及交互

- 最少提交 kind=B2_RULE、name、domain。definition 与 source_note 选填。subject 为 B1 类，constraint 为 HARD 或 SOFT。缺字段可暂存。inputs 保存既有输入的 name、datatype、可选 purpose、source_note、unit、scale。用途和来源说明供作者回读，不能充当运行值或来源审核。V0.14 的 @ 不增加参数按钮。
- applies 为整条规则适用表达。groups 每组有稳定 id，可有 name、subject、steps、quantifier、applies、test。未另选对象沿用主体。mode 为 DIRECT 或 COUNT。COUNT 按判断对象唯一标识去重，保留 count_op 和非负整数 count。计数键和真实集合完整性须在后续执行阶段证明。
- combination 用 GROUP 节点引用组 id，逻辑节点 op 取 AND、OR、NOT，args 为子树。前端括号转成嵌套子树，预览由树生成。删除或重排保留稳定编号，不静默改写逻辑。组和输入各最多 16，路径、逻辑及依赖深度分别限 8。拒绝重复 ID 及越界请求。
- 适用和判断均使用结构化比较及逻辑节点。EQ、NE、LT、LE、GT、GE、CONTAINS 使用 left、right。IN 的 right 为有类型常量列表。IS_NULL、NOT_NULL 只给 left。EXISTS、NOT_EXISTS 使用非空 steps。仅判断位置可用 RULE 节点，传 reference、expected（SATISFIED 或 UNSATISFIED）、可选 steps 和 bindings。bindings 从被引用方参数名映射到本地输入名。
- 操作数 source 为 FIELD、METRIC、INPUT 或 VALUE。FIELD 带 field 和可选 steps、quantifier。模拟字段改用 unresolved 标签，不得伪造 IRI。METRIC 带 reference、可选 steps、bindings。INPUT 带 name。VALUE 指明 datatype、value，十进制数用与 scale 一致的定点字符串。集合量词为 ANY、ALL 或 NONE。无单值依据时报告基数问题，不推断空集语义。
- 检查结果含 check_status、issues、paths、dependencies、summary、executable。paths 按引用位置给出基数和每步边界。summary 提供适用、组判断、组合及未来业务结果枚举，不能回填为表达式。STATIC_PASSED 只指本轮静态检查通过，INCOMPLETE 表示有待补项。工作稿不能执行。正式版 /read 返回原表单、original、review_ref、依赖 metrics 和 executable。历史初始化缺审核时保持只读核对。

## 最小保存示例

```json
{"kind":"B2_RULE","domain":"orders","name":"图书价格检查"}
```

以下是分组与输入示意。实际请求还应使用候选补齐主体，输入应来自已明确的业务用途。运行时价格不写入规则。

```json
{
  "kind":"B2_RULE","domain":"orders","name":"图书价格检查","constraint":"SOFT",
  "inputs":[{"name":"price","datatype":"decimal","scale":2,"unit":"CNY","purpose":"申请单价"}],
  "groups":[{"id":"C1","name":"超过提示线","mode":"DIRECT","test":{
    "op":"GT","left":{"source":"INPUT","name":"price"},
    "right":{"source":"VALUE","datatype":"decimal","scale":2,"unit":"CNY","value":"12.00"}
  }}],
  "combination":{"op":"GROUP","id":"C1"}
}
```

保存后退出编辑，再用稿号回读。下一次保存提交 form 并附稿号和预期工作修订，不提交 summary、状态或审核信息。历史正式表达不自动转换成新组。

## 发布与执行

- 仅当 G 授权且稿件 allowed_actions 含 publish 时允许发布。若内容变更，先保存并使用新修订号和独立发布键。提示本次会审核并生效。失败保留待生效稿及原生效版。成功刷新列表和版本页，三态显示待生效、已生效、已失效，按钮仍称编辑。
- 支持直接比较、分组适用、量词、路径、去重计数及精确子规则。涉及集合时受信宿主额外装配 rule_rows.plan 和 read，绑定业务键、快照、上下文、内容和范围。只有获准的 C1/C2 来源可供给。表单不接收行集、键证明、结论或物理查询。无获批来源、量纲不符、路径不明或子规则过期均拒绝发布。
- 正式 /read 的 metrics 只列指标。新增 children 按子规则 object_id 返回 base、rule 和 review_ref。表单和 original 分别用于编辑回显和核对正式定义。V2 中用 FACT 记录的计划摘要不属于 inputs，禁止由客户端回填。见[分组验收](../docs/07-optimization/workbench-v0.14/P6-3.md)。
- [D 单能力任务](../../../ontoexec/docs/workbench-v0.14/P6.md)另走任务入口。F 按根协议只传 target.asset_id 及 payload.inputs，D 从 A4 锁定精确生效版本。参数为标量，定点小数传足位字符串，上例为 `{"inputs":{"price":"12.01"}}`。类型、单位、精度由受信后端读取正式输入定义并核验。不传内部处理器、表单或指标结果。

## 诊断和联调

- 未解析字段、悬空或遗漏组、缺路径、类型或单位冲突、输入绑定不全等在 issues 按字段路径定位，可带问题暂存。无效结构、重复组、非法常量、位置禁止、假引用或超限均拒绝请求。不得提交执行代码、算法入口、授权或运行证据。
- 400 核请求结构和幂等键，401 核委托，403 核权限，404 核租户及稿件类型，409 核版本、并发或同键异文，422 核引用，503 核服务或提交状态。提交结果不明时沿用原键核对。读取旧稿发现版本漂移或权限收回，返回 STALE 或 RESTRICTED，隐藏正文和依赖，禁用覆盖操作。
- [供应链测试](../backend/tests/contract/test_p61_rule_workbench.py)按实际 TTL 校验库存、BOM 和替代候选。指标和子规则使用独立隔离版本。Q3 已确认按保守组合处理。不得将静态通过、不适用或建议满足解释成许可。
