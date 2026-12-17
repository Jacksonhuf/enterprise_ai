# T04-05N · ABC 整体测试与跨模块端到端联调执行报告

2026-12-13，北京时间，第三阶段。对应[任务书](../05-codex-tasks/T04-05N_ABC整体测试与跨模块端到端联调实施任务.md)、[统一清单第 6 节](../05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md)、[两个代表场景的请求响应及回执](./T04-05N_两个代表性业务场景端到端设计与验证报告.md)、[接口台账及联调操作单](../02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)。

## 1. 验收结论

**本机有界验收通过。** 第一、二阶段沿用 [05M](./T04-05M_ABC综合知识依赖与真实业务事实供给闭环执行报告.md) 已确认范围。第三阶段以独立客户端调用真实 ABC，运营指标取得 75.00%，库存与替代两个独立子任务分别获得三集合和四证。SC-04/07 新增真实来源对账，正式供给未验。用户已接受这个边界。对端缺获权环境与签认，实际 D/E/F/G、平台 E2E、GATE2 均 NOT_RUN。05O 未启动。

| 验收层 | 已完成 | 仍受限 |
|---|---|---|
| ABC 本机真实组件 | 既有管理库、受信双身份、A/B 专业服务、A4、C1/C2、Ontop、Neo4j 与新进程回执 | 单机开发授权，限定精确资产、来源和批次 |
| 独立客户端 | 结构化参数代表 F，断言及业务核算代表 D 预期 | 未调用真实 F、D。E 按需，未构造 E 成功 |
| 隔离契约 | 旧接口、预算、不同模型和键、失效及故障分支 | 不等于实际停机、自然到期、对端或全库回归 |
| 团队环境 | 只核源码与入口，给出十角色比对和交接步骤 | 无真实 G2、D3、Session/Turn、团队授权或部署版本证明 |

## 2. 安全、授权与实际运行

开工核两级指令、基线索引、A/B 目标设计、05I/K/L/M、IF、清单、初始化状态、manifest、coverage、种子顺序与独立 oracle。下载任务与模块存档一致，SHA-256 33d03280080c7f57e3a36872c2b87628bb585b254104b08249b6d1d34c8e8215。Windows 既有受信会话，Python 3.13.8，MySQL 8.4.11，Ontop 5.5.0，manufacturing-neo4j Community 5.26.32。原开发授权最迟北京时间 2027-01-11 15:53:44.696。DPAPI、ACL、绑定、实例、撤销标记及证明经现行入口核对，无续签。

### 2.1 先验权限与事后读回

通过现有域连接检查实例、当前账号、SHOW GRANTS 及 CURRENT_ROLE()。C2 三槽共用同一常态身份，独立连接样本 39233/39235、39483/39485，角色 NONE。末次新进程复核 ACTIVE。精确常态为 USAGE 加下列权限。

| 表 | 常态 | 必须不存在 |
|---|---|---|
| c2_runtime_slot | SELECT，INSERT(asset_id, mapping_id)，UPDATE(asset_id, current_revision) | UPDATE(last_revision) |
| c2_runtime_config | SELECT，UPDATE(runtime_status) | INSERT |

C2 查询需槽锁及失效处理，常态权限与 Ontop 业务只读身份分开。未发现 05M 临时权限残留。local_02_runtime.RuntimeConnections.preparation 在每项申请前入栈，finally 逆序分项回收、收集异常、独立重查常态。此轮未派生，未重授权复现。历史残留根因未证，保留 OBSERVATION。再现先冻结该路径并查权限、角色、指针、事件和回执，禁止盲重试。

B2、A5、A123、C1、B1、A6、B3 事后核对的授权行数分别 3、4、5、4、8、2、2，按域既有精确权限检查。B2/B3/A6 与 A5 未发现额外临时写权。05M 的 B2 分项回收沿用，不新增写入。除 N-02 明确授权的两项本机专用只读配置外，未变更域授权。新调用按原机制记录审计和受保护回执。

### 2.2 三槽、两图清单及部署

均为 A5 正式代 1，C1 资源修订 1。核对运行指针、配置、工件、监听归属、监督器与 Java 绑定、只读身份、真实查询及回执。PID 只作本次观测定位。

