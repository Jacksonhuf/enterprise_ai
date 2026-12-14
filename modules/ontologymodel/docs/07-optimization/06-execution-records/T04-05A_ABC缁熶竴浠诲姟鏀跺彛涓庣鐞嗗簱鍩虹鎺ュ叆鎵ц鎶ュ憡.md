# T04-05A ABC 统一任务收口与管理库基础接入执行报告

2026-12-11（Asia/Shanghai） · 执行依据为附件 1 v1.1，附件 2 用于交接背景。

| 本轮范围 | 状态 | 证据 |
| --- | --- | --- |
| A · 现场收口 | `INTERNAL_IMPLEMENTED` | 已核对原始设计、审批、证据及工件。LOCAL-02 与 P2/X 并入原 T04-04，第 6 节为当前待办入口。 |
| B · 管理库基础接入 | 物理结构 `REAL_COMPONENT_VERIFIED`，正式服务接入 `BLOCKED` | 授权管理员以只读事务复核目标实例、29 表、166 列、19 个 CHECK 以及主外键。未找到可复用的最小权限域账号和受信 G 绑定。A1/A6/B1/C1 正式服务读回及真实越权验证 `NOT_RUN`。 |
| C · B1/C1 最小准入 | 离线 `CANDIDATE`，真实登记 `BLOCKED` | 精确工件 dry-run 和隔离环境的 owning service 候选登记/读回、双身份拒绝已通过。现场正式存量、登记回执和生效 `NOT_RUN`。 |

## 1. 原始依据及统一路线

核对根/模块 AGENTS、平台正式索引和业务 V1.2／产品 V1.1／架构与工程参考 V0.3，以及模块 A/B V1.0。核对初始化总体设计 V1.0、授权规则 V1.0、LOCAL-01 原报告及验收 JSON、LOCAL-02 原任务、原 T04-03/04 与 IF-001–013、LOCAL_HANDOFF、CURRENT_STATE、README、CHANGELOG、两份 manifest 和 LOCAL-01 的批准、结构差异及清理候选。附件 1 与仓库任务单的 SHA-256 均为 `2cebd40540aa65690425bb6fa6eb6420a8b3288652d0595e5424c667160585ca`。 [任务单](../05-codex-tasks/T04-05A-ABC统一任务收口与管理库基础接入.md) · [模块 A/B 基线](../target-design/target-design-index.md) · [初始化设计](../../../scripts/initialization/supply_chain/T04_ABC基础数据与B知识资产初始化需求及详细设计_v1.0.md) · [原环境授权](../05-codex-tasks/T04_开发环境与测试数据持续授权规则_v1.0.md) · [LOCAL-01 审批](../../../scripts/initialization/supply_chain/validation/LOCAL-01_APPROVAL.md)

| 本机原任务 | 归并后的责任和出口 |
| --- | --- |
| L02-01 | T04-05A 负责管理库与 B1/C1 最小准入。原 04C/04H/04I 承接 C1 原生结构及 A5 衔接。 |
| L02-02 | 04C/04H/04I 承接 A5 正式 Mapping、C1 受控图读取、C2/Ontop 派生、激活和回退。 |
| L02-03 | 04B/04D 负责 B2 专业能力和类型；04E/04F/04I 负责 A4/B3、局部与公共依赖、41 项可支持资产对账。 |
| L02-04 | 04C-1/C-2/C-3B/04I 承接来源和 FactPorts；04G/04I 承接真实 D/E/F/G、D3/G2 和验收。 |
| P2-01 | 04C/04I。C1/A5/宿主提供获权、版本化的原生结构及快照证据。 |
| P2-02 | 04H。C1/A5/图所有者提供受权图资源、方向、深度、数量、完整性和版本证明。 |
| P2-03 | 04B 负责精确专业定义与审核来源，04C-1/C-2/C-3B 负责消费。共同观察、独立覆盖、结果同粒度和精确版本由正式来源签发。 |
| P2-04 | 04C 承接 C2/C1/部署侧 Ontop 有界逐集合读；04C-3B 集成真实 FactPorts。 |
| P2-05 | 04B/04D 负责 B2.4/2.5 类型、审核、存储和版本；04E 承接 A4 投影，需用的 A1 兼容及迁移另审。 |
| P2-06 | 04E/04F。A4/B/消费者沿 Discover、Context、Bundle v1 核验精确、局部、公共依赖、环和预算。 |
| X-01（LOCAL_HANDOFF 的 GX） | 04G/04I。D 校验受控任务、实际状态与证据；E 仅核验确有依赖的既有固定步骤；F/前端验证 A4 与动态调用；G/D3 验双身份、撤权、整包持久回执和获权回读。 |

