# T04-05I B2 共用专业审核与 OTD 真实结果直读闭环执行报告

2026-12-12 · 窗口 2 · 本机开发环境 · 操作时间为北京时间，来源观察时间另标 UTC

## 1. 结论

**SC-01 固定切片 RESULT 单路径达到 LOCAL_REAL_VERIFIED。** 正式调用经 B2 规划与 C2 execute_reviewed_result，从已激活的独立 Ontop 5.5.0 读取一行，返回 **75.00%**。同一次调用实测业务结果读 1、持久结果回执 1、订单和承诺明细读取 0、重算 0。独立新进程验证回执、权限、配置、来源及调用唯一性。

| 层级 | 范围与证据 |
| --- | --- |
| INTERNAL_IMPLEMENTED | B2 通用审核签发与读证、内部受限结果投影、本机分阶段装配。复用已有 MetricSourceReader、ProfessionalApprovals、EffectiveVersions、A5 门禁、C2 服务及 reviewed_results 契约 |
| CONTRACT_PASS | METRIC/RULE 共用审核、异构用能指标、旧 v1/v2、授权与故障关闭。未实际审核 RULE |
| LOCAL_DEV_AUTH_VERIFIED | 原 Windows 用户与 Application 双身份，定义、来源、运行、短时写权分别确认。无团队 G 授权声明 |
| REAL_COMPONENT_VERIFIED | 两库结果行与结构、B2/A1/A6、C1/A5/C2 持久读回、私有 Ontop 与 MySQL 真实下推、原班次复验 |
| LOCAL_REAL_VERIFIED | 仅 otd@1、candidate-otd、获批批次、四笔完整贡献以及独立本机回执 |
| BLOCKED / NOT_RUN | 共享审核与来源权威、团队 G2/D3、D/E/F 联调、E2E/GATE2、FACTS 和多集合、规则正式生效与执行。B2 分项 SQL 回收实测待下次获批写入 |

依据[任务书](../05-codex-tasks/T04-05I_B2共用专业审核与OTD真实结果直读闭环实施任务.md)、[目标设计](../target-design/target-design-index.md)、[统一清单第 6 节](../05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md)、[IF 台账](../02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)、[05G](T04-05G_B2.2正式指标来源与真实获取规划执行报告.md)、[05H](T04-05H_B2.3业务规则通用能力执行报告.md)。核查两级 AGENTS、Index、平台基线、A/B 目标、04B/04C-1/2/3B-R1、05C-R2 和 05D–H 记录、初始化交接和工程。附件和仓库已有任务书 SHA-256 相同。开工确认授权、旧两条 A5 目录、B1 已批历史、班次 C2 2/2 BOUND、六项 B2 修订 1 均无 A1、05G 两项未绑定及独立对账。

## 2. 实际审批与写入

用户确认本人担任本机 B2 专业负责人，确认口径与等价关系、固定快照方案，并同意按阶段 Windows 安全确认。下表时间来自本机受保护记录，具体用户与应用指纹仅在本机验证。短时窗口以签发时刻起最多 30 分钟计，SQL 权限在对应操作后立即回收。本期授权及 05I 证明最晚至 **2027-01-11 15:53:44.696**，提前撤销即拒绝，未延长旧授权。

| 编号 | 本机确认与影响 |
| --- | --- |
| I-01 | 22:12:30 批准精确定义、本人负责的 A1 登记和 A6 生效。实际仅 A6 事件表短时 INSERT。使用既有 A123 账号 |
| I-02 | 22:22:45 具名数据与专业负责人确认物化版本、单位、时间、四笔贡献及来源绑定。独立固定快照已复核。22:22:48 另批双身份全贡献查询与本机回执 |
| I-03 | 22:13:48 两个仅单表 SELECT 的回环账号与限定检查。22:15:00 C1 精确登记。22:15:36 A5 候选登记，22:15:43 单独批准发布代 0 → 1。分别回收 A5 两张登记表及正式表临时 INSERT |
| I-04 | 22:17:27 批准独立空槽准备、私有部署和受控验证。临时配置 INSERT 及槽 last_revision 更新已回收。22:20:48 单独批准激活，原班次未停机 |

