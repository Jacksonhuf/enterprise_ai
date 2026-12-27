# D 专项二 · 通用指标计算与正式规则判断

**实现及隔离验证完成。** [总体设计](D-general-execution-design.md) · [ABC 提供方与工作台交接](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/D2-provider.md) · [D 专项一](D1-execution.md) · [供应链统一台账](../../../modules/ontologymodel/docs/07-optimization/workbench-v0.14/supply-chain-issues.md)

## 1. 从提问到执行

以“6 月甲园区准时完工率达标吗”为例。

1. F 在用户及应用权限内查询 A4 知识，结合正式名称或别名候选定位报修按时完成率与适用的门槛规则。别名只用于选定资产。若存在多个版本、口径或同名主体，先消歧。仅有指标时只回答数值。
2. F 受信宿主用 formal_execution.candidates 和 describe_inputs 取得精确目标、类型、日期角色、范围、分组组合和过滤维度。示例中 d0 是园区。规则读取其自有 inputs。该过程不读取业务行。LLM 仅组织业务参数，F 校验时间、单位与业务键，身份和任务 ID 由宿主提供。
3. F 每次只发一个结构化能力请求。D 重新核对 A4、A6、B2 精确版本、审核和 G1，依赖单独授权。询问达标时直接提交正式规则，由 D 按已发布绑定自行取数。需要同时展示指标时可单独查询，禁止把上次展示值作为本次规则输入。

BASIC_METRIC 的 payload 示意，按园区返回两行。全域查询使用空 dimensions。查甲园区标量时使用空 dimensions 和 `[{"property":"d0","operator":"eq","value":"甲"}]`，也可使用 in 和非空值列表。

```json
{"parameters":{"start":"2026-06-01","end":"2026-07-01"},"dimensions":["d0"],"filters":[]}
```

BASIC_RULE 的 payload 示意，适用于声明 start、end、park 并正式绑定 d0 的规则。

```json
{"inputs":{"start":"2026-06-01","end":"2026-07-01","park":"甲"}}
```

上述是现有信封内的 payload。代码端口及参数说明没有新增根 HTTP 路由。Go、Vue、提示模板、联调展示与 G 的权限策略由 F/G 负责。E 的预测、优化、复杂算法和服务封装后置，D 不执行模型生成的程序。

## 2. 执行语义和边界

- [metric_program](../../app/metric_program.py) 只读经 B2 回核的 V3 正式结构。支持六种聚合、常量、四则和括号、比较、集合、空值、逻辑组合、整体与单项条件。按集合独立聚合，再按相同维度键对齐。按键去重遇到冲突值拒绝。完整空集的计数为零，其他聚合为空时未知。关键条件未知时不生成确定值。零分母给出 ZERO_DIVISOR。固定精度采用十进制，最后按既有 ROUND_HALF_EVEN 舍入。
- RESULT 的 NONE 要求唯一，SUM 需要可加贡献。RATIO 汇总分子分母，百分号单位转百分数。WEIGHTED_AVG 使用已审加权和与总权重。DISTINCT 合并原始键集合，拒绝仅有计数的来源。月度结果只能按整月边界查询。日期范围左闭右开。实际粒度、批次和观察点由受信提供方保证。
- 标量返回 value、unit、row_count、reason，分组返回 rows，每行保留 dimensions、value、reason，最多 1000 组。全域从贡献重算。分组和参数只收窄审核范围。一个受控窗口最多 8 个集合、10000 行、8 MiB。旧版不开放额外维度或筛选。当前未实现按全库任意切片实时下推、跨映射自由关联或跨批次对齐。
- [正式规则](../../app/b2_execution.py)和[组合判断](../../app/rule_groups.py)使用已发布输入绑定，保留适用性、四态、强三值及完整性政策。规则比较必须获得标量，按键等值过滤后重算。只允许分组的定义无法直接作标量。对同一指标两个期间分别绑定，按调用及参数摘要隔离，同一任务同范围可复用。证据包含精确版本、审核、来源请求与参数摘要、读取引用及判断明细。撤权、来源不完整和换版返回任务错误。
- B3 旧版跨步骤协议继续保留。V3 暂拒绝复用到旧步骤，专项三再核对步骤、切片、行键、证据和回放。真实业务、前后端及 E 属后续专题。

## 3. 验收结果

| 层次 | 检查与结果 |
|---|---|
| [报修跨模块隔离测试](../../tests/test_d2_program.py) | 独立 TTL、专业保存与发布、别名“准时完工率”、A4、动态参数、C2 受信测试端口及 D1～D3。重复工单按单号去重，甲 1/2、乙 8/8，全域 9/10。RESULT 和 FACTS 均为 90.00%，两个分组分别 50.00%、100.00% |
| 规则与换版 | 全域 ≥90% 满足，≥95% 不满足。按园区绑定得到甲不满足、乙满足。两段日期对调判断随输入改变。空分母未知。改为统计未按时工单得 10.00%，旧指标及旧规则停止执行。越权、超范围、错批次、缺页、内容变化和撤审均拒绝 |
| [供应链数据对照](../../tests/test_d2_calculation.py) | 只读仓库 04-facts-seed.sql 和 independent-oracle.json。SC-01 已有值与 3/4 均为 75.00%。SC-02 两条库存和三条在途独立计算 120 − 30 + 70 = 160 EA，需求 180 不满足、160 满足，缺在途不补零。SC-03 强三值有确定反证时不满足，要求完整时未知，原 CR-03 隔离用例另行回归。SC-07 净工时 8 − 1 + 0 = 7 小时，不能据此推定可排产 |
| 兼容与回归 | 两批定向 pytest 分别通过 344 项和 45 项，共 389 项，另有 86 个子测试通过。两批各报告同一 Starlette 测试客户端弃用提示。根契约冻结及执行请求检查通过，18 条路径、18 项操作及 14 条 D/E 路由保持兼容 |

验证沿用专项一临时数据副本、ABC 和 D 的 PYTHONPATH、DE_SKIP_TEST_BOOTSTRAP=1 及 python -B -m pytest -p no:cacheprovider --tb=short -q -o addopts=。首批为专项一回归加上述两份新测试。另批为 ABC test_p51_metric_workbench、test_p61_rule_workbench、test_p63_rule_groups 和 test_p3_term_workbench，规避两端同名测试模块收集冲突。另跑 scripts/validate-fg-contract-freeze.py 与 scripts/validate-fg-execution-profile.py。

**NOT_RUN**　未启动真实 MySQL/Ontop、LLM 或前端。供应链样例为离线数据对照，未把初始化配置标为已受审。V3 实际读取与记录依赖宿主提供的 window_ports，真实部署须另验。
