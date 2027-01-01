# B2.2 指标工作台提供方 · P5-1 / P5-2 / P5-3

[阶段与验收](../docs/07-optimization/workbench-v0.14/P5.md) · [请求模型](../backend/src/cognitive_platform/domains/b_cognition/metric_drafts.py) · [HTTP 接入](../backend/src/cognitive_platform/workbench_rest.py) · [可执行请求样例](../backend/tests/contract/test_p51_metric_workbench.py)

## 装配和操作

ABC 专用增量。由可信宿主在 build_abc_providers 显式传 metric_workbench=True、model_workbench 和 b2，再由 compose_api 挂载。复用已有 B 工作稿连接、租户、人员显示和审计。直接结果另需 resource_workbench，指定映射另需 mapping_workbench。P5-2 在以上服务齐全时另传 metric_authority，增加下表最后三项。未装配所需服务时拒绝对应操作。默认应用、Go、Vue 和根协议均未变。

统一 POST /api/b2/workbench/metrics 加下表后缀。仅 JSON，无查询串。Authorization 使用受信 Bearer。所有操作要求 G 提供 DELEGATED 的用户与 Application/Agent，并在各操作和实际引用范围分别授权。不能提交主体身份、审批证明、执行语句或连接信息。保存、发布各自必带 Idempotency-Key。X-Request-ID 可选。写回执 request_id 跟随首次成功操作，响应头 X-Request-ID 对应本次请求。禁止缓存。

| 后缀 | 请求 | 成功结果 |
|---|---|---|
| /reference-candidates | B1 [Candidates](../backend/src/cognitive_platform/domains/b_cognition/b1_references.py)，位置、精确包、可选起点、路径、对端包、查询与分页 | 与 B1 相同的授权对象、关系或属性候选。这里使用指标双身份。保存重新校验每一处，不信任候选页缓存 |
| /check | MetricForm | check_status、issues、fields、parameters 和 executable。只核结构、引用、类型和选择，不取业务数据 |
| /save | MetricForm 加可选编辑选择器 | 检查结果及 draft_id、draft_revision、request_id、display_status=PENDING、allowed_actions。缺项可保存，非法请求与失效引用不写入 |
| /drafts | domain，可选 query、offset、limit，默认 0、20，上限 100 | can_create、total、offset、limit、items。只列当前租户有权读的待生效指标，按名称过滤 |
| /read | 仅 draft_id 或精确正式选择器 | form 与检查结果。稿件返回修订、动作、编辑人显示及可能的 base、original。当前正式版返回 EFFECTIVE、base 与原专业定义 original，获批 RESULT 或 FACTS 另含 binding |
| /publish | draft_id、expected_draft_revision | request_id、draft_id、object_id、base、display_status=EFFECTIVE。成功回执可幂等重放，当前状态重新读取 |
| /search | 同 /drafts | total、offset、limit、items。只返回可读的当前正式版本，含 base、object_id、名称、业务域及单位 |
| /versions | asset_id，可选 after_revision 从 0 开始、limit 默认 20 上限 100 | 按 A6 修订升序返回发布历史。每项含 base、名称、定义、单位、changed_at、EFFECTIVE 或 INACTIVE。按 next_after 继续，停用事件不重复生成版本 |

新建省略选择器。修改稿件同时提供 draft_id 和 expected_draft_revision，按**完整表单**替换。编辑已生效指标时，先按 asset_id、revision、digest、lifecycle_revision 回读，首次保存把该四元组放在 base。后续传稿号与稿修订。缺少可逆编辑信息的旧版本保留 original，自动带入基本信息，待作者确认主体、日期和来源，不推断映射或改写正式内容。

## 专题一 从已审核来源发布新指标

**F05 正常操作不增加输入、确认或成功弹窗。** 仍用原有八个接口。选统计主体和业务口径后，明细提交结构化计算定义、条件、所选分析维度和日期选择。直读提交精确资源、度量、该度量的维度选择（无维度传空数组）和适用日期。保留“查看数据映射”。无须填写单位、小数位、技术映射、行键、批次或审核证明。切换度量或重写公式时，重新提交业务选择，清除前一来源自动带出的依赖值。显式提交的口径若与来源冲突会阻止发布。