**权限结论**　B2 沿用 t04r1_b2，两表 b2_object / b2_version 仅 SELECT 和 USAGE，连接校验 CURRENT_ROLE() 为 NONE。未改已登记版本、未获 B2 SQL 临时写权。审核记录走获准的独立 DEV_ONLY 适配。05H 列锁残留观察已并入 05F 原条目，未为验收故意授权。下一次真实获批 B2 SQL 写入必须逐项回收并用独立连接比较完整起止 grants 和角色，保留残留及非零退出处理门槛。A6、A5、C2 均在操作后及新连接核实常态权限。管理员未承担专业业务写入。

## 3. 审核、版本与资源

- B1 supply-chain/supply-chain@1.2.0，包 `00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b`，A1 `ce642777c51940fba9c8327f066ab6e2`，审核和生效均 1。只复核，未重审。
- METRIC otd@1 沿用种子版本 1.0.0 的原定义 `d86144c8caa436e78a63cea4755698af47858f7c8c3cbb6da4f1098550a65ee0`。审核 1，`dev.review.7a32b935e0cce87df94e8c8173f5cd3712535bc2ce1df075`。A1 `fd4cfb73eb684a2098de8ee6d37f53e1`，A6 EFFECTIVE 1，独立进程精确读回。B2 旧快照的静态 NOT_READY 字段保持原语义，真实可用性另由生效版本、批准来源及运行依赖验证。
- 本机未找到共用批准签发存储。B2 ReviewAuthority 经受信装配接受授权范围、定义 Exact、真实审核人/应用摘要、结论、签发和截止时点、修订、证据引用与最新决定摘要。DPAPI CurrentUser、目录 ACL 和不可覆盖的授权/决定/头记录分离。缺件、旧头、错绑、撤销或过期拒绝。仅允许首份本机决定，未知提交先核历史。通过 B2Reviews 接缝向 ProfessionalApprovals 返回 B2Approval，A1/A6 服务保持原所有权。实际签发后将首次提交步骤提取为指标和规则共用方法，双类型隔离复验，新进程读回原证，未重复签发。未注入审核及错修订实测拒绝。
- projected-availability、alt-equivalent、cert-validity、contract-allows、cr03 仍为修订 1，无 A1 绑定。三条规则静态通过且未就绪。05G 两份未绑定草案继续拒绝规划。未重初始化、写事实、图或 TTL。

### C1、A5 与运行绑定

既有源身份只读班次。05F 血缘账号不含结果表，05G t04r1_metrics_ro 能读取明细，仅用于独立对账。为匹配 C1 credential_ref 和实际执行权限，新增两个专用连接来源。未扩大班次账号。

| C1 来源及资源，均修订 1 | 工作范围 |
| --- | --- |
| t04-erp-result-source / t04-erp-metric-results | t04r1_erp_result_ro，仅 ontology_demo_database.metric_results，REFERENCED |
| t04-facts-result-source / t04-facts-metric-results | t04r1_facts_result_ro，仅 cognitive_platform_data.metric_results，HELD。血缘指向上行，初始化批次 t04-sc-20260601-v1 |

两项原生结构摘要均为 `96469132e3578b61096603882efe5210bd4a346c77c2741f0b026a9eddd935ee`。C1 readiness 分别为 `c1.mysql.579df208f0aa47eb8c9f5ac0acf3cbc81484679f663e9e04f77e4b3acb379418` 和 `c1.mysql.910e9699dbee7d58ed77bd1d4b81e09a76eb2a22729e0b82be9708e7201190d2`。按获批精确 ID 查重和读回，未做无范围全库资源扫描。

A5 从 fulfilment 单表子集形成 `t04-otd-result`。B1 类 `urn:enterprise-cognitive-platform:supply-chain#OTDResult`，键 result_id，模板 `https://example.invalid/t04/supply-chain/OTDResult/{result_id}`，14 个属性覆盖版本、值、单位、日期、观察、粒度、贡献和批次。通过统一门禁，修订 1，正式引用 `a5.release.t04-otd-result.1`。运行时重新比对已发布快照、B1/A6 和 C1。B2 不保存物理映射。

