# B3.2 分析方法编制接口 · P7-2

## D 专项三兼容增量

沿用现有 check、save、publish、read 及审核事件。下列字段只属于 ABC 专业工作台的 prior。旧表单省略字段时签名保持原义。根任务、Go 和 Vue 未改。

| 字段 | 约束 |
|---|---|
| row_bindings | method 中可选，形如 `{"d0":"park"}`。键是前序正式指标的分组维度，值为本步骤正式规则的输入名。检查正式指标与规则操作数中的绑定，执行时必须覆盖全部分组键，精确选一行。禁止用行号或显示名称代替绑定 |
| expected_outcome | condition 中可选，值为 SATISFIED 或 UNSATISFIED。当前可执行条件须仅含一个 prior，指向前序正式规则的命名结论。其他文字条件仍可编写，不能自动判定。与 row_bindings 互斥 |

示例省略外层步骤，signature 由前一次 check 返回并经确认，示意值不可直接发布。

```json
{"prior":{"purpose":"本园区按时率","step_id":"rate","result_id":"rates","signature":"<已确认的来源签名>","row_bindings":{"d0":"park"}}}
```

```json
{"prior":{"purpose":"需复核","step_id":"check","result_id":"verdict","signature":"<已确认的来源签名>","expected_outcome":"UNSATISFIED"}}
```

新增检查问题 INVALID_ROW_BINDING 和 INVALID_TRIGGER。绑定随正式方法、审核及下游来源签名一起复核。客户端不提交证据正文。受信宿主调用顺序见 [ABC 运行说明](../docs/07-optimization/workbench-v0.14/D3-provider.md)。

[阶段验收](../docs/07-optimization/workbench-v0.14/P7-2.md) · [参数模型](../backend/src/cognitive_platform/domains/b_cognition/method_drafts.py) · [预算与齐套样例](../backend/tests/fixtures/p72_methods.py) · [BE-13](BE-13_b3_2_and_context_contract.md)

## 接入和状态

ABC 在 build_abc_providers 注入 model_workbench、b2、b3，显式设置 method_workbench=True，通过 compose_api 挂载。四类知识可同时开启 knowledge_workbench。旧版审核读取端口保留。以下为 ABC 增量，根契约、旧五项和 BE-13 不变。

POST 前缀 `/api/b3/workbench/methods`，UTF-8 JSON、Bearer、用户和应用双身份。save 和 publish 各传独立 Idempotency-Key，重试同一请求复用原键。可传 X-Request-ID。可选字段无值时省略，不能传 null。禁止提交身份、运行结果或审核回执。

| 操作 | 输入 | 返回与协作 |
|---|---|---|
| drafts、search | kind 固定 B32_METHOD，domain，可加 query、limit、offset | 前者查待生效稿与 can_create，后者查当前生效资产及 base |
| reference-candidates | kind、position、selection | B1 精确包及对象、属性、关系。selection.position 固定 reference |
| dependencies | kind、domain、position、source，可分页或加 query | source 取 METRIC、RULE 或 B3。B3 同传 category。选项含 name、精确 target |
| check | kind、name、domain、content、references | issues、anchors、steps。检查不保存，不生成业务结果 |
| save | check 表单及编辑定位 | 新稿可只传 kind、name、domain。返回 draft_id、draft_revision、PENDING、allowed_actions、issues、request_id |
| read | 仅 draft_id 或平铺 base | 表单、显示状态、允许动作及 check 信息。缺可靠编制原文的历史快照以 professional 只读返回，readonly_reason 为 NO_EDIT_PROJECTION |
| publish | kind、draft_id、expected_draft_revision | 先核验依赖，再审核专业版本、登记和生效，返回 EFFECTIVE、base、object_id、draft_id、request_id |
| versions | asset_id，可加 after_revision、limit | 正式版本、状态及 next_after。换版前原版持续有效，换版后历史版 INACTIVE |

base 包含 asset_id、revision、digest、lifecycle_revision。续存传 draft_id 和 expected_draft_revision，从当前正式版编辑传 base。删除既有外部引用随 save 显式传 removed_ref_ids。只读旧版不可直接覆盖。Go 在点击发布时先保存最新内容，再以保存回执发布。保存后允许退出。页面统一显示「编辑」，含内部动作 revise。权限和受限引用处理沿用[四类知识](B3_knowledge_workbench_provider.md)，方法专业权限为 b32.list、read、create、edit、review（均带 b32. 前缀），保留 draft、A1、A6 及目标权限。客户端无权代填审核人。

