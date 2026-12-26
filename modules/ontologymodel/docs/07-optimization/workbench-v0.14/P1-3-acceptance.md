# 查询专题 P1-3 · 跨模块验收记录

[三项任务与验收标准](P1-A4-query-plan.md) · [A4 v2](../../../contracts/a4.context-bundle.consumer.v2.md) · [C2 集合查询](../../../contracts/c2.semantic-query.v2.md) · [D 与 F/G 交接](../../../../../ontoexec/docs/workbench-v0.14/P1-semantic-query.md) · [供应链台账](supply-chain-issues.md)

**P1-1～3 在 ABC 与 D 提供方范围内完成。** 同一套能力覆盖工厂、园区报修、预算及物料齐套。新增场景未增加行业分派代码。既有正式资产、启停、版本和权限的写入权威保持不变。本轮只新增或调整测试与交接记录。

| 验证层次 | 结果与证据范围 |
|---|---|
| 提供方跨模块隔离验收 | PASSED。B1、B2、B3.2 在隔离存储内按专业流程发布，A4 提供发现和上下文，D 实际执行。模型提议为固定输入，委托、来源、范围和执行配置使用测试装配 |
| 真实组件只读核查 | PASSED。既有班次映射经 C2 编译后在 Ontop 和 MySQL 取数，另核对 Neo4j 中已获准的替代项切片。两条独立核查没有跨库合并 |
| 真实端到端 | NOT_RUN。实际 Go 工具、在线 LLM、部署态 G1 委托、B3 受信凭据跨网络传递、页面与全量供应链业务场景另验。无数据库写入、迁移、增量授权、初始化变更或根契约改动 |

## 六组验收

