# T04-05K A4 统一上下文 Reader 与知识消费契约执行报告

窗口 2 · 2026-12-12 开工，2026-12-13 收尾 · 本机开发环境 · 时间按 Asia/Shanghai

## 1. 结论和决策

**两项正式资产的 Discover → Get Context → Context Bundle 本机读回通过。** otd@1 单根和增加 CustomerOrder 精确语义根的双根均得到 9 个去重内容、8 条必要引用，同一指标正文摘要。必要依赖已覆盖，B1 局部结构有界，整体 LIMITED。运行可行性 UNKNOWN。未运行 D 任务或重新查询 OTD 结果。

| 证据层 | 结论 |
| --- | --- |
| INTERNAL_IMPLEMENTED | 原 A4 装配复用为统一 Reader，授权、快照、投影、条件及预算在请求内处理。新增内部 KnowledgeQuery，不增加公共路由 |
| CONTRACT_PASS | SC-05 混合候选和按需读取、SC-06 异构展场方法与局部步骤、SC-03 静态 v2、SC-08 双身份、拒绝和故障。旧接口黄金契约通过 |
| LOCAL_REAL_VERIFIED | 两项正式资产目录和上下文、八项真实语义声明、双主体分别缺少引用权限的拒绝。另有 CR-03 候选管理静态读回 |
| BLOCKED | 正式 B3 多类别与规则消费缺已审核有效资产，五类局部目标与公共约束待专题。共享审核、来源权威和跨模块协议仍待签认 |
| NOT_RUN | 新的业务结果请求、其他事实切片、真实 D/E/F/G 联调、团队 G2/D3、E2E、GATE2、数据库迁移及发布 |

[任务书](../05-codex-tasks/T04-05K_A4统一上下文Reader与知识消费契约实施任务.md) 已原样归档，SHA-256 为 `5A70DEC80947AB1AA8898E9980C53002912A24F2D9553DD112C4F916A96489F1`。核对两级 AGENTS、模块 Index、平台基线、[目标设计](../target-design/target-design-index.md) A §2.4–2.7 和 B §5–6、§8.3、[统一清单第 6 节](../05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md)、[IF 台账](../02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)、05G/H/I 和本机初始化包。A-D03–05 为本轮收敛依据。未发现 05J 专项落地或另一个工作区差异。

用户决定暂缓 05J。保留产品 §6.3.5–6.3.6、CAP-013/014、已有定义及种子。B2.4/2.5 DEFERRED 至文档知识库、知识关联与运行态联合消费专题，届时审定 C1 原文/派生资源、B2 专业权威、A5 来源、U-KG、版本时效和证据职责。41 项仍按原 ID 及依赖核算，不能替换延期类型或删除必要依赖。SC-01–08 未整体通过。

## 2. 实现和兼容矩阵

沿用 A4Service.discover 的目录、名称、别名、术语、业务对象与场景匹配及授权过滤。相关性仅表示候选。空结果仅表示在本次获权搜索中未命中。内部经 get_context_bundle 传入 KnowledgeQuery，单根 read_context 封装相同请求。旧 GET 经 assemble 的元数据投影读取一根，保留旧关联和执行提示边界。

| 消费面 | 本轮行为 | 边界 |
| --- | --- | --- |
| GET /api/a4/assets | 保留过滤、排序、分页和游标，默认 20、候选上限 32 | 400/404/409/503，no-store。本机走真实范围目录，增强搜索用隔离投影 |
| GET /api/a4/assets/{asset_id}/context | 默认 SUMMARY，保留 STANDARD、EXECUTION_CONTEXT、Exact 及旧执行提示 | 2 秒、65536 字节，400/404/503，no-store。不返回新依赖图或授予执行权 |
| POST /api/a4/context-bundle | consumer.v1 仍为 CONSUMER、SUMMARY/STANDARD，默认 STANDARD，1–8 根，深度 0–2 默认 1，普通关联默认关 | 24 内容、64 关系、196608 字节、15 秒，400/401/404/413/503，no-store。保留 exact、completeness、limits、warnings、untrusted |
| 内部 KnowledgeQuery | 双身份、正式版本、授权投影、必要覆盖、就绪三者分开。可选引用默认关闭，条件判断仅从注入的受信读取端获取 | 无判断时保留条件及 PENDING，触发后按 REQUIRED，未触发不要求展开。技术失败关闭。未接正式 D/E 判定 |
| B2 v1 / v2 | 保留 v1 日期、字符串和整数及原定义摘要。v2 内部保留 applies、decision、绑定、强度、证据政策、精确引用与四态，技术错误不生成业务结论 | 旧参数无法表示 decimal 或 v2 时拒绝专业正文，不降级成 bool。摘要可见不代表可以执行 |

