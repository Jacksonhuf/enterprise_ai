# T04-05L B3 五类专业知识与 U-KG 执行报告

2026-12-13（北京时间） · 窗口 2 · [任务书](../05-codex-tasks/T04-05L_B3五类专业知识与U-KG实施任务.md) · [统一清单](../05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md) · [接口台账](../02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)

## 1. 验收结论

本机已通过两类正式整项联合消费。经专业审核和 A6 生效的行动建议可以按需引用业务经验，两者各自指向已生效 B1 的具体语义元素。使用 05K 同一 Reader，未执行行动，也未授权自动执行业务。五类隔离通过，正式局部仍缺上游专业版本。

| 层次 | 证据与边界 |
|---|---|
| INTERNAL_IMPLEMENTED | 五类独立定义共享专业引用、必要依赖、条件依据及版本校验。U-KG 由获权声明和导航关系在请求内组织。 |
| CONTRACT_PASS | 五类历史 JSON 与原摘要、跨类精确局部、同名 ID、范围合并、必要前置、撤权、条件和预算、v1 黄金契约。新增 25 项。 |
| LOCAL_DEV_AUTH_VERIFIED | 原日常双身份和六次分段确认。移除任一方的必要引用权均拒绝。临时写权已回收。撤销竞态为隔离验证，未撤销现行有效授权。 |
| REAL_COMPONENT_VERIFIED | 两项真实 MySQL b3_version 经专业服务 create、exact、validate、history 及独立进程读回。A1 绑定、A6 持久事件与独立 B3 审核证明吻合。 |
| LOCAL_REAL_VERIFIED | B3.1、B3.5 单根及 B3.5 → B3.1 跨类整项，含两项 B1 引用。05K B1 与 otd@1 原读回复验通过。 |
| BLOCKED | SC-05 正式 B3.2 局部及 B3.3、B3.4 正式供给。五类真实读回尚未全部完成。 |
| NOT_RUN | 正式 B3 局部消费、团队授权与共享审核、D/E 实际条件判定、F/Go 真实消费、G2/D3、E2E、GATE2。未重取 OTD，未运行 SC-02/03 业务事实执行。 |

## 2. 基线与设计取舍

