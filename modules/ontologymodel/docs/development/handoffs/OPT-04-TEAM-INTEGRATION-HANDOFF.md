# OPT-04 团队联调统一交接

更新于 **2026-12-04（北京时间）** · OPT-04-08 V3 · **团队集成分支的 A/B/C 离线回归通过，正式宿主与联合验收待办。**

## 1. 目的与适用范围

这是 A/B/C 与 D/E/F/G 开展 OPT-01 至 OPT-04 联调的唯一现行入口。适用于稳定资产选择、精准引用、发布、受控关系查询和审计回执。历史实施和测试报告作为证据保留。正式设计、模块责任和 Issue 分类以原基线为准。

| 核查对象 | 本次实查结果 |
| --- | --- |
| V-FIX 交付来源 | 基线 `8d752299cc3bbaa89ec62d9e024cc131369363dc`，两次 OPT-02/03 提交及四项 OPT-04 工作树成果封装为 16 文件。原补丁 SHA-256 为 `f468b9ca5d79d93977232ad86736634dc4a664a7fad09566368b78b59ab533a9`。 |
| 团队集成分支 | `Jacksonhuf/enterprise_ai` 的 `codex/opt-04-abc-sync` 基于正式 `main` 的 `4a32b63bb6e31d0884f6eade7c000177d820b749`。本文件随团队集成提交等待人工审核。 |
| 正式部署与联合验收 | 部署 SHA、运行配置、HTTPS、正式 G1/G2 与 D/E/F/G 联合验收仍为 `NOT_RUN` 或 `NOT_VERIFIED`。 |

[项目基线索引](../../../docs/00_current_project_baseline_index.md) · [架构 V0.3](../../../docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md)

## 2. A/B/C 当前可消费的能力

原交付报告记录 V-FIX 和原基线补丁副本各通过 672 项离线测试。OPT-04-08 V3 以当前团队 main 为基底独立复跑，并保留主线现有 A1 Seed 接口和测试。

| 能力 | 交付与证据 | 团队现在如何使用 |
| --- | --- | --- |
| INT-02 组件工厂与可信接线 | V-FIX 的 `build_abc_providers`、`compose_api`、`TrustedHttpRuntime.a4_evidence` 和默认 503 保护。OPT-04-04 记录完整离线回归 672 项通过，其中 134 项定向回归通过 | D/E 使用同进程夹具开发共用解析和查询适配，宿主通过端口注入逐请求可信 evidence |
| A4 Discover / SUMMARY / STANDARD / Exact | Canonical 已登记于真实 MySQL。历史进程内夹具 13 项符合预期。OPT-04-03 真实回环 TCP + MySQL 诊断 15 项符合预期，其中 7 项 HTTP 200。身份和审批采用本地测试权威 | 可按下文固定三元组做受控验证。团队 HTTPS、正式 G1 策略、真实撤权及联合发布为 `NOT_RUN` |
| A4 Bundle 和 EXECUTION_CONTEXT | `get_context_bundle` 有 V-FIX 同进程契约证据。Canonical 的 EXECUTION_CONTEXT 当前为 `NOT_READY`，缺正式执行引用和依赖证明 | Bundle 可用于契约开发。发布或执行须独立验证相关动作、版本和 Scope |
| A5 普通关联 | OPT-04-06 以真实 MySQL 和独立 TCP 验证 A5 `outgoing()` 与 A4 STANDARD / Exact 一致，19 项观测符合预期。业务正例曾为 `VISIBLE_ONLY`；测试边撤回后读回为空。受控数据库拒绝时为 `UNAVAILABLE` | 复用 A5 公开服务及现有 INT-02 只读连接。团队须自行签认正式宿主、受信身份、范围和连接配置 |
| C1/A5/B1/A6 与 C2 QueryProvider | `PublicDependencies.observe` 经各域公开接口解析来源、技术 Mapping 和正式有效依赖。OPT-01 在独立 `customer/places` 数据上记录真实 Ontop、一跳查询、SQL 范围下推及测试回执。历史 r3 已 `INVALIDATED`，活动指针为空，回环 Ontop 已停止 | 可复用 C2 接口及拒绝契约。团队查询必须准备当前 ACTIVE ConfigRef、真实 Scope 和独立部署，OPT-04-07 采购独立夹具已有查询、撤销与 SQL 下推证据，共享环境仍待签认 |