- `check` 和 `save` 只读授权元数据，不取业务行。后台匹配获准的单资源窗口，核对 B1 引用、C1 结构摘要及完整唯一键、A5 已发布版本和 C2 活动配置，生成 V3 定义。检查通过仍是工作稿。草稿正文内部保存来源证明摘要，禁止客户端传入或把它当作审核凭证。
- `save` 可返回 HTTP 200、`check_status=INCOMPLETE`。保留稿号和修订，显示 `issues[].message`，无消息按 `path/code` 定位，停止自动连发。修正并重新保存后才可继续。若直接发布被拒，使用现有错误窗口显示 `error.message` 和 `error.issues[].path/code`。不得将草稿标为已生效。原有 403、409、503 和脱敏回读处理见下文。
- `publish` 复核同一快照，分别验证定义审核、来源审核与 A6 生效权限。仅成功后按正式 base 回读。已提交但回执丢失时沿用原键恢复。A4、D 继续消费正式版本，执行前后复核授权和来源，C2 对实际取数核对完整性、行数、摘要、行键、批次和证据。F 不传查询语句或自选物理字段。

| 来源问题（发布时 HTTP 422） | 处理 |
|---|---|
| SOURCE_MISSING、SOURCE_AMBIGUOUS | 无唯一授权来源。核对主体、度量和映射，联系数据负责人检查审批范围 |
| SOURCE_FIELD、SOURCE_MEASURE、SOURCE_GRAIN、SOURCE_TIME | 核对属性、计算方式、维度、粒度和统计日期，禁止猜测多表关联 |
| SOURCE_UNIT、SOURCE_PRECISION | 核对公式及度量口径，由来源负责人完善元数据 |
| SOURCE_CHANGED、SOURCE_EXPIRED、SOURCE_MISMATCH | 核对批次、结构、授权有效期和运行配置，重新检查并保存 |

### ABC 受信装配与范围

经 [WindowAuthority 与 SourceWindow](../backend/src/cognitive_platform/metric_sources.py) 接入。宿主向 `build_abc_providers` 传 `metric_authority=WindowAuthority(approvals, catalog)`、D 的 `program_support` 和 C2 的 `window_ports`。沿用现有 B2、模型、资源、映射工作台和双身份策略。未装配时保留原有流程。该路径不自动改变供应链安装器及已发布版本。

1. `approvals.grant_for/authorized` 负责签发和复核精确版本授权。`catalog(evidence)` 只返回当前租户、用户及应用可用、已核准的来源快照。按 B1 主体、模式和已选映射或资源缩小候选范围。每份快照独立于指标名、公式摘要和预置答案，包含精确版本、度量单位及输出精度、允许的聚合、条件列、分组与过滤白名单、时间范围、行键、数据范围、批次、观察标识、行数、摘要和固定到期时间。相同快照应稳定复现，禁止在每次读取时顺延到期时间。
2. FACTS 支持单类直接属性和已核准聚合、同单位加减、常量缩放。计数为无量纲整数。不能唯一推导的新单位、跨集合推算和跨对象路径不自动批准。RESULT 采用已审核的粒度、固定条件和合并策略，按策略检查贡献列和不重叠证明。业务人员选择的日期和分析维度仍需匹配。
3. `window_ports.read/record` 接入已有 [C2 窗口契约](../backend/src/cognitive_platform/domains/c_resources/c2_metric_window.py)，按配置、批次、观察标识和审核引用定位完整窗口。集合名取 A5 根项 ID，行保留物理键，明细字段按 A5 数据项 ID、结果按物理列名取值。不能沿用仅按预置指标摘要放行的读取器。已发布旧版的读取与回退须在切换前验证。

## 表单与引用

最小新建请求如下。

```json
{"kind":"B2_METRIC","domain":"operations","name":"履约及时率"}
```

