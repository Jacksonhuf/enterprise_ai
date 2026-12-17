# T04-05E C1 资源就绪与 C2/Ontop 真实语义访问执行报告

2026-12-12，Asia/Shanghai · 本机开发 AP-04 · `codex/t04-abc` · HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`

**AP-04 班次关系型切片达到 `LOCAL_REAL_VERIFIED`。** 唯一正式 Mapping 对应的 C2 配置修订 1 已激活。两个独立新进程通过真实 C2 服务查询同一 Ontop 实例，得到全部五键和批准子集两键，拒绝后指针不变。**原开发授权截至北京时间 2026-12-12 22:55:58。** 监督进程届时自动停止本轮 Java 子进程。数据库的 ACTIVE 记录可以持久保存，端点在线和授权有效性必须另查。未自动续权。

| 分层 | 本次证据与边界 |
| --- | --- |
| INTERNAL_IMPLEMENTED | C1 关系可用性探测与 C2 适配、Windows 本机装配、权限控制、部署及审计读回。无迁移或共享契约变更 |
| LOCAL_DEV_AUTH_VERIFIED | 当前 Windows USER 与 APPLICATION 双身份、专用只读身份、独立激活确认、两种范围、八类拒绝、DPAPI 回执 |
| REAL_COMPONENT_VERIFIED | MySQL C1、C2 运行槽，Ontop 5.5.0、Temurin 17.0.20.1、Connector/J 26.10.0，实际装载、SQL 下推和查询 |
| LOCAL_REAL_VERIFIED | 正式 C2 受控 LIST、COUNT、新进程读回及独立事实对账。无本轮未解阻塞 |
| NOT_RUN | ACTIVE 实例重启恢复、真实旧版回切、团队 G、D3、已审核结果直读、真实新 FactPorts、多集合共同观察、图文、全部 SC-01–08 及跨团队 E2E |

## 1. 开工与精确依赖

工作树 `C:/enterprise-cognitive-platform`，模块 `modules/ontologymodel`，Git common dir `C:/team-project/.git`。开工核对两级 AGENTS、[模块 Index](../../00_current_project_baseline_index.md)、[CAP-021/022](../../01-business-design/01_capability_catalog_v1.2.md)、[A/B 目标设计](../target-design/target-design-index.md)、[初始化设计](../../../scripts/initialization/supply_chain/T04_ABC基础数据与B知识资产初始化需求及详细设计_v1.0.md)、统一清单、[IF 台账](../02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)、[LOCAL_HANDOFF](../../../scripts/initialization/supply_chain/validation/LOCAL_HANDOFF.md)、初始化 README/CURRENT_STATE、05B 至 05D 记录、05C 审批材料与现有服务和测试。采用既有公开服务、端口和数据所有者的事务边界。

从模块根执行以下只读复验，退出码均为 0。没有重复初始化、专业审核、生效或登记发布。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_activation verify --confirm-local-development
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_mapping verify --confirm-local-development
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_dev structure --confirm-local-development
```

| 对象 | 现场核验 |
| --- | --- |
| B1 / A1 | `supply-chain/supply-chain@1.2.0` / `ce642777c51940fba9c8327f066ab6e2`，B1 技术字段沿用 CANDIDATE |
| 包与成员 SHA-256 | `00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b` / `b6eb64dd188ea771f868e604fd70d7a6a18847cceb4ed9b4fd442451a4355952` |
| 审核与生命周期 | LocalReviewer 验证 `local.r2.06320b80…ce01`，审核 1 APPROVED、A6 1 EFFECTIVE，各一条，复验结束仍一致 |
| A5 | `t04-work-center-shift-name` 修订 1，代 1，PUBLISHED。`a5.release.t04-work-center-shift-name.1`，独立 AP-03 证明未过期、未撤销，观察依赖时重新核验 |
| 候选与结构 SHA-256 | `97a81510f84b387899e392d1140b0a34de65ad7318e697ada5eb2a2370b0d931` / `37ecf0428a9f03eba3b645d236467b6f137db081614bb07c304ad4e3e31dde1f` |
| C1 | `t04-facts-mysql@1` / `t04-facts-work-center-shifts@1`，HELD，`cognitive_platform_data.work_center_shifts`。原 ERP 仅作血缘 |
| C1 原生指纹 | `7c0b5f47a0497b3981b9d73d530b65e6c2c6437236ab7c12358df23f7a6df60b` |
| C1 可用性引用 | `c1.mysql.958e2a1961cc7259892ba65fcf26a810d9b96c03522ebb60bd0246b228b32908`。最终新进程初检时间 15:20:41.124109 |

