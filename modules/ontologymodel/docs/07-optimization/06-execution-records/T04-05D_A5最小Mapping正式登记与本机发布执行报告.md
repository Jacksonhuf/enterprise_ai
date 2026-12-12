# T04-05D A5 最小 Mapping 正式登记与本机发布执行报告

2026-12-12（Asia/Shanghai）｜工作树 `C:/enterprise-cognitive-platform`｜模块 `modules/ontologymodel`｜分支 `codex/t04-abc`｜HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`｜Git common dir `C:/team-project/.git`

**AP-03 已达到 `LOCAL_REAL_VERIFIED`。** 本机 A5 管理库现有一项班次 Mapping，修订 1、发布代 1、状态 `PUBLISHED`。已回收临时写权限，关闭执行进程后重新连接读回正式指针、精确快照、审批证据和下游派生输入。AP-04 与真实 C2/Ontop 运行 `NOT_RUN`。

## 1. 存量查重与指针实测

| 时点 | A5 目录及精确候选 | 正式指针 |
| --- | --- | --- |
| 开工与登记前 | 目录 0 个 ID，`list` 无匹配，`get` 返回 `NOT_FOUND` | `get_formal_revision` 返回 `None` |
| 登记后 | `t04-work-center-shift-name` 修订 1，登记时间 14:40:05.635050 | `None` |
| 本机专业批准后 | 精确候选摘要、结构与修订一致 | `None`，按 A5 首次发布契约传入预期代 0 |
| 独立发布后 | 仍为同一修订 1 | `PUBLISHED`，修订 1、代 1 |
| 新进程复验 | 目录共 1 个 ID，精确快照与登记主体一致 | `a5.release.t04-work-center-shift-name.1`，正式指针与有效修订一致 |

`A5Service.list` 要求显式提供 1–32 个 ID。为排除相同用途的其他 ID，本机 A5 目录提供者先经 A5 专用只读连接查询标识列。限定单 Mapping 的复验入口遇到其他 ID 会停止，待确认额外读取范围后再查重。内容、修订和指针经 A5 owning service 读取。所有业务写入分别经过一次 `A5Service.create` 和一次 `A5Service.publish`。本轮无旧正式指针，未使用 revise、组合发布或撤销。正式指针表没有发布时间字段，登记时间与审批时间均取自各自证据。 [A5 服务](../../../backend/src/cognitive_platform/domains/a_assets/a5_service.py) · [A5 仓储](../../../backend/src/cognitive_platform/domains/a_assets/a5_mysql.py) · [本机装配](../../../scripts/initialization/supply_chain/local_02_mapping.py)

## 2. 精确依赖和候选核验

| 对象 | 本机服务读回与对账 |
| --- | --- |
| B1 / A1 | `supply-chain/supply-chain@1.2.0`，绑定 `ce642777c51940fba9c8327f066ab6e2` |
| B1 SHA-256 | 包 `00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b`，TTL 成员 `b6eb64dd188ea771f868e604fd70d7a6a18847cceb4ed9b4fd442451a4355952` |
| AP-01 / AP-02 | 发布前后专业审核 1 条、修订 1 `APPROVED`，A6 事件 1 条、修订 1 `EFFECTIVE`。B1 技术字段仍为 `CANDIDATE`。R2 证明引用 `local.r2.06320b808ee943969cab550989f6ce01`，经 LocalReviewer、B1LifecycleAdapter 和 EffectiveVersions 复核通过 |
| C1 | `t04-facts-mysql@1` / `t04-facts-work-center-shifts@1`，`HELD`，物理对象 `cognitive_platform_data.work_center_shifts`，原 ERP 资源仅作血缘 |
| C1 原生指纹 | `7c0b5f47a0497b3981b9d73d530b65e6c2c6437236ab7c12358df23f7a6df60b` |
| A5 结构绑定 | `37ecf0428a9f03eba3b645d236467b6f137db081614bb07c304ad4e3e31dde1f` |
| A5 候选 | `T04 ShiftDef name preflight`，`RELATIONAL`，1 项资源、2 项映射，`validate` 无诊断 |
| 规范候选 SHA-256 | `97a81510f84b387899e392d1140b0a34de65ad7318e697ada5eb2a2370b0d931`，05C 审批 JSON、运行器构造值与持久化读回一致 |
| CLASS `shift` | `urn:enterprise-cognitive-platform:supply-chain#ShiftDef`，实际主键 `shift_id`，模板 `https://example.invalid/t04/supply-chain/ShiftDef/{shift_id}`，仅限本机演示 |
| DATA_PROPERTY `shift-name` | `urn:enterprise-cognitive-platform:supply-chain#shift_name`，subject 为 `shift`，列 `shift_name`，`string / IDENTITY` |

