# D 专项二配套 · B2.2、B2.3 与 C2

**提供方增量已实现，隔离验证完成。** [D 执行与验收](../../../../../ontoexec/docs/workbench-v0.14/D2-execution.md) · [原型指标区](../target-design/asset_workbench_v0_14.html#L718) · [B02～B05](../target-design/V0.14_ABCDE后端开发与优化说明.md#L74) · [J05～11](../target-design/V0.14_前后端接口与联调验收.md#L54)

## 工作台交接

- 复用 ABC 专业工作台指标和规则的检查、保存、发布、回读、版本接口。指标表单增加可选 `execution_version: 3`。F/G 显式选择后才进入新协议。省略时保留原签名、固定切片和老审核。服务未装配时拒绝新协议发布。保存待生效，审核及来源均通过后发布生效。编辑再发布形成新版本，旧规则不能跟随换版。
- 业务人员选统计主体、来源、时间角色、单位、输出类型与精度。明细模式提交结构化 expression，整体 where 与叶子 where 分开，@ 引用绑定精确 B1 包、路径和属性。括号转树，COUNT_DISTINCT 与按键去重后求和含义不同。日期列当前要求业务日 date，时区转换在来源侧核准。固定条件、引用和未解析项不能由调用时参数替换。
- 已有结果沿用 resource、mapping、measure、grain、row_key、dimensions、fixed、batch、date_column、time_role 和 merge。直接值要求唯一。比例与加权平均需两个贡献列。聚合能力和业务范围由来源审核限定。按 dimensions 原顺序确定 d0、d1 等版本内标识，RESULT 的业务显示名由受信来源提供，禁止把物理列名推送给模型。
- 专业定义中 program 保存版本、规范 JSON、输出与输入类型。正式回读的 binding 含范围、分组组合、可筛选维度、标签和已有结果时间粒度。规则候选提供指标签名及必需 inputs。指标操作数 bindings 按“指标参数名 → 本规则输入名”配置，允许绑定已审维度做等值限定。例 `{"start":"from","end":"until","d0":"park"}`。两个引用可有不同绑定。发布要复核同一主体、精确版本、审核、输入、单位和精度。
- 别名仍由 B2.1 管理。授权的正式候选查询兼容双身份，工作台术语编辑仍要求直接用户。F 对不唯一的名称请求澄清，选定版本后读取参数声明。客户端不提交公式执行器、来源证明、查库文本或指标值。

## 受信宿主装配

沿用 build_abc_providers 的 metric_authority、rule_authority 和 rule_support。另注入 program_support.supports 与 window_ports.read、record。依赖由装配端传入，ABC 没有导入 D。缺件不得宣称可执行。

1. B2 通过 [WindowProof](../../../backend/src/cognitive_platform/domains/b_cognition/metric_program.py) 接收来源审核。form_digest 绑定完整编写依据。绑定一个当前活动的 A5 关系映射及其 C2 配置，最多八个集合，共一万行。每个集合钉住 C1 资源修订、稳定行键、授权范围、覆盖与有序内容摘要。字段位置如 source.expression.left.field 对应唯一的 A5 数据项。时间、维度和整体条件必须可传递到每个集合。单项条件限定在对应集合内。
2. 审核以 requested 表示整段已授权数据，独立记录观察点、批次和有效期。groups 枚举合法组合，空组合表示可查标量。filters 只允许收窄。RESULT 以 WHOLE、DAY、MONTH 表示允许查询的时间粒度，默认只能整段读取。可加贡献须由来源证明互斥，distinct_keys 必须是绑定内容的一部分。业务行键唯一与贡献互斥须分别举证。
3. [C2 读取](../../../backend/src/cognitive_platform/domains/c_resources/c2_metric_window.py) 的 read(evidence, request) 按已审引用读取完整数据，返回 request_digest、batch、observation、complete 和 collections。最多 8 MiB。FACTS 行用已核准的数据项 ID 及行键，RESULT 行使用受控列。record(evidence, request, record) 需持久留存请求、查询参数、覆盖三项摘要并回送相同字段及 evidence_ref。批次、覆盖、主键、摘要、权限或当前版本异常均拒绝。
4. G1 校验用户、应用和完整受审范围。当前在受控完整窗口上过滤，只有部分行权限的用户无法借运行筛选获得窗口读取权限。审核内容变化后必须重新核准。来源权威负责证实物理数据、贡献和快照的一致性。D 无权直接访问业务库或把 SQL 当作参数。

## 范围与状态

复用 B2 专业版本和 DEFINITION、RESULT、FACTS 审核事件的现有 JSON，未迁移、未重新初始化。回归使用隔离存储及受信测试端口，真实 MySQL/Ontop 读取、真实审计持久化和 Go/Vue 交互均为 NOT_RUN。真实接入需要为新端口提供实际的按审核引用读取和留证实现。既有 P5 连接不会自动成为 V3 读取器。供应链核查回填[统一台账](supply-chain-issues.md)，未更改原业务资产。
