# D 专项一 · 正式定义驱动基础与通用语义查询

**专项一提供方及隔离验收完成。** [Q1～Q3 设计](D-general-execution-design.md) · [ABC 输入与语义投影](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/D1-provider.md) · [D01](../../../modules/ontologymodel/docs/07-optimization/target-design/V0.14_ABCDE后端开发与优化说明.md#L129) · [J11](../../../modules/ontologymodel/docs/07-optimization/target-design/V0.14_前后端接口与联调验收.md#L60)

本次不调整原初始化资产，不迁移数据库，不改根契约、Go、Vue、G 或 E。真实组件、真实 LLM、端到端业务和前后端联合验收为 NOT_RUN。下列调用按受信装配说明，不代表本机服务正在运行。

## 1. F 如何利用 A4 和 LLM

以“本月华东园区的准时完工率有没有达标”为例。以下园区业务仅作协作示意。

| 次序 | 责任 | 应交付的内容 |
|---|---|---|
| 1 | F 与 A4 | 识别需要判断而非只查定义。在当前应用允许的资产中发现术语、指标、规则、相关对象和必要的 B3 知识，按需读受权上下文。区分正式依赖与解释材料 |
| 2 | ABC、D 为受信宿主供给 | 按域和对象解析正式名称或别名，对候选取授权交集。同名异义需澄清。读取目标精确版本、允许的参数、时间角色、输出单位和用途。禁止在发现环节取业务结果 |
| 3 | F 的 LLM | 依据用户问题、可见知识和允许的参数声明提出业务值。可建议“华东园区”“本月”和候选操作。不能编造达标线、输入数据、执行程序或授权信息 |
| 4 | F 服务端 | 用业务日历和时区解析月份，用授权对象确定园区键。检查应用选用范围、歧义、必填项、版本及类型。固定切片不覆盖该月时告知不支持。缺少正式门槛时可以查询获准数值，不能宣布达标 |
| 5 | D | 若正式规则内部已绑定该指标，直接提交一次规则任务，由 D 解析正式指标依赖。若方法要求先查指标再判断，由 F 分步提交并用受信回执引用。禁止把 LLM 转述的数值当成指标证据 |
| 6 | F 与 G | 对结果和证据分别鉴权，按实际时间、粒度、单位、覆盖与判定解释。空值、缺证、无权、不适用和失败须分开显示 |

可参考 [Palantir AIP Analyst 的工具划分](https://www.palantir.com/docs/foundry/aip-analyst/capabilities)中有关对象发现、消歧和带参数函数调用的做法。本工程继续使用单能力任务和现有受信端口，不增加工作流、MCP 或任意代码执行。

## 2. 可用入口与协作样例

[D 提供方](../../app/formal_execution.py)增加两个受信进程内函数。它们不属于公共 HTTP，不直接暴露给 LLM。

- candidates(domain, name, subject=...) 返回授权范围内的精确对象、属性和指标候选。需要装配 B2.1。F 结合 A4 所选范围确定目标。规则来自 A4 正式规则引用，无须为规则增设术语类别。
- describe_inputs(selection, call_id) 对照 A4 生效版、专业摘要、生命周期修订与执行权。selection 由受信宿主构造，含 capability_type、target（资产 ID 和精确版本）、base（资产 ID、专业修订、摘要、生效修订）。指标返回已核准的 mode、grain、unit、date_role、起止时间、观察点、fixed 参数和可选范围，规则仅返回正式业务输入声明。当前指标不开放额外分组或筛选。该检查不替代 D1 的本次执行校验。

例如已选资产是规则，声明仅含 cost，类型为 integer。模型建议的业务参数如下。

```json
{"inputs":{"cost":30}}
```

服务端检查并绑定目标。以下只展示 [ExecutionRequest](../../../contracts/api/fg-ae-v0.3.json#L1514) 业务片段，省略委托、请求关联和幂等头。直接调用沿用 POST /internal/v1/executions。

```json
{
  "capability_type": "BASIC_RULE",
  "target": {"asset_id": "<服务端选定的正式规则ID>"},
  "payload": {"inputs": {"cost": 30}}
}
```

固定指标用 BASIC_METRIC，payload 传 parameters。无业务参数时传空对象，不允许遗漏必要值。已有空 dimensions 和 filters 可兼容，非空则明确拒绝。参数名称、实际值及类型均须与当前授权切片一致。禁止传结果、审批记录、处理器、SQL 或脚本。LLM 不能将 30 改成字符串或自行更换单位。后续专项二再按新审核范围开放动态参数。

### 宿主和 F/G 交接

- 在受信装配中启用正式 A4 和 integrated 模式，关系访问使用 inproc 或已核准 C2 HTTP，图使用 C1 HTTP。沿用 [C2 装配](../../app/c2_inproc.py) 的 configure(providers, evidence_for=...)。回调由可信宿主核对 F/G 当前委托的用户、应用、租户与用途并返回 ABC 可验证的 evidence。拒绝或缺证不能降级。内部调用在已有的请求级授权和证据上下文中运行。不得将请求体身份或任意 bearer 直接当作已验证的 evidence。
- [Go 单步工具](../../../backend/platform/internal/platform/adapters/runtime/task_tool.go#L81)会先检查 READY。[旧 A4 适配器](../../app/asset_resolver.py#L184)仍可按历史处理器评估就绪。需由 F/G 联调时接入受审专业能力的实际检查，禁止把所有生效指标直接标 READY。现有外部 target 只有 asset_id，D 在服务端重新核当前版本。跨请求锁定 F 早先看到的精确版还需受信宿主绑定或另行联审协议。
- [Go 关系工具](../../../backend/platform/internal/platform/adapters/runtime/assets.go#L44)当前只声明单字段。保留该形状。新多列和路径样例见 ABC 文档，后续 F/G 需要扩展允许的业务参数。A4 所选目标、身份、配置、审批和回执由受信服务管理，不能由模型指定。
- 业务解释只需要获准的结果与必要依据。不要把技术配置、真实委托、全部证据或数据库详情送入模型。

## 3. D 的执行及证据

- [D1](../../app/d1.py)核身份、版本、候选和能力。正式 B2 入口装配后不允许请求方通过额外字段切换普通演示处理器。缺少来源、审核或依赖时拒绝。
- [D2](../../app/d2.py)与[C2 两种接入](../../app/adapters_http.py)校验受信配置和请求。兼容 Go 嵌套 query_ir.query，COUNT 不下发分页。投影按受权业务主体 IRI 对齐，拒绝超预算、行冲突与丢条件。已有 [C1 图查询](../../app/c1_graph_http.py)只接受起点、谓词、方向、深度与完整回执。TTL 能提供语义，不能证明某个实际资源已经加载、映射、授权或数据完整。
- [D3](../../app/d3.py)记录版本、请求及结果摘要、运行配置、子查询、授权范围和审核证据。在步骤中加入 validation_ms，正式 B2 读取记录 read_ms，总时限包括校验和执行。本轮不宣称已满足生产时延。
- [正式指标回放](../../app/formal_execution.py)复核当前授权、确切版本、审核、批次、请求与结果摘要。HTTP 重试和恢复查询均复核，不重复读指标值。不能证明当前仍可使用的普通正式查询或规则需新请求重新取证。方法跨步骤仍沿用 [P7-3](P7.md) 的受信回执和限定范围。
- 原始正式指标入口保留 RESULT、已受审 FACTS 和原有数量能力边界。任意截图公式、跨组重算、动态审核和复杂规则参数绑定归专项二。更通用的 B3 步骤消费、性能与跨模块隔离验收归专项三。原初始化调整、真实场景、F/G 联合验收及 E 属下一专题。

## 4. 验证结果

使用现有 Python、已有临时 jsonschema 依赖、隔离数据目录与测试库，按 [P5 测试准备](P5.md)关闭默认 bootstrap。没有安装依赖、启停组件或写入真实数据库。

- [正式调用测试](../../tests/test_d1_formal.py)对照预算指标 80.00 的受信宿主与 HTTP 响应，验证同键回放、换批、撤权、恢复查询、伪造值和额外分组。
- [ABC 跨模块隔离测试](../../tests/test_d1_abc.py)使用真实工作台代码与隔离存储保存、发布及 A4 解析，受控结果提供方为测试替身，验证返回 75.00 及来源失效拒绝。C2 通过模拟 Ontop 传输验证进程内及 HTTP 多列查询、路径、分页、配置不匹配。另有设施房间标签、数值过滤、错序及多值拒绝对照。此处各链分项验证，不代替真实组件整链。
- 定向 python -B -m pytest -p no:cacheprovider --tb=short -q -o addopts= 联合回归 329 项通过，另有 86 个子测试通过。覆盖 D1、D2、D3、P1、P3、P5、P6、P7、C1、C2、HTTP 适配、身份及直接执行、证据和恢复。1 项 Starlette 测试客户端弃用告警。首次复现嵌套查询失败；修复后补验旧 COUNT 显式 limit、参数类型、超时及恢复专用用途，最终联合回归通过。
- scripts/validate-fg-contract-freeze.py 和 scripts/validate-fg-execution-profile.py 通过，18 条路径、18 项操作和 14 条 D/E 路由保持兼容。本次未发现需要新增的供应链初始化问题，沿用原 SCU-01～37。