## 表单

- content 含 definition、summary、aliases、sections、perspectives、steps。发布至少有定义、分析目标 objectives、一个有描述的视角和一个有效步骤。sections 还支持 scenarios、questions、applicability、limitations、sources、inputs、outputs。各段为 `{"segments":[{"text":"核对"},{"ref_id":"r1"}]}`。摘要为空时专业摘要取定义。
- perspectives 最多 12 个。每项有稳定 id、description 段落，可选 name、focus 和 condition。原型仅填描述时取第一段前 160 字作为专业名称。可将多段保留在同一视角。
- steps 最多 24 项。每项 id、name、perspective、method，可选 description、necessity、condition。顺序由数组决定。调整顺序时保留 ID。步骤与视角 ID 全局不重复，不占用段落键或 method、asset、subject、perspective、step。REQUIRED 为默认必需，OPTIONAL 为可选，CONDITIONAL 必须填写 condition，其他类型不带条件。条件是有序业务描述，B 不据此执行分支。
- references 最多 32 条。沿用四类知识的 ref_id、position、target、purpose、necessity、condition、basis、usage。候选查询 position 用生产位置的类别 step、perspective、段落键、subject 或 asset。提交时前两者换成实际步骤或视角 ID。subject 仅一个 B1 类。subject 和 asset 不要求行内标记，其他引用每个位置使用独立 ref_id。来源仅支持 B3，场景仅 B1 与指标。受限引用原位保留，不能作为已核实来源。
- method 与 condition 是有序片段数组，支持文字、ref_id、runtime、before 和 prior。runtime 只声明已知任务输入的用途，无需增加独立参数按钮。仅 method 可用 result 命名本步产出。文字不产生绑定。若声明产出来自正式指标或规则，result.ref_id 必须指向本步方法中的 DETERMINISTIC 引用，宿主 knowledge_support 须认可该精确版本，缺失时保留待生效。KNOWLEDGE 表示引用知识依据，不证明具有计算结果。

## 预算两步的选择过程

以下数组放在 content.steps。视角 main 由同一表单声明。初次 check 会要求确认来源。

```json
[
  {"id":"balance","name":"核对额度","perspective":"main","method":[
    {"text":"按批准预算和已占用金额确定"},
    {"result":{"id":"available","name":"可用额度","role":"available","unit":"CNY"}}]},
  {"id":"evaluate","name":"核对申请","perspective":"main","method":[
    {"text":"将本次申请金额与"},
    {"prior":{"purpose":"额度上限","step_id":"balance","result_id":"available","role":"available","unit":"CNY"}},
    {"text":"比较，超额时提示复核。"},
    {"result":{"id":"note","name":"复核说明","role":"note"}}]}
]
```

1. prior 可先仅传 purpose 和已知的 role、datatype、unit、grain。check 的 steps[].bindings 返回当前位置及未选来源的 candidates。只在角色明确且唯一兼容时给 suggestion，多项返回 AMBIGUOUS_SOURCE。缺少候选为 MISSING_SOURCE。建议不代替选择。
2. 用户选定后，在 prior 填 step_id、result_id 和来源步骤的 signature。仅提及步骤用 `{"before":"balance","necessity":"OPTIONAL"}`，同样需确认来源 signature，明确为必要前提时改 REQUIRED。不可将新签名自动覆盖旧选择。多级依赖按先后顺序复核。
3. 返回 steps 中 prerequisites 为必要前置，optional 为可选参考，inputs 为使用目的，results 保留本步命名。有效选择标记 EXPLICIT。运行数据不放在这些字段。审核事件保留作者提交的选择、用途、来源摘要和最后编辑者摘要。
4. NOT_PREVIOUS 表示前序被删除、移到后面或自引。RESULT_MISMATCH 表示结果或约束不符。REVIEW_SOURCE 表示来源已改，UPSTREAM_INVALID 表示需先处理上游。必需步骤强取可选或条件步骤的结果返回 CONDITIONAL_SOURCE。保存可保留未确认项，发布重新检查。更改摘要或别名不改变结果选择。
5. anchors 中 paragraph 在段落内为从 0 开始的段号，在步骤中为 method 或 condition。segment 从 0 开始。issues.path 按稳定步骤 ID 定位。完整示例见[契约测试](../backend/tests/contract/test_p72_methods.py)。原型没有的发布和历史入口由 F/G 对接。