| 摘要对象 | 实测 SHA-256 或引用 |
| --- | --- |
| A5 候选 | `5cf94c178638d70f11d38e4d395986738ad2c7156febe8216e4f7324bbe2cf6b` |
| A5 结构 | `398ff5f5ffc73462941dd72ab665906fbeb52240ae005a89e2c43ef39fe7cb1a` |
| C2 ConfigRef 修订 1 | `0e2606ee2e1cd925e660acb9c44040a3d86ae1d735d2d0c7ab430d2ab7b00868` |
| OBDA | `d8ab320b244c0d8024b18026aa39665aec5ceba033859f6d47ec093856a2128c` |
| Ontology | `b6eb64dd188ea771f868e604fd70d7a6a18847cceb4ed9b4fd442451a4355952` |
| C2 激活 | `local.audit.dbdec180de548e44b881fe00d161410bbc2e45bd36cfd41163af8a2e4b6bc742` |
| 部署及工件组合 | `d8942886d832b6841170e4390cd47605c3feec0eec06cdfd8b713b61a1bf825a` |

RuntimeKey 由 B1 的 A1 与新 Mapping 组成，独立 current/last=1/1，ACTIVE。原班次 current/last=2/2，保持 `77d00101cb79578092c9ea5f86441dc671ee85d521018699b3f783cc04b0351e`，实测 LIST/COUNT 5 和 2，9 项拒绝，13 份本机回执。原图 Mapping ID 仍在目录，未写图、未执行图查询。旧工具只增加新精确 ID 兼容，其他未知 ID 拒绝。

## 4. 来源证明和实际读链

SC-01 的 plant=P-N、tier=STRATEGIC、period-start=2026-06-01 含、period-end=2026-07-01 不含。先按订单取最大承诺版本，再取同版最大 ID，按 COMMITTED_DATE 入期，排除未交付。粒度 PLANT_CUSTOMER_GRADE_PERIOD。物化版本 `otd-be11-v1-candidate` 由责任人绑定 otd@1，来源 PERCENT 对应 %，无乘除 100。结果表 DECIMAL(18,4)，直读核实数值与获证值精确相等后按定义 2 位显示，禁止通过舍入接受差异。观察 2026-07-02 00:00:00 UTC 属于来源，未塞入统计期内 observed_at。

独立审核阶段在同一平台只读一致性快照核对订单 40、承诺 50、结果 1，按主键及全部字段对照初始化包。原始结果另用独立来源账号核对。完整候选集合、获选版本及贡献摘要与覆盖文件、定义、Mapping、批次一起封存。源方具名批准前再次独立核对一致。离线 coverage 的 OFFLINE_CANDIDATE 和 oracle 仅用于对照。固定快照由本机批准及加密存证约束，未声称业务库永久不可变或已具备团队签发机制。

| 订单 | 获选承诺 | 是否计入分子 |
| --- | --- | --- |
| SO-001 | ATP-001-B | 是 |
| SO-002 | ATP-002 | 是 |
| SO-003 | ATP-003 | 是 |
| SO-004 | ATP-004 | 否，仍计入分母及授权 |

结果键 `OTD-JUNE-N`，结果批次 `t04-otd-20260702-v1`。3/4 的独立期望为 75.00%。独立快照摘要 `475f808a34637976ff4edc1c4b53a0bd1f9ccfcc78b3cd1b6226ecac55bb288b`，批准来源绑定 `76140247338d77ec73aa6572254f7c1e9547ba9482fb337d43a2963808919a0f`。来源授权与用户/应用的四笔贡献权限分开。正式 RESULT 不通过明细重建贡献。

