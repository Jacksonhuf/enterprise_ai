# T04-05C B1 专业审核与 A5 最小 Mapping 发布前验证执行报告

2026-12-11 至 12-12（Asia/Shanghai） · REVIEW / READ_ONLY / CANDIDATE_VALIDATION · 本机开发环境

| 范围 | 本轮结论 |
| --- | --- |
| B1 精确包与现存状态 | `REAL_COMPONENT_VERIFIED`（真实 owning service 读回）。唯一已见版本 `supply-chain/supply-chain@1.2.0` 仍为 `CANDIDATE`，A1 `ce642777c51940fba9c8327f066ab6e2`，审核 0，A6 `NO_EVENT`。 |
| C1 → A5 班次候选 | `REAL_COMPONENT_VERIFIED`（只读验证）；`LOCAL_DEV_AUTH_VERIFIED`（本机双身份）。单一事实表候选静态校验无诊断，标识为 `PROPOSED`。 |
| A5 正式登记、审核与发布 | `NOT_RUN`。本机 A5 持久连接和对应批准未获证。正式发布额外 `BLOCKED_IMPLEMENTATION`，A5 当前直接入口未核验 B1/A6 生效门禁。 |
| B1 审核写入、A6 生效、C2/Ontop 派生/部署/激活 | `NOT_RUN`。真实只读门禁返回 `B1_APPROVAL_REQUIRED`、`ASSET_UNAVAILABLE`、`ASSET_INACTIVE`。团队 G、实际 Ontop 语义读取、E2E/GATE2 `NOT_RUN`。 |

## 1. 开工与依据

分支 `codex/t04-abc`，HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`，common dir `C:/team-project/.git`。用户提供附件与仓库副本 SHA-256 均为 `31636fe10bb9fced65190c0689f593d1c965650fc36b60d3cb131beed96392e8`。核对当前根/模块 AGENTS 与 Index、A/B V1.0、初始化总体设计、`LOCAL_HANDOFF` P2-01、CURRENT_STATE、README、CHANGELOG、工程与发布 manifest、兼容评审、05A/R1/05B 完整报告、原 T04-03 差异及 IF-006/011/012、统一 T04-04 清单。SC-01–08 继续作为当前样板，前次 334 项不计入本轮。 [任务](<../05-codex-tasks/T04-05C-B1 V1.2.0 专业审核与 A5 最小 Mapping 发布前验证.md>) · [05B 基线报告](T04-05B_C1原生结构供给与A5对接执行报告.md) · [审批材料](../02-impact-analysis/T04-05C_B1精确包审核与A5最小Mapping审批材料.md)

## 2. 技术与专业证据

- **精确包。** 真实 `B1Service.read_package` 的唯一 TTL 成员和发布文件逐字节一致；包 SHA-256 `00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b`，成员 SHA-256 `b6eb64dd188ea771f868e604fd70d7a6a18847cceb4ed9b4fd442451a4355952`。管理库和离线 L1–3 均通过，L4 无获准 SHACL，结果 `NOT_APPLICABLE`。V1.1 原文件采用 LF 统一后的 SHA-256 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`，RDF 规范摘要 `381f7268e121f01dbff15e679667ee3c38de92311213b6002d4a63b221a915b4`。比较旧图与发布图的实际三元组，增 196、删 17，既有类和属性 IRI 保留。领域／范围、BOM/供货/合同/认证、单位和时间，以及 `active_pos` 旧声明与本包 `PurchaseOrder` 新类的矛盾详见审批材料。
- **版本与引用。** `list_versions` 只返回 `1.2.0`，无下一页。对目录中的 `1.1.0 → 1.2.0` 精确比较返回 `NOT_FOUND`，因此以原 V1.1 TTL 做 RDF 差异。`outgoing` 真库返回 3 条 `UNRESOLVED`（`capacity_snapshot`、`inventory_snapshot`、`active_pos`），离线 L3 索引可见 9 个 `MODELING_OPEN`。A6 的 `history` 为空，`resolve_effective` 返回 `ASSET_UNAVAILABLE`。没有证据能据此排除其他系统中的消费者或精确引用。Exact 读取可访问候选，不能证明有效版本。 [B1 服务](../../../backend/src/cognitive_platform/domains/b_cognition/b1_service.py) · [A6 服务](../../../backend/src/cognitive_platform/domains/a_assets/a6_service.py)
- **真实资源。** 现行来源 `t04-facts-mysql@1`，资源 `t04-facts-work-center-shifts@1`，`HELD`。血缘是 `t04-erp-mysql@1` 下的 `t04-erp-work-center-shifts@1`，批次 `t04-sc-20260601-v1`。R1 已配置只读身份分别验证实例、登录、作用库与有效授权。本轮只在事实库观察 Mapping 结构，复核结果与 05B 一致。原生列均 NOT NULL，主键 `shift_id varchar(50)`，`wc_id varchar(50)`、`shift_name varchar(30)`、`start_time/end_time time(0)`（`COLUMN_TYPE` 显示 `time`）、`available_days json`。无其他唯一约束及物理 FK。
- **A5 验证。** 现有 `A5Service.validate` 和 `C1StructureReader` 用真实 B1/C1 读回校验候选 `t04-work-center-shift-name`，使用独立的内存 `Candidate` 且 A5 无持久仓储注入。原生指纹 `7c0b5f47a0497b3981b9d73d530b65e6c2c6437236ab7c12358df23f7a6df60b` 与事实资源 A5 绑定摘要 `37ecf0428a9f03eba3b645d236467b6f137db081614bb07c304ad4e3e31dde1f` 均与 05B 相符。提议内容规范 SHA-256 `97a81510f84b387899e392d1140b0a34de65ad7318e697ada5eb2a2370b0d931`。正常无诊断；错用 `start_time` 返回 `TYPE_MISMATCH`；错误资源修订返回 `C1_VERSION_MISMATCH`；缺任一主体授权均在连接仓储前拒绝。旧 `RelationStructure` 摘要精确兼容由隔离测试复验。
- **独立数据预期。** 使用 `t04r1_facts_ro` 在只读会话对唯一班次表执行 `COUNT(*)` 和按 `shift_id` 排序的 `SELECT shift_id,shift_name ... LIMIT 100`。实际 5 行、键均唯一。按行存 `[shift_id,shift_name]` 列表，使用 `initialize.json_bytes` 规范化（UTF-8 JSON，终止换行），SHA-256 `a1e881baaecc31cd87bb85f7059c34f4aa826aa7d402e4e19932672e025c9776`。名单、命名空间选项和独立预期见审批材料。没有进行 Ontop 查询。