对照 [V0.14 指标输入](../target-design/asset_workbench_v0_14.html#L718)、[关系选择和去重](../target-design/asset_workbench_v0_14.html#L750)、[查询时分组](../target-design/asset_workbench_v0_14.html#L776)、[开发说明](../target-design/V0.14_ABCDE后端开发与优化说明.md#L49)及[接口与联调 J05～J11](../target-design/V0.14_前后端接口与联调验收.md#L54)。原型用于确认业务含义，调用结构按提供方契约和[现有单能力入口](../../../../../contracts/api/fg-ae-v0.3.json)核对。

| 验收组 | 输入、判据与结果 |
|---|---|
| A4 发现与版本 | [供应链 TTL 隔离样本](../../../../../ontoexec/tests/test_p13_boundaries.py)中，待生效指标不可发现。履约及时率命中同名术语和指标，OTD 经术语的 name_source 指向精确指标。发布第二版后旧引用被拒。两域“园区”分页各见一项仍报告歧义，限定域后命中原包。33 个候选、1025 个专业条目分别拒绝，不能推断唯一。[v1/v2 回归](../../../backend/tests/contract/test_p1_a4_consumer_v2.py)覆盖旧定义、五类 B3、来源停用和裁剪 |
| 制造业多对多 | [集合测试](../../../backend/tests/contract/test_p12_sets.py)中，华东可生产 P-1 的工厂按主体得到 A、C。名称相同仍保留两个键。计数 2，逐页各一家，命中明细 2 行，入选工厂全部产品 3 行。完整登记下无 P-1 得 D，缺覆盖证明拒绝否定 |
| 关联作用域与通路 | P-1 已失效、P-2 有效不能拼成同一条有效的 P-1。两项独立存在条件可以同时成立。对照同一 A → B → C 后，关系清单还能包含有后继的 D。图仅能回答获准起点、谓词、方向和深度内的问题。越界起点、超深、在图请求里夹带集合过滤、沿用换版前的图来源均被拒 |
| 跨行业与下游 | [报修联合用例](../../../../../ontoexec/tests/test_p13_acceptance.py)用同一份已发布 TTL 及版本摘要，经 A4 发现、C2 两跳、正式指标和规则、B3.2 跨步消费。另验[直接结果和明细两种模式](../../../../../ontoexec/tests/test_d2_program.py)、[预算两步](../../../../../ontoexec/tests/test_p73_steps.py)和[齐套六步对照](../../../../../ontoexec/tests/p73_supply.py) |
| 身份、换版和故障 | [D 入口](../../../../../ontoexec/tests/test_p12_semantic.py)覆盖进程内、HTTP、文档样本、续页换键、重放和未处理的授权义务。C2 核对范围、筛选列、批次、缺页和过期。来源停用、授权变化、错版、证据无权、错运行或错期间及超时均按所属接口拒绝或停止。业务未知、无权和零匹配分开处理 |
| 效率与复测 | 固定一页增加主体和关系数，D 调用及来源读取次数保持稳定。真实组件仅对照小样本班次，详见下表 |

### 报修链路如何复测

1. A4 从园区、楼栋和工单正式引用提供出向关系。公开上下文 readiness 为 UNKNOWN。隔离宿主另行提供受信的 C2 配置。查询有未结工单的园区，D 一次调用、C2 五次受控读取，得到甲、乙。此时正式指标的来源读取为零。
2. F 样本校验参数名、日期范围和分组，拒绝额外结果值、配置、查询文本及未知维度。[指标输入说明](../../../backend/src/cognitive_platform/metric_workbench.py#L150)把带日期字段的明细按日开放查询。来源审核按整批覆盖。本例按到期日取六月全月，以园区分组。未结条件只决定选哪些园区，正式指标分母由其已审核定义决定。
3. 宿主核对业务键和方法版本。rate 一次读取正式来源，甲 50%、乙 100%。check 按 d0 → park 选行，门槛 90%，只有甲触发 review。D3 可追溯到原 rate 证据。用查询页证据冒充 rate 被拒，未重复读取指标来源。缺绑定时只显示查询页。
4. 齐套按原包与独立对照验证。M002 缺口 20 EA。M005 缺合格到期在途时为未知，合同不许可时不满足，仅对照证据齐备时满足。不得用对照折算值 24 EA 默认填补缺证，也未执行替代分配或写入行动。

## 真实组件与读取开销

每组预热 1 次，连续采样 10 次，P95 取最近秩第 10 个样本。字节为对应对象的紧凑 UTF-8 JSON 长度。各组计时范围不同，不能据此推断生产吞吐或多跳下推性能。

**隔离关系查询**　D 入口到返回，含临时执行记录。存在条件检查产品编码，页长 1。每页各读取一次主体、关系和编码。使用隔离 RDF 图，字节只计 D 的 data。

| 主体数 × 每主体关系数 | D 调用 | 来源读取 | 返回行 / 命中主体 | 字节 | P95 毫秒（首次 / 复测） |
|---|---:|---:|---:|---:|---:|
| 2 × 1 | 1 | 3 | 1 / 2 | 1538 | 181.23 / 176.57 |
| 12 × 1 | 1 | 3 | 1 / 12 | 1539 | 168.37 / 186.39 |
| 12 × 4 | 1 | 3 | 1 / 12 | 1539 | 320.99 / 193.20 |

**班次实测**　MySQL 8.4.11，Ontop 5.5.0。使用原班次映射修订 1、已登记只读身份、[临时 Ontop 宿主](../../../backend/tests/integration/p42_private_ontop.py)和[只读对照函数](../../../backend/tests/integration/p13_readonly.py)。核验原审核链、A5 正式代次、C1 结构和依赖，按前 2 条和全部 5 条授权。逐次与独立只读基准对照键、名称和计数，结束后再核对事实及依赖。计时包括范围复核、编译、查询和结果处理，排除启动与装配。字节只计 rows，直接走 C2 编译与执行器，未经过 D。

| 授权主体 | 操作 | 每次来源返回行数 | 输出行 | 字节 | P95 毫秒 |
|---:|---|---|---:|---:|---:|
| 2 | 原单跳去重计数下推 | 1 | 1 | 15 | 66.39 |
| 2 | v2 批量计数 | 2 + 2 | 1 | 15 | 169.14 |
| 2 | v2 名称清单 | 2 + 2 | 2 | 179 | 140.57 |
| 5 | 原单跳去重计数下推 | 1 | 1 | 15 | 70.78 |
| 5 | v2 批量计数 | 5 + 5 | 1 | 15 | 150.14 |
| 5 | v2 名称清单 | 5 + 5 | 5 | 446 | 157.46 |

简单计数保留原受控下推路径。v2 样本含名称列，先读取完整主体与名称再做集合计算。小页只减少返回量。此次未测真实多跳、否定覆盖证明或大规模并发，未激活或覆盖原运行槽。临时 Ontop 已关闭。

**图实测**　Neo4j 5.26.32 Community。复用原只读许可和[物理核查](../../../scripts/initialization/supply_chain/local_02_graph.py#L238)，核对 BL-02 与 ALT-01、ALT-02 共 3 节点、2 条 has_line_alternative 边及授权属性。原容器已运行，保持原状。图服务的 D → C1 HTTP 通路另用隔离图验证。没有用局部图声称全体对象覆盖。

旧 [AP-03 枚举](../../../scripts/initialization/supply_chain/local_02_mapping.py#L288)对后来新增的记录拒绝全目录核查，已关联 SCU-27。此次只按授权标识读班次正式映射，继续检查原审批及依赖。未扩大授权，未重跑初始化。

## 复测入口

最终合并回归覆盖 47 个文件，**652 项通过，另有 63 个子测试通过**，用时 97.61 秒。仅出现 1 条 Starlette TestClient 使用 httpx 的弃用提示。未将单独复跑或真实组件采样叠加计数。

在仓库根目录使用新 PowerShell 会话和已有开发环境，沿用已具备 jsonschema 的隔离依赖。每次运行前准备独立临时数据目录。

```powershell
$module = "$PWD/modules/ontologymodel"
$env:PYTHONPATH = "$module/backend/src;$module;$PWD/ontoexec;$PWD/ontoexec/tests;$env:PYTHONPATH"
$env:PYTHON_DOTENV_DISABLED = "1"
$env:PYTHONUTF8 = "1"
$env:DE_DATA_DIR = Join-Path ([IO.Path]::GetTempPath()) ("de-p13-" + [guid]::NewGuid().ToString("n"))
New-Item -ItemType Directory -Path $env:DE_DATA_DIR | Out-Null
Copy-Item -LiteralPath "ontoexec/data/raw" -Destination $env:DE_DATA_DIR -Recurse
```

<details>
<summary>完整隔离回归文件与命令</summary>

测试入口包含跨工程文件，需显式传入路径。

```powershell
$tests = 'modules/ontologymodel/backend/tests'
$unit = 'test_be10_c2_runtime test_preprod_c2 test_c2_seed_scope_probe test_t04_c2_fact_evidence test_b1_semantics test_be09_a4_service'.Split(' ')
$contract = 'test_a4_consumer_bundle test_p1_a4_consumer_v2 test_p1_a4_quantity test_be09_a4_contract test_be12_discovery_contract test_be10_c2_contract test_t04_c2_fact_ports test_t04_c2_result_evidence test_t04_c2_verified_facts test_t04_c1_graph_access test_d1_projection test_p12_sets test_p52_metric_publication test_p71_knowledge_workbench test_p72_methods test_p73_output'.Split(' ')
$integration = 'p1_a4_execution'.Split(' ')
$execution = 'test_d1_abc test_d1_exact_context test_d1_formal test_p12_semantic test_d2_calculation test_d2_program test_d3_evidence test_d3_method test_c2_receipt_pagination test_c2_inproc_spec test_fg_http_adapters test_fg_evidence_contract test_issue391_inproc_c2 test_issue391_taskenvelope test_p63_rule_groups test_fg_direct_execution_contract test_fg_a4_asset_resolver test_fg_evidence_integrity test_fg_evidence_redaction test_p73_steps test_c1_graph_http test_p13_acceptance test_p13_boundaries p73_supply'.Split(' ')
$paths = @(
    $unit | ForEach-Object { "$tests/unit/$_.py" }
    $contract | ForEach-Object { "$tests/contract/$_.py" }
    $integration | ForEach-Object { "$tests/integration/$_.py" }
    $execution | ForEach-Object { "ontoexec/tests/$_.py" }
)
python -B -m pytest -q -p no:cacheprovider --tb=short -o addopts= --maxfail=3 @paths
```

</details>

新增跨模块样本及交接文档中的 JSON 样例单独复测 13 项通过。复跑时准备同样的隔离环境后使用下列命令。

```powershell
python -B -m pytest -q -p no:cacheprovider --tb=short -o addopts= -s ontoexec/tests/test_p13_acceptance.py ontoexec/tests/test_p13_boundaries.py ontoexec/tests/test_p12_semantic.py
```

实库辅助函数不参与 pytest 自动发现。仅在已授权的只读环境中注入现有身份、只读连接和临时引擎调用 compare。禁止通过初始化脚本写入、重新发布或推断新的覆盖证明。