工作树 `C:\enterprise-cognitive-platform`，分支 `codex/t04-abc`，HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`，common dir `C:\team-project\.git`。以下路径相对 modules/ontologymodel。附件与归档 SHA-256 为 `ce5d293f0e4b2826dc1612dc236ebf7142e0bb2b7f4542c3bcc43deceb64f82c`。

按项目基线索引、A §2.4–2.7、B §5–6 和 §8.3、BR3-01–09、KG-01–07、04F/P2-06、05H/I/K 及初始化 manifest、种子、顺序和独立场景预期核查。现行 B3Service.for_kind → CategoryService 已分类型管理定义和历史，b3_mysql 及 b32_mysql 的历史解码路径保留。管理库有 b3_version 与历史 b32_version，前者供本次读取与登记。未迁表、未回填历史、未增加局部 A1 身份或单独生命周期。

开工只读核实 B1 supply-chain/supply-chain@1.2.0，A1 `ce642777c51940fba9c8327f066ab6e2`，摘要 `00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b`，审核及生效修订 1。班次 2/2 BOUND，OTD 独立槽 1/1 ACTIVE，t04-otd-result 发布代 1，固定四笔贡献。05I 的 SC-01 75.00% 限固定 RESULT，未由本轮重新查询或计算。复查 otd@1 绑定 `fd4cfb73eb684a2098de8ee6d37f53e1`，其余五项已登记指标/规则仍未绑定。05K 复验 9 内容、8 必要关系，LIMITED / COVERED / UNKNOWN。

### 2.1 责任和实现

| 设计 | 实现及验证 |
|---|---|
| BR3-01–03、KG-01 | 保留经验的适用限制与依据、方法的视角和步骤、判断的依据与推理、决策的因素与原则、行动的条件与风险。仅方法提供结构化局部选择。五类均复用 ReferenceUse，按已有 asset 或 method/inputs/outputs 表达公共约束，其余随正文位置生效。 |
| BR3-04、KG-02 | b32_model.LocalUnit v1 以 STEP 或 PERSPECTIVE 和稳定 ID 定位，外层 B3Reference 固定类别、对象、修订、摘要，A4 绑定实际 A1 及生效修订。局部强制 EXACT，拒绝错属、删改、跨版本替代。语义不变时保留 ID，变义须换 ID 并复核所有入边，机器无法仅凭名称判断语义等价。整项逻辑版本仍经 FormalReferences 验有效版本和兼容证明。 |
| BR3-05、KG-03 | CategoryService.dependencies 与 Reader 复用局部范围，选步补视角、传递前置与公共要求，合并同一精确版本的整项和局部，区分不同所属资产。AnalysisApprovals 对必要边按精确版本和局部有界查环，A4 再验实际触发和多根合并后的必要链。RELATED 仍由 A5 导航，反向索引仅取自获权边。 |
| 条件与证据 | 新条件局部须提供 ConditionBasis v1。校验 B2 精确 RULE、输入全集及声明的非逻辑证据名，条件规则本身作为必要引用。旧无 basis 声明保留。无判定 PENDING，真转必要，假不展开，技术失败拒绝。真实 D/E 未接线，未在 B3 求值。可选默认不展，显式请求时按组处理。 |
| BR3-06–08、KG-05/06 | 专业正文保留适用场景、目标、问题、步骤、输出和限制供识别。经验不能替代硬约束，建议不授行动权。无 E 目标类型，未增加 F 任务态、执行证据、引擎或物理图。 |
| BR3-09、KG-04/07 | 原 Discover → read_context → get_context_bundle(KnowledgeQuery) → assemble。按请求固定解析结果，披露前再次核验，候选与有效版本隔离。依赖不足标明 INCOMPLETE 或拒绝，执行就绪独立 UNKNOWN。B1/B2/合法 C1 路径沿用现有契约，本次实库 B3 无 C1 依赖。 |

IF-003/008 已记录。公共 GET 保持 2 秒及 65,536 字节，POST 保持 1–8 根、深度 0–2 默认 1、24 内容、64 关系、196,608 字节、15 秒。内部另限 64 次依赖展开。无新增端点或公共字段。旧快照省略空扩展以保持原序列化和摘要。consumer.v1 遇无法无损表达的扩展正文失败关闭，已测 POST 503 和 no-store。回退旧程序前必须隔离保护含扩展的 JSON 及既有 v2 记录，禁止删除或降格重写。本次两项实际记录未使用新局部格式。

## 3. 真实种子及前置

按 knowledge/seeds.json 的原 ID 和 order.json 对账。41 项均保留源版本 1.0.0、PENDING。以下按本机已获证的最高阶段归类，种子版本、专业修订与 A6 事件修订分开计。

| 类别 | 本机阶段 | 去重 ID |
|---|---|---|
| B2.1 | 草案，未获登记证据 | otd-term、atp-term、bom-term、readiness-term、customer-grade、on-hand-term、reservation-term、inbound-term、available-term、safety-stock、bottleneck |
| B2.2 | 已登记、已审核、已生效 | otd |
| B2.2 | 已登记，未就绪 | projected-availability、alt-equivalent |
| B2.2 | 草案 | delivery-deviation、on-hand、reserved、effective-inbound、current-availability、shortfall、bom-demand、net-hours |
| B2.3 | 已登记，未就绪 | cr03、cert-validity、contract-allows |
| B2.3 | 草案 | stock-sufficient、delivery-exception、bom-validity |
| B2.4 | DEFERRED | order-process、purchase-process、substitution-process、readiness-process |
| B2.5 | DEFERRED | delivery-policy、stock-policy、quality-policy、substitution-policy |
| B3.1 / B3.5 | 已登记、已审核、已生效 | supply-risk、follow-up |
| B3.2 / B3.3 / B3.4 | 草案，依赖或定义未齐 | readiness-method、root-cause、select-alternative |

已登记有证 8 项，其中 3 项生效，5 项仅候选。另有延期 8 项、草案 25 项。计数用于核对清单，查重范围限获权目录及目标键，未对库中其他主体资产作不存在断言。

- B3.1、B3.5 是 SC-04 的轻量经验与建议，必要依赖限已生效 B1。未依赖延期知识、业务事实执行或新 Mapping。
- B3.2 readiness-method（BOMHeader）含 S01–S06。SC-05 独立 oracle 的公共预期为 bom-validity、projected-availability、shortfall、stock-sufficient，条件为 cr03。种子声明实际落在 S01–S03，不能擅自改写为 method 级。选择 S04 时沿 S03 → S02 → S01 补齐上述四项和 bom-demand。S01 缺 bom-validity、bom-demand，S02 的 projected-availability 仅候选，S03 缺 shortfall、stock-sufficient，S04 条件 cr03 也未生效。S05 条件 select-alternative、可选 supply-risk，S06 可选 follow-up。后两项生效不补足前面缺口。
- B3.3 root-cause（Inventory）在 evidence_basis 要求有效 projected-availability。B3.4 select-alternative（AlternativeItem）正文要求四项硬约束，未见向 cr03 的显式正式声明。须先由专业负责人明确准入绑定和证据，不能从文字推断引用。
- SC-06 只用异构隔离夹具，SC-08 覆盖版本及权限拒绝。SC-02/03 仅引用既有知识组织与限制，SC-04 本轮只验知识供给。

## 4. 审批和真实持久化

L-AP1 已批准内部兼容扩展。L-AP2 批准两项及新增的 OPTIONAL 边，L-AP3 由用户担任本机 B3 专业负责人，L-AP4 仅批准审核获证后的 A1/A6 和 A4 必要范围。以下 Windows 确认已完成，时间取独立进程读回的签发时间，均为 2026-12-13 北京时间。

| 时刻 | 阶段 | 实际操作及控制 |
|---|---|---|
| 00:21:41.803168 | catalog | 初查无本机 t04r1_b3。经确认建立专用回环账号，常态只读 b3_version。查重两键均无版本、A1 或 A6。 |
| 00:22:13.849540 | register | 先经验后建议。限 B3Service 两次 create，复查原键、摘要、历史唯一与静态校验。临时 INSERT 随即回收。 |
| 00:23:18.169736 | review | 原 Windows 用户和获准应用下核准两项精确定义，仅知识阅读。独立 B3 证明修订 1。 |
| 00:23:30.220182 | bind | 经 AssetService.register_asset 绑定两项 A1 及负责人，复用既有 A123 权限。 |
| 00:23:43.905552 | activate | 经 LifecycleService 及 AnalysisApprovals 复核专业证据和必要依赖，分别生效，事件修订 1。A6 事件表临时 INSERT 回收。 |
| 00:25:12.186112 | context | 按实测 ID 允许原双身份只读发现三个资产和三条专业引用，未扩展到其他候选。 |

未发现共享 B3 审核存储。本机使用独立、不可覆盖、可撤销的 DEV_ONLY CurrentUser DPAPI 记录，按原双身份、种子、模型和两项精确定义绑定，同一审核批次按引用分别派生证明。未借用 B1/B2 批准。短时操作窗口 30 分钟，持续读回受上游授权约束，最晚北京时间 2027-01-11 15:53:44.696，未续期。撤销整批审核或仅撤销 context 的方式见[复验说明](../../../scripts/initialization/supply_chain/README.md)。无共享审批权威或永久授权推论。

两项来自 knowledge/seeds.json 的 SC-04 DEMO，经 knowledge/payloads.py 的 b3_payload 转换。下列摘要为专业版本指纹。

| 资产 | A1 / 专业修订 / A6 | 必要 B1 CLASS |
|---|---|---|
| B3.1 supply-risk 供应延期风险经验 | `902f18d39099498eb52ed29e4f1c46b8` / 1 / EFFECTIVE 1 | `urn:enterprise-cognitive-platform:supply-chain#ItemSupplier` |
| B3.5 follow-up 催交与备料建议 | `e423bdbd127647429b1d4e7ba5dedb74` / 1 / EFFECTIVE 1 | `urn:enterprise-cognitive-platform:supply-chain#PurchaseOrder` |