- definition 选填。output 为 decimal 或 integer，unit 为单位，scale 为 0–12。subject 为当前域 B1 CLASS 精确引用，含 source=B1、domain、model、version、digest、iri、kind。date_policy 的 UNSET、NONE、FIELD 分别表示暂不指定、不设默认日期和指定日期字段。统计日期只选择 date 或 dateTime，业务期间和查询范围在使用时输入。
- source 一次只写 RESULT 或 FACTS。省略未选字段，禁止 null、未知键、重复 JSON 键和混投另一模式字段。切换选择后重新检查。表单中的自然语言仅作说明。
- 每个 FieldPath 含可选 steps 和终点 field。每步为 relation、direction 和 target，方向 OUTGOING 或 INCOMING，最多 8 步。关系对象维度可以只给 steps。待绑定属性用 {"unresolved":"在途状态"} 保留原意，产生 BIND_FIELD，不生成虚构 IRI。不同模型包按实际引用核验版本和导入关系。
- 完整 source 结构深度最多 32，最多 512 个数组或对象。每次最多核对 64 种精确位置与路径组合。错误路径从 form 内字段开始，数组下标从 0 起。

### RESULT

先从 [C1](C1_workbench_provider.md) 获取资源和授权结构。resource 携带 source_id、source_revision、resource_id、resource_revision、digest，最后一项为当前授权结构摘要。可选 mapping 携带 mapping_id、revision、mapping_digest、generation，按 [A5](A5_workbench_provider.md) 正式发布代次、B1 模型、C1 双修订、同一映射类的行键与可用列重新检查。没有映射时只检查资源结构。

以下为履约示例的 source 片段，提交时补入 C1 本次返回的 resource，否则无法核验列。

```json
{
  "mode": "RESULT",
  "measure": "value",
  "dimensions": ["plant_id", "customer_grade"],
  "grain": ["plant_id", "customer_grade", "period_start"],
  "row_key": ["result_id"],
  "fixed": {"plant_id":"P-N","customer_grade":"STRATEGIC","period_start":"2026-06-01","period_end":"2026-07-01"},
  "date_column": "period_start",
  "time_role": "COMMITTED_DATE",
  "batch": "t04-otd-20260702-v1",
  "merge": "RATIO",
  "numerator": "qualified_count",
  "denominator": "eligible_count"
}
```

每个度量单独提交可分析维度，未确认时省略 dimensions，明确无维度传 []。切换度量后清空原维度确认、日期、贡献及合并设置。merge 默认 NONE，另支持 SUM、RATIO、WEIGHTED_AVG、DISTINCT 的编写意图。比例与加权均值要求两项不同的数值贡献列。P5-2 按批次及完整贡献核准一个精确切片。跨粒度、跨组重算尚未开放，即使声明 RATIO 也不能直接平均占比。

### FACTS

