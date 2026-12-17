# T04-06A｜ABC 团队仓同步与集成合并执行报告

2026-12-13（Asia/Shanghai） · [任务原件](../05-codex-tasks/T04-06A_ABC团队仓同步与集成合并任务.md) · [05O 固定交付](./T04-05O_ABC优化最终收口与正式工程基线交付执行报告.md) · [IF 台账](../02-impact-analysis/T04-03_接口变更与跨模块协作台账.md)

**集成候选待审。** 团队 `main` 已安全快进，独立分支已完成本地三方合并并解决全部 Git 冲突；相对团队 tip 的 230 个路径与批准清单一致，主回归 1289 通过、4 跳过。**B2 执行就绪语义存在可复现的跨端差异**，不能据此开放共享调用。本轮没有创建合并提交、推送、发布 Issue/PR、部署或初始化数据。

## 1. 两处工作树与三方基点

| 角色 | 实际引用 / SHA | 核验结果 |
|---|---|---|
| 团队主工作树 `C:/team-project` | `main`，上游 `origin/main`，起点 `c11ce5a25dc8ae0fb907132214564c50cba29a6c` | Fetch 后本地独有 0、落后 33；本地与远端共同祖先即起点，允许快进 |
| 定向 Fetch 快照 | `4567f3695782b569e5f8ae5c42ba383122570522` | Fetch 时 `FETCH_HEAD = origin/main`；快进后 `main = origin/main = MERGE_HEAD`。仅代表这次 Fetch 的快照 |
| 专项工作树 `C:/enterprise-cognitive-platform` | `codex/t04-abc`，无上游，`457fb050ef09e9d317f443d296065a6a92c7b535` | 单亲提交，原分支及对象保留；未改写历史，是专项回退基准 |
| ABC 与团队唯一共同祖先 | `864aaa7da24b1bcc665bca649336354cd75dcd06` | 即 ABC 父提交；左右独有提交数为 1 / 95。非重复交付 |
| 当前集成工作树 | 原专项工作树切换至 `codex/t04-abc-integration`，无上游 | `HEAD` 仍为 ABC，`MERGE_HEAD` 为团队 tip；未来父序 ABC、团队。**尚无集成 SHA**，单独检出当前 HEAD 不含本次合并 |

两处顶层与目录相符，共享 `C:/team-project/.git`，专项 Git 目录为其 `worktrees/team-project6`；`origin` 为 `github.com/Jacksonhuf/enterprise_ai`。两处开工均无跟踪或暂存改动，无进行中的合并、变基或拣选。核过 `git worktree list` 的 10 条登记，未清理、变更其他工作树或新建工作树。两份 AGENTS 的适用约束一致。使用根与模块索引、业务 V1.2、产品 V1.1、技术与交接 V0.3、架构第 15 章、05N/O、成果导航、初始化说明和 IF 台账；未将示例或候选视为已签接口。

1. `git -C C:/team-project fetch origin main`；核对两端分支、上游、精确 SHA、`merge-base --is-ancestor` 和待更新的 128 个路径。团队 5 个未跟踪文件、183 个忽略文件无同名或父子路径碰撞。执行 `git -C C:/team-project merge --ff-only --no-autostash --no-overwrite-ignore --no-stat 4567f3695782b569e5f8ae5c42ba383122570522`，退出 0。188 个原文件前后哈希一致，跟踪区干净；包括根 T04-00A/B、`docs/development/` 下两个 HTML 和一份试点报告，均留在原处。
2. 专项侧受保护范围为根 `docs/07-optimization/06-execution-records/` 中的 T04-01、模块 `05-codex-tasks/` 中的 06A 任务书和忽略目录 `modules/ontologymodel/.venv/`。两份未跟踪原件哈希不变，任务书与下载件 SHA-256 均为 `5c816b7b388a9f35f62b56f7aa71e1974c81cea882f30c1187049742bdc473f6`。合并路径无碰撞；忽略文件前后均 18988 项，仅统计路径，未读私有证明、复制凭据或更改 ACL。没有对运行实例作完整性或存活性背书。
3. 确认分支名未占用后执行 `git switch --no-track -c codex/t04-abc-integration 457fb050ef09e9d317f443d296065a6a92c7b535`，再执行 `git -c merge.renames=true -c rerere.enabled=false merge --no-ff --no-commit --no-autostash --no-overwrite-ignore 4567f3695782b569e5f8ae5c42ba383122570522`。退出 1 为下述单文件冲突。仅对 §2 所列三份本方处理文件执行定向 `git add --`。没有整侧覆盖、自动暂存用户文件或操作数据库。