- supply-risk@1 摘要 `5ae6f4ea973e85a3b88f30f4eeabfc25109ecf22f3514388a3cba84f286bef99`，审核证明 `dev.b3.a0e897cdeb97d11186d3a7fb8d6b3f944a1c1d8290bb659df0a02d81982e1bca`。
- follow-up 转换后的原始摘要 `a0e25b128323bddd626b0702deb9a773b6d4250626b837ac60d40ec2f3665e06` 未写入。经批准在 risks 增加 OPTIONAL EXACT → supply-risk@1，仅参考延期风险，不作为行动准入依据。原种子未改。实际 follow-up@1 摘要 `712aa820ef8eab468a4ac0e8359262cf179664b8a8c29d55fc24b80fed1f8df9`，审核证明 `dev.b3.77b6ba6324bfc7b1f745bec0c0ea33892087d7a84540c1755c307a95e201a866`。两项无条件边。

权限按域、按表分别回收。使用独立新连接核对完整 SHOW GRANTS 和角色，B3 仅 USAGE 与 b3_version SELECT，A6 仅 USAGE 与 a6_asset_lifecycle_event SELECT，均无活动角色。无遗留临时写权。B2 SQL 未写，05H 的列权限回收观察保持 OPEN。异常中断先读回授权、版本、证明和事件，禁止盲重放。