04A/04A-R1 保留历史离线验收，04B、04C-1/C-2 及 04C-3B-R1 保留已实现的内部成果。真实 `reviewed_results`、来源独立覆盖、真实 `FactPorts.resolve/read/record`、真实消费者及 GATE2 待依赖和审批。IF-012 增补本轮实际授权依赖，其他接口台账保留既有内容。O-B03–06、B2.4/2.5 专业与持久化、OTD 口径及 CR-03 政策保持 OPEN。 [统一任务清单](../05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md) · [原 LOCAL-02](../05-codex-tasks/T04_ABC_LOCAL-02_平台通用能力及知识初始化任务.md) · [LOCAL_HANDOFF](../../../scripts/initialization/supply_chain/validation/LOCAL_HANDOFF.md) · [IF 台账](../02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)

SC-01–08 为唯一当前供应链业务验收基准。SC-05 覆盖获权发现与上下文/局部依赖，SC-06 覆盖不依赖供应链固定输入的通用性，SC-08 覆盖双身份、撤权、版本及证据。原 A01–A14、MR/RR/BR3/KG、稳定错误和 v1 序列化与摘要继续回归。 [固定场景](../../../scripts/initialization/supply_chain/scenarios/scenarios.json) · [独立 Oracle](../../../scripts/initialization/supply_chain/scenarios/oracle.json)

## 2. 管理库核验与正式装配

- **历史读回。** LOCAL-01 `VERIFIED/PASS` 记录 MySQL 8.4.11、`127.0.0.1:3306`、实例 UUID SHA-256 前缀 `6b9d0cbbf615`。`ontology_demo_database` 为模拟业务源（31 表/392 行），`cognitive_platform_data` 为选择性运行事实（11 表/226 行），`cognitive_platform_metadata` 为统一管理库（17 个既有迁移、29 表、166 列、19 个 CHECK 及主外键）。专用 `manufacturing-neo4j` 的 `neo4j` 库为选择性图投影（137 节点/227 关系）。本轮直接引用原装载与恢复证据。 [原执行报告](T04_ABC_LOCAL-01_本机初始化执行报告.md) · [原验收 JSON](T04_ABC_LOCAL-01_已验证证据.json)
- **首轮环境检查。** `127.0.0.1:3306/7474/7687` 的 TCP 连接成功，文档中的受信宿主端口 `18082` 未见可达。当前进程未配置 `MYSQL_*` 或 `TRUSTED_HOST_*` 所需值，模块与仓库根均无 `.env`。LOCAL-01 一次性本机对话框提供装载身份，其产物只记非秘密证据。续核结果见第 6 节。
- **源码复用。** `build_abc_providers` 已为 A1/A6/B1/C1 装配正式 MySQL Repository 和 owning service，宿主传入连接工厂、身份和策略。`compose_api` 复用现有 A1/B1 HTTP 契约，A6/C1 所需专业读口可由 owning service 调用。默认宿主失败关闭。仓库内 WeKnora 预生产适配器采用现有只读账号和精确策略，要求已有 A1 资产，并且不给本轮专业写入授予权限。服从现行 G1 校验，保持默认装配与共享宿主原样。 [配置](../../../backend/src/cognitive_platform/config.py) · [ABC 装配](../../../backend/src/cognitive_platform/abc_provider.py) · [受信宿主](../../../backend/src/cognitive_platform/trusted_host.py) · [预生产实现](../../../backend/src/cognitive_platform/weknora_preprod_host.py)
- **本轮增量。** `local_02_foundation` 默认比对 LOCAL-01 发布清单及 22 个工件，只输出候选。显式 `verify-management` 在本机安全终端使用 MySQL 密码隐藏入口，核验回环、UUID 前缀、端口、大小写、目标库及 `CURRENT_USER()`，在只读事务复用原结构校验器核对表、列类型、CHECK 与主外键。结果区分结构和 owning service。凭据引用仍由宿主/本机批准配置负责，本轮没有创建账号、配置或授权。 [工具](../../../scripts/initialization/supply_chain/local_02_foundation.py)