1. MetricSourceReader 读取批准绑定、独立审批摘要和生效版本。coverage 复核贡献授权、资源就绪和 A5 代。B2Service.plan_metric_acquisition 仅生成 candidate-otd 的单一 RESULT 计划。
2. C2Service.execute_reviewed_result 在对应槽内读前、读后、回执后各重新核验。仅向受信 Ontop 适配器提交已发布语义项及受限键和批次。实际 SQL 仅访问 metric_results，result_id 和 observation_batch 两个等值条件同时下推，LIMIT 2 检出多行。响应必须恰好一条，逐项核签类型、范围、日期、版本、值和单位。无回退。
3. 按调用号摘要确定唯一受保护文件，独占创建临时文件、刷盘、Windows 不覆盖重命名、独立读回。记录请求、双身份摘要、定义/来源、贡献范围、配置与部署、实际观察、值摘要和独立 SQL 证据。回执不延长披露权限。重复调用号实测在读取前拒绝，错绑另有隔离测试。保持串行锁与本域事务边界，未实现跨域原子提交。

### 验收调用

| 项目 | 实际值 |
| --- | --- |
| 调用 / 结果观察 | `result.7ca6eda127b140928963d674eae72484` / 2026-12-12 22:26:31.284584 |
| 请求摘要 | `a3956d1771b5b11dca203fcb5526104015b033febaa499388d2d97052e3017c4` |
| SPARQL 摘要 | `26249dfefb6e769bc28d45694ecec41a78e4c913ef8f61bea900a3bdba63bef4` |
| Ontop 改写证据摘要 | `0783ab32e36cd6f3966683e651e2f47ed177c59a1dc966c349138f9fca6eb7d2` |
| 实际行摘要 | `7e01ab307b4764481c0a100a9c2e44305a2dfc7c6449318fb4a3a7ecd6fa0936` |
| 值及摘要 | 75.00% · `e7e468653b271d375d667f7deba5f72fdb2f42ed62b865ea6849cdcc14bfb0ad` |
| 唯一回执 | `local.result.345feb0f12ca307c829abcfd3fb4867989497639ead5b21cf3a51b6c5c4d3982` |

实测同一次 query_result 的 Result 装配至返回，Ontop _fetch=1、read=1、record 成功=1、检查 3 次。Python 本机验收计数器记录已知样本/独立核算函数 0 次、订单和承诺 SQL 0 次、直接取结果行 SQL 0 次。另计 C1 就绪探测 30 条（投影 LIMIT 0、常量 LIMIT 1），元数据、授权和工件检查独立于业务结果。计数与 Ontop 实际 SQL、新回执及单表身份交叉验证，不代表全服务器审计。独立进程核验相同回执及重复调用号拒绝。

**异常与修正**

- 首次激活返回后检查报 RUNTIME_STORE_UNAVAILABLE。ACTIVE 状态读取会调用 verify_binding，本机读取器当时未注入适配器。装配修正后只读复核指针、部署、激活证明及 grants 成功。未再激活，未将本次现象推定为 05F 根因。
- 首次结果调用 `result.f657818d030b4cdb9a0c0f9ba6bd4edd` 已写入另一份真实回执。验收计数报告 2 次离线函数，命令退出 1。发现旧 daily.setup 经 dry_run 触发离线场景重建。将 RESULT 启动改为直接校验已批准 manifest、B1 和迁移文件摘要并跳过班次行读取。先用新进程核对旧回执和重复调用拒绝，再用上述新调用号验收。首次未计作零重算成功。探测、对账和不同调用各自保留证据。
- 用户或应用缺 SO-004、错修订、错绑定、错单位的真实受控负例全部拒绝，0 次业务读及 0 份结果回执。旧草案未装配审批仍拒绝。补充核验脚本一度按返回空值断言错版本，实际接口抛 AuthorizationDenied。按真实拒绝契约复验通过。超时、空/多行、精度、过期、撤权、部署错绑和持久化故障使用隔离测试，不破坏有效实库。

## 5. 真实复验和分层回归