## 5. A4 独立进程验收

正式供给只走专业服务，不从 SQL 拼上下文。Discover 在本次受限目录命中 B31_EXPERIENCE、B1_MODEL、B35_ACTION。按实际修订、指纹和 A6 修订读取。结果由专业正文的 insights、constraints、实际边位置、方向及包含标志交叉核对。

| 请求 | 内容 / 关系 | 结果 |
|---|---|---|
| read_context 分别读取两个根 | 各 2 / 1 | 仅各自 REQUIRED 语义，默认不展开可选边 |
| follow-up 单根，depth=2，include_optional=True | 4 / 3 | 经验作为依赖，两项 B1 语义均保留 |
| follow-up 与 supply-risk 双根，同一选择 | 4 / 3 | 经验兼有主项角色，无重复内容 |
| 分别从本次进程的 USER、Application 权限中去除 follow-up → B1 必要关系 | 均拒绝 | AuthorizationDenied，未改共享授权 |

联合读取 limits 为空，AUTHORIZED_ONLY / COVERED / UNKNOWN，仅保证本次声明覆盖。独立进程多次复验所得内容及关系摘要一致，单根 `345099179bf448b13f0b5658301d0062b72ae72f860c7589a8fff6f03a147807`，双根 `d63b55839251cda6ec53458f8f6d53f549d9f35f6dc1316ef6da78f057c7009b`。授权范围校验摘要 `00333c133e5936f0c69f3d4e69299540134656f798775fb6d4e19af80d55d333`。

## 6. 验证命令与结果

