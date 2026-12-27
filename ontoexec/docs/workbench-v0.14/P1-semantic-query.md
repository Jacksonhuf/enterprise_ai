# 查询专题 P1 · 复杂关联查询与 F/G 交接

**P1-3 已完成 ABC 与 D 提供方验收。** [验收记录](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/P1-3-acceptance.md)分别列出隔离链路、真实 Ontop 班次读取和 Neo4j 局部核查。F 调用使用固定提议和受信宿主样本。真实模型、Go 工具、G1 委托和页面联调仍待 F/G 接入。

[ABC 适配与三项任务](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/P1-A4-query-plan.md) · [现行单能力接口](../../../contracts/api/fg-ae-v0.3.json) · [V0.14 J11](../../../modules/ontologymodel/docs/07-optimization/target-design/V0.14_前后端接口与联调验收.md#L60) · [F/G 接入边界](../../../modules/ontologymodel/docs/07-optimization/target-design/V0.14_FG前端与权限开发说明.md#L36)

## P1-1 交给 F 的调用入口

沿用 POST `/api/a4/context-bundle`。省略版本走原 v1，F 显式提交 `contract_revision` 为 `a4.context-bundle.consumer.v2` 才收到新版。详见 [ABC 契约与请求样本](../../../modules/ontologymodel/contracts/a4.context-bundle.consumer.v2.md)和[机器契约](../../../modules/ontologymodel/contracts/a4.context-bundle.consumer.v2.schema.json)。

1. F 用授权目录的候选和精确引用取局部上下文。需要的输入包括业务术语的名称来源、指标窗口和分组、规则参数及方法选行依据。选择权在 F，LLM 仅提议业务值。程序、物理定位和身份不交给模型。
2. F 对照 scope、limits、dependency_coverage 和 followup 判断当前步骤是否具备所需信息。DESCRIBED 只表示有正式输入说明，DEFINITION_ONLY 只能按定义解释。A4 的 execution_readiness 仍为 UNKNOWN，不能直接转成 Go 工具的 READY。受信调用方按实际版本和双身份确认能力，D 执行时复核。
3. 例子中 rate 按 d0 返回园区分组，check 用 park 选唯一行，review 只在正式结论为 UNSATISFIED 时触发。F 负责安排步骤，D 只通过受信回执取值。旧固定切片的 fixed_parameters 只描述参数，值由宿主重新核权取得。跨步凭据和版本锁定未新增 Go 根协议字段。

## P1-3 从用户问题到执行结果

以“哪些园区有未结报修单，六月按时完成率是否达标，需要复核哪些园区”为例。[验收用例](../../tests/test_p13_acceptance.py)按下面的顺序传递信息。

1. **选定含义。** 用 A4 发现并按业务域、类型和精确版本取上下文。两个域都叫“园区”时，第一页只有一项也要处理 ambiguous。查 OTD 可先命中术语，再核对 name_source 指向的正式指标。换版后重新发现和核权。搜索超出范围或依赖未展开时不得认定唯一。
2. **查主体。** 模型建议“园区 → 楼栋 → 报修单，状态为 OPEN”。F 根据 B1 的属性定义域、值域及 paths 中允许的 OUTGOING 方向选择路径。局部结构中关系条目的展示方向不能单独决定遍历方向。一次关系查询返回甲、乙两个园区。若问题只问名单，此处结束。
3. **查正式指标。** 这里的未结条件只筛选园区。六月完成率仍按正式定义计算全部应计工单。窗口允许按日指定起止，本例为 2026-06-01 至 2026-07-01，左闭右开，按 d0 分组。F 复核 parameters、window 和 groups。禁止模型增加未获准的维度、覆盖来源或自填计算结果。D 重新校验正式定义和实际来源。本例返回甲 50%、乙 100%。
4. **决定是否复核。** 宿主核对园区键和方法版本，按正式步骤分别提交 park 与期间。D 依据 d0 → park 从受信的 rate 回执选行。check 的 90% 门槛来自规则。甲未满足，进入 review。乙满足，到此结束。指标来源共读一次。以语义查询页的证据替换 rate 证据会被拒绝。这里按键分别判断，未开放任意集合批量传入规则。

**F/G 接入差距。** 当前 [Go 上下文客户端](../../../backend/platform/internal/platform/connectors/abc/client.go#L49)选用 v1，[关系工具](../../../backend/platform/internal/platform/adapters/runtime/assets.go#L44)仍提供 field_item、limit 和 offset。[请求组装](../../../backend/platform/internal/platform/adapters/runtime/assets.go#L298)需分别适配 A4 v2、集合查询及游标。B3.2 此次由受信宿主在进程内绑定运行、步骤和证据，未新增公开 HTTP 字段。F/G 后续需共同验证换版、跨用户重放和每步实际授权，模型只接收获准的业务信息。

## 先与 F 负责人对齐的问题

“列出华东所有能生产 P-1 的工厂”可以拆成查华东工厂、逐厂查产品、合并清单。这样拆会把分页、重复、关联对象身份、数据变化和权限裁剪的处理交给 F。只要漏掉一页，或把另一家工厂的产品配过来，整张清单就可能出错。

**建议由 F 用 LLM 分解业务意图，同一对象集合内的关系运算交给一次 D 查询。** 一次指一次业务能力调用。内部可由 C2 执行一条受控查询，或按相同权限和数据范围分批查询。分页续取属于同一查询。只有存在不同能力、前序依赖或需用户澄清的选择，才需要增加业务步骤。D 仍接收单能力任务，F 独立负责动态调度。

| 用户真正要什么 | F 应选择的方式 | 服务端必须保证 |
|---|---|---|
| 哪些华东工厂能生产 P-1，有几家 | 选择工厂为主体，地区是工厂条件，“可生产”是存在条件。名单或计数各走相应操作 | 同一工厂下存在目标产品。按主体身份去重，先过滤和去重，再计数或分页 |
| 这些工厂分别有哪些符合条件的产品 | 明确要工厂和产品明细，指定展开“命中的产品” | 每行绑定工厂键、产品键。需要区分生产线或有效期时另保留业务关系键 |
| 找出能生产 P-1 的工厂，再看这些工厂的全部产品 | 筛选用 P-1，展示范围选“入选工厂的全部获准产品” | 筛选关系与展示关系分别绑定。不能将 P-1 条件错误套到展示集合上 |
| 哪些工厂未登记可生产 P-1 | 明确登记范围、时点和关系方向，使用相关 NOT EXISTS | 仅当该范围内登记、读取与授权都完整才可作否定。部分可见、图只装载子集、未取完或超时，不能据此说不能生产 |
| 这些工厂本月良率如何，哪些达到正式门槛 | 按 A4 提供的正式定义选择指标、规则或分析方法。已有规则封装全部依赖时直接请求规则 | 只有正式声明允许按工厂键筛选、分组和消费时才传递。规则取正式结果，不能把展示值当作证据。无批量判定能力须说明限制 |
| 哪种排产最优 | 识别为优化任务，查询事实只作输入 | E 专业服务后置。无获准服务时停止，不由 LLM 或 D 猜测最优解 |

示例中的“可生产”假设是 B1 中已有、已映射且语义明确的能力关系。若实际只有历史生产记录，须澄清是查“曾生产过”还是按已发布的资格规则判定。地址文本也不能自行推导华东范围，须有获准的区域字段、关系或分类依据。

## P1-2 已验证的调用样例

沿用 `POST /internal/v1/executions`，能力为 `RELATIONAL_SEMANTIC_QUERY`。A4 的 contract_revision 决定读取哪些知识，以下 query_version 单独决定 D/C2 的查询形态。两者分别选择。F 受信宿主绑定 target.asset_id、业务版本对应的激活 config、call_id、双身份和请求头。LLM 只建议获准的业务对象、条件、值和输出粒度。

下例是工厂场景的 **payload.query_ir.query**，省略外层受信字段。示例 IRI 来自隔离 TTL。实际部署从 A4 候选与已激活映射中选取。

```json
{
  "query_version": 2,
  "object_item": "urn:example:Factory",
  "select": [{"name": "name", "property": "urn:example:label"}],
  "where": {
    "op": "AND",
    "conditions": [
      {"op": "TEST", "property": "urn:example:area", "operator": "eq", "value": "华东"},
      {
        "op": "EXISTS",
        "name": "p1",
        "path": ["urn:example:produces"],
        "where": {"op": "TEST", "property": "urn:example:code", "operator": "eq", "value": "P-1"}
      }
    ]
  },
  "limit": 1
}
```

| 业务意图 | 对上例的调整 | 隔离验证结果 |
|---|---|---|
| 名单 | 保持上例。两家工厂显示名相同 | 第 1 页 A，第 2 页 C。按 subject 去重，不按名字合并 |
| 数量 | 加 `"operation":"COUNT"`，不带 cursor 或 expand | 返回一行 `{"count":"2"}`，row_count 为 1 |
| 仅看命中产品 | 加 `"expand":{"path":["urn:example:produces"],"mode":"MATCHED","match":"p1"}`。给 select 加 `{"name":"product","at":1,"property":"urn:example:code"}` | 按 subject 和 related_1 返回 A/P-1、C/P-1，共 2 行 |
| 入选工厂全部获准产品 | 上述 expand 改为 ALL，去掉 match，保留原筛选 | 增加 A/P-2，共 3 行。重复的 A/P-1 只记一次 |
| 未登记 P-1 | EXISTS 改为 NOT_EXISTS，去掉 name，保持主体粒度 | 完整登记下只有 D。无覆盖证明时拒绝，不能解释成工厂没有生产能力 |

**条件作用域。** 需要“同一条资质记录同时为 P-1 且有效”时，把两个 TEST 放在一个 EXISTS 的 where 内。样本中 P-1 已失效、P-2 有效，结果为空。需要“既能生产 P-1 又能生产 P-2”时，在工厂上用 AND 连接两个独立 EXISTS。多条分支共同筛选时只展开一条，避免相乘。

**换行业。** 下例列出有未结工单的园区及关联明细。去掉 expand 与 select 即得园区名单。查询结构与工厂相同，执行端不识别行业名称。

```json
{
  "query_version": 2,
  "object_item": "urn:example:Park",
  "where": {
    "op": "EXISTS",
    "name": "open",
    "path": ["urn:example:houses", "urn:example:requests"],
    "where": {"op": "TEST", "property": "urn:example:state", "operator": "eq", "value": "OPEN"}
  },
  "expand": {"path": ["urn:example:houses", "urn:example:requests"], "mode": "MATCHED", "match": "open"},
  "select": [
    {"name": "level", "at": 1, "property": "urn:example:floor"},
    {"name": "status", "at": 2, "property": "urn:example:state"}
  ],
  "limit": 2
}
```

North、West 两个园区命中，共 4 条园区→楼栋→工单路径。T1 同时关联 H1、H2，保留两条路径。4 是路径数，不能直接解释为 4 张不同工单。HTTP 取首批 2 行后，在相同受信配置与身份下由进程内入口取剩余 2 行，合并顺序与整批一致。

### F 如何续页和处理拒绝

- 读取 `result.rows`、`result.row_count`、`result.c2.has_more` 和 `result.c2.page`。grain 为 SUBJECT 或 PATH。total 是同一粒度匹配总数。COMPLETE 只证明获核准的登记范围，AUTHORIZED_ONLY 只报告本次可见结果。展示覆盖、粒度及剩余页状态，证据入口用外层 evidence_ref。
- 有下一页时状态为 PARTIAL，F 宿主保留原查询和有效页长，把 page.next_cursor 原样放回 query.cursor。每页用新的请求号、任务号和幂等键。末页 has_more 为 false、next_cursor 为 null。只展示成功取得的页面。复用旧任务或幂等键不会重新授权交付旧集合。
- 403 停止，禁止暴露隐藏内容。409 按原因区分登记缺证、游标失效、版本变化和旧请求重放。补证或从首批重新查询，不能忽略条件拼接新旧页面。429 缩小实际来源范围，单纯改小展示页无法补齐中间缺页。超时与来源故障均没有业务结论。
- 详情见 [C2 提供方增量](../../../modules/ontologymodel/contracts/c2.semantic-query.v2.md)及 [query 机器契约](../../../modules/ontologymodel/contracts/c2.semantic-query.v2.schema.json)。[D 验收样本](../../tests/test_p12_semantic.py)通过 D 单能力入口、进程内及 HTTP 适配验证。C2 生成的受控 SPARQL 在隔离 RDF 图上执行，A4 和委托采用受信测试替身。P1-3 补测了真实 Ontop 的小范围计数和列表。多跳下推、实际授权覆盖、Go 工具和前端联调仍待验证。

## 通用语义查询增强后的能力边界

下表用于 F 选择工具和向用户说明限制。旧一跳和原多列单值投影保留原义。F 只能使用当前部署实际声明的能力，旧端不支持 v2 时应停止或澄清。

| 范围 | P1-2 提供方当前支持 | 超出范围时 F 如何处理 |
|---|---|---|
| 关系查询 | 同一激活配置和获准范围内，按 B1 路径做关联对象过滤、相关 EXISTS / NOT EXISTS、有界多跳、一对多与多对多 | 暂不引入任意跨数据库关联。MySQL 和 Neo4j 共用语义模型不能证明实例键、覆盖和时点一致。缺受审的跨源键和消费契约时分开展示，不拼接结论 |
| 关系查询深度 | 仅沿已映射出向关系，条件从根至多 4 跳，一条展开路径至多 4 跳。全树最多 32 节点，至多 12 个显示属性、16 个不同谓词 | 不做无限层级遍历、自动反向、任意递归或绕过限制的循环调用。未知路径请澄清，超限请缩小范围 |
| 图查询 | 已知起点，在 C1 获准的图切片内按指定谓词、方向和深度取节点与边。接口最多 8 跳，实际取授权和预算允许的更小范围 | 不用图遍历枚举全体主体、判断全局不存在或代替资格规则。起点越界、超深、图来源换版时停止，不自动切换数据源 |
| 取数方式 | C2 对每个不同谓词整批受控读取一次，按授权 IRI 集合关联。工厂名单每页 5 次读取，命中产品明细 4 次，报修明细 5 次。每页一次 D 调用 | 单跳与中间路径都必须在预算内完整读完。大集合下推、任意排序、关系库与图的任意连接均未开放 |
| 多记录结果 | 主体清单去重、按主体计数、稳定分页。一次选择一条多值明细路径，明确命中明细或入选主体的所有获准明细 | 不任意平铺多个多值分支，不把第一页当全量。跨页无一致性证明时不得声称为同一快照 |
| 否定和统计 | 完整登记范围内可查不存在。复杂统计、全部满足和正式判定沿用已发布指标或规则的口径 | 权限裁剪、图未全量装载、缺页、缺证、超时均不推导为“不存在”。禁止用局部清单替代正式指标贡献 |
| 调度与专业计算 | F 根据正式知识组织不同能力的步骤，D 每次处理一项，C 执行获准查询 | 不接受模型编写的查询语句或程序。预测、优化和分配转交已批准的 E 服务，未提供时明确说明限制 |

[关系和图对照](../../tests/test_p13_boundaries.py)中，从 A 出发两跳，两条通路均得到 A → B → C。关系范围另有 D → C，按“存在后继”列出 A、B、D，不能从 A 的局部图推出这张名单。实库只读核对了 BL-02 的两个替代关系，资格与可用量仍须走正式规则和指标。

## 行业依据和本项目取舍

- [Palantir AIP 的工具配置](https://www.palantir.com/docs/foundry/chatbot-studio/tools)区分对象查询、函数调用和请求澄清。[Foundry 对象集示例](https://www.palantir.com/docs/foundry/functions/api-object-sets)展示先筛对象、沿已定义的连接取相关对象、聚合或按需加载。可借鉴工具边界及集合运算，无需引入其 SDK。
- [W3C SPARQL 1.1 §8](https://www.w3.org/TR/sparql11-query/#neg-notexists)中 EXISTS 和 NOT EXISTS 用当前绑定检验图模式，不引入新的输出绑定。[§15](https://www.w3.org/TR/sparql11-query/#solutionModifiers)给出去重和分页等结果处理语义。项目还需单独证明来源覆盖，查询语言本身不保证业务世界完整。
- 在同一已授权来源内，优先让 C2 把关联过滤交给 Ontop 及底层数据库。只需要名单时不搬运全部产品明细。真实驱动对特定模式的兼容性和效率待验证。按主体逐次调用仅用于估算对照，禁止作为生产兜底。

## 已有链路与接入缺口

| 环节 | 现有工程事实 | P1 建议 |
|---|---|---|
| F 发现与读取 | [assets.go](../../../backend/platform/internal/platform/adapters/runtime/assets.go#L186)已调用 A4 Bundle，支持精确引用、步骤选择和预算 | 保留完整性、裁剪和不可信文本标记。业务资料仅供理解，不能改变工具、授权或版本 |
| F 工具 | [关系工具](../../../backend/platform/internal/platform/adapters/runtime/assets.go#L44)只声明一个可选 field_item，支持主体、LIST/COUNT 和分页。专用指标工具仍有订单参数。[通用任务工具](../../../backend/platform/internal/platform/adapters/runtime/task_tool.go#L32)覆盖指标、规则、图和文档 | 扩展关系工具的业务参数，按正式指标和规则声明收集参数。复用现有工具，按版本协商可用形态，不在提示词中写死行业参数 |
| 运行资格 | [Go 转换](../../../backend/platform/internal/platform/connectors/abc/client.go#L778)把 COMPATIBLE 映为 READY。[单步工具](../../../backend/platform/internal/platform/adapters/runtime/task_tool.go#L92)检查 READY。[旧 D 解析器](../../app/asset_resolver.py#L184)还存在处理器判断 | 由专业端口按目标、版本、能力与许可预检，再由 D 执行时复核。禁止全局放开 READY 或把 PROFESSIONAL_ONLY 当作取数许可 |
| 正式输入和结果 | [formal_execution.py](../../app/formal_execution.py)的 candidates、describe_inputs 属受信进程内接口。[D 专项三](D3-execution.md)支持正式前序结果和按完整分组键选一行 | F 的 Go 宿主需有受审的获取方式。现有单行回执不自动支持把整页、整组或任意数组送入规则 |
| 查询与证据 | [进程内](../../app/c2_inproc.py)和 [HTTP](../../app/adapters_http.py)均核对 v2 回执及页边界，D3 保存读取与页证据 | F 接入版本选择、粒度和续页，G 核实批次和完整覆盖依据。正式规则继续按审核定义判断 |
| G1 附加限制 | [D2](../../app/d2.py#L66)对当前正式关系、审核任务及图查询无法落实的附加行约束会拒绝 | G 明确主体、关联对象、过滤和返回列的许可。用有权工厂关联无权产品作反例。C 无法在数据层落实的限制继续拒绝，禁止交给 F 在结果中删行 |

## 一次任务如何组织

下面是业务参数示意，供 F 设计工具和构造样本。字段名称不构成新的 JSON Schema。

| 输入位置 | 工厂例子 | 谁决定 |
|---|---|---|
| 主体与输出 | 工厂，列出工厂键和名称，每厂一行 | F 从 A4 的授权对象中选择，默认输出问题所问的主体 |
| 主体条件 | 该工厂的区域等于华东 | LLM 建议条件，宿主解析有效区域值并校验类型 |
| 存在条件 | 从同一工厂沿“可生产”到产品，该产品编码等于 P-1 | F 只选允许的方向、路径与条件组。多个含义不同的路径需澄清 |
| 时间、顺序和页 | 若定义要求业务日期则补齐，按主体稳定键排序，首批 20 家 | F 负责确认业务日期和继续请求。D 限制实际预算，返回续取信息 |
| 可信信息 | 用户及应用、应用选用范围、精确版本、激活配置、请求关联及幂等键 | F 受信宿主与服务端按职责绑定，禁止由模型传入授权、物理字段、ConfigRef 或程序 |

1. F 先取得 A4 授权候选，按需要取局部知识和正式参数。选择唯一语义目标。命中多个版本、同名不同义或必要依赖未展开时，补读或澄清。没有授权时停止。
2. LLM 只建议允许的对象、属性、关系、业务值和输出粒度。F 服务端校验应用选择、必填项与业务歧义。请求不得含 SQL、SPARQL、Cypher、代码或自由表达式。无需为每次普通查询先读整套 B3。
3. F 经既有 `POST /internal/v1/executions` 提交单能力。关系走 `RELATIONAL_SEMANTIC_QUERY`，图走 `GRAPH_QUERY`。当前关系请求的 `target.asset_id`、`payload.query_ir` 与领域 [TaskEnvelope](../../contracts/task_envelope.schema.json) 分层适配。集合查询显式选择 query_version 2。跨请求锁定精确版需受信绑定，不能仅凭相同 asset_id 自动换版。
4. D1 校验能力、预算、正式引用、G1 双身份及实际范围。D2 只分派到获准的 C2 或 C1。D3 记录请求和结果摘要、依赖版本、授权范围引用、来源与读数时点、返回粒度及分页状态。C 负责按资源核权和执行，不允许 F 直连。
5. F 展示匹配粒度、已返回条数、是否还有下一页、有效范围和证据入口。首批行数不代表总数。查询完成且无匹配、分页未完、来源覆盖不足、无权、规则未知或不适用要分开展示。授权拒绝不泄露被隐藏对象或数量。

## 多步消费的允许条件

- 同一能力内多跳或多条件，优先用一次集合查询。多种能力之间按已确认的 B3.2 前序依赖或用户目的分步。先检查规则是否已绑定指标，避免重复取数。F 决定步骤，D 复核用途、键、单位、时间、版本和证据。
- 需要把一批对象交给下一步时，先检查下游是否已允许该业务键及批量范围。明确指定的少量筛选值可走已审核的输入。对“上一步所有结果”须有完整集合和可验证的来源。没有集合消费契约时停止自动传递，不能取首行或把第一页冒充全量。
- 如确有跨源批量需求，另评审受控结果集引用，绑定租户、用户和应用、执行、选择条件、键、范围、版本、时点和有效期。每次消费再授权。缺对应键、批次或一致性证明时不做跨源拼接。本期不预建通用工作流或结果集存储。

## 与 F/G 评审时需要定下的三件事

| 待对齐项 OPEN | 建议默认选择 | 评审产物 |
|---|---|---|
| F 选择 v2 与执行资格 | ABC 协议已确认，需 F/G 对接显式版本、精确目标和能力预检，保留 v1 客户端 | 同一资产的新旧响应、局部读取、换版及未就绪样本 |
| 查询工具和行粒度 | 业务工具提供主体、条件组、关联路径、存在判断、返回字段和展开范围。默认主体清单，明细明确选择 | 同一问题的主体清单、计数、命中明细、全部明细和无完整覆盖样本 |
| 续取及错误 | 服务端管理稳定边界，F 展示已返回和可继续范围。撤权、过期和换版需重新确认有效请求 | 认证、续页、失效、失败重试及证据查看样本。G 复核查询、过滤、读取返回列和证据权限 |

评审前不更改根协议、F/G 工具或页面。真实前后端联合验收、供应链初始化调整和 E 开发继续后置。