1. 复用 A1/A6 绑定、现行有效版本、B1/B2/B3 专业读取和审核证明。显式 Exact 对照版本、摘要、生效修订和局部坐标。未指定版本取当前正式有效项。已声明的 LATEST_COMPATIBLE 通过 FormalReferences 核对兼容证明，禁止同版本替换摘要。单次读内固定解析结果，第二次独立观察比对根、必要内容和身份，披露前复核范围与权限。无跨请求缓存或会话。
2. B3.2 以资产精确版本及步骤/视角 ID 选取，内部保留前置步骤、所属视角和公共约束。旧 v1 的步骤裁剪保持原样。B3Reference 只有整项身份，不能从整项引用推断局部目标，同一整项依赖与局部根冲突时拒绝含混组合。B3 持久层未动。
3. 必要目标缺失或无权限时拒绝，深度不足时 INCOMPLETE，预算不足时报错。可选项按整组裁剪，普通关联只导航。合并后的必要边检查环，反向 incoming 只索引当前获权边，不建立全局反查索引。B2 按专业声明和表达式引用交叉核验，正式投影不直接转发静态契约中的传递目标。
4. 05H 候选从 B2Service.rule_contract 读入，project_rule 复用 RuleContract.bind。定点值按 B2 RuleLiteral 的固定字符串、显式 scale 和单位精确校验。max_precision 是现行编码允许的 26 位整数加 scale，并非授权业务精度。隔离验证 20.0000 EA，拒绝浮点、整数、指数、错 scale 和非规范字符串。四态为 SATISFIED、UNSATISFIED、NOT_APPLICABLE、UNKNOWN。无 B2 规则执行或条件推断。

## 3. 现场证据

开工比较上轮清单无路径变化。05F 日常授权有效。沙箱内班次监听未确认且结果部署检查报 Wrong deployment，经原 Windows 会话只读复核班次 2/2 BOUND、结果 1/1 ACTIVE、t04-otd-result 发布 1、两项结果资源修订 1、来源批准和四笔贡献。未重启、重发或新增结果回执。05I 的 75.00% 属于已完成的 SC-01 固定 RESULT 验收。FACTS、多集合、其他切片、团队 G2/D3 与真实 D 分开记录。

- B1 supply-chain/supply-chain@1.2.0，A1 `ce642777c51940fba9c8327f066ab6e2`，摘要 `00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b`，审核/生效各 1。
- otd@1，A1 `fd4cfb73eb684a2098de8ee6d37f53e1`，定义 `d86144c8caa436e78a63cea4755698af47858f7c8c3cbb6da4f1098550a65ee0`，审核/生效各 1。A4 正文摘要 `913e94fd503892c27319bff6310462942aab34a906a87169cfb1135bed57daf2`，单根和双根两次独立进程一致。
- 最初只核对顶层声明，实库 dependencies 还含表达式引用。首次在签发前拒绝。一次接线中间检查因 assemble 参数尚未同步而停止。修正并通过旧契约后，在 Windows 逐项显示 8 个引用并获批。DEV_ONLY 双身份范围摘要 `2b9149fe48e93d7e6e7e0997bf5baca7cc4f2daf71863789e2afdf66f1cf4c45`，北京时间 2026-12-12 23:49:28 签发，最晚 2027-01-11 15:53:44.696 到期，可提前撤销，不延长原授权。
- B1 前缀 `urn:enterprise-cognitive-platform:supply-chain#`。获权的 CustomerOrder 为 CLASS，generates 为 OBJECT_PROPERTY，order_plant_key、order_customer_grade、commitment_committed_date、commitment_version、commitment_id、actual_delivery_date 为 DATATYPE_PROPERTY。双根 CustomerOrder 同时保留 PRIMARY 与 PROFESSIONAL_DEPENDENCY。局部邻居最多展示 8 项，保留 LOCAL_STRUCTURE。两个主体分别缺少关系授权时均拒绝，原持久授权未变。
- CR-03 修订 1 仍无 A1，NOT_READY。定义 `aee3d57263c507b9bca7de013ceca3e4cdda196764d7416eb11e4513389cb9a9`，候选投影 `ab7e48b5e5f83260a3c67170fe8276c9b9acda6d90ec86bed0b93ade856612d8`，HARD、STRONG_KLEENE、need 为 EA、scale 4，3 个 B2 依赖。没有虚构专业审核。普通消费未生效拒绝经隔离验证。