## 3. 候选对账及登记准入

| 候选 | 可复核证据 | 写入前的阻塞与最小动作 |
| --- | --- | --- |
| B1 `supply-chain/supply-chain@1.2.0` | TTL 成员摘要 `b6eb64dd188ea771f868e604fd70d7a6a18847cceb4ed9b4fd442451a4355952`，包摘要 `00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b`。1494 triples，40 类、76 对象属性、163 数据属性，L1–3 通过，L4 不适用。保留原有类及属性 IRI。`Item` 统一物料身份，成品与组件角色允许重叠。 | 用 `B1Service.catalog/list_versions/read_package` 核对实际模型、既有 V1.1、V1.2.0 摘要与批准所覆盖的精确版本，用 A1 查询既有绑定。相同摘要复用，同 ID 异内容停止。只有已获权主体才调用正式候选导入和 A1 绑定；有独立专业审核与明确生效批准后才走 A6。正式 ID、审批、登记回执和读回当前均无现场证据。 |
| C1 关系 `facts.work_center_shifts` | 清单定位 `cognitive_platform_data.work_center_shifts`，主键 `shift_id`，前置来源 `erp.work_center_shifts`，`HELD`。 | 以获准精确 ID 调用 `get_source/get_resource` 对账。须有事实只读凭据引用、获准的来源 ID/revision 和原生结构观察。本轮无实际 ID、revision、凭据引用或回执。 |
| C1 图 `graph.supply-chain` | 只选 `T04SupplyChain` 图资源。发布包物理 database 槽为空，LOCAL-01 证据确认专用 `manufacturing-neo4j` 的 `neo4j`。资源清单声明 17 个来源，实际 C1 来源引用待对账。 | 独立图只读身份，实际来源资源、观察批次及范围齐备后才以 owning service 登记。现有 `register_resource` 校验关联真实存在，不能省略已声明来源凑齐登记。无实际 ID、revision、凭据引用、回执或真实图读取。 |

写入分支再次对账身份、范围、版本、摘要与现有精确 ID。B1 通过内建版本冲突保护，C1 已有内容走按 ID 读取并对账，候选登记成功后再从 owning service 读回。重复请求以同一批准 ID 与内容复用。同 ID 异内容或缺回执停止，由域责任人按已批准版本及撤回路径处理。本轮阶段结束于离线准入，没有数据库或图写入。 [B1 兼容评审](../../../scripts/initialization/supply_chain/ontology/REVIEW.md) · [C1 资源清单](../../../scripts/initialization/supply_chain/package/metadata/resources.json)

### 本轮涉及的兼容性

选定事实表继续用 `shift_id`。`shift_name` 从 `VARCHAR(50)` 收窄至 `VARCHAR(30)`，后续 C1 原生读取应核对新类型，当前实际原生结构读回 `NOT_RUN`。Go/ONTOEXEC 的 A4/C2 真实部署消费 `NOT_RUN`。工件按字节比对，UTF-8 TTL 与包摘要匹配。旧场景型用例继续作为隔离回归，其固定数值仅属历史证据。