C1 仍统一管理持有和引用型数据与知识资源。新增关系检查复用 05B 的双身份、精确授权、来源绑定、位置、credential_ref 和原生结构读取。在独立只读事务中校验数据库和表或视图，对登记对象做零行投影权限检查及最多一行的常量探测，不返回业务值。空表可用。完成后再次核对目录和权限。证据含观测时间，摘要绑定源、资源、版本、位置、供给方式、连接引用和物理结构。每次消费均重新观测，同一引用不提供离线有效期或事实范围授权。断连和授权不明时失败关闭，不把暂时不可用写成全局撤销。C2 的 PublicDependencies 通过 C1Readiness 接入，C1 不转发语义查询。

## 2. 最小授权与持久状态

确认 `127.0.0.1:3306/cognitive_platform_metadata`，实例 UUID 指纹前缀 `6b9d0cbbf615`。已有 17 个复用迁移中的运行槽和配置表与现场列类型一致。开工 C2 同名用户、该库两表显式表级授权均为 0。管理员仅用于账号、授权和会话检查。新建 `t04r1_c2@127.0.0.1` 时先锁定，随机口令经 DPAPI CurrentUser 保存并验证后启用。每次连接检查实例、账号、库和角色 NONE。原有域账号不扩权。

| 对象 | 常态及回收后 | 仅准备修订 1 期间额外授权 |
| --- | --- | --- |
| c2_runtime_slot | SELECT、INSERT(asset_id, mapping_id)、UPDATE(asset_id, current_revision) | UPDATE(last_revision) |
| c2_runtime_config | SELECT、UPDATE(runtime_status) | INSERT |

除连接级 USAGE 外无其他授权。准备前、临时授权后、finally 回收及两次复验均逐项校验 SHOW GRANTS。日常最小写权保留是因为 [C2 仓储](../../../backend/src/cognitive_platform/domains/c_resources/c2_mysql.py) 在查询中也用 INSERT ON DUPLICATE KEY UPDATE 加锁，依赖撤销可能更新状态和清空当前指针。禁止授予配置内容 UPDATE、DELETE、DDL。事实库复用 `t04r1_facts_ro`，仅目标表 SELECT。Git 忽略目录中本轮 55 项文件与目录核验属主和 ACL，未发现其他获准主体。

[服务](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py) 的 RuntimeKey 取精确 A1 资产和 Mapping ID。真实只读事务观察到 current 为空、last_revision 为 0、修订 1 不存在，服务准备前再次读回相同指针。经 `prepare_runtime_config` 和 `export_candidate` 持久读回 PREPARED 修订 1，current 仍为空。通过 `validate_runtime_config` 后为 VALIDATED，current 仍为空。激活采用真实 expected_current=None，槽内核验确认、部署、上游依赖及审计回执，`activate_runtime_config` 后 current=last_revision=1、ACTIVE。两次新进程均读回同一修订和绑定。没有第二项历史或可回切的旧正式指针。

## 3. 真实部署与确认