## 4. 复验与测试

工作目录为 `modules/ontologymodel`。原用户在受信 Windows 会话使用[复验说明](../../../scripts/initialization/supply_chain/README.md)。预检依次运行 local_02_daily status、local_02_runtime inspect、local_02_result verify 和 source。授权使用 local_02_context approve 一次，勿重放。下列命令独立复核，退出 0。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -u -m scripts.initialization.supply_chain.local_02_context verify --confirm-local-development
if ($LASTEXITCODE -ne 0) {exit $LASTEXITCODE}
```

| 范围 | 收集 | 通过 | 失败 | 跳过 | 退出 |
| --- | --- | --- | --- | --- | --- |
| A4/B3 定向 | 155 | 155 | 0 | 0 | 0 |
| 05I 加 05K 选择器，53 文件及 3 个场景用例 | 1182 | 1178 | 0 | 4 | 0 |

重叠项不累加。新增 05K 测试 24 项。原 BE-11 test_be11_mysql.py 第 118、219、249、286 行要求独立 runner，未启用或创建新库。另有 Starlette TestClient 的 httpx 弃用警告 1 项。首批旧接口 88 项通过。新增夹具最初把冻结的提供者当成服务，14 项失败，修正测试装配并通过既有 get_context_bundle 核对转发。扩大回归发现身份端超时下旧 GET 从 404 变为 503，已恢复 404，范围端故障仍为 503。最终另测声明漏读与未生效拒绝。

定向命令

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m pytest -q --tb=short -p no:cacheprovider backend/tests/contract/test_be09_a4_contract.py backend/tests/contract/test_a4_consumer_bundle.py backend/tests/contract/test_be13_context_contract.py backend/tests/contract/test_be131_b3_contract.py backend/tests/unit/test_be09_a4_service.py backend/tests/contract/test_t04_a4_shared_read.py backend/tests/contract/test_a1_minimum_seed_a4.py backend/tests/unit/test_b32_definition.py backend/tests/contract/test_opt04_a4_provider.py backend/tests/contract/test_be12_discovery_contract.py
```