在模块目录使用项目虚拟环境。以下为只读检查，首次三条为前检，后续为复验。一次性写入阶段按第 4 节先后分别用相同入口 local_02_knowledge 的 enroll、register、review、bind、activate、grant 和同一确认参数执行，不要重放。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -u -m scripts.initialization.supply_chain.local_02_runtime inspect --confirm-local-development
if ($LASTEXITCODE -ne 0) {exit $LASTEXITCODE}
$env:PYTHONPATH=(Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -u -m scripts.initialization.supply_chain.local_02_result source --confirm-local-development
if ($LASTEXITCODE -ne 0) {exit $LASTEXITCODE}
$env:PYTHONPATH=(Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -u -m scripts.initialization.supply_chain.local_02_context inspect --confirm-local-development
if ($LASTEXITCODE -ne 0) {exit $LASTEXITCODE}
./.venv/Scripts/python.exe -B -u -m scripts.initialization.supply_chain.local_02_metrics rules-verify --confirm-local-development
./.venv/Scripts/python.exe -B -u -m scripts.initialization.supply_chain.local_02_context verify --confirm-local-development
./.venv/Scripts/python.exe -B -u -m scripts.initialization.supply_chain.local_02_knowledge verify --confirm-local-development
```

| 选择 | 收集 | 通过 | 失败 | 跳过 | 警告 |
|---|---|---|---|---|---|
| 新增契约 | 25 | 25 | 0 | 0 | 1 |
| B3/A4 定向 | 181 | 181 | 0 | 0 | 1 |
| 05K 选择器及本轮增量，54 文件和 4 场景用例 | 1208 | 1204 | 0 | 4 | 1 |
| 另查 BE-13/13-1 MySQL 隔离套件 | 25 | 0 | 0 | 25 | 1 |

各行存在重叠，不相加。主回归 69.46 秒，4 项 test_be11_mysql.py 需要 BE-11 隔离 runner。另查 10 项 BE-13 与 15 项 BE-13-1 需要隔离库和升级 runner，未创建临时库，未将跳过算通过。真实 B3 仓储证据单列于第 4、5 节。警告均为现有 Starlette TestClient 使用 httpx 的弃用提醒，未更改依赖。

开发中先修正隔离夹具遗漏的修订 1，随后局部目标复现 METHOD_SCOPE 仅标根的问题，已覆盖依赖目标。超过两层的术语依赖通过额外获权根验证，不提高默认深度。新增用例还验证局部变义、审核读取期间撤销和重复展开上限。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m pytest -q --tb=short -p no:cacheprovider backend/tests/contract/test_be09_a4_contract.py backend/tests/contract/test_a4_consumer_bundle.py backend/tests/contract/test_be13_context_contract.py backend/tests/contract/test_be131_b3_contract.py backend/tests/unit/test_be09_a4_service.py backend/tests/contract/test_t04_a4_shared_read.py backend/tests/contract/test_a1_minimum_seed_a4.py backend/tests/unit/test_b32_definition.py backend/tests/contract/test_opt04_a4_provider.py backend/tests/contract/test_be12_discovery_contract.py backend/tests/contract/test_t04_b3_local_context.py scripts/initialization/supply_chain/validation/test_initialization.py::test_professional_shapes_and_local_context
if ((Test-Path Env:BE13_DB_RUN) -or (Test-Path Env:BE131_MODE)) {throw 'Unexpected runner'}
./.venv/Scripts/python.exe -B -m pytest -q -rs -p no:cacheprovider backend/tests/integration/test_be13_mysql.py backend/tests/integration/test_be131_mysql.py
```

完整选择如下。以相同选择器加 --collect-only 核对收集数。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
$tests = rg --files backend/tests | rg 'test_(b1_contract|be07_a6_service|be07_a6_contract|a5_contract|a5_mapping|d01b_publish_enable|t04_c1_a5_structure|t04_a5_publish_gate|be10_c2_contract|be10_c2_runtime|int02_abc_provider|weknora_preprod_host|preprod_c2|trusted_host|opt03_trusted_a4_fixture|abc_val_(a4_context|scenario|workbench)|be08_integration_contract|t04_b1_local_activation|t04_metadata_foundation|be06_a123_contract|be06_a123_service|be09_a4_contract|t04_local_mapping|t04_local_runtime|t04_cr03_contract|t04_result_local|t04_metric_contract|t04_b2_metric_source|t04_b2_rule_readiness|be11_contract|be11_mysql|be12_discovery_contract|t04_local_daily|t04_c1_graph_access|c1_contract|c1_metadata|b1_semantics|be09_a4_service|a5_ontop_poc|t04_c2_fact_evidence|t04_c2_verified_facts|t04_c2_result_evidence|t04_c2_fact_ports|opt04_a5_read_connection|opt04_a4_provider|a4_consumer_bundle|t04_a4_shared_read|be13_context_contract|be131_b3_contract|b32_definition|a1_minimum_seed_a4|t04_b3_local_context)\.py$'
if (Test-Path Env:BE11_DB_RUN) {throw 'Disposable runner unexpectedly enabled'}
$tests.Count
./.venv/Scripts/python.exe -B -m pytest -q -rs --tb=short -p no:cacheprovider $tests scripts/initialization/supply_chain/validation/test_initialization.py::test_otd_scope_before_output_and_no_eligible scripts/initialization/supply_chain/validation/test_initialization.py::test_stock_collections_and_bad_join scripts/initialization/supply_chain/validation/test_initialization.py::test_cr03_four_way_evidence_and_policies scripts/initialization/supply_chain/validation/test_initialization.py::test_professional_shapes_and_local_context
exit $LASTEXITCODE
```

## 7. 差异及持续事项

开工 23 M、180 ??，已有未提交成果保留。结束 26 M、184 ??，相对 HEAD 累计已跟踪差异 +1739/-178，包含此前改动。a4_bundle.py 开工已修改，结束相对 HEAD 为 +281/-44。本轮其他跟踪文件为 be13_professional.py +18/-5、b32_model.py +69、b32_service.py +11/-2 及索引 +1。新文件为任务归档、报告、契约测试和本机入口。下列为本轮 13 项涉及文件，其他未跟踪状态文档为原位增量。

- `docs/07-optimization/06-execution-records/T04-05L_B3五类专业知识与U-KG执行报告.md`
- `docs/00_current_project_baseline_index.md`
- `docs/07-optimization/05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md`
- `scripts/initialization/supply_chain/CURRENT_STATE.md`
- `scripts/initialization/supply_chain/README.md`
- `docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md`
- `docs/07-optimization/05-codex-tasks/T04-05L_B3五类专业知识与U-KG实施任务.md`
- `backend/src/cognitive_platform/domains/b_cognition/b32_model.py`
- `backend/src/cognitive_platform/domains/b_cognition/b32_service.py`
- `backend/src/cognitive_platform/domains/a_assets/be13_professional.py`
- `backend/src/cognitive_platform/domains/a_assets/a4_bundle.py`
- `backend/tests/contract/test_t04_b3_local_context.py`
- `scripts/initialization/supply_chain/local_02_knowledge.py`

未修改 D/E/F/G、前端、TTL、初始化数据、图、A5 或 C2 指针。未重新初始化、发布、重启、执行迁移或提交。检查 git diff --check、工作区前后清单、文件语法及文档链接。

- 本次 L-AP1～4 精确范围内无待确认写入。建议下一窄任务先查 SC-05 四项缺失定义、projected-availability 的有效来源与审批条件，再单列精确版本审批。条件 cr03 及其证据链、决策硬约束需专业确认。未启动后续任务。
- 05J、B2.4/2.5、CAP-013/014 与文档知识和运行态联合消费继续 DEFERRED。O-B03–06、O-B07–12 未签认部分保留。IF-001/002/012/013 未改公共契约。IF-005/009 decimal、v2、rule_identities 真实宿主注入、D 消费和回执、Go 单 primary 与多根差异待联调。T04-G-01～04 角色与权限便利化仍待办。
- 七项原关闭门槛保留。T04-RISK-01 涉及 DPAPI/ACL 和重建前恢复，T04-RISK-02 涉及跨域并发与撤权时效，前后复核不具备跨域原子性。显式图项、Neo4j 共享准入、首次恢复及分项回收、重启或真实满期恢复、文档检索与更广图语义均未关闭。后续按依赖分批审批，再验 SC-02 多集合 FactPorts、SC-03 四证及对端联合消费。