[INT-02](../../../contracts/INT-02_abc_provider_composition_contract.md) · [A5 真实验收](#4-a4a5-当前状态与调整方向)

### OPT-04-08 V3 集成与测试

原补丁的 12 个无重叠路径进入过滤补丁，其中四个配套文件只调整了可信 Seed 的导入路径。另对 4 个重叠路径作如下处理。

| 主线已有路径（相对 A/B/C 模块） | 处理结果 |
| --- | --- |
| `scripts/seeds/__init__.py` | 仅有包说明文字差异，保留主线。 |
| `scripts/seeds/a1_minimum.py` | 保留主线可配置 CLI 和构造接口。独立审批、分域连接、租约、撤权和续跑进入 `a1_minimum_trusted.py`，供正式宿主接线。 |
| `backend/tests/unit/test_a1_minimum_seed.py` | 保留主线 8 项回归。V-FIX 的拒绝、授权校验和恢复测试进入 `test_a1_minimum_seed_trusted.py`。 |
| `docs/development/A1_minimum_asset_seed.md` | 保留主线操作说明，追加可信宿主入口与验证范围。 |

有效补丁共 15 个路径，SHA-256 为 `5f807511a787e77740a54ee950d50cf0408ad82be1fcefb8d544d893b42ff06a`。团队 Worktree 的定向及公开契约测试 228 项通过，原交付范围 672 项通过，含主线 Seed 回归的完整范围 680 项通过。每批均有 1 条既有 TestClient 弃用告警。首轮 Windows 既有 CRLF 检出造成摘要验证失败，恢复同一 Git 内容的 LF 检出后复跑通过。真实 MySQL 写入门控保持关闭。

实际集成文件（仓库根目录相对路径）。

- `.gitattributes`
- `modules/ontologymodel/backend/src/cognitive_platform/abc_provider.py`
- `modules/ontologymodel/backend/src/cognitive_platform/composition.py`
- `modules/ontologymodel/backend/tests/contract/test_a1_minimum_seed_a4.py`
- `modules/ontologymodel/backend/tests/contract/test_opt03_trusted_a4_fixture.py`
- `modules/ontologymodel/backend/tests/fixtures/a1_seed.py`
- `modules/ontologymodel/backend/tests/integration/test_a1_minimum_seed_mysql.py`
- `modules/ontologymodel/backend/tests/unit/test_a1_seed_mysql.py`
- `modules/ontologymodel/contracts/INT-02_abc_provider_composition_contract.md`
- `modules/ontologymodel/scripts/seeds/a1_seed_mysql.py`
- `modules/ontologymodel/backend/tests/contract/test_opt04_a4_provider.py`
- `modules/ontologymodel/backend/tests/contract/test_opt04_a5_read_connection.py`
- `modules/ontologymodel/scripts/seeds/a1_minimum_trusted.py`
- `modules/ontologymodel/backend/tests/unit/test_a1_minimum_seed_trusted.py`
- `modules/ontologymodel/docs/development/A1_minimum_asset_seed.md`

## 3. Canonical Fixture

| 字段 | 交付值 |
| --- | --- |
| 逻辑标识 | `OPT04-A-CANONICAL` |
| A1 Asset ID | `a6674928482a4b249ebf1afa739c94ba` |
| B1 package version | `1.0.0` |
| B1 package digest | `22aff4d623a1dcb7a79a05e6c899a81a4e6b8b757eeb4c681776f3430bc5cfa3` |
| A6 activation revision | `1` |
| Tenant | `opt04a-fixture-north` |
| 状态 | `EFFECTIVE`，OPT-04-07 在独立 MySQL 只读复核 |
| 专业引用 | `a1/ref/B1/MODEL/opt04-a-validation/order-reference` |
| 元数据库 | `abc_issue_fix_meta`，MySQL 8.4.11，实例 `f81673cb-c2d0-11f1-a7b7-2ceafc278d1d` |

F/G 选择并保存 `asset_id`。D/E 以同一 ID 读取 STANDARD，并用精确版本、包摘要、A6 修订再次验证。旧 OPT-02 的另一资产只作历史回归对照。SHA-256 TTL 文件摘要与 B1 package digest 分别保留，Exact 使用后者。此资产作为可复验的只读基准。关联正例用独立获批的同租户测试边和端点。

```http
GET /api/a4/assets
GET /api/a4/assets/a6674928482a4b249ebf1afa739c94ba/context?level=STANDARD
GET /api/a4/assets/a6674928482a4b249ebf1afa739c94ba/context?level=STANDARD&version=1.0.0&digest=22aff4d623a1dcb7a79a05e6c899a81a4e6b8b757eeb4c681776f3430bc5cfa3&activation_revision=1
```

使用获批宿主的可信身份和受众匹配的委托。进程内样本的运行标记是 `IN_PROCESS_TEST_FIXTURE`。回环 TCP 另有真实网络和 MySQL 证据，两类测试使用本地测试权威。Context 200 只证明当次受控读取。正式 G1 策略、引用校验与执行授权分别签认。 [Exact 契约](../../../contracts/BE-12_a4_asset_discovery_contract.md#L37)

## 4. A4/A5 当前状态与调整方向

- **A4 可读边界。** 当前可验证 Canonical 的授权目录与精确读取。无权、错租户、过期或精确版本不符按契约返回隐藏语义（Context 404），未装配或服务不可用为 503。选定 A4 为来源后，消费层应关闭当前路径，不回退旧目录。
- **A5 真实结果。** OPT-04-04 的 1141/1142 与 `UNAVAILABLE` 为历史阻塞。OPT-04-06 确认当时元数据库缺可复用的限权普通关联读连接，按授权创建回环四列 SELECT 账号 `opt04_a5_assoc_reader@127.0.0.1`，另用最小权限写账号完成单边操作，结束锁定写账号。两项专用生效资产同属 `opt04a-fixture-north`，源 `561aa692f9e14ca3b176115656ede497`，目标 `56102487b1144c149db83188b3728e19`，均为 B1 `1.0.0`、A6 修订 1。
- **调用和终态。** A4 经 `A4Service._links → SearchSources.read_direct → AssociationService.outgoing(evidence, asset_id, limit=8, target_access=...)` 获取关联，A4 只访问公开 A5 服务。用同一受信 evidence 对照 A5 outgoing 与 A4 STANDARD 或 Exact，正例保持 A5 端点和目标可见性一致。边 `4562e47868903bdc6ce2192a8003be7975ab6153a9cdcb66a425a181a041f288` 已撤回，当前不再可见。需要新的正例时另行授权新的测试边或端点。未复用域读连接时复现 503，复用经校验的连接后 STANDARD 179 ms、Exact 174 ms。正式宿主仍待签认既有 A5 服务、最小权限身份、连接复用、TLS 和真实 G1。 [A5 公开接口](../../../backend/src/cognitive_platform/domains/a_assets/a5_associations.py#L118)

A5 普通关联和 C2 的 A5 技术 Mapping 是两条证据链。前者只生成可见关系投影。后者由 A5 管理 Mapping 修订，C2 负责受控运行配置及查询验证。

## 5. 已解决的问题及证据

| Issue/主题 | 已完成范围 | 证据及待验范围 |
| --- | --- | --- |
| #240 · 组件供给 | 完成 INT-02 工厂、显式可信装配和本地 C2 受控查询验证 | OPT-01 独立真实验收、OPT-04 本地 Provider 回归。正式 D2 消费与团队配置待验 |
| #374 · 缺生效资产 | 交付审批与分域连接由可信宿主注入的 A1 Seed。OPT-02 的本地首个样本和 OPT-04 Canonical 分别已有实测证据 | 团队环境需审批登记、绑定候选并通过正式 A4 读回同一资产和确切版本。 [A1 操作说明](../A1_minimum_asset_seed.md) |
| #372 · A4 宿主接缝 | V-FIX 的受信装配、缺证据与故障关闭已实现，本地回环可以承载当前测试样本 | 受控测试权威的证据。正式 IdP/G1/HTTPS 和撤销待验 |
| OPT-04-04 / 06 · A5 普通关联 | OPT-04-04 完成只读连接装配。OPT-04-06 完成真实 MySQL 正例、双身份裁剪、故障关闭与撤回 | 本地受控宿主验收通过。正式宿主尚未验收，本地测试证据不授予团队读取资格。 [A5 历史证据](#4-a4a5-当前状态与调整方向) |
| #367、#378 | A/B/C 已提供 Canonical Exact、契约及本地证据 | D/E/F/G 修复与团队端到端验收仍开放 |

## 6. 四类原有根因与未关闭问题

沿用 B00-02 根因矩阵和 MASTER 的原有四类。`BASELINE_DEVIATION` 表示已确认架构偏差，`INTEGRATION_GAP` 表示欠缺接线或联合证据，`OPEN_DESIGN` 表示待责任方签认。

### OPT-01 统一装配与跨模块能力供给

**#240 / D2-C2 · `INTEGRATION_GAP`。** 当前主线 `d2.dispatch` 经 `resolver.c2()` 使用 mock 或 HTTP 适配，Go G1 源码仍含固定 `scope-east-42` 分支。团队须签认正式 D2 QueryProvider 接线与 G1 动态范围。正式运行配置未核实。

**责任和修改。** D 从结构化任务构造规范 `QueryRequest`，使用当前 ACTIVE `ConfigRef`、当次 evidence 和每个 C2 调用独立 `call_id`。C2 经 C1 和 A5 公开服务解析实际来源及 Mapping，核验 Scope 并将其下推。G1 交付可执行的主体和行范围。E 将同一次服务调用的依赖绑定传给各 D 步骤。
**验收。** 正例、授权空集、互斥范围、过期或撤销 Scope、失效配置、C1/A5 漂移和 Ontop 故障。对照 SQL 实际源/目标约束、`call_id`、`config.ref`、`scope_ref` 和 D3/G2 回执。 [D2](../../../../../ontoexec/app/d2.py#L54) · [团队授权适配](../../../../../ontoexec/app/fg_api.py#L367) · [C2 契约](../../../contracts/BE-10_c2_runtime_provider_contract.md) · [架构 §6–8](../../../docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md)

### OPT-02 认知资产初始化、登记及生效

**#374 与联调数据 · `INTEGRATION_GAP`。** 基线由 A1 分配稳定标识，B1 持有包内容及审核，A6 持有生效修订，A4 提供授权发现。Canonical 在 V-FIX Meta 库的真实生效读回已完成。团队尚未签认该实例、该资产和候选绑定。采购事实计划的两个表、五个计划主键已做只读核查，目标批次仍为 0 + 0。

**责任和修改。** A/B/C 确认资产、版本及候选，宿主和环境方签认目标环境。D/E、G1、C2 证明实际查询边界和状态解释，环境及数据负责人在确认隔离后决定事实写入窗口与账号。
**验收。** 同一资产能在批准环境读回相同三元组并有跨租户拒绝。独立事实批次需另验按实际查询范围的完全和部分入库，精确匹配五键并保存写入回执。

### OPT-03 可信身份、授权及正式宿主

**#372 与 #367 的身份/目录阶段 · `INTEGRATION_GAP` 和 `BASELINE_DEVIATION`。** 历史检查发现 A4 故障后目录与详情回退。当前主线在 `catalogMode() == "abc"` 时，目录和 Context 直接返回 A4 结果，目录测试已覆盖不回退。F/G 仍需在正式配置下核对目录/详情失败语义、逐请求调用者与 G1 资源授权，并验证发布。正式 #199 宿主拓扑、委托受众与签发接线仍有 `OPEN_DESIGN`。

**责任和修改。** F/G 传递受信调用者证据，按同一来源选择及获取资产，保留 A4 的拒绝或不可用语义。G1 按真实租户、资产、用户和委托分别配置发现、Context、引用及执行授权，替换旧白名单规则。宿主/运维签认版本、路由、HTTPS、审批权威和真实撤销，A/B/C 提供受保护 A4 与候选装配。
**验收。** A4 正式登录/委托、两租户、撤权、过期、403/404 与故障关闭，核对首屏和游标；对照旧场景。 [F/G 目录](../../../../../backend/platform/internal/platform/api/server.go#L955) · [G1 旧策略](../../../../../backend/platform/internal/platform/api/server.go#L264) · [原 #367 证据](https://github.com/Jacksonhuf/enterprise_ai/issues/367)

### OPT-04 跨域资产引用、版本及上下文消费契约

**#378 和 #367 的引用/发布阶段 · `BASELINE_DEVIATION` / `INTEGRATION_GAP`。** 当前主线的 `_assets_context_request` 仍用 `asset_context_items` 和固定 `v1`，`validate_references` 独立查 `FG_ASSET_CATALOG`。历史 Canonical 探测得到 Context 不可用与 `BLOCKED / VERSION_INCOMPATIBLE`，正式环境需要复验。
**责任和修改。** D/E 的 `/internal/v1/assets/context` 与 `/internal/v1/references/validate` 共用一个可信 A4 Resolver，校验实际返回资产 ID、版本、摘要和修订。F/G 持久保存稳定 ID，取得 Context 后独立发起发布引用检查。G1 分别核验 `asset.context.read` 和 `reference.validate`。E 在调用初始解析并固定有效依赖，各 D 步骤共享同一快照，并保存实际依赖。兼容签发、登记、撤销及运行中变化仍为 `OPEN_DESIGN`，由 E/D、A/B/C 和 G3 按既有版本契约签认。
**验收。** 使用一个 Canonical ID 跑选择、保存、Context、Exact、发布，并校验 E 的实际依赖证据。变更 digest、版本、修订、租户或权限，模拟 A4 故障，均不得得到 PASS。 [D/E Context](../../../../../ontoexec/app/fg_api.py#L642) · [引用版本检查](../../../../../ontoexec/app/fg_support.py#L1007) · [E 依赖构造](../../../../../ontoexec/app/e.py#L347)

**D3/G2 证据与持久回执 · `INTEGRATION_GAP`。** 团队 D3 有本地证据，`direct_completion_events` 发出生产者 D，G2 接收分支只接受 E 和符合限制的 G，D 在持久化前被拒。现有 GET 回执实现查询 G 镜像。D 的部分 TCP 测试使用自带接收器。固定租户 42 的写入/回执键若用于正式多租户构成 `BASELINE_DEVIATION`。
**责任和修改。** D3 提供真实执行证据、可信生产者身份和关联键。G2 确认 D 生产者的接收、幂等、持久化、回执读取及租户隔离；生产者绑定和跨跳字段由 D/G2 按正式契约签认。A/B/C 提供 C2 实际配置、Scope 引用和调用线索。
**验收。** 实际 D 执行触发 G2 写入与可检索回执。覆盖相同事件重送、异内容冲突、越权、数据库故障、重启读回，以及 `event_id/execution_id`、G1 决策、C2 `call_id` 与实际版本对账。 [D3 记录](../../../../../ontoexec/app/d3.py#L111) · [D 生产者](../../../../../ontoexec/app/fg_events.py#L256) · [G2 接收](../../../../../backend/platform/internal/platform/api/server.go#L1215) · [回执读取](../../../../../backend/platform/internal/platform/api/delivery_receipt.go#L8)

## 7. D/E/F/G 开发与联调分工

| 模块 | 模块自行交付 | 与 A/B/C 的对接 |
| --- | --- | --- |
| D | 共用可信 Resolver；改造 D2 正式分派；保留实际 G1 Scope、C2 调用和 D3 执行证据；投递持久审计事件 | 接收 A4 Exact 与 C2 QueryProvider，核对当前活动配置和返回版本 |
| E | 共用 D/E Resolver；发布前做引用校验；解析一次有效依赖快照并贯穿固定步骤；输出实际版本与证据 | 使用 A4/A6 精确引用与 A/B/C 的兼容证据端口。兼容权威未签认前，对未核实版本按契约关闭 |
| F | 按 A4 选择和保存稳定 ID，转发可信调用者，修正目录/详情回退和发布流程 | 与 A/B/C 验证相同 ID、目录来源、Context 和失效语义 |
| G | G1 真实身份、委托、授权签发与撤销、可执行 Scope；G2 接收 D 并持久回执；G3 参与兼容证明责任签认 | 向可信宿主提供策略、候选、拒绝和审计契约；供应方复核自身域权限和版本 |

正式环境下，历史场景用的 mock、直读 SQLite 及绕过 D/Scope 的 E 固定步骤不能被配置成目标执行路径。演示回归可独立保留。

## 8. 跨模块调用约定

1. 宿主调用 `build_abc_providers(...)` 创建提供方。HTTP 门面由 `compose_api(providers, trusted_runtime)` 挂载。可信 evidence 来自逐请求 IdP/G1，禁止客户端自报候选范围、主体或运行证明。
2. Python 侧用 `providers.a4.discover(evidence, query)`、`providers.a4.get_context(evidence, asset_id, level=ContextLevel.STANDARD, exact=ExactReference(...))` 或 `get_context_bundle`。F/G 使用正式保护的 A4 HTTP 路由。D/E 从实际响应保存 `asset.asset_id`、`asset.version.package_version`、`asset.version.activation_revision` 和 `professional.package_digest`。现有引用封套无法表示完整绑定时，由双方签认字段映射及服务端绑定。
3. D/E 经 `providers.c2_status(evidence, runtime_key)` 取得 ACTIVE `ref`，再调用 `providers.c2_query.execute_semantic_query(evidence, QueryRequest(config=status.ref, call_id=..., query=...))`。使用受控结构化 IR，G1 的 ScopeAuthority 提供有效期内的源和目标范围。保留 C2 现行错误及空结果语义，故障路径禁止 SQL 回退。
4. 联验回执附实际部署 SHA、资产三元组、脱敏主体及范围、请求/跟踪 ID、G1 决策、C2 call_id/ConfigRef、D/E 执行 ID、G2 事件 ID 与持久回执。具体字段变更先完成契约签认。

[INT-02 契约](../../../contracts/INT-02_abc_provider_composition_contract.md)

## 9. 数据集 OPT04-DE-ORDER-001

**独立夹具验收已通过。** C1 数据源 `opt04-07-procurement@1`，资源 `abc-purchase-orders@1` 和 `abc-inventory-inbound@1`。A5 技术 Mapping `opt04-07-po-inbound@1` 绑定专用 B1 `opt04-07-fixture/purchase-receipt@1.0.0`，A6 修订 1。验收资产为 `92efb5baf9f748939281eed4005e094f`，配置 r1，digest `bec355507b91fc3e4deb7804695996696c7ff16760b9cc4dd959d20e8b3e9b70`，终态 `INVALIDATED / MAPPING_UNAVAILABLE`，活动指针为空。接口见 [BE-10 C2 契约](../../../contracts/BE-10_c2_runtime_provider_contract.md)。团队部署时重新取 ACTIVE 引用。

OPT-04-07 使用独立的真实 Ontop 和 MySQL 验证两个互斥子范围、源及目标 SQL 下推、错误摘要、Scope 撤销、C1 漂移与 A5 撤销。按五键读取订购和入库数量并核对来源、物料及状态，结果为 **100 − (60 + 40) = 0** 和 **100 − 40 = 60**。缺行或未授权的入库不能按已收零笔计算。

**共享环境仍为计划批次。** 以下主键和数量已在隔离夹具逐行读回。共享库仅执行只读核查，五键和关联引用 0 命中。共享表定义为在途/预计入库，真实已收口径由业务负责人签认。

数据库 `cognitive_platform_data`，目标实例 UUID `f81673cb-c2d0-11f1-a7b7-2ceafc278d1d`。计划写入 2 条 `purchase_orders`、3 条 `inventory_inbound`。正式写入 **未执行**。OPT-04-07 以精确主键只读核查，实际命中数均为 0。

| 计划订单 po_id | 计划入库 inbound_id 及数量 | 计划验收结果 |
| --- | --- | --- |
| `opt04a-de-r001-po-001` | `opt04a-de-r001-in-001` 为 60，`opt04a-de-r001-in-002` 为 40 | 订购 100，已收 100，未收 0 |
| `opt04a-de-r001-po-002` | `opt04a-de-r001-in-003` 为 40 | 订购 100，已收 40，未收 60 |

两表均没有物理 `tenant_id` 或 `dataset_id` 列。使用 Manifest 中的确切主键、物料/供应商键和入库 `source_type=PO`、`source_id=po_id` 界定归属。数据库已有状态值与计划的 `Received/PartiallyReceived` 口径需由业务查询负责人验证。D/E、G1 和 C2 应先提供实际消费路径的允许及拒绝证据、源/目标 Scope 和下推约束。环境/数据负责人核对表结构、关联约束、键冲突和专用两表 SELECT/INSERT 账号后，才可在批准窗口运行 Seed。记录精确主键、行数、SHA-256、写入及读回回执。

## 10. 权限、租户与隔离

- **六个月只读授权为 `PENDING`。** 需要可核验的 G1/正式授权权威按测试租户、资产和只读动作签发，并保存授权凭证、期限及撤销回执。OPT-04-06 对新资产使用本地短期读 evidence 并实测独立撤销，和 B1 历史审核证明、已关闭的临时写权限分别记录。既往 Canonical 本地测试截止时间为北京时间 2026-12-05 12:15:19.225385。禁止直接改本地到期字段。
- **A4/A5 权限分别核验。** A4 关联读取按根、目标、边范围判 `a4.associations.read`；目标还需候选、发现和 A123/A6 专业可见性。A5 `a5.association.read` 按源、目标和关联 ID 判权。使用同租户、独立获批的测试关系，A5 写入只经 A5 正式接口。
- **Scope 必须落到执行。** 资产可见性、服务发布授权、查询行范围、执行和审计权限各自有独立检查。验证委托中用户与应用/Agent 双方访问范围，以及跨租户准确拒绝。元数据、业务事实及历史 C2 隔离库按各自归属使用。 [A4 权限契约](../../../contracts/BE-09_a4_discovery_context_contract.md#L28)

## 11. 联合验收清单

- [ ] **版本与环境。** 宿主/运维签认各组件部署 SHA、URL/TLS、元数据和事实实例，以及授权、撤销、审计接线。
- [ ] **正式 A4。** 用真实用户与委托执行 Discover、STANDARD、Exact。核对 Canonical ID/版本/digest/A6 修订，覆盖两租户、撤权、过期、版本不匹配和上游故障。
- [ ] **#378 与 #367。** 共享 Resolver 和 F/G 修订接通后，同一资产经选择、保存、Context、Exact、引用校验与发布。复测拒绝、不可用、撤权、旧场景和 E 固定依赖快照。
- [x] **A5 本地真实关联。** MySQL 和独立 TCP 的 outgoing/Context 对账、权限裁剪、故障关闭和撤回已通过。 [A5 历史证据](#4-a4a5-当前状态与调整方向)
- [ ] **A5 正式宿主。** 签认正式 G1 与 A5 读取身份，在批准测试范围重跑上述场景并取团队回执。
- [x] **采购本地供给。** 真实 MySQL、Ontop、INT-02 对账及失败关闭通过。隔离夹具已结束，配置已撤销。
- [ ] **D2/C2 团队运行。** 激活获批的 C1/A5/C2 运行依赖，验证实际 Scope 下推、越权及拒绝。当采购批次准许写入时，再核对全收/部分收及五个确切键。
- [ ] **D3/G2。** 同一实际执行产生持久审计与可读回执。测试幂等、篡改冲突、跨租户、重启和关联键完整性。

正式验收为 `NOT_RUN`。各责任模块在统一回执中记录实际运行证据。

## 12. 当前阻塞和下一步

| 阻塞 | 下一步和责任 |
| --- | --- |
| 正式宿主与六个月测试读权 | 宿主/运维和 G1 确认路由、版本、委托、签发及撤销。A/B/C 配合交付 Canonical 和正式接线 |
| A5 正式接线 | A/B/C 已完成本地真实供给。正式宿主、A5 服务/环境负责人验证现有服务和最小权限身份可复用，签认连接复用、故障关闭和实际回执。旧测试边留作撤回证据 |
| D/E Resolver 和 F/G 来源、策略及发布 | D/E、F/G 可并行使用本分支的契约夹具。G1 实施正式资产动作，以同一资产签认发布和故障关闭。 |
| 事实批次和实际 Scope | D/E、G1、C2 先证明查询隔离与状态口径；数据环境负责人确认启用窗口和最小写入身份。采购和入库 Seed 当前暂停 |
| D/G2 回执 | D3 与 G2 先对齐生产者认证、租户、事件键和回执契约，再做真实投递、查询和重启验收 |

## 13. 证据索引与后续维护

- OPT-02 Seed 的正式接口、测试条件和 A4 读回见 [A1 最小资产种子工具](../A1_minimum_asset_seed.md)。对应团队需求见 [ISSUE-014 仓库记录](../../../../../docs/issues/ISSUE-014-a1-asset-seeding.md)。
- OPT-04 的复验数据、输入和历史结果见本文件 §3 至 §5 和 §9。接口定义与团队已归档背景见 [INT-02 契约](../../../contracts/INT-02_abc_provider_composition_contract.md)、[C2 契约](../../../contracts/BE-10_c2_runtime_provider_contract.md)和 [#240 既有装配记录](../reports/INT-02-STEP02-ISSUE240-ABC-PROVIDER-REPORT.md)。
- 后续联调结果更新在本文件。追加日期、部署 SHA、责任人、范围和可复查回执，区分离线测试、隔离组件试验、正式环境验证与联合验收。#366 和 #371 保持独立跟踪。

## 14. 同事 Codex 启动提示

> 以本文件为当前交接入口，先查自己负责的 Issue 和团队最新 main，只修改本模块的公开接缝。按 §6–§11 选择本模块的验收项，复用实际 A4、C2 和 G1/G2 契约。分别记录源码、离线测试、团队环境和联合验收证据，回执注明提交 SHA、环境、身份、范围及失败语义。真实数据写入与签发由各自负责人批准。