- 直接用原安装的 Java 主类核验版本，避开本机批处理入口的类路径错误。复用 BE-10 的 Java 参数与环境白名单、ABC-VAL 的 CLI/JDBC 包摘要与监听归属检查，未运行旧 seed。依次核对 CLI 和 JDBC 的 SHA-256 `8cbcc390fca315be7ce3c74cde997aa4d476d87e51a57560af5f73e82ac58181`、`cef70caf532833c9ab8f41f74773ce22c08bf503fad215c9c2ee1e9db87e759e`。
- C2 生成器 `c2-obda-1`。配置 `77d00101cb79578092c9ea5f86441dc671ee85d521018699b3f783cc04b0351e`，OBDA `cce3f09553d065d6a558238df26abb92eeda56d9784eb97b8785bcad6dc0621b`，派生 TTL 摘要等于本次成员摘要。无密码 properties 摘要 `a19c8dfcda6c1def68b7530f31bceaa889df76364c0a7c683762952d39042264`。工件逐字节核验，凭据只传给受控子进程，私有上下文仅随加密会话保留。
- CLI validate 成功。首次候选 PID 1744 已装载，两键 LIST 一致，DPAPI 临时路径超长导致取证停止。复核 PREPARED、无指针且无其他写者后由监督进程停掉该专用子进程，确认退出、保全旧会话，缩短证据路径后以相同导出工件启动新候选。未重做 prepare。最终监督 PID 27340，Java PID 38452，监听仅 `127.0.0.1:59561`，15:15:41 启动完成。无私有上下文的默认路径返回 404。两条 JDBC 会话的 TCP 端口、归属 PID 与 MySQL 用户和事实库逐条匹配。沙箱看不到宿主 PID，部署核查在获准 Windows 会话执行。
- 加载实证含四组候选探测、实际 reformulation 及正式适配器 ASK。绑定 `local.ontop.e0fe03687ec24ca8b8b36f75dcc6df2a`，范围证明 `local.sql.d66d0d20b32bf44f6ddd1f2bf1bc895f2ad9a97baead59d0ade05ba021d19130`。每次执行检查 PID、会话、工件、连接及证明。私有路径仅用于本机隔离，不能替代团队环境的网络与服务身份治理。
- Windows 会话中本人确认精确配置、空旧指针、授权范围及串行条件。USER 与 `dev-only.t04.foundation-runner` 绑定的上下文摘要前缀 `162e13222878`。独立确认 `local.ap04.e64336e…` 于 15:17:48 签发，写入期限 15:47:48，证明最晚 2027-12-12 15:17:48，可撤销。激活授权回执 `local.audit.f6d39136f9e5c85ad84643f9f281aa3f26f1dda2290faacf5a5c4c36770e905b`，指针另行确认提交。证明期限不延长开发授权。

## 4. 正式语义对账和拒绝

对照只用既有只读账号执行 `SELECT shift_id, shift_name FROM work_center_shifts ORDER BY shift_id`。五键依次为 `SHIFT-WC-N1`、`SHIFT-WC-N2`、`SHIFT-WC-N3`、`SHIFT-WC-S1`、`SHIFT-WC-S2`，名称均为 `DAY`。键与名称对按初始化 json_bytes 编码的 SHA-256 为 `a1e881baaecc31cd87bb85f7059c34f4aa826aa7d402e4e19932672e025c9776`。子集只准前两键。查询前后独立事实未变。

正式路径为 `execute_semantic_query` → C2 编译器 → 私有 Ontop → MySQL。LIST 针对 `urn:enterprise-cognitive-platform:supply-chain#ShiftDef`，逐条核验 `https://example.invalid/t04/supply-chain/ShiftDef/{shift_id}`、`urn:enterprise-cognitive-platform:supply-chain#shift_name` 字符串与顺序，无分页余项。COUNT 只指定类，按不同 subject 计数，非名称去重。授权主体从本机受信策略取得范围，C2 编译 VALUES。对应实际 SQL 用 UNION ALL 组成授权键表，与事实表按 shift_id 等值连接，COUNT 在数据库内 COUNT DISTINCT。逐次匹配新产生的 Ontop SQL 证据和已核验候选计划，未在客户端过滤返回集。

最终独立新进程证据如下。结果摘要按 C2 TermValue 行数组计算，与独立键名 JSON 的编码不同。审计列为 local.audit 后的摘要前缀。

| 范围与操作 | 实测 | 调用号 | 结果 SHA-256 | 审计 |
| --- | ---: | --- | --- | --- |
| 五键 LIST | 5 | `26b4741e75fc4bd2832449f190355e8b` | `ff8d206c17fd9d180e9cf3e8acb5ef705a61cf77c3e6342e5fbc873719b0ed16` | `3ee47d97b886` |
| 五键 COUNT | 5 | `b824fe520b1f42ddac6b9d86f02af421` | `56e32b6c3a9483a2414ac0bdf80894cf25b58264dbb5e3d3105205b499d6cbfe` | `e9b4ec8b8fc8` |
| 两键 LIST | 2 | `8476445ad62a43778ce79d61c188ccd9` | `cbe17e495a83a898ed6efb61b7d31f20f30ce3e9d9564003c4a6aba2bfce87fe` | `161eb636b6b4` |
| 两键 COUNT | 2 | `b75267a8bdb945feb6586beb7342a5c8` | `5340d140e0ca5f17989576fb8e24b06d78709c6b958e6573bcc2c3caf56fb685` | `f887e3f6687a` |