模块根目录为 `modules/ontologymodel`。原登记用户在仍授权及部署在线的前提下按[初始化 README](../../../scripts/initialization/supply_chain/README.md) 的 05I 节复验。先查日常身份和 source，再运行 negatives。仅查已有回执时直接使用 readback 和第 4 节调用号。下列正式查询会新增一个调用及一份回执，独立读回时用新调用号替换。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -u -m scripts.initialization.supply_chain.local_02_result query_result --confirm-local-development
if ($LASTEXITCODE -ne 0) {exit $LASTEXITCODE}
./.venv/Scripts/python.exe -B -u -m scripts.initialization.supply_chain.local_02_result readback --call-id result.7ca6eda127b140928963d674eae72484 --confirm-local-development
```

分阶段执行轨迹使用同一模块的模式参数。inspect → review → verify → prepare_reads → register → publish → mapping → prepare → serve（独立后台会话）→ validate → activate → deployed → issue → source → negatives → query_result → readback。各写入与新激活均按实际批准执行过一次，勿重放。第 4 节记录异常退出 1 及相应独立核对。最终验收查询及独立读回退出 0。原工具 local_02_runtime 的 inspect、verify 及 local_02_metrics 的 rules-verify、verify 分别核对既有运行与候选。保留授权中的独立监听，停用或重新部署须另批。

| 选择 | 收集 | 通过 | 失败 | 跳过 | 退出码 |
| --- | --- | --- | --- | --- | --- |
| 定向契约 | 380 | 380 | 0 | 0 | 0 |
| 05H 选择器加 05I，48 个文件及 3 个场景用例 | 1141 | 1137 | 0 | 4 | 0 |

新增 50 项在上述两组内，重合不累加。早期定向回归有 3 项失败，旧运行测试替身缺少实际槽的 config.ref.key.mapping_id，已补齐目标身份并复跑。完整选择器另以 `--collect-only` 核对 1141 项，退出 0。4 项跳过均为 backend/tests/integration/test_be11_mysql.py 的临时库集成（118、219、249、286 行），未启用专用 runner 或建库。另有 Starlette TestClient 与 httpx 相关弃用警告 1 项。

定向回归命令

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m pytest -q --tb=short -p no:cacheprovider backend/tests/contract/test_t04_b2_metric_source.py backend/tests/contract/test_t04_metric_contract.py backend/tests/contract/test_t04_b2_rule_readiness.py backend/tests/contract/test_t04_cr03_contract.py backend/tests/contract/test_t04_result_local.py backend/tests/contract/test_t04_c2_result_evidence.py backend/tests/contract/test_t04_c2_verified_facts.py backend/tests/contract/test_t04_c2_fact_ports.py backend/tests/contract/test_t04_local_daily.py backend/tests/contract/test_t04_local_runtime.py
exit $LASTEXITCODE
```