## 3. 真实门禁与后续实施范围

| 阶段 | 实现、阻塞及后续最小范围（需另批） |
| --- | --- |
| B1 专业审核 | `B1Service.record_review` 经 `b1.review` 授权并持锁追加 `b1_review`。本机 R1 B1 账号对审核表只有 SELECT，DEV_ONLY 当前无批准的专业审核授权。`authoring_rest.py` 在当前版本提供导入/版本/浏览/比较等入口，本轮未发现已接的专业审核写路由。后续优先复用 owning service，由经批准的开发装配调用，限定精确包及专业主体；按最小范围批准 `b1_review INSERT`。若需补专业授权证据读取，候选文件 `b1_service.py`/`b1_mysql.py`（B1 owning 证据）及本机受信装配；不从其他模块直接读写私表。 |
| A6 生效 | A6 `B1LifecycleAdapter` 先验证有效技术证据和最新 `APPROVED`，再验证 `ReviewClaim` 的 `ALLOW` 与可信引用。R1 A6 仅 SELECT，需批准 `a6_asset_lifecycle_event INSERT`、`a6.activate` 与获权 verifier，本机 runner 当前未装配专业来源。历史预生产 verifier 强依赖批准文件与私表查证，只作为参考。现行 A6 追加和 CAS 足够，候选本机装配、`a6_service.py` 的现有接口与目标验证测试。回退经 `deactivate`，仅在可证明的旧精确版本兼容时复激活。 |
| A5 持久登记、审核、发布 | 正式 Repository 已实现，`build_abc_providers` 需要 `AbcConnections.a5`。R1 六个核验账号无 A5 持久授权，本机验证用 `A5Service(None, ...)`。未见可用 A5 owning 持久读取主体，现有 ID/修订、发布代、消费者和旧指针未知。后续按获准账号先查重，后授 `a5_mapping`、`a5_mapping_revision` 的必要 SELECT/INSERT、`a5_mapping.current_revision` 的必要 UPDATE；发布阶段另按 `a5_mapping_formal` 最小 INSERT/CAS UPDATE，组合路径才需要 `a5_publish_operation` 的必要权利。业务批准、登记及发布分开。A5 直接发布未查 A6，组合路径会先发布再经 C2 拒绝。本轮状态 `BLOCKED_IMPLEMENTATION`。推荐下一任务限定 `a5_service.py`（独立发布前 A1/A6/审核核验）、相关本机装配或 `abc_provider.py` 的可选绑定、相应契约测试；若采用独立入口，必须同时关掉实际绕经原方法的授权路径。 |
| C2/Ontop | `PublicDependencies.observe` 真库只读调用返回 `ASSET_INACTIVE`，发生在 A5 发布读取和编译前。现行路径要求 A6 有效、发布代、精确 B1 审核与摘要、结构绑定、C1 `UpstreamReadiness.resource` 的可用性证明，单来源和安全凭据。`C2Service.prepare_runtime_config` 后接 `export_candidate`、可信部署、`validate_runtime_config` 和 `activate_runtime_config`。激活要求确认、expected current、绑定范围证据、审计回执和 CAS。R1 未装配相关本机 C2 账号或端口，C1 原生结构读取不等于 READY。后续候选范围为本机装配与各现有 C2/部署/ACL 连接配置、`c2_dependencies.py` 及现有 C2 入口的定向契约/集成验证，生产源码仅在具体准入缺口另批后变更。没有运行 C2 持久方法。 |