## 2. 三方审查与实际处理

共同祖先至 ABC：230 文件，+53001/−178；至团队：266 文件，+19319/−7564。按 `git log`、`git diff -M --name-status` 核对，未发现改名冲突。团队增量为 `backend` 151、`ontoexec` 56、`docs` 16、`frontend` 14、`scripts` 9、`deployment` 7、ABC 6、`.github` 3、`contracts` 2、`.gitignore` 和 `Makefile` 各 1。**交集仅 `abc_provider.py`**。团队未同期修改三份正式根基线、ABC 迁移或专业定义，没有修订号或 DDL 编号冲突。

团队 ABC 的两笔提交为 `1c12a217`（#424 的 A4 投影维护、宿主、测试和操作说明）和 `0f0654e1`（ABC-VAL 种子采用 LF 摘要）。`weknora_preprod_host.py`、`test_a1_minimum_seed.py`、`test_weknora_preprod_host.py`、`docs/development/trusted_host.md`、`scripts/poc/abc_val/scenario.py` 均与团队 tip 完全一致。#424 的既有预生产复验属于旧资产和旧部署，不能替代本候选的真实联调。

本轮人工修改均在 `modules/ontologymodel/` 之下：

| 文件 | 复现、处理与边界 |
|---|---|
| [backend/src/cognitive_platform/abc_provider.py](../../../backend/src/cognitive_platform/abc_provider.py) | `AbcProviders` 末尾字段和 `build_abc_providers` 返回处产生两个冲突块。保留团队第八位 `rebuild_projection`，追加 `c2_facts`，工厂按名称赋值。仓内仅此构造点；外部若曾按第八个位置传专项 facts，应改用关键字。保留 A2/A6 变更回调、专用维护证据和主动重建；未配置维护证据不开放，普通 A4 消费接口不暴露重建。保留 A5 精确生效校验、B2 来源读取与 C2 显式绑定，缺任一必要事实端口仍拒绝 |
| [backend/tests/contract/test_t04_c2_fact_ports.py](../../../backend/tests/contract/test_t04_c2_fact_ports.py) | 新增双入口共存测试：实走隔离 C2 已审核事实取得，断言不调用投影证据、不建立外部连接，普通 A4 无重建方法；旧查询另核两个入口默认关闭 |
| [backend/tests/fixtures/abc_val.py](../../../backend/tests/fixtures/abc_val.py) | 定向首跑 `bootstrap_facts()` 有 13 个 setup 错误。Git LF 种子 25939 字节、SHA-256 前缀 `394a6b35`；现有 Windows CRLF 26498 字节、前缀 `54e2283c`。逐字节证实只有 559 个换行差异。只在离线夹具对全 LF / 全 CRLF 核团队 LF 全摘要，混合换行和内容改变均拒绝；保留原 SQLite 逐行对账。未改种子、团队摘要、真实库 `verified_inputs()` 或签发包 |

**遗留 PoC 限制：** `scripts/poc/abc_val/real_database.py::verified_inputs` 仍比对原字节。本机旧 PoC 的 9 份 DDL 和 `fixture.sql` 原字节也不匹配该脚本常量，不能直接用它恢复旧现场。若需复跑，先核来源、既有 checkpoint 与受控检出字节，另批后使用匹配工件；不重签或放松校验。此问题不影响下列 T04 包离线检查。

## 3. 本次验证证据

Python 3.13.8，模块根 PowerShell，`$env:PYTHONPATH=(Resolve-Path backend/src).Path`；主组及初始化禁用 dotenv，隔离 runner 变量未启用。下表 ABC 测试使用 `./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider`，主组及定向另加 `-rs --tb=short`。各组有重叠，禁止相加。