完整命令。独立收集时将 `-q -rs` 替换为 `-q --collect-only`，1182 项，退出 0。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
$tests = rg --files backend/tests | rg 'test_(b1_contract|be07_a6_service|be07_a6_contract|a5_contract|a5_mapping|d01b_publish_enable|t04_c1_a5_structure|t04_a5_publish_gate|be10_c2_contract|be10_c2_runtime|int02_abc_provider|weknora_preprod_host|preprod_c2|trusted_host|opt03_trusted_a4_fixture|abc_val_(a4_context|scenario|workbench)|be08_integration_contract|t04_b1_local_activation|t04_metadata_foundation|be06_a123_contract|be06_a123_service|be09_a4_contract|t04_local_mapping|t04_local_runtime|t04_cr03_contract|t04_result_local|t04_metric_contract|t04_b2_metric_source|t04_b2_rule_readiness|be11_contract|be11_mysql|be12_discovery_contract|t04_local_daily|t04_c1_graph_access|c1_contract|c1_metadata|b1_semantics|be09_a4_service|a5_ontop_poc|t04_c2_fact_evidence|t04_c2_verified_facts|t04_c2_result_evidence|t04_c2_fact_ports|opt04_a5_read_connection|opt04_a4_provider|a4_consumer_bundle|t04_a4_shared_read|be13_context_contract|be131_b3_contract|b32_definition|a1_minimum_seed_a4)\.py$'
if (Test-Path Env:BE11_DB_RUN) {throw 'Disposable runner unexpectedly enabled'}
$tests.Count
./.venv/Scripts/python.exe -B -m pytest -q -rs --tb=short -p no:cacheprovider $tests scripts/initialization/supply_chain/validation/test_initialization.py::test_otd_scope_before_output_and_no_eligible scripts/initialization/supply_chain/validation/test_initialization.py::test_stock_collections_and_bad_join scripts/initialization/supply_chain/validation/test_initialization.py::test_cr03_four_way_evidence_and_policies
exit $LASTEXITCODE
```

## 5. 实际文件和 Git

- 新增 `docs/07-optimization/06-execution-records/T04-05K_A4统一上下文Reader与知识消费契约执行报告.md`
- 更新 `docs/00_current_project_baseline_index.md`
- 更新 `docs/07-optimization/05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md`
- 更新 `scripts/initialization/supply_chain/CURRENT_STATE.md`
- 更新 `scripts/initialization/supply_chain/README.md`
- 更新 `docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md`
- 新增 `docs/07-optimization/05-codex-tasks/T04-05K_A4统一上下文Reader与知识消费契约实施任务.md`
- 更新 `backend/src/cognitive_platform/domains/a_assets/a4_bundle.py`
- 更新 `backend/src/cognitive_platform/domains/a_assets/a4_service.py`
- 更新 `backend/src/cognitive_platform/domains/a_assets/a4_consumer.py`
- 更新 `backend/src/cognitive_platform/domains/a_assets/a4_model.py`
- 新增 `backend/tests/contract/test_t04_a4_shared_read.py`
- 新增 `scripts/initialization/supply_chain/local_02_context.py`

分支 `codex/t04-abc`，HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`，common dir `C:/team-project/.git`。开工 19 个已跟踪修改、176 个未跟踪，累计 +1330/-51。收尾 23 个已跟踪修改、180 个未跟踪，累计 +1574/-152。四个 A4 已跟踪文件共 +243/-101，其他已跟踪增量来自 Index。未跟踪脚本、测试、任务书及文档不在 git diff 计数中。未暂存、未提交、无 D/E/F/G、前端、TTL、基础数据、共享配置或迁移变更。

## 6. 缺口与后续审批

- 本机已批范围无需追加批准。保留原受保护目录和 ACL，不延长证明。B2 仅 USAGE 及两表 SELECT，未触发写入。下次实际获批 SQL 写入逐权限回收并独立核对完整 grants 和角色。沿用 T04-RISK-01/02、显式图项、Neo4j 共享只读、05F/05H 恢复与权限观察、重启或满期恢复、C1 文档及更广图语义的原门槛。本机串行和读前后观察不能提供跨域原子保证。
- IF-002/003/005/008/009 已记实际差异。Go connectors/abc/client.go 的 GetContextBundle 只构造一个主项，F3 assets.go 使用 v1。前端 References.vue 使用现有详情，ontoexec/app/asset_resolver.py 继续检查旧 level 和版本，upstream.py 仅注册固定能力。正式 v2 还需装配 B2 的 rule_identities，abc_provider 当前未注入该参数，正式读会关闭。建议集中签认多根校验、条件来源、decimal 精度与单位、适用/判断、四态、技术失败和证据回执后再新增公共版本。保护旧 v2 历史。
- T04-G-01～04 已归入统一清单第 6 项，角色与权限模板仅为候选，未变更 G。保留 O-B03–06 未确认部分。下一步建议 05L 先解决五类 B3 与 U-KG 专业声明，再按支持类型及依赖分批登记、SC-02 FactPorts、SC-03 四证及 D/E/F/G 联调。未自行执行下一轮。