实机调用 `B1LifecycleAdapter.read_approval`（只读）得到 `B1_APPROVAL_REQUIRED`。隔离 A6 测试验证假批准、错摘要/审核证明、失去权限及并发拒绝。隔离 `test_formal_release_is_independent_of_saved_revisions` 以 `reviews=[]` 的 B1 仓储成功发布 Mapping，确证缺失的 A5 门禁。隔离 `test_validation_failure_is_published_not_enabled_and_retry_does_not_prepare_again` 验证发布但未启用和重读。C2 隔离用例验证未发布、依赖变化、旧配置及启用指针。上述隔离测试使用替身与临时环境，未写真实状态。 [A5 服务](../../../backend/src/cognitive_platform/domains/a_assets/a5_service.py) · [A5 仓储](../../../backend/src/cognitive_platform/domains/a_assets/a5_mysql.py) · [组合发布](../../../backend/src/cognitive_platform/a5_publish_enable.py) · [C2 依赖](../../../backend/src/cognitive_platform/domains/c_resources/c2_dependencies.py) · [C2 生命周期](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py)

预生产旧读取器及发布指针保持原路径。换用含原生证据的 `StructureReader` 会改变新快照绑定摘要，不能用新算法重释旧快照。后续应先读真实旧 Mapping 修订/代，选择保持旧读取器直到审定切换，或用新摘要重验并发布新修订。候选失败沿已有 A5 `revoke` /重新发布及 C2 对兼容旧配置的 last good 流程，不能回切没有证据的旧版本。正式环境接口和团队部署不在本轮。

## 4. 可复现验证与 Git

在模块根使用 Python 3.13.8、R1 ACL 保护配置和原 MySQL 8.4.11。初始和收尾 `verify` 核对 owning 状态，收尾不调用 `apply`。以下前两段针对已有真库和包读取，最后 Pytest 为隔离定向回归。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path + [IO.Path]::PathSeparator + (Get-Location).Path
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_dev verify --confirm-local-development
./.venv/Scripts/python.exe -B .venv/t04-05c-semantic-diff.py
./.venv/Scripts/python.exe -B .venv/t04-05c-verify.py
./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider backend/tests/unit/test_b1_semantics.py backend/tests/contract/test_b1_contract.py backend/tests/contract/test_authoring_rest.py backend/tests/unit/test_be07_a6_service.py backend/tests/contract/test_be07_a6_contract.py backend/tests/contract/test_t04_c1_a5_structure.py backend/tests/contract/test_a5_contract.py backend/tests/contract/test_d01b_publish_enable.py backend/tests/contract/test_be10_c2_contract.py backend/tests/unit/test_be10_c2_runtime.py
```

| 验证 | 实际结果 |
| --- | --- |
| R1 `verify` | 初始及收尾均退出 0。六个账号验证既有授权，B1 摘要、0 审核、A6 `NO_EVENT` 及两库 C1 修订 1 一致。 |
| 精确语义差异 | 退出 0。首次直接执行忽略目录脚本时因未把模块根加入 `PYTHONPATH` 退出 1，修正启动环境后通过，代码和模型未修改。 |
| 真库候选/门禁/独立事实核验 | 退出 0。47 个实际连接。ISO 观测 `2026-12-11T15:46:54.008674+00:00`（本机时区 23:46:54），目标绑定均与 05B 一致。 |
| 定向 Pytest | 收集并通过 198，失败 0、跳过 0，退出 0。有 1 项既有 Starlette TestClient 弃用警告。无新增测试、无真实外部服务或真实持久变更。 |

本机脚本及证据保留在 Git 忽略的 `.venv` 下。`t04-05c-evidence.json` SHA-256 `69edffc53f1e046051ffee42c2901b79db0b36f02a935c52a527d8cc057e0b0f`，`t04-05c-semantic-diff.json` SHA-256 `daddc638b7bfa5b08b76c538db5deb1812779b27185e424e2c9451d1b6085947`。脚本使用现有安全装配和只读连接，输出不含秘密。SC-05 涉及的精确候选解析、SC-06 的类型/复合键通用回归、SC-08 的授权与版本负例已经验证，其他场景没有作为本轮验收。

本轮 Git 新增审批材料与本报告两份 Markdown。开工、结束完整状态保存在 `.venv/t04-05c-git-start.txt` 与 `.venv/t04-05c-git-end.txt`。`git diff --check` 与两份未跟踪文档空白检查通过。保存原有未提交成果。未改生产或测试源码、TTL、配置、权限、图、事实及管理资产，未重新初始化、派生 Ontop、执行正式写入、提交或推送。

## 5. 需审批后才能实施

AP-01 需指定专业审核主体并决定是否接受已记录的开放语义。AP-02 必须在有可核验精确审核后决定本机 A6 生效。AP-03 需分别授权查重、登记、专业审批与发布，以及确认 A5 门禁修复和实例 IRI 命名空间。AP-04 需在前置权限、C1 readiness、部署/范围/审计证据及回退方案齐备后单独批准。本报告完成审批准备，所有发布动作仍 `NOT_RUN`。 [AP-01–04 选择及回退](../02-impact-analysis/T04-05C_B1精确包审核与A5最小Mapping审批材料.md)