## 4. 测试、改动和 Git

模块根使用 `.venv/Scripts/python.exe`（3.13.8），`PYTHONPATH` 指向 `backend/src`。离线命令如下。

```powershell
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.initialize check --output scripts/initialization/supply_chain/package
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_foundation dry-run
./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider scripts/initialization/supply_chain/validation
./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider backend/tests/contract/test_t04_metadata_foundation.py backend/tests/contract/test_authoring_rest.py backend/tests/contract/test_b1_contract.py backend/tests/contract/test_c1_contract.py backend/tests/contract/test_a5_contract.py backend/tests/contract/test_be07_a6_contract.py backend/tests/contract/test_int02_abc_provider.py backend/tests/contract/test_a4_consumer_bundle.py backend/tests/contract/test_t04_metric_contract.py backend/tests/contract/test_t04_c2_result_evidence.py backend/tests/contract/test_t04_c2_verified_facts.py backend/tests/contract/test_t04_c2_fact_ports.py
```

两条检查命令均退出 `0`，包清单 SHA-256 为 `3d49ed209c43e513714be3bc9615c130562a9b6390facaf9d68c4d5080826125`。初始化验证 20 通过，契约 289 通过（既有 282、新增 7），均无失败或跳过，退出 `0`。两组 pytest 各有一条既有 Starlette TestClient 弃用告警。新契约覆盖默认离线、非交互拒绝、不同实例/端口/大小写/库/账号提前拒绝。相关旧用例输入与断言原样保留。真实组件授权集成、候选登记重试读回、真实消费者、E2E/GATE2 均 `NOT_RUN`。未运行历史 seed、真实环境装载/恢复或迁移，未触及历史库、`romantic_dijkstra`、ONTOEXEC 旧订单/SQLite 样板与现有配置指针。

本轮增量为 `scripts/initialization/supply_chain/local_02_foundation.py`、`backend/tests/contract/test_t04_metadata_foundation.py`、原 T04-04、IF 台账、ABC 模块索引、初始化 README/CHANGELOG/CURRENT_STATE 和本报告，共九个文件。任务原文和两份 manifest 均保持相同。平台根索引和正式基线未修改，若要提供统一入口，可在正式基线修订时补模块索引引用。

