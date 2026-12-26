# D 专项一 · ABC 正式引用与语义数据提供方

[总体评估](D-ABC-assessment.md) · [D 运行说明与 F/G 交接](../../../../../ontoexec/docs/workbench-v0.14/D1-execution.md) · [V0.14 输入](../target-design/asset_workbench_v0_14.html#L718) · [J05～11](../target-design/V0.14_前后端接口与联调验收.md#L54)

Q1～Q3 已确认。专项一保留当前固定切片。通用正式表达树与动态范围审核归专项二。以下为提供方增量，未改变根接口、审核权限、数据库或初始化。

## 1. 发现和业务输入

- [TermWorkbench.execution_targets](../../../backend/src/cognitive_platform/term_workbench.py) 是受信进程内入口。传委托证据、域、精确名称或别名，可选精确 B1 主体。名称忽略首尾空格和大小写，描述和模糊命中不能选为唯一目标。直接指标名无需先建同名术语。可选主体用于缩小查找范围，编写术语时主体仍必填。
- 来源只取可见生效版本。别名须有正式术语、原始名称来源、可核对的目标修订。返回 OBJECT、PROPERTY 或 METRIC 的精确目标。对象和属性带模型资产、主体及字段语义引用，指标带专业版、摘要、生效修订和单位。同一目标去重，异目标并列，空列表无可用目标。与 A4 授权候选取交集后由 F 选择。不能依据同名自动换目标。
- [MetricWorkbench.metric_task](../../../backend/src/cognitive_platform/metric_workbench.py) 提供已审核的 RESULT/FACTS 请求。D 读取当前允许的时间、粒度及参数后，再经 C2 核实际访问范围。既有来源不授予新分组。只有编写表单而没有审核及配置的资产无法执行。
- [RuleWorkbench.rule_inputs](../../../backend/src/cognitive_platform/rule_workbench.py) 复用生效版本、审核与精确依赖校验，返回输入声明。规则模板、数据行和指标回执不属于供模型填写的参数。实际值继续通过 rule_task 按正式类型核验。

## 2. B1、A5 与 C2

TTL 声明类、属性和关系。A5 定义语义到技术资源的联系。C2 只用激活配置中的 QueryTerm，按声明的起点和终点逐步匹配，拒绝缺失和歧义。B1 独立生效，实际取数仍需来源、映射、当前配置和范围。图经 C1 既有授权路径，禁止从数据库名、表名或节点标签推导权限。

[投影实现](../../../backend/src/cognitive_platform/domains/c_resources/c2_projection.py)经 [C2Service](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py)和[HTTP 适配](../../../backend/src/cognitive_platform/c2_http.py)提供。保留 [BE-10](../../../contracts/BE-10_c2_runtime_provider_contract.md) 的 QueryRequest。新增受控列投影形状，进程内使用 execute_projection，HTTP 沿用 POST /c2/v1/semantic-query 的 query_ir.config、call_id、query，以下仅示意 query 部分。

```json
{
  "object_item": "urn:facilities:Room",
  "select": [
    {"name": "name", "path": ["urn:facilities:Name"]},
    {"name": "seats", "path": ["urn:facilities:Seats"]}
  ],
  "filters": [{"property": "seats", "operator": "ge", "value": 10}],
  "operation": "LIST",
  "descending": false,
  "limit": 20,
  "offset": 0
}
```

| 约束 | 行为 |
|---|---|
| 对象及路径 | 使用本配置映射项 ID 或语义 IRI。每列 1～4 段有向路径，中间段须为对象关系。最多 12 列、16 个不同读取步骤，禁止重名及覆盖 subject。可选 subject 是受权实例 IRI |
| 条件 | 最多 16 个条件，按 AND 组合。property 为选中列名。支持 eq、ne、lt、le、gt、ge、in，in 限 1～100 项。布尔、常用数值、日期、时间、字符串和 IRI 按返回 RDF 类型处理。小数传十进制字符串。缺值不匹配，不做自然语言推断 |
| 主体与基数 | 每个子请求复用已授权的一跳查询，按主体 IRI 对齐，禁止按返回次序拼接。共享步骤一次读取。单主体出现多个候选值拒绝；缺字段显示 null。多值边可单独走原一跳查询，不能在本投影中随意取首条 |
| 分页与计数 | 每个中间集合必须在 C2 一次受控读取预算内完整返回。缺页或超预算整次失败。按主体 IRI 稳定排序，过滤后分页。COUNT 统计符合条件的唯一主体并返回单行，不叠加分页 |
| 证据 | 绑定 ConfigRef、映射修订、子调用号、查询摘要、授权范围引用和 has_more。返回前复核配置、身份及逐次范围，拒绝范围收缩。合成显示结果不构成事务级一致快照，不作 B2 正式指标贡献来源 |

目前组合投影适用于有界查询。多值展开、跨数据源关联、任意排序、自定义表达式和大范围统计不在此端口内。多值计算与聚合须走经审核的指标能力。关系和图的同义对象也需要可证明的键及版本才能合并。

## 3. 验证边界

[正式术语测试](../../../backend/tests/contract/test_p32_terms.py)覆盖设施模型、名称和别名、同名不同目标、属性及目标停用。[规则测试](../../../backend/tests/contract/test_p62_rule_publication.py)覆盖已发布输入声明。[投影测试](../../../backend/tests/contract/test_d1_projection.py)覆盖不同领域字段、乱序对齐、过滤、关联、COUNT、缺页、权限变化及多值冲突。真实数据库、真实图、前端和供应链全链另属后续专题。