独立事实预期通过既有只读事实账号定列查询，按 `shift_id` 排序。5 行、5 个唯一键 `SHIFT-WC-N1`、`SHIFT-WC-N2`、`SHIFT-WC-N3`、`SHIFT-WC-S1`、`SHIFT-WC-S2`。使用初始化工程 `json_bytes` 对键与名称对生成带末尾换行的 UTF-8 JSON，SHA-256 为 `a1e881baaecc31cd87bb85f7059c34f4aa826aa7d402e4e19932672e025c9776`，与 05C 一致。后续需由 AP-04 对语义查询独立对账。 [05C 审批材料](../02-impact-analysis/T04-05C_B1精确包审核与A5最小Mapping审批材料.md) · [R2 执行报告](T04-05C-R2_B1专业审核与A6本机生效执行报告.md)

## 3. 本机专业批准与正式发布

本次用户消息授权 AP-03 的登记和发布，明确接受 example.invalid 模板。完成登记并回收登记权限后，用户在原 Windows 会话中通过独立对话框确认本人作为 Mapping 专业批准人、受信应用、实际候选与本机串行操作范围。开发 USER 与 APPLICATION 沿用 R2 登记，受保护授权记录绑定主体摘要、实例、A1、B1 包及审核、A6、C1 版本、原生指纹、结构、模板、实际 ID、修订和预期发布代。登记主体与当前双身份匹配。

- 独立专业批准为 `APPROVED`，脱敏引用 `local.ap03.211a5aec…31fa`，确认时间 2026-12-12 14:42:10.624273。操作窗口截至当日 15:12:10.624273，证明至 2027-12-12 14:42:10.624273，可通过本机撤销标记提前撤销。R2 证明有独立期限。每次复验均需两套证据有效。
- 正式发布引用为 `a5.release.t04-work-center-shift-name.1`，由 A5 根据 Mapping ID 与实际代返回。专业批准保存在本机 DPAPI 外部证据中，适用范围为本机开发。本轮没有新增全平台审批类型或改变共享宿主。
- 发布使用 R1 统一门禁，传入实际修订、预期代 0、候选摘要和预期 A1。门禁复核 B1 当前审核、精确有效版本、成员内容、C1 结构及双身份，A5 事务通过首代唯一键 CAS 建立指针。发布进程退出后，独立的新进程验证 `get_effective_revision` 和 `derivation_input` 返回同一快照、1 项关系和 1 个 TTL 成员。 [R1 统一门禁](T04-05C-R1_A5发布门禁完善执行报告.md)

## 4. A5 持久连接和权限回收

已核对原 R1 六域配置、管理库表级授权及精确账号。现场没有合适的已登记 A5 域连接，三张目标表原有表级授权主体数为 0。通过已有本机管理入口创建专用回环账号 `t04r1_a5@127.0.0.1`。锁定状态下生成随机口令，受保护保存后授予只读并启用。凭据和批准分别由 Windows DPAPI CurrentUser 保护，存放在 Git 忽略的原受限目录。两份文件分别核实当前用户所有、其他允许访问主体数为 0。原六个域账号及 R2 证明保持独立。

目标为 `127.0.0.1:3306/cognitive_platform_metadata`，实例 UUID 摘要前缀 `6b9d0cbbf615`。连接逐次核对完整 UUID、库名、回环账号、端口与当前角色 `NONE`。三张表的列和类型与 LOCAL-01 已复用迁移一致。管理员用于身份准备、会话和权限核验及授权回收，业务通过各自服务和分域账号执行。

| 阶段 | a5_mapping | a5_mapping_revision | a5_mapping_formal |
| --- | --- | --- | --- |
| 开工新账号基线 | SELECT | SELECT | SELECT |
| 登记期间 | SELECT、INSERT | SELECT、INSERT | SELECT |
| 登记回收、专业批准 | SELECT | SELECT | SELECT |
| 首次发布期间 | SELECT | SELECT | SELECT、INSERT |
| 发布回收、新进程复核 | SELECT | SELECT | SELECT |