| 实际拒绝 | 返回码 | 调用号 |
| --- | --- | --- |
| 两键范围显式请求 S2 | SCOPE_UNENFORCEABLE | `594b4f59ce8c4c7c94f0ad32e1b75371` |
| 错修订、错配置摘要 | CONFIG_NOT_FOUND | `66a6fb3cefdd4b9f8ace15e93e7f79d6`、`d7fbc3e7772648c690498714295ff669` |
| 本机范围已过期 | QUERY_DENIED | `cd1c168194314464b10bb14003c4adfb` |
| 逐一撤去 USER、APPLICATION 的范围权 | QUERY_DENIED | `fa920a264ff445ae9421a8f0b1ab95aa`、`2c8c71c6717849c8b9bcefc34df9ee1f` |
| 逐一撤去 USER、APPLICATION 的查询权 | AuthorizationDenied，打开仓储前拒绝 | `d83e2543434048e9a2146abf942cce90`、`a845a6750aa84aca9f705e22e4baa2cb` |

负例只改变进程内本机临时授权或受控请求，没有更改正式上游、开发原始绑定或 ACTIVE 数据。两个独立验证进程均读回激活事件、指针和绑定，每轮四条成功及八条拒绝分别有本机持久回执。C2 AuditPort 记录激活授权及进入服务拒绝分支的事件。成功查询和入口提前拒绝由本机运行器补充记录。DPAPI 写后读取逐项比对，第一轮含激活的 13 份回执另由新进程验证摘要。仅计 LOCAL_DEV，未宣称团队 G2、D3 或多集合原子回执。

## 5. 命令与隔离回归

模块根目录下用现有虚拟环境。首次准备由受保护串行锁下的 `upstream()`、`connect_runtime(..., enroll=True)`、`prepare(...)` 执行。后台以隐藏进程运行 `serve_candidate()`。对应运行器模式为 prepare、serve，首次执行后不要重新调用。其余实际命令如下，validate、activate 均退出 0，verify 两次退出 0。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -u -m scripts.initialization.supply_chain.local_02_runtime validate --confirm-local-development
./.venv/Scripts/python.exe -B -u -m scripts.initialization.supply_chain.local_02_runtime activate --confirm-local-development
./.venv/Scripts/python.exe -B -u -m scripts.initialization.supply_chain.local_02_runtime verify --confirm-local-development
```

Java 进程由监督器创建。下列为去除私有环境后的参数，工作目录为原受保护目录下的 05e-配置摘要，环境由 safe_java_env 提供，不能单独复制启动。

```text
java -Xmx512m -Dfile.encoding=UTF-8 -Dserver.address=127.0.0.1 -Dlogback.configurationFile=C:\ontop\log\logback.xml -Dlogging.config=C:\ontop\log\logback.xml -cp "C:\ontop\lib\*;C:\ontop\jdbc\*" it.unibz.inf.ontop.cli.Ontop
  validate -m mapping.obda -t ontology.ttl -p ontop.properties
  endpoint --port 59561 --disable-portal-page -m mapping.obda -t ontology.ttl -p ontop.properties