| A5 | current / last | 监督器 / Java | 只读域 | 配置 SHA-256 |
|---|---|---|---|---|
| t04-work-center-shift-name | 2 / 2 | 32932 / 27116 | facts_ro | 77d00101cb79578092c9ea5f86441dc671ee85d521018699b3f783cc04b0351e |
| t04-otd-result | 1 / 1 | 28564 / 34472 | facts_result_ro | 0e2606ee2e1cd925e660acb9c44040a3d86ae1d735d2d0c7ab430d2ab7b00868 |
| t04-stock-facts | 1 / 1 | 26372 / 17996 | facts_stock_ro | 41aed23f540f5722f64e96e3512f934fcb03397a5f20b84eb5766733e09269d9 |

激活事件依次为 `local.audit.a456c1297adb7a3d866e1a89c2b9a2f87f3ffeeb234339053ee6a54b42dd9993`、`local.audit.dbdec180de548e44b881fe00d161410bbc2e45bd36cfd41163af8a2e4b6bc742`、`local.audit.0f9d3f2a0f31937992e92a758780264a8b8212193377a1c74bd8118ed172a63f`。班次历史修订 1 未启用。另核 t04-bom-line-alternatives 与 t04-substitution-evidence 正式代 1，C1 t04-supply-chain-graph@1，17 项来源 137 行。未发布或切换。

班次实际 LIST 5、COUNT 5、限域 LIST 2、COUNT 2。调用依次为 af6df8cff67342d19621052ec04d6c0c、c0887bc32fc441eaafeee53e70608bee、7321d0f8c2bd453c81a3ffa2a6794b52、cbd4d67cd04147ad8b9fb4790805164f。合计 13 份含拒绝回执。图正反向及 11 项拒绝复验。OTD 新读 1 次，库存两份整包读回及七项图证明详见场景报告。

### 2.3 缺陷复现、改动与限制

1. 原 `stock status_check` 在 ACTIVE 槽退出 1，报 C2Error / RUNTIME_STORE_UNAVAILABLE。同一指针补实际部署适配可读。原检查用空适配器读当前部署。现先读 pointer，仅有 current 时接 LocalDeployment，再由同一 C2 服务读回。复验 ACTIVE、last 1，空槽仍不加载部署。未修改指针。
2. 库存监督器 01:07:27 启动，会话 01:07:49.973，早于脚本改名 01:10:25 和新确认 01:10:50。旧进程沿用 activate 名称，不能假定监听新 stock-activate。原应用传输处只验部署和监听，未同步拒绝配置撤销至轮询退出之间的请求。N-01 采用现有配置级控制。local_02_ontop.enabled 汇合全局 05e-activation.revoked、配置级 05i-〈配置摘要〉-activation.revoked 和同前缀 stop。沿用非班次 05i 命名。新代码启动、监督轮询、Stock.activated、session_for 及实际 POST 前复核。旧实例保留已有配置撤销与 stop 轮询，未热加载新代码。
3. 当前标记均未触发。证明级 stock-activate 与 A6 activate 继续分开，stock-read、stock-source 等证明撤销会阻断相应应用路径，单一证明失效不保证宿主退出。临时目录隔离验证全局、单槽、stop、错会话、失联及发送前拒绝。监督轮询约 2 秒，已在途调用和跨域撤权仍有时效窗口。未真实撤销、终止、重启、重签或改部署。未来获批后需核实际进程、监听消失、旧调用拒绝及恢复新绑定，不能以本次测试替代。

## 3. 能力与需求追溯

按统一清单六项及原 IF 追溯。正式资产读回与新写入分开，41 项中仍为 15 生效、0 仅候选、18 草案、8 延期。