分支 `codex/t04-abc`，HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`，Git common dir `C:/team-project/.git`。开工 Git 状态为 7 个已修改跟踪文件、124 个未跟踪文件。结束仅增加本轮 3 个未跟踪文件项，原有文件项均保留。完整 `git status --short --branch --untracked-files=all` 本机快照归入忽略目录 `.venv/t04-05a-git-start.txt` 和 `.venv/t04-05a-git-end.txt`。现有跟踪差异及本轮涉及的未跟踪文件完成 Git 空白检查。所有成果保持未提交。

## 5. 下一步选择

优先解除 B/C 准入阻塞，再进入 A5/C1 最小结构、正式 Mapping 及最小 C1/C2 读取。

| 可行方案 | 最小范围、成本及风险 |
| --- | --- |
| 复用已批准的本机受信绑定（推荐） | 由环境/G 所有者在本机安全入口提供正式管理库域账号、已有真实主体及准确的 A1/A6/B1/C1 资源授权。先以只读工具核验结构，再用正式服务读回存在或缺失、有权和越权；候选写入用各域最小角色。范围限 Git 忽略的本机配置与 `test_t04_metadata_foundation.py` 真实验证。无共享宿主改动，成本最低，依赖可用的授权绑定。 |
| 批准新的本机受信适配绑定 | 如果现有入口确实无法重用，先由 G 和部署所有者明确身份验证、撤权、精确授权与审计责任。ABC 侧最小评审范围为 `abc_provider.py`/`composition.py` 的显式本机装配，以及定向契约和真实集成验证。新增 G 契约、改变共享宿主或共享权限扩大需要独立批准。维护及安全评审成本较高。 |

确认点为本机可复用的 G 受信配置/域服务账号，以及是否已有覆盖 B1 V1.2.0 上述精确包摘要的业务审核和生效批准。未批准生效时可在获权后先验证候选登记。后续 C1/A5 原生结构接口最小输入包括获权 C1 资源 ID 与精确 revision、物理对象及限定范围；输出包括对象类型、列/原生类型/可空、主/唯一/外键、注释、观察时间/时效、结构摘要，图扩展另加数据库、投影批次、标签/边、方向及预算。预计由 `c1_service.py` 及 C1 专业适配器供给，`a5_service.py` 复用 `StructureReader` 消费，配套契约和真实组件测试。此处保留候选设计及跨模块审批。

## 6. 续核本机账号与隔离配置链路（2026-12-11）

**管理库真实结构。** 用户许可后复用本机 MySQL 登录配置 `opt0203_admin`。MySQL 8.4.11 认证为 `root@localhost`，当前 database 为 `cognitive_platform_metadata`，UUID SHA-256 前缀 `6b9d0cbbf615`、端口 `3306`、大小写模式 `1` 均匹配。通过 MySQL 原生客户端 `START TRANSACTION READ ONLY` 运行结构校验器的读取语句，29 张 InnoDB 表、166 列的顺序/类型、19 个 CHECK 及主外键与现有 17 个迁移定义一致。未执行迁移、写入或权限变更。

**账号与 G 入口。** 已保存的 MySQL 登录配置只有管理员项。目标库直接库、表、列授权均无记录，匹配目标的通配库授权、角色边和强制角色也均无记录。查到一个非系统、非 root 的全局数据权限账号，权限范围超过本轮域角色所需。可识别的 A1/A6/B1/C1 旧 `abcval` 账号处于锁定状态。环境变量、项目本地配置、Windows 已保存凭据目标和本机运行容器均未提供可复用的本机 ABC/G 绑定，文档中的 18082 端口未开放。管理员用于取得上述结构和权限元数据，真实服务授权仍 `NOT_RUN`。

**开发路径。** 复用已有 ABC-VAL 隔离身份、策略与内存存储，从后端直接调用 owning service。两项新增测试基于 `t04-supply-chain 1.0.0` 发布包，分别覆盖 B1 V1.2.0 精确导入、版本冲突、重复复用及 A1 绑定/A6 状态读回，以及 C1 最小关系和图候选、来源关联、读回及缺少应用授权时拒绝。测试使用双身份并调用现有 G1 判定，正式策略与数据库没有变更。 `test_t04_metadata_foundation.py` 9 项通过。`test_authoring_rest.py`、`test_c1_contract.py`、`test_be07_a6_contract.py`、`test_int02_abc_provider.py` 及 `test_abc_val_{workbench,scenario,a4_context}.py` 共 104 项通过。两组均退出 0，无失败或跳过。旧 ABC-VAL 只作为既有链路回归，当前候选证据以两项新测试为准。

**正式接入所需本机准备。** 在本机安全存储中注入指向 `127.0.0.1:3306/cognitive_platform_metadata` 的 A1/A6/B1/C1 域连接账号，按 owning service 的必要操作分配权限；事实和图读取使用独立只读账号及非秘密凭据引用。宿主需要可核验本机开发用户与 Application/Agent、能判定允许与越权的 G1 策略，以及 B1 精确版本和 C1 精确 ID 范围内的候选登记授权。可复用获准的现有 G 入口。开发环境若需在同事的 G 服务未就绪时联真实 MySQL，最小决策是批准一个显式的开发专用受信绑定，以真实开发主体与限定策略实现现有 G1 接口，同时采用开发专用账号及隔离存储。该绑定的真实身份来源及环境隔离须在写入前确定。正式候选登记、真实 G 拒绝与跨模块端到端仍待此条件。