完整回归命令。仅收集时将 `-q -rs` 替换为 `-q --collect-only`。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
$tests = rg --files backend/tests | rg 'test_(b1_contract|be07_a6_service|be07_a6_contract|a5_contract|a5_mapping|d01b_publish_enable|t04_c1_a5_structure|t04_a5_publish_gate|be10_c2_contract|be10_c2_runtime|int02_abc_provider|weknora_preprod_host|preprod_c2|trusted_host|opt03_trusted_a4_fixture|abc_val_(a4_context|scenario|workbench)|be08_integration_contract|t04_b1_local_activation|t04_metadata_foundation|be06_a123_contract|be06_a123_service|be09_a4_contract|t04_local_mapping|t04_local_runtime|t04_cr03_contract|t04_result_local|t04_metric_contract|t04_b2_metric_source|t04_b2_rule_readiness|be11_contract|be11_mysql|be12_discovery_contract|t04_local_daily|t04_c1_graph_access|c1_contract|c1_metadata|b1_semantics|be09_a4_service|a5_ontop_poc|t04_c2_fact_evidence|t04_c2_verified_facts|t04_c2_result_evidence|t04_c2_fact_ports|opt04_a5_read_connection|opt04_a4_provider|a4_consumer_bundle)\.py$'
if (Test-Path Env:BE11_DB_RUN) {throw 'Disposable runner unexpectedly enabled'}
$tests.Count
./.venv/Scripts/python.exe -B -m pytest -q -rs --tb=short -p no:cacheprovider $tests scripts/initialization/supply_chain/validation/test_initialization.py::test_otd_scope_before_output_and_no_eligible scripts/initialization/supply_chain/validation/test_initialization.py::test_stock_collections_and_bad_join scripts/initialization/supply_chain/validation/test_initialization.py::test_cr03_four_way_evidence_and_policies
exit $LASTEXITCODE
```

## 6. 文件、风险与后续审批

本轮涉及以下 17 个文件，路径相对模块。共用接口在 B2、受限结果适配在 C2，场景和本机授权仅在脚本侧装配。未修改 D/E/F/G、公共 Schema、迁移、数据包或共享配置。

- 新增 `docs/07-optimization/06-execution-records/T04-05I_B2共用专业审核与OTD真实结果直读闭环执行报告.md`
- 更新 `docs/00_current_project_baseline_index.md`
- 更新 `docs/07-optimization/05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md`
- 更新 `scripts/initialization/supply_chain/CURRENT_STATE.md`
- 更新 `scripts/initialization/supply_chain/README.md`
- 更新 `docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md`
- 新增 `backend/src/cognitive_platform/domains/b_cognition/b2_reviews.py`
- 新增 `backend/src/cognitive_platform/domains/c_resources/c2_reviewed.py`
- 新增 `backend/tests/contract/test_t04_result_local.py`
- 新增 `scripts/initialization/supply_chain/local_02_result.py`
- 更新 `backend/tests/contract/test_t04_local_daily.py`
- 更新 `backend/tests/contract/test_t04_local_runtime.py`
- 更新 `scripts/initialization/supply_chain/local_02_metrics.py`
- 更新 `scripts/initialization/supply_chain/local_02_mapping.py`
- 更新 `scripts/initialization/supply_chain/local_02_graph.py`
- 更新 `scripts/initialization/supply_chain/local_02_daily.py`
- 更新 `scripts/initialization/supply_chain/local_02_ontop.py`

分支 `codex/t04-abc`，HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`。开工 19 个已跟踪修改、171 个未跟踪，累计 +1329/-51。收尾 19 个已跟踪修改、176 个未跟踪，累计 +1330/-51。Git 统计只含已跟踪差异，前序大量未跟踪成果原位增量维护。本轮新增路径为上述 5 项。检查 git diff --check、Python 解析、新报告链接及文件范围。未暂存或提交。

### 待批与建议

- **本次限定切片无待批项。** 未来批次、口径、来源、贡献范围和授权变更需重新核证，不能由现有静态快照推定。定义、来源、访问可分别撤销。需先核对指针、授权、历史及回执再处置，未经批准不撤销、不改指针、不删历史。单机证明不能替代团队权威，建议共享化前单独批准审核存储、版本迁移、撤销和 G1/G2/D3 接入。
- 沿用统一清单七项处理门槛。T04-RISK-01 要求更换用户、机器或重建 .venv 前保护原 DPAPI 工件和 ACL。T04-RISK-02 保留串行化及本域版本检查的跨域并发风险，共享上线前验证。05F 恢复与权限回收含 05H 观察项、图账号只读边界、A5 显式图项、重启或真实满期恢复及更广 C1 图和文档访问均未关闭。
- IF-004/007 仅追加本轮真实消费范围。保留 O-B03–06 未确认部分和 IF-005/009。A4 旧投影缺 decimal 定点字符串的精度、单位及完整政策，旧解码器拒绝 v2，D 固定注册能力仍有限。后续按真实消费者验证，禁止静默降级，旧程序回退前保护或隔离 v2 历史。
- 建议下一轮按实际需求审批 B2.4/2.5 专业类型、版本与持久化，再处理 A4 Reader、B3/U-KG、41 项按依赖分批、SC-02 多集合 FactPorts、SC-03 四证及 D 集中消费。保留两条事实路径及团队联调门槛，本轮到此为止。
