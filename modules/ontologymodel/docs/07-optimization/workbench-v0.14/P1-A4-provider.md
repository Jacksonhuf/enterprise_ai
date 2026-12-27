# 查询专题 P1-1 · A4 全面适配与 F 调用基础

[总体计划](P1-A4-query-plan.md) · [消费契约和样本](../../../contracts/a4.context-bundle.consumer.v2.md) · [JSON Schema](../../../contracts/a4.context-bundle.consumer.v2.schema.json) · [F/G 交接与查询边界](../../../../../ontoexec/docs/workbench-v0.14/P1-semantic-query.md)

**本轮交付 ABC 提供方和接入说明。** 已确认复用 POST `/api/a4/context-bundle`，显式请求 v2。未更改 v1 文件、根契约、D/E、F/G 代码和数据库。后续集合查询与跨模块验收见 [P1-3 收口记录](P1-3-acceptance.md)。

## 交付对照

按 [V0.14 关系路径选择](../target-design/asset_workbench_v0_14.html#L750)、[查询时分组](../target-design/asset_workbench_v0_14.html#L776)、[步骤成果引用](../target-design/asset_workbench_v0_14.html#L664)、[A02 与 D01](../target-design/V0.14_ABCDE后端开发与优化说明.md#L49) 和 [J05、J09、J11](../target-design/V0.14_前后端接口与联调验收.md#L54)核对编制、消费和执行三个阶段。

| 业务任务 | 已交付能力 | 验收时需注意 |
|---|---|---|
| 从问题找到资产 | A4 沿用 A1 身份、A2 业务域和分类、A3 责任可见性与 A6 有效版本。搜索按身份及可见内容限制结果，区分同一模型不同 IRI 的同名命中。C1 可按明确类型增强检索 | 限制为单次获准范围最多 32 个资产、1024 个专业条目，超限返回不可用。分页仍需检查完整性。A3 责任人未加入模型上下文 |
| 解释对象与术语 | B1 精确类返回有界邻域、类型、方向及可证的正向或逆向基数。正式术语区分对象、属性和指标的名称来源，保留选填说明 | 不根据不完整邻域断言路径唯一，不把名称、别名或普通 A5 关联当作正式绑定。旧术语缺来源时不推断 |
| 准备指标请求 | 兼容传统表达式和数量定义，支持 V3 直接结果与明细、时间范围、粒度、精度、维度和允许组合。V3 取出经类型校验的 B1 引用，沿 A4 关系逐项复核 | 不写回或更改专业摘要。固定切片不可由用户改值。window 可用于参数组织，不能替代执行时的 G1、A5 及 C2 复核 |
| 准备规则请求 | V2 正式输入、硬软约束、策略、四态和可见的指标、子规则参数绑定 | 不从摘要生成判断程序。判断未发生、条件未触发、未知和不适用独立处理 |
| 准备分析步骤 | 五类 B3 保留业务位置及有权内容。B3.2 局部选择带前置、结果 ID、步骤内用途、选行键及条件结论。结果目标仅在相应依赖可见时提供 | 可选内容默认不展开，必要条件无权不能跳过。只有正式前序绑定和受信结果证据才能自动消费。决策和行动建议没有执行权限 |
| 读取受权资源 | 资源按 C1 修订及可信生效证明核对，复查来源启用和关联访问。缺少资源证明时保持关闭。B1 仍可独立解释 | 没有通用物理定位查询。A4 不读取业务行，不代替 A5 发布、C2 激活、C1 图授权或 D 的实际能力检查 |

## 代码位置与职责

- [受信装配](../../../backend/src/cognitive_platform/abc_provider.py)复用指标、规则与方法专业读取端口。请求版本和错误映射见 [a4_rest.py](../../../backend/src/cognitive_platform/domains/a_assets/a4_rest.py)、[a4_model.py](../../../backend/src/cognitive_platform/domains/a_assets/a4_model.py)。[v1 投影](../../../backend/src/cognitive_platform/domains/a_assets/a4_consumer.py)与 [v2 投影](../../../backend/src/cognitive_platform/domains/a_assets/a4_consumer_v2.py)分开校验。
- [目录与上下文](../../../backend/src/cognitive_platform/domains/a_assets/a4_service.py)、[排名](../../../backend/src/cognitive_platform/domains/a_assets/a4_rank.py)、[语义与关联](../../../backend/src/cognitive_platform/domains/a_assets/a4_search.py)、[组合读取](../../../backend/src/cognitive_platform/domains/a_assets/a4_bundle.py)共用有界授权读取，复核身份、版本和权限。普通关联、必要/可选依赖和条件状态保持区分。
- [B2 服务](../../../backend/src/cognitive_platform/domains/b_cognition/b2_service.py)及[引用校验](../../../backend/src/cognitive_platform/domains/b_cognition/b2_validation.py)提取正式程序的业务引用。[指标输入](../../../backend/src/cognitive_platform/metric_workbench.py)和[方法输入](../../../backend/src/cognitive_platform/method_workbench.py)只提供获准的声明。规则复用 rule_inputs。资源证明经 [正式引用端口](../../../backend/src/cognitive_platform/domains/a_assets/be13_professional.py)与 [C1 服务](../../../backend/src/cognitive_platform/domains/c_resources/c1_service.py)核验。

## 验收记录

最终合并回归 438 项通过，另有 ABC-VAL 16 项通过，合计 454 项。分批重跑和 Schema 示例核对不重复计数。

- [HTTP 契约测试](../../../backend/tests/contract/test_p1_a4_consumer_v2.py)覆盖缺省 v1、显式 v2、错误版本、同一模型不同方向、授权、跨租户、条件、预算、当前修订、换版和来源停用。[数量指标测试](../../../backend/tests/contract/test_p1_a4_quantity.py)验证旧定义 v1 不降级、v2 保留运算口径及固定范围。
- [报修联合测试](../../../backend/tests/integration/p1_a4_execution.py)以隔离存储发布指标、规则、方法及别名。既验证直接结果也验证明细来源。按正式引用解析到报修单、单号、是否按时、园区和到期日共 5 个 B1 语义单元。选择 check 只得到 rate 和 check。查看上下文时业务读取次数为 0，D 执行 rate 后判断 check 共读取一次。规则使用 d0 到 park 的绑定，复核步骤只接受 UNSATISFIED。
- 命令使用 `python -B -m pytest -q -p no:cacheprovider --tb=short -o addopts=`，指定以上文件及 A4、B2、B3、C1、映射、投影、D 的相关隔离测试。测试路径包含模块根、backend/src、ontoexec、ontoexec/tests 和既有临时依赖。专项 19 项、目录及资源等回归 351 项、指标规则方法等回归 68 项。首轮合并检查中一项 Schema 对比受 Python Literal 的枚举排列顺序影响，已改为按枚举成员核对。JSON Schema Draft 2020-12 另外验证两组 HTTP 请求和响应以及错误样本。
- ABC-VAL 的 A4 读取回归另有 16 项通过。SCU-26 的 v1.1 TTL 在当前工作区有 1169 处 CRLF。仅在临时目录转回 LF，核对原 SHA-256 后运行，未修改原件。以上均为隔离验证，出现 Starlette TestClient 弃用提示。
- 供应链只对照[既有 SCU 台账](supply-chain-issues.md)。旧数量表达现在可经 v2 读取，SCU-28 的历史生效证据与来源问题仍保留。未调整初始化。本轮未发现新的供应链初始化问题。

## F/G 接入验收仍需完成

F 按应用授权选择版本，LLM 只组织可见的业务参数。受信宿主取得精确版本和必要证据，D 执行时重新验证。当前 Go 工具的参数限制、跨请求版本锁定、固定切片取值及受信前序回执的网络传递仍需 F/G 联调。禁止把 UNKNOWN 直接映射为 READY。真实 LLM、实库和组件、Go/Vue 端到端均为 NOT_RUN。