- expression 为树。ADD、SUB、MUL、DIV 通过 left 和 right 表示运算与括号。NUMBER 的 value 为十进制字符串。SUM、AVG、MIN、MAX、COUNT、COUNT_DISTINCT 叶子携带唯一 id、field 路径及可选 unit、where、collection、keys。collection 可选 INDEPENDENT 或 DEDUPLICATE，后者配套同一路径的去重键。每个运算项有独立条件，禁止按属性名合并。
- source.where 是整体条件。单项 where 仅作用于该项。AND、OR 使用 2–16 项 args，NOT 仅 1 项。比较 op 支持 EQ、NE、LT、LE、GT、GE、CONTAINS、IN、IS_NULL、NOT_NULL。field 为 FieldPath。空值判断省略 value，IN 用非空字符串列表，其余用类型相容的常量、同路径字段或参数。参数为 {"parameter":"need_date","datatype":"date"}，同名类型须一致。布尔值用 JSON 布尔，小数用十进制字符串。多值可声明 ANY 或 ALL。
- dimensions 为最多 16 项路径，date_field 为统计日期路径。missing 保留 UNKNOWN。可选 mappings 列出 A5 精确选择。fields 按使用位置返回 datatype、cardinality 与 mapping_candidates。候选来自所选映射中同一模型、终点类和属性的可见项。空列表代表未匹配，多项需再确认，不据此推断唯一关联或批次覆盖。
- [预计可用样例](../backend/tests/contract/test_p51_metric_workbench.py#L189)按「现货 − 他单预留 + 有效在途」建树，到货日期和状态只约束在途项。使用初始化 TTL 时状态条件保持待绑定。验证时不可把条件挪到整体或丢弃。

## P5-2 发布及取数

启用 P5-2 后，对静态检查通过的 RESULT，检查、保存、回读均可返回 definition_preview。展示人工说明或按口径生成的默认说明。正式定义见 original.definition，不能用预览替代审核。

1. 保存成功为 PENDING，可退出再编辑。装配了发布能力、草稿允许 publish 且选择了 RESULT 映射时，才向页面提供发布动作。FACTS 按下文 P5-3 的独立条件启用。修改后先保存，使用新修订发布。例如传 `{"draft_id":"<保存返回的稿号>","expected_draft_revision":1}`。浏览器不能提交审核结论或绑定证明。
2. 发布用单独的 Idempotency-Key。后端复核 B1、C1 结构、A5 修订和代次、C2 活动配置、物化版本、批次与完整贡献，分别留存专业与来源审核。获权者可一次点击。失败时保留原有效版，409 刷新基线，422 提示补齐定义、审核或绑定，403 按权限处理，提交结果未知时保留原请求和原键。
3. 用回执 base 中的 asset_id、revision、digest、lifecycle_revision 请求 /read，返回当前正式表单、original 和 binding。binding 含 metric、selection、requested_slice、config、result_key、batch、materialized_version、review_ref、contribution_ref、valid_until。仅返回证据引用。历史版本查 /versions，不能用旧绑定执行或编辑。
4. 将 binding 中 metric、selection、requested_slice 原样提交 [A5 提供方](A5_workbench_provider.md) POST /api/a5/workbench/bindings/check。正式取数 POST /api/a5/workbench/result，传 config、metric、requested_slice、binding_id（取 selection.binding_id）和本次 call_id。成功返回 value 与 evidence_ref，展示单位取自获批切片。版本、时间、范围、单位、配置或授权变化都要重新校验，禁止回退到预览值。运行拒绝不改变 A6 状态。

### 受信宿主

- 发布按原有 draft.publish、B2 创建或编辑、A1/A3、A6.activate 加上 b2.review 与 b2.source.review 分别验权。回读绑定和取数需 b2.source.read、c2.query、c2.result.read 等，用户及应用均须覆盖精确版本和全部贡献。/versions 要求 A6 历史和逐版专业读取。G 管真实身份、授权及审计。
- [审核与绑定](../backend/src/cognitive_platform/domains/b_cognition/metric_reviews.py)依赖宿主提供 grant_for、authorized、prove、current、read、record。前两项按用途签发、独立核验历史授权和撤回状态。prove 须逐度量核实表单摘要、物化版本等价性、固定维度、参数含义、期间、单位、精度、批次、行键、结果摘要、完整贡献范围、C2 配置及有效期。current 复核当前可用性。read 和 record 服从 C2 受控读取和回执契约。保留 b2.result. 审核引用前缀给本提供方，既有来源沿用原端口。
- [隔离示例](../backend/tests/contract/test_p52_metric_publication.py)和[本机验证](../backend/tests/integration/p52_metric_mysql.py)演示装配。Windows 开发身份、固定业务对照和本机回执仅供验证。正式环境须提供授权与来源证明适配器。

## P5-3 明细来源与下游消费

八个工作台接口不变。FACTS 发布复用保存、发布、版本、正式回读及检索，新增的是可核准的来源类型。先执行 [B2 显式迁移](../scripts/migrations/b2/004_metric_fact_review.sql)，再由可信宿主启用。仅装配 P5-2 时保持原行为。

- 对应 [V0.14 的预计可用](../docs/07-optimization/target-design/asset_workbench_v0_14.html#L109)，受支持的正式口径为 ADD(SUB(SUM(a), SUM(b)), SUM(c))。三项 id 独立，每项 collection=INDEPENDENT，单位与结果相同，decimal 需 scale 0–12，integer 按 0。一个正式关系映射可含多个资源。每项要有唯一已映射的数值字段、精确资源修订和业务键。不同运算项可使用同一数据表。除下述折算外，其他形状仍可存稿，返回 UNSUPPORTED_CALCULATION 或绑定提示。
- P6-3 增补 CONVERT_NET。表单为 MUL(SUM(net), SUM(factor))，两项独立集合。左侧须为已核准净量，右侧是唯一无量纲比例，单位填 `1`。审核只接受同一来源、时间、粒度和切片，比例项必须恰有一行。执行时比例必须为正，空净量为未知。未提供可追溯净量时禁止自行用现货或缺行补零。详见[审核及反例](../backend/tests/contract/test_p63_conversion.py)。
- 整体过滤、每项 where、日期和维度分别保存在规范化表单中。来源方对完整口径以及实际参数签发覆盖凭据，须先应用整体限制，再按各项条件独立选择。缺证明不能发布。未绑定字段保留在稿件并报告 BIND_FIELD。预计可用的来源审核独立约束在途状态，页面不得把未解析的条件删掉后自行推定等价。详见[状态核查](../docs/07-optimization/workbench-v0.14/supply-chain-issues.md#业务指标专项)。
- 在 P5-2 装配基础上，提供 fact_support.supports（D 核对 V2 能力）和 FactPortProviders 的 reader、recorder。metric_authority.prove 返回 [FactProof](../backend/src/cognitive_platform/domains/b_cognition/metric_facts.py)，核对表单摘要、配置、观察点、不可变快照、期间、参数、逐集合业务键和范围、数量、键摘要与完整内容摘要。current 重验来源有效性，authorized 独立核验原审核。宿主负责实际签发和撤回。当前限定 UTC 按日窗口及 string/date 参数，完整空集也须有来源证明。不得按表名或字段名自动批准。
- [ABC 提供方](../backend/src/cognitive_platform/metric_fact_ports.py)为 b2.facts. 前缀保留计划标识，按计划号及专业修订加载获批来源。既有其他计划仍交原受信端口。G 在原发布与专业权限之外核 c2.query、c2.fact.read、计划版本及三个集合全部贡献范围。任一主体缺少一笔贡献均拒绝整次读取。
- /read 的 FACTS binding 包含 metric、selection、requested_slice、config、plan_ref、plan_revision、window、dimensions、review_ref、observation、valid_until。前三项原样提交 /api/a5/workbench/bindings/check。受信调用方以 config、plan_ref、plan_revision、window、dimensions 和唯一 call_id 调 /api/a5/workbench/facts。只有 C2 校验全部集合并持久化回执后才返回明细。前端不得自行拼接明细算结果。
- 正式计算由 [D 的 BASIC_METRIC](../../../ontoexec/docs/workbench-v0.14/P5.md)接收精确目标和参数，使用进程内 fact_task 重新解析，返回 value、unit 及 evidence_ref。不得从客户端传入行数据、计算程序或 G1 授权。当前不新增根路由。历史 A4 v1 对未支持的计算正文仍明确拒绝。

## F/G 处理及运行边界

- CHECKED 仅表示编写检查未发现问题。INCOMPLETE 返回 issues 的 path 与 code，可定位缺项、错误类型、路径基数、重复项、参数冲突、单位冲突、零除或缺贡献。保存成功退出编辑，按稿号回读。仅启用 P5-1 时无发布动作或路由。工作稿始终不可执行。
- 400 为非法结构，401 为缺失可信凭据或调用模式不符，403 为拒绝，404 为目标不可用，409 为修订、幂等或结构冲突，422 为引用等校验失败。503 的 COMMIT_UNKNOWN 按相同请求和幂等键重试。正文及原始身份凭据不写入审计。
- 回读时复核授权和版本。RESTRICTED 或 STALE 且 redacted=true 时只返回基本表单，隐藏专业引用及来源。前端保留本地未提交内容，禁止将脱敏响应直接回写。撤权后禁止覆盖被隐藏内容，换版后先重新选择并核对，正式基线冲突需重新读取。
- G 按原有 draft.create、draft.read、draft.save、draft.reference、draft.formal.read、draft.revise 及 B1、B2、C1、A5 各自权限授权。Go 传递受信身份和重试标识，Vue 处理表单和返回定位。实际使用时由 D 按指标或知识定义进行确定性查询与计算。预测等复杂算法由 E 提供调用服务，已形成的合格结果可经 RESULT 核准后使用。P5-1 未改 D/E、F/G 或正式执行契约。