```

**最终隔离回归 38 个文件，收集并通过 857 项，0 失败，0 跳过，退出码 0，40.72 秒。** 既有 Starlette TestClient 弃用警告 1 项。首轮 851 通过、4 项因沙箱 TEMP 加摘要路径超长失败，改用短临时目录名。另补准备与激活重试测试时修正测试夹具的身份字段，随后全量重跑。合计新增 11 项 C1 和 30 项本机测试。隔离覆盖不同账簿资源及复合键、空表、持有和引用、撤销、权限、连接故障、漂移、SQL 约束、审计不匹配、授权回收、失败不激活、合法激活与重试、CAS、同依赖 last-good 及组合发布。没有用测试替身替代第 1–4 节真实证据。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
$tests = rg --files backend/tests | rg 'test_(b1_contract|be07_a6_service|be07_a6_contract|a5_contract|a5_mapping|d01b_publish_enable|t04_c1_a5_structure|t04_a5_publish_gate|be10_c2_contract|be10_c2_runtime|int02_abc_provider|weknora_preprod_host|preprod_c2|trusted_host|opt03_trusted_a4_fixture|abc_val_(a4_context|scenario|workbench)|be08_integration_contract|t04_b1_local_activation|t04_metadata_foundation|be06_a123_contract|be06_a123_service|be09_a4_contract|t04_local_mapping|t04_local_runtime|c1_contract|c1_metadata|b1_semantics|be09_a4_service|a5_ontop_poc|t04_c2_fact_evidence|t04_c2_verified_facts|t04_c2_result_evidence|t04_c2_fact_ports|opt04_a5_read_connection|opt04_a4_provider|a4_consumer_bundle)\.py$'
$tests.Count
./.venv/Scripts/python.exe -B -m pytest -q --tb=short -p no:cacheprovider $tests
exit $LASTEXITCODE
```

## 6. 文件、风险与恢复

Git 开工 18 项已跟踪修改、150 个未跟踪文件，原 diff 统计 1002 增 47 删。收尾 19 项已跟踪修改、154 个未跟踪文件，已跟踪合计 1032 增 47 删，包含前序工作。保留全部未提交成果，未提交、推送、清理或更换分支。

| 本轮文件 | 改动 |
| --- | --- |
| [c1_service.py](../../../backend/src/cognitive_platform/domains/c_resources/c1_service.py)、[c1_structure.py](../../../backend/src/cognitive_platform/domains/c_resources/c1_structure.py)、[c2_dependencies.py](../../../backend/src/cognitive_platform/domains/c_resources/c2_dependencies.py) | 复用精确结构检查，新增可用性端口、只读探测与 C2 通用适配。保持 05B 签名和已有消费者 |
| [local_02_runtime.py](../../../scripts/initialization/supply_chain/local_02_runtime.py)、[local_02_ontop.py](../../../scripts/initialization/supply_chain/local_02_ontop.py) | 新增 AP-04 本机装配、受保护部署及查询对账。固定业务范围只在本机装配 |
| [test_t04_c1_a5_structure.py](../../../backend/tests/contract/test_t04_c1_a5_structure.py)、[test_t04_local_runtime.py](../../../backend/tests/contract/test_t04_local_runtime.py) | 扩展原用例，新增独立本机契约测试 |
| [任务清单](../05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md)、[Index](../../00_current_project_baseline_index.md)、[README](../../../scripts/initialization/supply_chain/README.md)、[CURRENT_STATE](../../../scripts/initialization/supply_chain/CURRENT_STATE.md) 及本报告 | 同步状态、操作及风险门槛，无新增长期台账 |

- **T04-RISK-01 OPEN**。R2、AP-03、AP-04 和分域凭据依赖当前 Windows 用户及原受限目录。清理或重建前按 README 复验保全。跨账户恢复、迁移和回退未验证，不迁移、不延长证明。
- **T04-RISK-02 OPEN**。A5 最后一次上游检查到正式提交、C2 激活最后一次 _fresh 到保存状态和切换指针之间均可发生上游变化。C2 普通查询检查执行前后依赖和范围，仍无跨域原子快照。采用本机文件锁、会话检查、无其他写者确认、槽锁与预期指针 CAS。共享写入前审定撤销时效、一致性、栅栏及恢复策略并做竞争实测。
- **恢复边界**。不确定提交先核对有效授权、槽指针、状态和审计。异常退出先复查临时 grants。错绑定、端点失联或授权失效时停止，不用其他端点或自由 SQL 代偿。真实旧版回切无前置版本可测。开发授权到期后，如需恢复，由本机负责人重新确认合法授权，核验既有工件及部署身份，再按实际指针批准重新部署、验证与切换。当前单配置运行器不会用新进程静默接管旧实例。
- **后续边界**。未改 D/E/F/G、基础事实、TTL 源包、图、共享部署及公共契约。后续由 ChatGPT 根据本报告确定新任务，B2/B3/A4 优化、41 项初始化、图文及其他场景保持独立待办。