| 需求 | 本次证据 | 边界 |
|---|---|---|
| L02-01，IF-012/013 | A1/A6、B1 1.2.0 精确包和 C1 来源经本机双身份读取 | 未重新登记、审核或生效。共享审核未验 |
| L02-01/02，P2-01/02/04 | C1 结构和就绪、两图清单、三 A5 关系映射及三槽实际查询 | 显式图 items 和更广图语义延期。实际共享只读未验 |
| L02-03/04，P2-03/05 | B2 RESULT / FACTS、精确 @2、HARD 与证据政策，历史 cr03@1 仍 NOT_READY | v2、decimal、数量运算限内部。D 状态与执行未验，B2.4/2.5 延期 |
| L02-03，P2-06 | A4 Reader、B3 五类、局部、多根、必要及可选边，条件未判定 | 真实条件来源、跨端多主项和旧投影差异待签 |
| L02-04，P2-03/04 | 结果直读、多集合、授权回执、图证据和来源复核 | 局部固定范围，无共享一致性保证 |
| X-01 / GX，P2-02/03/04/06 | 原 IF-001～013 增量核对、角色与对端操作单 | 真实消费者 BLOCKED，独立客户端未替代对端 |

### SC-01～08 专项矩阵

| 场景 | 既有基础 | 05N 证据及判定 | 未验影响及关闭责任 |
|---|---|---|---|
| SC-01 | 05I 精确 RESULT | 新调用、新回执、独立 3/4，75.00%，零明细零重算。LOCAL_REAL_VERIFIED | F/D/G 按精确版本、贡献和调用号核实实际披露 |
| SC-02 | 05M 正式 FACTS | 2/2/3 行三集合，7 探测，独立 120−30+70=160，样板 180 缺 20。LOCAL_REAL_VERIFIED | 实际需求未供给。来源负责人证明同一需求与分配前不得冲销 |
| SC-03 | 05M 双清单与四证 | M005 的 1/1/0 行、7 关系、独立 24 EA、四真。真实供给通过，执行 NOT_RUN | B/D/G 核实际规则执行、证据关联及拒绝。无行动许可 |
| SC-04 | 隔离 BOM 预期 | N-02 真库核对缺 20/0/0，正式供给 NOT_RUN | 数据负责人及 C1/A5/C2 按第 4 节补覆盖，未验前不输出正式齐套结论 |
| SC-05 | 05K/L/M 统一 Reader | S04 9/13、决策单根深度不足、补规则根 16/18，真实局部通过，条件 PENDING、执行 UNKNOWN | B3/D/E 签条件来源和未决状态，再验真、假、未知和失败 |
| SC-06 | 异构模型、ID、键、单位契约 | facilities / Room 无供应链包导入、不同 FACTS 计划和投影均隔离通过 | 未建异业实库。新领域由 ABC 与领域方核真实契约和权限 |
| SC-07 | 班次实读，产能隔离预期 | 班次 5/2 真实，N-02 独立对账 7 小时，正式产能供给 NOT_RUN | 生产数据方及 ABC 核工单依赖、完整时段和签发。不推导排程能力 |
| SC-08 | 双主体与失败关闭 | 真实服务收窄用户或应用后拒绝，错版本、范围与缺必要边拒绝。隔离故障通过 | G、运维及 ABC 另批实测撤权竞争、真实停机、故障恢复、共享审计 |

SC-08 的服务负例采用进程内临时收窄，未动持久授权。班次拒绝含 SCOPE_UNENFORCEABLE、CONFIG_NOT_FOUND、CONFIG_NOT_ACTIVE、QUERY_DENIED，含注入过期。错部署、超时、截断、错页、回执失败、撤权竞争等故障用隔离契约验证，不能据此宣称实际故障演练通过。

## 4. SC-04 与 SC-07 独立来源复核

N-02 已获用户授权并在 Windows 确认。核实缺账号后新增两个回环常态 SELECT。t04r1_facts_capacity_ro 仅 production_orders、operations、work_center_calendar、work_center_maintenance_schedule，t04r1_erp_capacity_ro 再加仅 ERP 持有的 operation_dependencies。原设想 6/5 表，经复用原班次身份缩至 5/4。复用 lineage_ro 的 17 项来源、两侧库存和班次身份。表级只读不等于行级隔离，业务范围由受信专项固定过滤和双身份控制。无 DML、无全局权限新增。日常证明失效不自动删除数据库账号，停用或回收须独立复核。

受保护 n02-audit 对应范围 audit/6a8897cad03c264e4155030fa7373511ce63a8923ebb8fe9f05fa4a8393fa0a9。每连接 REPEATABLE READ 只读一致性快照，固定键、排序和行数上限，实读行与基准逐字段核验，持有侧有对应数据时再比较。两次观察和独立进程 verify 摘要一致，3752c3ecd7e0dc3e1394a495b693a19f1ec42742740c8e55739dc5722d863925。仅为独立核账，未回填 C2、未伪造正式事实证明。