| 集合与选择器 | 收集 | 通过 | 跳过 | 失败 / 错误 | 退出 |
|---|---:|---:|---:|---:|---:|
| 定向 12 文件，首次 / 修复后 | 241 / 241 | 228 / 241 | 0 | 0 / 13 → 0 / 0 | 1 → 0 |
| [05O §2.2](./T04-05O_ABC优化最终收口与正式工程基线交付执行报告.md) 原 57 文件 + 5 个显式节点，119.75 秒 | 1293 | 1289 | 4 | 0 | 0 |
| `backend/tests/integration/test_be13_mysql.py backend/tests/integration/test_be131_mysql.py` | 25 | 0 | 25 | 0 | 0 |
| `scripts/initialization/supply_chain/validation/test_initialization.py::test_unrelated_ttl_import_without_supply_chain_package`（SC-06） | 1 | 1 | 0 | 0 | 0 |
| `scripts/initialization/supply_chain/validation` | 20 | 20 | 0 | 0 | 0 |
| `ontoexec/tests/test_c2_inproc_spec.py` 单跑（仓库根，禁用 bootstrap） | 4 | 4 | 0 | 0 | 0 |

主组比 05O 的 1290 收集、1286 通过、4 跳过多 3 项：团队宿主的内部资产范围与独立连接两项，加本轮双入口一项。BE-11 跳过 4，BE-13/13-1 另跳过 25，均缺专用隔离 runner，不是通过。保留 Starlette TestClient 的 httpx 弃用警告，不变更依赖。