除连接级 USAGE 外，以上为完整授权。按仓储实际新建路径，登记与首次发布均无需 UPDATE。组合操作表无授权。运行器验证临时授权与原集合的精确差异，结束后逐项回收并核对基线。双身份的 create 与 publish 按阶段单独开放。登记后、正式发布前后及新进程中分别测试仅 USER、仅 APPLICATION 获权，两种调用均在打开 A5 仓储连接前被拒绝。每次拒绝后复查指针和代，发布前指针为空，发布后保持修订 1、代 1。此为本机真实开发授权验证，团队 G 联调未运行。

## 5. 测试与实际入口

工作目录为模块根目录，使用现有虚拟环境。R2 verify 与 05B structure 成功，随后用本机模块 `setup(prepare=True)` 准备账号及只读查重。依次执行 `local_02_mapping` 的 `preflight`、`apply --phase register`、`approve`、`apply --phase publish`、`verify`，均带 `--confirm-local-development`，退出码均为 0。复验仅需以下命令。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_activation verify --confirm-local-development
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_mapping verify --confirm-local-development
```

**最终隔离回归 25 个文件，517 项通过，0 失败，0 跳过，退出码 0。** 首轮 514 项通过，补充历史发布复用、提交回执丢失及权限漂移测试后全量重跑。本轮新增 30 项。既有 Starlette TestClient 依赖弃用提示 1 条。范围包括 A1、B1、A6、候选与正式门禁、双身份、不同模型及复合键、错版本及资源、结构漂移、撤销、CAS 竞争、组合发布恢复、临时权限回收和 C2 独立检查。隔离契约使用替身，真库证据见第 1–4 节。 [新增测试](../../../backend/tests/contract/test_t04_local_mapping.py)

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
$tests = rg --files backend/tests | rg 'test_(b1_contract|be07_a6_service|be07_a6_contract|a5_contract|a5_mapping|d01b_publish_enable|t04_c1_a5_structure|t04_a5_publish_gate|be10_c2_contract|be10_c2_runtime|int02_abc_provider|weknora_preprod_host|preprod_c2|trusted_host|opt03_trusted_a4_fixture|abc_val_(a4_context|scenario|workbench)|be08_integration_contract|t04_b1_local_activation|t04_metadata_foundation|be06_a123_contract|be06_a123_service|be09_a4_contract|t04_local_mapping)\.py$'
$tests.Count
./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider $tests
exit $LASTEXITCODE
```

## 6. 恢复边界、文件与后续事项

本机采用受保护目录文件锁、相关数据库会话检查、用户确认无其他写者和 A5 CAS。跨域最终依赖检查到提交之间仍有时间窗口。遇不确定提交时先读回候选和正式状态，禁止盲重试。相同有效发布只读复用，已撤销、内容不符、额外目录 ID 或批准失效时停止。进程异常退出应先检查账号有效 grants，按授权范围收回残留临时 INSERT，再复核历史及审批文件。已有发布如需撤销应单独授权，现场没有旧正式指针可回切。专业批准到期或撤销将阻止本机批准复验，已有 A5 历史记录由其原有生命周期管理。

新增本机运行器、专用测试及本报告。对 [原开发连接](../../../scripts/initialization/supply_chain/local_02_dev.py) 做窄调整，允许 A5 子类复用原账号和表结构核验。同步 [模块 Index](../../00_current_project_baseline_index.md)、[统一任务清单](../05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md)、[当前状态](../../../scripts/initialization/supply_chain/CURRENT_STATE.md) 和 [复验说明](../../../scripts/initialization/supply_chain/README.md)。开工与收尾均有 18 项已跟踪修改，未跟踪文件从 146 个增至 149 个。完整状态逐项比较仅新增 [本机运行器](../../../scripts/initialization/supply_chain/local_02_mapping.py)、[契约测试](../../../backend/tests/contract/test_t04_local_mapping.py) 和本报告。其余五个更新文件在开工时已存在未提交成果。`git diff --check`、三个新增文件的空白检查和本报告链接核验均通过。未提交或推送。

**AP-04 待授权。** 后续先核实 C1 资源可用性证明、C2 运行仓储和独立授权，接入受信的 Ontop 部署绑定、只读事实凭据、确认与审计回执，再从正式 Mapping 派生、验证和激活，按明确的五键范围验收语义查询及越权拒绝。本轮仅验证到 A5 输入可读，未执行 C2 或 Ontop 实际运行操作。团队发布、真实 FactPorts、图资源、41 项知识与全场景 E2E 均留待后续。