**SC-04**　P-N，06-10，P001 × 60。只取当日唯一有效 RELEASED BOM，排除 BH-OLD，按用量 ×（1 + 损耗率）展开，本样本损耗均为零。BH-01 经 BL-01/02/03 分别取 M001×1、M002×3、M004×1。BH-02 展开 M001，BL-04/05 分别取 M003×2、M004×1。按路径防环、遍历预算 100。缺版、循环、预算单独隔离验证。

| 叶项 | 需求 EA | 预计可用 EA | 缺口 EA |
|---|---|---|---|
| M002 | 180 | 160 | 20 |
| M003 | 120 | 130 | 0 |
| M004 | 120 | 120 | 0 |

现有两图清单没有覆盖该 BOM 展开，M003、M004 未进入已签库存。建议正式使用前核 C1 原始结构和版本，按上述头、行、单位、有效期、损耗及完整性限定 A5 清单，补两物料获权库存和空集证明，验证真实服务、漏边拒绝及整包回执。当前独立核对数值不能作为正式齐套输出。

**SC-07**　2026-06-10，WC-N1，08:00～16:00，日历 8 小时，加班 0，MT-01 10:00～11:00 占用 1 小时，净 7 小时。重叠维护按时段并集，隔离重复区间不重复扣减。RT-01 有三道模板工序，WO-01 实有 OP-01、OP-02，由 OD-01 确认先后并核对模板、工厂、物料与中心。未将第三道模板工序加入工单。

现行班次仅支持有限语义查询。生产候选缺完整班次起止和适用日、加班、停机区间、路由及工单关系，持有侧无 operation_dependencies。建议来源负责人先确认 ERP 工单依赖权威与读取方式，沿 C1、A5、C2 补精确字段和有效范围，核真实关联、缺证拒绝与回执后再验正式能力。未建新同步链或排程算法。

## 5. 运行及回归

实测入口见[复验说明](../../../scripts/initialization/supply_chain/README.md)。stock status_check 修复后、runtime verify、graph verify、acceptance A/B、result readback、evidence receipts、specialties enroll 及新进程 verify 均成功，退出 0。enroll 是本次一次性 Windows 授权，日常仅运行 verify。新进程读回核两份库存各集合终页与四证关联、OTD 结果及重复调用拒绝。

模块根目录主组命令如下。沿用 05M 的 55 个文件和 5 个选择器，增加 test_t04_supply_facts、test_t04_local_acceptance。05M 基线 1226 收集、1222 通过、4 跳过。本轮 57 个文件另加 5 个选择器，共 **1290 收集，1286 通过，0 失败，4 跳过**，退出 0。跳过项需 BE-11 隔离库。新增控制测试单跑 12 通过，已含在主组。首次 Windows 临时路径过长，缩短隔离目录名后复验，未触碰真实控制文件。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
$tests = rg --files backend/tests | rg 'test_(b1_contract|be07_a6_service|be07_a6_contract|a5_contract|a5_mapping|d01b_publish_enable|t04_c1_a5_structure|t04_a5_publish_gate|be10_c2_contract|be10_c2_runtime|int02_abc_provider|weknora_preprod_host|preprod_c2|trusted_host|opt03_trusted_a4_fixture|abc_val_(a4_context|scenario|workbench)|be08_integration_contract|t04_b1_local_activation|t04_metadata_foundation|be06_a123_contract|be06_a123_service|be09_a4_contract|t04_local_mapping|t04_local_runtime|t04_cr03_contract|t04_result_local|t04_metric_contract|t04_b2_metric_source|t04_b2_rule_readiness|be11_contract|be11_mysql|be12_discovery_contract|t04_local_daily|t04_c1_graph_access|c1_contract|c1_metadata|b1_semantics|be09_a4_service|a5_ontop_poc|t04_c2_fact_evidence|t04_c2_verified_facts|t04_c2_result_evidence|t04_c2_fact_ports|opt04_a5_read_connection|opt04_a4_provider|a4_consumer_bundle|t04_a4_shared_read|be13_context_contract|be131_b3_contract|b32_definition|a1_minimum_seed_a4|t04_b3_local_context|t04_integrated_supply|t04_local_acceptance|t04_supply_facts)\.py$'
if (Test-Path Env:BE11_DB_RUN) {throw 'Disposable runner unexpectedly enabled'}
$tests.Count
./.venv/Scripts/python.exe -B -m pytest -q -rs --tb=short -p no:cacheprovider $tests scripts/initialization/supply_chain/validation/test_initialization.py::test_otd_scope_before_output_and_no_eligible scripts/initialization/supply_chain/validation/test_initialization.py::test_stock_collections_and_bad_join scripts/initialization/supply_chain/validation/test_initialization.py::test_cr03_four_way_evidence_and_policies scripts/initialization/supply_chain/validation/test_initialization.py::test_professional_shapes_and_local_context scripts/initialization/supply_chain/validation/test_initialization.py::test_material_readiness_and_capacity_negative_cases
```

另跑 SC-06 导入 1 通过，退出 0。BE-13/13-1 两文件 25 项全部跳过，退出 0，无获批隔离或升级 runner，持久库兼容覆盖未完成。三个组各见 Starlette TestClient 的 httpx 弃用警告。未在现用库启用破坏性测试，未安装或变更依赖。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider scripts/initialization/supply_chain/validation/test_initialization.py::test_unrelated_ttl_import_without_supply_chain_package
if ((Test-Path Env:BE13_DB_RUN) -or (Test-Path Env:BE131_MODE)) {throw 'Unexpected runner'}
./.venv/Scripts/python.exe -B -m pytest -q -rs -p no:cacheprovider backend/tests/integration/test_be13_mysql.py backend/tests/integration/test_be131_mysql.py
```