复现命令（从模块根执行；只提取固定报告的选择器，不执行文档中的脚本）：

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
$env:PYTHON_DOTENV_DISABLED='1'
$env:PYTHONIOENCODING='utf-8'
if ((Test-Path Env:BE11_DB_RUN) -or (Test-Path Env:BE13_DB_RUN) -or (Test-Path Env:BE131_MODE) -or (Test-Path Env:PYTEST_ADDOPTS)) { throw 'Check isolation' }
$python='./.venv/Scripts/python.exe'
$focus=rg --files backend/tests | rg 'test_(int02_abc_provider|opt04_a4_provider|trusted_host|a1_minimum_seed(_trusted|_a4)?|weknora_preprod_host|t04_c2_fact_ports|abc_val_scenario|a4_consumer_bundle|t04_a4_shared_read|preprod_c2)\.py$'
& $python -B -m pytest -q -rs --tb=short -p no:cacheprovider $focus
$report=Get-Content 'docs/07-optimization/06-execution-records/T04-05O*'
$pattern=($report | Where-Object {$_ -like '$tests = rg*'}).Split("'")[1]
$tests=rg --files backend/tests | rg $pattern
$extras=(($report | Where-Object {$_ -like '* $tests scripts*'}) -split ' ') | Where-Object {$_ -match '^scripts/initialization/supply_chain/validation/test_initialization.py::test_\w+$'}
if ($tests.Count -ne 57 -or $extras.Count -ne 5) { throw 'Selector drift' }
& $python -B -m pytest -q -rs --tb=short -p no:cacheprovider $tests $extras
& $python -B -m scripts.poc.int02.verify_abc_provider
& $python -B -m pip check
$entry='scripts.initialization.supply_chain.initialize'
& $python -B -m $entry check
& $python -B -m $entry plan
& $python -B -m $entry check --output scripts/initialization/supply_chain/package
& $python -B -m scripts.initialization.supply_chain.local_02_foundation dry-run
```

- 以上 INT-02、依赖、两个 check、plan、dry-run 均退出 0；INT-02 核精确 SUMMARY、404、C2 限域单跳、空与拒绝。额外用内存 `SEED.read_bytes()` 替身回放全 LF、全 CRLF、首行混合、追加空格，结果依次为接受、接受、拒绝、拒绝。
- 可选对端：仓库根设 `PYTHONPATH=ontoexec`、`DE_SKIP_TEST_BOOTSTRAP=1`、`PYTHON_DOTENV_DISABLED=1`，用模块解释器 `-B -m pytest -q -rs --tb=short -p no:cacheprovider ontoexec/tests/test_c2_inproc_spec.py ontoexec/tests/test_fg_a4_asset_resolver.py`，联合收集因 `app.fg_support` 缺 `jsonschema` 中止（退出 2）；未执行 resolver 完整套件。去掉后一个文件重跑 INPROC，4 项通过。`ontoexec/requirements.txt` 已声明该依赖；请在已备齐依赖的 D/E 环境复跑。不安装、不模拟缺失库、不启动 `bootstrap.ensure()`。
- 另行离线探针：在 `scripts.poc.int02.verify_abc_provider.offline_only()` 下仅替换 D `asset_resolver.httpx.get` 的传输，连接到现有 ABC `TestClient`，保留两端解析与校验。`OfflineScene + offline_host` 的 B1 三层响应均 200、版本一致、`NOT_READY`，隐藏主体 404 → `ASSET_UNAVAILABLE`，均 `no-store`。再使用 `test_a4_consumer_bundle.host` 的 METRIC、RULE 和夹具授权请求 `EXECUTION_CONTEXT`，结果见 §4。两次探针退出 0，仅证明观察到的行为，不代表状态一致或真实网络联调。

## 4. 跨端差异及建议（待签，不修改 D/E/F/G）

| 接缝与实际证据 | 影响、推荐选择与备选 |
|---|---|
| **优先决策：IF-004/005/009，B2 版本与就绪**。两个离线 B2 样本均 200，版本为 `professional_version + activation_revision`。ABC `a4_service.py::_execution` 仅为有证明的 B1 提供执行引用，`a4_bundle.py::_metadata` 输出 `NOT_READY`；`ontoexec/app/asset_resolver.py::context` 读到专业版本，却按 B2 类型映射成 `READY`。Go `backend/platform/internal/platform/connectors/abc/client.go::MapContextItem` 只取 `package_version`，仅 `COMPATIBLE` 映射 READY；`adapters/runtime/task_tool.go` 要求有版本且 READY，`api/chat_b2_metric.go` 另接受 PROFESSIONAL_ONLY | 实测为 ABC/D 投影不一致；Go 为静态分析，可能缺版本或阻断。不能据此断言已越权执行。建议 F/D/ABC 分开签认可见专业版本、受支持处理器、实际授权与证据就绪，Go 兼容专业版本，D 逐项校验，不按类型授权。备选：未签前仅发现/展示或明确拒绝；不伪造 B1 Mapping 兼容证明 |
| IF-001/002/003/008/013：Go `GetContextBundle` 发送单 `AssetID`，要求 primary 非空且存在目标；ABC `a4_consumer.py::BundleRequest` 支持 1～8 根。单项与多根共用 Reader。团队新增 A4 选择、执行前读取和投影恢复 | 先保留单根 v1，联合约定多根归属、去重、局部、条件来源和预算。用 S04 9/13 条件未决及双根 16/18 覆盖回放；不能表达则明确拒绝。覆盖不等于执行就绪 |
| IF-004～007：`abc_provider.py` 支持显式 `metric_source_reader` 和 `fact_providers`，未见等价的 `rule_identities` / `reviewed_results` 常规注入；`weknora_preprod_host.py` 当前构造未传 B2/B3 或 facts。团队 `capabilities_ext.py::m_shortage_qty_real` 支持整数 `target_quantity` 和单库存缺口；`adapters.py` 的 Metric/Rule 仍按注册表工作 | 新的 BASIC_METRIC 和 E 路径不是三集合 FACTS、OTD RESULT 或 v2 通用执行器。先签批准来源、定点字符串/单位/尺度/舍入、有限运算、四态与技术失败、贡献和终页。备选只开放已签支持集，不把未知/不支持改成布尔、默认值或旧计算 |
| IF-006/007/010：`ontoexec/app/adapters_http.py` 访问 `/c2/v1/semantic-query`，`c2_inproc.py` 调用 `c2_query.execute_semantic_query`，均有部分回执字段，不等于新版完整证据。`GraphAdapter` 不是 C1 图读通路的接通证明 | 保留旧受控查询；C2 经 Ontop 取关系事实，C1 按图范围和来源取证。共同签认请求、结构化配置、`call_id`、`scope_ref`、页链、拒绝、幂等与可披露回执。备选保持新路径关闭，禁止自由 SQL、第二套 Mapping 或将共同批次视为原子快照 |
| IF-009/011/012：#424 仅在已配置时启用独立维护连接及资产限域证据。团队共享专业审核、来源、跨域撤权和真实 G2/D3 未验 | G1 实测具名用户与应用交集、实际数据范围、到期、撤权及职责分离；F 保存 Session/Turn，D 保存单能力及 execution_id，E 按注册步骤另验，G2/D3 与 ABC 回执关联。备选仅隔离验证。不得复制个人证明或用维护身份代业务身份 |

没有主动改动团队侧授权、数据结构、公开契约、部署或其他模块。没有运行 Go、前端、真实 D/E/F/G、真实 MySQL/Neo4j/Ontop 读写、撤权或重启测试。05N 场景调用会生成新调用号和受保护回执；本轮无新增写审计或运行指针授权，不回放。真实联调及共享准入 **BLOCKED**，实际 E2E、G2/D3 和 GATE2 **NOT_RUN**。

## 5. 可移植工件、保留风险及差异审计

- [初始化指南](../../../scripts/initialization/supply_chain/README.md)与[当前状态](../../../scripts/initialization/supply_chain/CURRENT_STATE.md)：22 个 package 文件在工作区、索引和 `git cat-file --filters` 字节一致。清单 SHA-256 `3d49ed209c43e513714be3bc9615c130562a9b6390facaf9d68c4d5080826125`；B1 `supply-chain@1.2.0` 包 `00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b`，TTL 成员 `b6eb64dd188ea771f868e604fd70d7a6a18847cceb4ed9b4fd442451a4355952`，1494 三元组。17 项迁移计划、29 表，源 31 表/392 行、事实 11 表/226 行、图 137 节点/227 边是包或既有记录，**不是本轮重数数据库**。
- `local_02_metrics.inputs/reference` 与 `local_02_supply.definitions` 离线重建 15 项，ID 与摘要同一行匹配 05I（1）、05L（2）、05M（12）。`projected-availability`、`alt-equivalent`、`cr03` 为修订 2，其余 12 项为 1。历史 15 生效、18 草案、8 延期不等于仓内 41 个 PENDING 种子自动获批。3 来源、43 资源为候选，6 组 Mapping 待审核；班次 2/2、OTD 1/1、库存 1/1 是 05O 指针记录。没有搬运或重新核发 A1/A6、运行指针、受信连接、DPAPI、授权、数据库或卷。已有环境先查差异，只对缺口另批；全新环境按 README 分角色核准，禁止直接重跑 LOCAL-01。
- [清单 §6](../05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md) 七项继续开放：①受保护存储、ACL 与恢复；②跨域撤权竞争和恢复；③A5 显式图 items；④Neo4j 角色拒写、账号与网络隔离；⑤05F/H/M 临时权限回收及异常根因；⑥运行进程撤销、重启、到期及新绑定；⑦文档与更广图语义。保留 T04-RISK-01/02、O-B03～12 未决部分、全部未签 IF、SC-04 完整 BOM/库存、SC-07 工序依赖/时段供给、SC-05 条件未决。T04-G-01～04 的具名多角色、分授便利化、批量续撤与职责隔离待 G 验证；十角色职责不变。05J、B2.4/B2.5、制度流程及文档联合消费延期，不推迟共享安全门槛。
- 架构 §15.1～15.6 与修订 §0.4 的 ARCH-CR-027～032 一一对应、各登记一次；根与模块索引链接正常。107 份 Markdown 的 1029 个相对路径目标按大小写检查，旧 T04-01 有 10 处、PRE-01 有 1 处历史缺失，与 05O 一致，未改原件；本次未逐个复查历史锚点。90 个 Python AST、21 个 JSON 解析成功。候选未见私有目录、密钥文件、私钥头、典型令牌或带密码连接串；`metadata/local.env.example` 是原有模板，未纳入实际环境文件。仅为限定模式检查。

| 比较口径 | 索引结果 |
|---|---|
| `git diff --cached HEAD`（相对专项，合并暂存） | 268 文件，99 A / 160 M / 9 D，+19334/−7565。9 个删除来自团队自身，团队侧 266 路径中 265 与 tip 一致，仅 Provider 合并两侧 |
| `git diff --cached MERGE_HEAD`（相对团队，拟 PR） | **230 文件，201 A / 29 M / 0 D，+53016/−179**。根正式文档 3，模块 backend 54、docs 95、scripts 78。227 项与 ABC 固定提交字节一致，另 3 项见 §2；D/E/F/G、Go、前端、部署、共享契约均无相对团队差异 |
| 白名单与工作区 | 两侧对比的拟 PR 清单与 05O 原清单逐路径相等；路径序、UTF-8、逐项 NUL 的 SHA-256 为 `752b5803eb97015bacd76501de09c1a2b6ae80dd2c1812eb93b50535b8d36e8c`。`git ls-files -u` 空，`git diff` 无未暂存跟踪变更。未跟踪仅原根 T04-01、模块 06A 任务书、本文。后两份待批准是否纳入，**不在 230 项内**；根旧报告不纳入 |
| 空白检查 | 相对团队 `git diff --cached --check MERGE_HEAD` 退出 2，6 份历史原件 14 处，与 ABC 原增量输出逐字节一致；四份原始 Markdown 及两份签发 SQL 不格式化，排除它们退出 0。相对专项 `--check HEAD` 退出 2，团队原有 27 文件 5750 处，与基点至团队输出一致。人工处理的三文件单查退出 0，无新增空白问题 |

可重核：`git -c core.quotepath=false diff --cached -M --name-status MERGE_HEAD` 查看完整拟 PR 路径；`git diff --cached HEAD -- modules/ontologymodel` 查看带入模块的团队增量及本轮修复。当前索引不是最终提交，不在 `main` 上进行反向合并。

## 6. 综合交付 Issue 草稿（未发布）

团队 tip 的 `.github/` 仅有 workflows，仓内未找到可用 Issue/PR 模板；以下按范围、接入、验证与验收组织。发布前核实远端组织模板并检索同主题，已有则复用。以下正文可整体复制。

### [ABC] T04认知底座升级交付及团队集成联调

**交付范围与状态**

ABC `457fb050ef09e9d317f443d296065a6a92c7b535` + 团队 `main@4567f3695782b569e5f8ae5c42ba383122570522`。本地三方合并候选已解决冲突，尚未提交、推送或部署。集成 SHA、可访问分支、文档与 PR 链接待推送后补齐。交付 A4 精确局部/多根读取及投影维护兼容、B1/A5/C2 门禁、B2 指标与规则、B3 五类知识与依赖、C1 图事实和 C2 受控取得，以及供应链可移植包。不是共享上线通知。

**先看这些仓库入口**（无需通读阶段报告）

- `modules/ontologymodel/docs/00_current_project_baseline_index.md`
- `modules/ontologymodel/docs/07-optimization/T04_ABC优化成果总览与交付导航.md`
- `docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md` 第 15 章；`docs/03-architecture/03_baseline_revision_guide_v0.3.md` §0.4
- `modules/ontologymodel/docs/07-optimization/06-execution-records/T04-05N_两个代表性业务场景端到端设计与验证报告.md`
- `modules/ontologymodel/scripts/initialization/supply_chain/README.md`、`modules/ontologymodel/scripts/initialization/supply_chain/CURRENT_STATE.md`
- `modules/ontologymodel/docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md`（末节与操作单）

**验证分层**

- 05N/05O 原本机：受信 ABC 固定样本与独立客户端，不是真实 F/D；05O 回归 1286 通过、4 跳过，初始化离线 20 通过，另 25 隔离库跳过。
- 06A 合并后：定向 241 通过，主组 1289 通过、4 跳过，初始化离线 20 通过，另 25 隔离库跳过；INPROC 规范化 4 通过。各组不相加。完整 D/E resolver 测试缺 `jsonschema`，待在对端环境重跑。未重新查询真实业务数据。B2 样本实测 ABC `NOT_READY`、D 投影 `READY`，须先协调，不得视为获权。

**分工与最小验收条件**

- [ ] ABC/运维：给出获批集成 SHA、协议版本、受信来源与审核、精确 B1 和 A5 发布、C2 独立激活及读回证据。现有环境只补核准缺口，Git 不携带运行库、授权和私有证明。
- [ ] F/Go/前端：实测 A4 发现、精确版本、单根兼容、多根局部去重与预算、无权隐藏、失效拒绝。明确 `professional_version` 与就绪映射；无法保真不得降级。保存 Session、Turn 与调用关联。
- [ ] B/D/E：先签 RESULT 直读、FACTS 集合完整性、v2 定点量及四态、规则/运算支持集与不支持拒绝。校准 D 的 B2 类型就绪与 F 的执行门槛。D 逐单能力留 D3，E 仅已选服务按注册步骤取证。
- [ ] C/D/G：验证 C1 受控图访问与 C2/Ontop 关系访问两条路径；核双身份交集、实际贡献/图范围、撤权与故障拒绝。共享审核、来源、最小权限、网络隔离及恢复准入通过后，再将调用号、版本、整包回执与 G2/D3 关联。
- [ ] 联合验收 A：P-N / STRATEGIC，2026 年 6 月承诺日 OTD，直读 RESULT **75.00%**，3/4 仅作独立核对；缺贡献或越权不返回结果、不改走明细重算。
- [ ] 联合验收 B：M002 三集合 `120−30+70=160 EA`，样板需求 180、缺口 **20 EA**；独立替代资格样本 SO-001 / BL-02 / ALT-01 / M005，`48×0.5000=24 EA`，核四证及缺证拒绝。**不是同一需求链，不冲销、不执行替代。** 两组独立预期不能替代真实 D/F 结果。
- [ ] 各方在原 IF 台账登记责任人、环境、SHA、请求响应和拒绝证据；实际 E2E、GATE2、共享准入另验。SC-04/07 完整供给、七项持续风险、角色模板和延期专题保持原状态。

## 7. PR 摘要及集中待批

**拟题：** `[ABC] 集成 T04 认知底座与供应链验收基线，保留 A4 投影维护及旧宿主兼容`

**方向：** `codex/t04-abc-integration` → `main`（建议 Draft；关联综合 Issue 的实际编号待补）。

**摘要：** 在团队快照上交付已验收的 ABC 专业能力、正式基线增量和供应链包。合并 A4 维护与 C2 事实端口，新增隔离性验证，修复 Windows 离线种子校验。当前净差异 230 文件（根 3、模块后端 54、文档 95、脚本 78），无团队其他模块净变更。主回归 1289 通过/4 跳过、初始化 20 通过，隔离库另 25 跳过。重点审查 B2 版本与就绪差异、双身份、来源审核和完整证据；不包含真实跨端验收或发布授权。

**请集中决定：**

1. 是否批准当前 230 路径的合并结果，以及是否额外纳入 06A 任务书和本文（若两份均纳入，拟 PR 为 232 路径，重新审查；不含根 T04-01）。仅批准本地提交不自动授权远端操作。
2. 是否另行批准推送集成分支、复用或创建一份 Issue、发布 Draft PR。届时先重新 Fetch 核对目标；主干推进则保留当前双亲，按批准范围增量合并、复测后再发布，不强推。
3. 是否安排 F/D/E/G/ABC 与运维按 §4 签认就绪与授权边界、补齐对端测试环境并批准两场景真实联调。使用明确集成 SHA，先核共享准入，再验证实际消费、拒绝、G2/D3 和 GATE2。重大决定回写原 IF 台账及需要修订的契约；本轮不另建长期台账、不变更正式设计。