## 6. 集中审批、遗留与退出

| 决定 | 本次处理 | 再次审批触发点 |
|---|---|---|
| N-01 已确认 | 统一配置撤销，保留运行实例 | 真停机、撤销、切换、恢复或重新激活前由运行所有者审批 |
| N-02 已确认 | 固定范围独立真库对账与必要只读账号，接受正式供给未验 | 采用第 4 节最小补齐建议时另核精确资产、来源、授权、发布与运行 |
| N-03 已确认 | 独立客户端与操作单交付 | 真实团队入口、身份、部署和对端调用由各所有者签认后再测。不得把本机 DPAPI 直接开放共享 |

保留统一清单原七项关闭条件。T04-RISK-01 要求受保护工件迁移、恢复、回退及团队认可的证明，T04-RISK-02 要求跨域撤权时效、竞争和恢复实证。图显式 items 延期，Neo4j 身份分离、数据库级只读及网络隔离阻塞共享。05F 恢复及权限回收仍观察，实际重启或满期未测，文档检索及更广图语义延期。O-B03～12 未决部分、IF 未签部分及 T04-G-01～04 保留。05J、B2.4/B2.5、CAP-013/014、流程规范、制度与文档知识库联合消费继续延期。未开展 05O。

## 7. 文件与工作区

工作树 C:/enterprise-cognitive-platform，模块 modules/ontologymodel，codex/t04-abc，HEAD 864aaa7da24b1bcc665bca649336354cd75dcd06，common dir C:/team-project/.git。开工 26 M、192 未跟踪，含任务存档。完成 26 M、197 未跟踪。累计跟踪差异 26 文件 +1779/−178，较开工增加一行索引。其余本轮增量位于未跟踪成果，不能仅按 git diff 统计。未暂存、提交、推送、清理或改基线。

- scripts/initialization/supply_chain/ 下 local_02_ontop.py、local_02_stock.py 最小修复，新增 local_02_acceptance.py、local_02_specialties.py，更新 README.md、CURRENT_STATE.md。
- 新增 backend/tests/contract/test_t04_local_acceptance.py，隔离检查控制、指针、最小授权及工单边界。
- docs/00_current_project_baseline_index.md、原 T04-03 IF 台账、T04-04 清单、同目录两份 05N 报告。任务书原样保留。核查 git diff --check、暂存区、Python AST 和新增文档链接。
- 未改 D/E/F/G、Go、前端、公共契约、业务数据、TTL、种子或 oracle。未批量初始化、重新发布或变动现有实例。
