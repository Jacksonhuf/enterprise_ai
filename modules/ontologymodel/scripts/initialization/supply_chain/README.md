# T04 ABC 供应链标准初始化

**#486 跨机 P0**　先读[跨机输入包与隔离验证](P2-PORTABLE.md)和[交付状态](../../../docs/07-optimization/workbench-v0.14/P2-486-target.md)。基础演练使用一次性空库。完整模式提供四项扩展和应用配置输入，目标机仍需独立审核发布。

**演示选版**　使用 [package_v2](package_v2/manifest.json) 的 2.0.0、B1 1.3.0。[本机发布记录](../../../docs/07-optimization/workbench-v0.14/supply-chain-P2-release.md) · [F/G 业务用例与期望结果 HTML](../../../docs/07-optimization/workbench-v0.14/supply-chain-P2-business-cases.html)。

在模块根目录按下文设置 Python 路径，运行 `python -B -m scripts.initialization.supply_chain.v2 preview` 看预检，将末尾参数换成 `check` 逐文件复核，`prepare` 仅写新目录或核对相同工件。foundation 为中间步骤。新包 SQL 只供经批准的空目标使用。以下 1.0.0 的 initialize、LOCAL 命令及既有审批不可用于 P2。

## 历史 1.0.0 工程说明 · 不用于当前演示写入

旧 package 与 B1 1.2.0 保留为生成器输入、原图校核和历史回归依据。以下状态均为当时记录。

LOCAL-01 的实际进度见 [当前运行状态](CURRENT_STATE.md)。 [变更记录](CHANGELOG.md) 记录新版结构与消费者影响，[一次性审批单](validation/LOCAL-01_APPROVAL.md) 提供认证预检、白名单和恢复步骤。

## 05O 接手指南 · 先选环境

从[模块入口](../../../docs/00_current_project_baseline_index.md)进入[交付导航](../../../docs/07-optimization/T04_ABC优化成果总览与交付导航.md)。下方历次记录按当时阶段保留。当前固定范围与摘要以 [CURRENT_STATE](CURRENT_STATE.md)、[05N 证据](../../../docs/07-optimization/06-execution-records/T04-05N_两个代表性业务场景端到端设计与验证报告.md)和[收口报告](../../../docs/07-optimization/06-execution-records/T04-05O_ABC优化最终收口与正式工程基线交付执行报告.md)为准。05G/H 对初始候选的数量、版本和未绑定断言已被 05I/M 取代，不能对现库逐章重放历史步骤。

### 环境清单

| 对象 | 已有本机证据 | 移交前检查 |
|---|---|---|
| Windows 与 Python | 模块根 PowerShell，Python 3.13.8，模块 .venv | [模块依赖](../../../requirements.txt)与[环境样例](../../../.env.example)。另备受保护凭据，不将宿主设置放入 Git。先运行 `./.venv/Scripts/python.exe -B -m pip check` |
| MySQL | 05O 只读核实 8.4.11，回环 3306。源 ontology_demo_database、持有事实 cognitive_platform_data、管理 cognitive_platform_metadata | [逻辑模板](metadata/local.env.example)。备份、迁移、装载、独立核对、各管理域及 Ontop 分授。应用不使用管理员。C2 常态有槽锁和失效所需最小列权限，临时派生权限不得常驻 |
| Neo4j | 05N manufacturing-neo4j，Community 5.26.32，Bolt 7687，7474 为原本机 Browser | 核实例、database、批次、约束与网络。Community 本机切片仍缺共享只读证明。不得为测试启动、替换实例 |
| JVM 与 Ontop | 05O Java 17.0.20.1，05N Ontop 5.5.0，原 Windows 工具目录 `C:/ontop` | [定位与启动依赖](../../poc/be10/isolated_run.py)和[发行包、JDBC、监听与工件校验](local_02_ontop.py)。三槽分别动态监听回环，不复制私有 URL。各用独立只读域 facts_ro、facts_result_ro、facts_stock_ro |
| 授权 | 原 Windows 用户 + Application，日常授权最迟北京时间 2027-01-11 15:53:44.696，撤销优先 | 保护原 .venv 内 DPAPI、ACL、回执和撤销状态。禁止复制、清空、用 Git 迁移或延长证明。换机需重新申请身份、审批和来源。旧授权不包含正式写入或共享调用 |

### 已有环境 · 不初始化

1. 对照当前状态，确认工作树和目标实例、原登录用户、无并行写者。核授权、撤销、进程及监听归属。先执行以下预检。status 会用实际连接核验授权、域权限、B1、A5 上游及班次样本，inspect 走恢复模块的只读指针路径。若期限、目标或签名错误即停止，勿重签或覆盖。
2. 检查[管理库结构预检](local_02_foundation.py)、[既有数据复核](validation/local_verify.py)所需身份和指纹。精确资产与版本对照[当前状态](CURRENT_STATE.md)。核各槽部署记录、配置摘要、会话、PID 和既有回执。班次指针 2/2，结果和库存各 1/1。原日常授权本身不足以读取所有知识或来源。
3. 以下命令从模块根串行运行，失败立即停止。前两项为本机预检。后两组只在 05K/L/M 读授权仍有效时执行，预期 8 条必要引用、五类知识与 S04 的 PENDING。若仅交接代码，可跳到新环境离线核验。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
$env:PYTHONIOENCODING='utf-8'
function Test-ApprovedLocalRead([string]$entry,[string]$mode) {
    ./.venv/Scripts/python.exe -B -m "scripts.initialization.supply_chain.local_02_$entry" $mode --confirm-local-development
    if ($LASTEXITCODE -ne 0) { throw "$entry $mode failed" }
}
Test-ApprovedLocalRead daily status
Test-ApprovedLocalRead runtime inspect
Test-ApprovedLocalRead context verify
foreach ($domain in 'knowledge','supply') {
    foreach ($mode in 'inspect','effective','verify') { Test-ApprovedLocalRead $domain $mode }
}
```

4. **运行核验另行选择**。下节 05N 示例先定义 Invoke-LocalAcceptance，再按需要逐条调用。不要把下节整块作为只读预检。C2 状态核验或业务查询可能锁槽、因失效变更状态或清空指针，实际运行可新增回执。仅在获批的有效环境选择。历史回执不能替代实时授权。

| 参数，调用方式见下节 | 目的与副作用 |
|---|---|
| `result readback <已有 result 调用号>`、`collections receipts`、`evidence receipts` | 新进程核结果、整包页链与图证据关联。readback 含重复调用拒绝验证，须先确认已有回执。仍依赖有效部署与授权 |
| `stock status_check`、`result deployed` | 分槽核运行配置与绑定。遇部署失配立即查原工件及监听，不自行接管 |
| `runtime verify`、`graph verify` | 班次 LIST/COUNT 与图正反向和拒绝，实际查询并留证 |
| `acceptance A` | SC-01 和相关 SC-05/08。含独立对账与一次新 RESULT，按新号读回。勿再执行 query_result 来验证同次调用 |
| `acceptance B` | SC-02/03/05，含 collections 和 evidence 的新查询及持久回执。两笔输入各自核算。单项 verify 会再产生调用 |
| `specialties verify` | 需 N-02 既有证明，SC-04/07 只读独立对账。预期缺 20/0/0 EA、净 7 小时。不能替代正式供给 |
| SC-06、SC-08 | [回归命令与跳过条件](../../../docs/07-optimization/06-execution-records/T04-05N_ABC整体测试与跨模块端到端联调执行报告.md)。只用隔离负例模拟失联、撤销等，勿中断正在运行的槽 |

任何失败先查授权、当前指针、工件、SHOW GRANTS、CURRENT_ROLE() 与历史回执。未知提交结果先独立读回。班次恢复仅适用 [local_02_recovery](local_02_recovery.py)。OTD 与库存不得套用班次恢复或重新执行一次性激活，须各自核验发布、原会话和变更方案并重新获批。系统重启和真实满期恢复尚未实测。

### 全新隔离环境 · 分阶段准入

**先离线**。核对模块 [requirements](../../../requirements.txt)，只在已备环境运行。与后文“复现离线工件”不同，prepare 使用全新目录，避免覆盖已签包。Git 检出后先执行字节校验，切勿以重建 manifest 消除漂移。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
$env:PYTHONIOENCODING='utf-8'
$entry='scripts.initialization.supply_chain.initialize'
$package='scripts/initialization/supply_chain/package'
foreach ($mode in 'check','plan') {
    ./.venv/Scripts/python.exe -B -m $entry $mode
    if ($LASTEXITCODE -ne 0) { throw $mode }
}
./.venv/Scripts/python.exe -B -m $entry check --output $package
if ($LASTEXITCODE -ne 0) { throw 'Package drift' }
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_foundation dry-run
if ($LASTEXITCODE -ne 0) { throw 'Scope drift' }
# 可选，仅向全新临时目录写离线副本，不连接实例
$preview=Join-Path ([IO.Path]::GetTempPath()) ('t04-preview-'+[guid]::NewGuid().ToString('N'))
./.venv/Scripts/python.exe -B -m $entry prepare --output $preview
if ($LASTEXITCODE -ne 0) { throw 'Prepare failed' }
./.venv/Scripts/python.exe -B -m $entry check --output $preview
if ($LASTEXITCODE -ne 0) { throw 'Preview drift' }
```

check 和 plan 在内存校验、列出顺序及候选，dry-run 检查原范围，prepare 只写离线工件。预期规模见[发布清单](package/manifest.json)，local=NOT_RUN 是编译时标识。任何偏差先查换行、输入、依赖和版本，不覆盖现有包。

**再审目标准入**。以下为获批后的顺序和现有命令参数，禁止批量重放。原 [LOCAL_HANDOFF](validation/LOCAL_HANDOFF.md)、[一次性审批](validation/LOCAL-01_APPROVAL.md)与[范围](validation/LOCAL-01_SCOPE.json)用于对照。local_apply 绑定旧目标、既有备份与摘要，local_02 系列也有原实例指纹和既有版本限制。新实例不匹配应停止并重新评审装配、白名单与签发，严禁修改校验绕过。当前没有跨机器一键初始化入口。

1. 由 DBA/图管理员确认新目标、身份、表与图范围、维护窗口、备份及可恢复性。审阅 [MySQL 预检](validation/LOCAL-01_mysql_preflight.sql)、[图预检](validation/LOCAL-01_neo4j_preflight.cypher)。非空或异主对象先列差异，禁止直接装载。
2. 单独审批管理库 DDL。空库按 [01](package/metadata/01-create-target.sql)、[17 项计划](package/metadata/plan.json)、[02](package/metadata/02-reused-migrations.sql) 顺序显式执行。已迁移项按版本查重。预期 29 表。用 `local_02_foundation verify-management --mysql-user <只读账号> --confirm-current-user <批准的账号与主机>` 复核，参数遵循该入口帮助。DDL 隐式提交，异常先保存已完成对象和恢复点。
3. 仅新空目标按[源与事实包](package/business_data)的 00 建库、01/03 建结构、02/04 分库事务装载。检查 31 表 392 行、11 表 226 行及[同源覆盖](package/business_data/coverage.json)。再按下文图计划处理约束和单事务投影，核 137 节点、227 边。失败回滚对应事务，按实际进度决定恢复，禁止强制续跑。使用末尾 local_verify 参数化只读命令核实。
4. 确认独立域账号、受信用户和应用、实例和来源审批。参数全称为 `./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_<模块> <参数> --confirm-local-development`。先用各入口 `--help` 核对。accounts 另需 `--instance-uuid <获批实例>`。dev 的 verify、structure 核查在先，apply 仅登记缺失 B1/C1。activation 的 preflight、enroll、apply、verify 涉及专业审核与 A6，不替代 Windows 逐次确认。
5. C1 查重及结构就绪 → mapping preflight → 缺项时 apply --phase account、apply --phase register → approve → apply --phase publish → verify。C2 由 runtime 的 prepare、serve、validate、activate 分步实施，verify 验回执。serve 需要单独获批进程和相应监督机制。按专用身份、正式 Mapping 代、槽和摘要分别验收，任何漂移停止。
6. 参考[阶段任务与报告](../../../docs/07-optimization/T04_ABC优化成果总览与交付导航.md)按真实闭包推进。daily issue、graph enroll/register/publish 先确定授权与图来源。metrics 候选和规则按引用次序，result 独立审核 OTD 并核资源、映射、部署、来源，context 另授读取。knowledge 与 supply 只对批准缺项登记，按专业审核、A1 责任绑定及 A6 生效顺序再授权 A4。stock、collections、evidence 分别确认资源、两类映射、库存独立槽、完整贡献和四证。specialties 的 enroll 仅用于另批只读账号及范围。技术名均指各自脚本的子命令，详细阶段按原报告，未授权不得执行写入或启停。
7. 用独立连接逐项核临时权限和实际角色，按本页已有环境流程分层验收，保存部署版本、拒绝、回执及未验说明。新环境须重新获得来源与专业证明，不能复用旧用户 DPAPI。未获批的知识保持原状态。

## 05N 第三阶段复验

先核[状态](CURRENT_STATE.md)和[授权与退出条件](../../../docs/07-optimization/06-execution-records/T04-05N_ABC整体测试与跨模块端到端联调执行报告.md)。在模块根目录使用原登记 Windows 用户、原应用和有效授权串行执行。只运行已获权的检查和查询。A、B 生成新受保护回执。下面 readback 固定为[本次历史号](../../../docs/07-optimization/06-execution-records/T04-05N_两个代表性业务场景端到端设计与验证报告.md)，复验新回执时换为 A 刚输出的 result 调用号。勿重复 enroll、签发、审核、部署或激活。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
function Invoke-LocalAcceptance([string]$entry, [string]$mode, [string]$callId) {
    $extra = @()
    if ($callId) { $extra = @('--call-id', $callId) }
    ./.venv/Scripts/python.exe -B -u -m "scripts.initialization.supply_chain.local_02_$entry" $mode --confirm-local-development @extra
    if ($LASTEXITCODE -ne 0) { throw "05N $entry $mode failed" }
}
Invoke-LocalAcceptance stock status_check
Invoke-LocalAcceptance runtime verify
Invoke-LocalAcceptance graph verify
Invoke-LocalAcceptance acceptance A
Invoke-LocalAcceptance result readback result.0fbecdc5daf347d69e87f85c905dcf5a
Invoke-LocalAcceptance acceptance B
Invoke-LocalAcceptance evidence receipts
Invoke-LocalAcceptance specialties verify
```

SC-04/07 仅由最后一项按 N-02 做来源对账，不可当 C2 回退。库存非班次配置沿用 `05i-<配置摘要>-activation.revoked` 作为统一配置撤销控制，匹配的 `05i-<配置摘要>-stop` 阻断该实例，另有全局 `05e-activation.revoked`。stock-activate 的证明拒绝与 A6 activate 独立。旧进程不能只靠改名后的证明标记停机。任何标记、授权或部署异常均应停用对应查询并交所有者核查进程、监听、指针与回执，禁止删标记重试。实际撤销和恢复另批。

## 05M 本机复验

在模块根目录用原具名 Windows 开发会话串行运行。限既有开发授权及本人已确认的精确来源，截止北京时间 2027-01-11 15:53:44.696 或更早撤销。先看[当前状态](CURRENT_STATE.md)和[05M 报告](../../../docs/07-optimization/06-execution-records/T04-05M_ABC综合知识依赖与真实业务事实供给闭环执行报告.md)。

```powershell
$env:PYTHONPATH = (Resolve-Path backend/src).Path
foreach ($mode in 'inspect','effective','verify') {
    ./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_supply $mode --confirm-local-development
    if ($LASTEXITCODE -ne 0) { throw "05M $mode failed" }
}
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_stock status_check --confirm-local-development
if ($LASTEXITCODE -ne 0) { throw "Check stock binding" }
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_collections receipts --confirm-local-development
if ($LASTEXITCODE -ne 0) { throw "Check fact receipts" }
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_evidence receipts --confirm-local-development
if ($LASTEXITCODE -ne 0) { throw "Check graph and stock receipts" }
```

- 05G/H 的仅候选目录断言现已过时。用 supply inspect 查重、核对旧摘要和当前修订，不重放登记。05L 的缺项描述是当时状态。
- 如确需新受控调用，将 collections 或 evidence 的 receipts 换成 verify。前者分别取 M002 和 M005，后者复用 M005 计划并查图。每次新增调用与受保护回执，不替换历史。没有来源签发则拒绝，禁止以直连验收代替查询。SC-02 的 180 仅为样板输入。
- 本机保护目录内 05m-〈授权 ID〉-〈阶段〉.dpapi 的同名 .revoked 标记用于阻断该证明，保留原件。scope、context、stock-read、stock-source、evidence-source 分别控制初始范围、上下文、贡献读取、库存来源和图来源。正式撤销、变更、续签或重新部署另批。不得把 C2 的 stock-activate 和 A6 的 activate 混用。已启动库存宿主的退出应另核原 05F 总撤销及相应配置的运行撤销标记和实进程；勿以单份来源撤销推定进程停机。
- 保持三个槽独立。会话离线、证明丢失、批次或结构漂移、权限回收异常先停，核查实际授权、角色、部署绑定、正式指针和历史回执。禁止重放 prepare、serve、activate、issue 作为日常复验，班次恢复不能用于库存。旧读程序回退前隔离有 calculation 的版本。沿用下文 T04-RISK-01/02 及原安全门槛。

## 05L 本机知识复验（只读）

在模块目录、原 Windows 用户与已批准应用会话下运行。先检查原 05F 授权、DPAPI 和 ACL，截止北京时间 2027-01-11 15:53:44.696，过期、撤销或会话不符即停止。不要重放登记或激活。先查两项目录和授权，再核专业证明、A1/A6，最后在独立进程核精确 A4 读取和双主体拒绝。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
foreach ($mode in 'inspect','effective','verify') {
    ./.venv/Scripts/python.exe -B -u -m scripts.initialization.supply_chain.local_02_knowledge $mode --confirm-local-development
    if ($LASTEXITCODE -ne 0) { throw "05L $mode failed" }
}
```

预期常态 B3 和 A6 均只有 USAGE 与对应单表 SELECT，无额外角色。supply-risk、follow-up 均为修订 1，Discover 另含 B1。单根默认仅含各自 B1 必要语义。明确请求可选关系后联合 4 内容 3 关系，执行 UNKNOWN。SC-05 局部尚缺正式依赖，勿代以候选。完整清单见[当前状态](CURRENT_STATE.md)和[05L 报告](../../../docs/07-optimization/06-execution-records/T04-05L_B3五类专业知识与U-KG执行报告.md)。

撤权时由原授权人按原 05F 机制撤销上游，或在受保护的 `.venv/t04-05a-r1/` 中为对应的 `05l-<原授权ID>-context.dpapi` 建同名 `.revoked` 标记（替换扩展名，保留原证明）。撤销审核使用 review 阶段标记，会影响两项共用的审核批次。以新进程验证拒绝。不得删除历史、移除标记续用或手改 A6。异常退出先独立检查授权、版本和事件再处理。恢复旧程序前隔离保护扩展 B3 JSON 和既有 v2 历史，禁止降格重写。

## T04-05K 获权上下文只读复验

在模块根目录用原 Windows 用户执行。inspect 复核已批准范围及目录，verify 另读正式单根、多根和 05H 的候选静态契约，并在本进程分别移除两方引用权限验证拒绝。不会再次申请、触发业务结果请求或写入管理库。

```powershell
$env:PYTHONPATH = (Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_context inspect --confirm-local-development
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_context verify --confirm-local-development
```

预期两项 EFFECTIVE、9 个节点与 8 个必要引用。局部结构有界，执行就绪未知。原授权最晚至北京时间 2027-01-11 15:53:44.696。获准撤销时在原受保护目录给对应 `05k-read-<本期授权ID>.dpapi` 建立同名替换扩展名的 `.revoked` 标记。保留原件、ACL 及历史。未授权或过期时停止，勿重放 approve。详见[05K 报告](../../../docs/07-optimization/06-execution-records/T04-05K_A4统一上下文Reader与知识消费契约执行报告.md)。

## T04-05I 本机 OTD 单路径复验

使用原登记用户及可检查本机监听 PID 的 Windows 会话，在模块根目录逐条执行。只在授权、指针、当前绑定及部署均有效时查询。每次 query_result 创建新调用和独立受保护回执。下面 readback 使用验收时的实际调用号，也可替换为新 request 行中的调用号。该步骤复验持久回执，并验证同调用号拒绝重复读取。

```powershell
$env:PYTHONPATH = (Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_daily status --confirm-local-development
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_result source --confirm-local-development
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_result negatives --confirm-local-development
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_result query_result --confirm-local-development
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_result readback --call-id result.7ca6eda127b140928963d674eae72484 --confirm-local-development
```

只允许 `candidate-otd` 的固定 RESULT，预期一次结果读取、一份持久回执、三次检查、零明细及零重算。C1 元数据和就绪探测单计。正式查询通过 C2 槽事务及独立 Ontop。历史 05G 草案不参与执行。勿把 review、prepare_reads、register、publish、prepare、serve、validate、activate、issue 当成复验命令。仅在重新获批的对应阶段操作。

原用户受保护目录 `.venv/t04-05a-r1/` 中 `05i-definition.revoked`、`05i-source.revoked`、`05i-query.revoked` 分别用于撤销本期定义、来源或结果访问，`05i-read.revoked` 与 `05i-activate.revoked` 分别关闭资源访问与激活授权。仅获授权时建立标记，保留历史。撤销不会追写 A6 或删除指针。旧日常授权也可独立撤销。异常或过期先查 grants、审核、A1/A6、A5 和 C2 指针、监听及回执。新结果槽离线后须另批恢复，勿运行原班次恢复命令替换它。详见[05I 报告](../../../docs/07-optimization/06-execution-records/T04-05I_B2共用专业审核与OTD真实结果直读闭环执行报告.md)。

## T04-05H B2.3 只读复验

在模块目录以原登记用户先检查 05F 日常授权。05H 补充范围与当期授权同时到期，可在受保护目录建立 `05h-read.revoked` 单独撤销。保留原记录。当前仅需以下命令。

```powershell
$env:PYTHONPATH = (Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_metrics rules-verify --confirm-local-development
```

预期六项修订 1，仅 otd 存在 05I 的精确 A1 绑定，三条规则静态通过且缺任一主体均拒绝。05G 的 verify 和 audit 仍分别核验未获证来源及独立事实。任何新增 ID、版本或绑定变化须复核预期。首次 `rules-inspect` 经 Windows 确认绑定专用读取范围，`rules-register` 在缺项时需要另批精确摘要和临时权限，已完成，勿作日常操作。异常先查实际 grants 和已提交版本，确认两表只读后再复查，勿盲重试或延长授权。[05H 证据与限制](../../../docs/07-optimization/06-execution-records/T04-05H_B2.3业务规则通用能力执行报告.md)

## T04-05G B2.2 候选复验

在模块目录以登记用户执行。先按下节检查日常授权和当前状态。补充读取范围随本期授权截止，独立撤销可在受保护目录建立 `05g-read.revoked`。原受保护记录须保留。日常复验只使用以下命令。

```powershell
$env:PYTHONPATH = (Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_metrics inspect --confirm-local-development
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_metrics verify --confirm-local-development
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_metrics audit --confirm-local-development
```

inspect 核实批准范围内的定义和 A1 存量。verify 检查两项修订 1 的原始未绑定草案，预期两项都拒绝以草案规划。otd 的有效版本与正式来源须用 05I 单独核验。单独撤销来源时按对应加密记录同名建立 `.revoked` 标记。audit 仅从限定事实和 ERP 初始化行独立对账，不接入 B2 执行。变更审批、存量或版本后须重评当前预期。enroll、register 和 propose 已完成，不作为例行步骤。原批准不提供持续写权限，不重用历史写入决定。[05G 证据和后续门槛](../../../docs/07-optimization/06-execution-records/T04-05G_B2.2正式指标来源与真实获取规划执行报告.md)

## T04-05F 日常复验与恢复

在模块根目录使用已登记的 Windows 用户。需要能核实本机监听 PID 的会话，图验证另需访问指定 Docker 容器。以下命令逐条执行，任何失败先查原因。status 和 inspect 是只读预检。核对当前指针、授权及无其他写者后执行 verify。C2 受控查询会锁定运行槽，依赖失效时可能记录失效并清空指针。两条验证路径都保留本机回执。

```powershell
$env:PYTHONPATH = (Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_daily status --confirm-local-development
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_runtime inspect --confirm-local-development
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_runtime verify --confirm-local-development
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_graph verify --confirm-local-development
```

- 班次当前应为 C2 修订 2、最后修订 2，监听 BOUND。LIST 和 COUNT 分别核对 5 和 2，9 项拒绝。图验证独立于 Ontop，复核 17 张来源表及 C1、A5、B1/A6，SC-03 仅限 BL-02 和 ALT-01/02 的一跳关系，11 项拒绝。社区版只提供固定查询与读模式保护。
- 下述模式均沿用以上命令的模块前缀及 `--confirm-local-development`。本期授权截至北京时间 2027-01-11 15:53:44.696，依赖提前失效则拒绝。随时用 `local_02_daily revoke` 撤销本期，监督器随后停止自己的实例。到期或撤销后用 `local_02_daily issue` 经本人确认另签 30 天，图读用 `local_02_graph enroll` 单独确认。保留全部旧记录和撤销标记。日常授权不含正式审批、激活、图写或临时数据库写权。
- 仅需停止时先确认无使用者，核验专用进程和监听归属，在受保护的 `.venv/t04-05a-r1/` 建立空文件 `05f-r2-stop`。撤销当前激活批准用 `05f-r2-activation.revoked`，单独撤销图读用 `05f-graph.revoked`，撤销图专业批准用 `05f-graph-approval.revoked`。全局或专业撤销须重新核定，不删除标记解锁。后续修订使用对应修订号。停机不直接改正式指针。
- 仅当受控停机或离线且现有指针、历史、依赖和工件已核实，才在独立批准下执行 `local_02_recovery recover`。程序核对旧绑定、准备下一修订、启动专用进程、验证并再次确认切换，随后重新 inspect 和 verify。监听 OFFLINE_OR_STOPPING 时不要执行查询。状态不明、审批失效或工件漂移时保全现场，查指针、临时权限和回执，禁止盲重试或接管旧端点。不日常执行首次部署步骤或图 register、publish。

[05F 执行报告](../../../docs/07-optimization/06-execution-records/T04-05F_C1通用图资源访问与本机开发运行授权续期执行报告.md) · [05E 首次部署记录](../../../docs/07-optimization/06-execution-records/T04-05E_C1资源就绪与C2-Ontop真实语义访问执行报告.md)

### T04-RISK-01 · OPEN · 受保护工件

重建或删除 `.venv`、清理目录、切换 Windows 用户或机器前，先核对 `.venv/t04-05a-r1/` 的属主与 ACL、Git 忽略、分域凭据、R2/AP-03/AP-04 证明、撤销标记、工件及审计。以原用户执行下面的 R2、AP-03 只读复验和上面的 `inspect`，保全原用户可用的加密工件。R2、AP-03 证明分别截至北京时间 2027-12-12 14:18:35、14:42:10，均可提前撤销。短期写入窗口独立，不能据此续权。DPAPI CurrentUser 密文不保证跨用户或跨机器恢复。失败时停止并重新获批绑定，禁止复制明文、伪造或展期。本轮未迁移。最迟重建或团队联调前验证独立受保护存储、引用连续性、期限、撤销和回退，再决定切换。团队需接入认可的历史授权源。

### T04-RISK-02 · OPEN · 最终依赖核验与提交

仅本机串行操作，先确认无其他写者，检查受保护锁及数据库会话，复核精确版本、审批和授权，执行自身槽锁和指针 CAS，提交后独立读回。提交结果不清时先查指针、历史、审批和回执。异常退出时先核对 C2 的有效 grants，仅回收确认残留的配置 INSERT 和槽 last_revision 更新权，再决定恢复。保留日常锁槽及失效处理权限。A5 和 C2 各自的提交均不能冻结上游，禁止 last-good 越过撤销。共享并发前须完成统一清单列明的一致性审查及竞争验证。

## 班次 Mapping 本机只读复验

从模块根目录，在原登记的 Windows 用户及有效开发会话下读取已发布修订、正式指针、独立批准和 B1/A6、C1 依赖。此命令使用 A5 三表只读权限，验证单方缺权在仓储前被拒绝，读取 A5 派生输入并复核五个班次事实键。默认模式 `preflight` 可用于查询登记与发布状态。

```powershell
$env:PYTHONPATH = (Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_mapping verify --confirm-local-development
```

A5 连接和 AP-03 专业批准使用独立的本机 DPAPI 文件，随 R2 受保护目录保留。遇到额外目录 ID、授权异常或摘要变化时，先核实实际范围及历史快照。 [T04-05D 执行报告](../../../docs/07-optimization/06-execution-records/T04-05D_A5最小Mapping正式登记与本机发布执行报告.md)

## 本机审核与生效只读复验

在已登记的 Windows 用户会话和有效开发窗口内，从模块根目录运行以下命令。该入口核验受保护的本机审核证明、B1 历史、A6 当前事件、有效版本及 A4 标准上下文。普通宿主默认不启用本机适配。

```powershell
$env:PYTHONPATH = (Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_activation verify --confirm-local-development
```

受保护的授权与审核回执位于本机 Git 忽略目录 `.venv/t04-05a-r1/`，须随原 Windows 用户配置保留。删除或重建虚拟环境前应妥善保全该用户的受保护配置。证明失效时先核对原审核及授权来源，避免重放审核。 [R2 执行记录](../../../docs/07-optimization/06-execution-records/T04-05C-R2_B1专业审核与A6本机生效执行报告.md)

## 复现离线工件

在 `C:\enterprise-cognitive-platform\modules\ontologymodel` 使用已有模块 venv（核验版本 Python 3.13.8）。所需依赖已固定在模块 `requirements.txt`，主要是 RDFLib、FastAPI/Pydantic 和 pytest。初始化工程没有新增运行依赖。

```powershell
$env:PYTHONPATH = (Resolve-Path backend/src).Path
$env:PYTHONIOENCODING = 'utf-8'
$entry = 'scripts.initialization.supply_chain.initialize'
$package = 'scripts/initialization/supply_chain/package'
./.venv/Scripts/python.exe -B -m $entry check
./.venv/Scripts/python.exe -B -m $entry plan
./.venv/Scripts/python.exe -B -m $entry prepare --output $package
./.venv/Scripts/python.exe -B -m $entry check --output $package
./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider scripts/initialization/supply_chain/validation
```

`package/` 是本轮生成的候选交付包。`prepare` 先完成全部离线校验，再将工件写入同一父目录的临时目录并移动到目标路径。重复写入相同包返回 `UNCHANGED`。目标内容不一致时报错并保留原目录。重新生成可以选择同一父目录下新路径，复核版本及摘要后提审。

T04-05A 默认执行离线 dry-run，核对 LOCAL-01 清单、B1 精确版本和最小 C1 候选范围。获准本机账号可在交互终端显式运行 `verify-management`。使用真实 MySQL 账号与预期的 `CURRENT_USER()` 值替换下列变量，密码仅在本机隐藏提示中输入。

```powershell
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_foundation
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.local_02_foundation verify-management --mysql-user $mysqlInspector --confirm-current-user $expectedMysqlAccount
```

结构核验限定 LOCAL-01 的本机实例与管理库，结果与专业服务读回及授权状态分别记录。 [T04-05A 执行记录](../../../docs/07-optimization/06-execution-records/T04-05A_ABC统一任务收口与管理库基础接入执行报告.md)

| 可复核工件 | 内容 |
| --- | --- |
| [工程清单](manifest.json) 与 [已生成的发布清单](package/manifest.json) | 逻辑版本、输入来源、B1 包/成员摘要、数据范围、逐文件 SHA-256 及验收状态。 |
| [数据字典](business_data/schema.py)、[源/事实 SQL](package/business_data)、[来源和覆盖清单](package/business_data/coverage.json) | 31 个源表、11 个事实表，共用表从同一结构与同一 seed 生成，载明键、列、类型、注释、计数和摘要。 |
| [模型候选](package/ontology/B1_supply_chain_ontology_v1.2.0.ttl) 与 [兼容差异](ontology/REVIEW.md) | V1.1 增量；既有 IRI 保留，正式审核与生效另行处理。 |
| [图实例、装载计划](package/graph_data) | 选择性源数据投影，137 节点/227 条关系；固定 IRI、关系方向、来源表键、批次及参数化写入计划。 |
| [管理库工件](package/metadata) 与 [管理库方案](metadata/PLAN.md) | 新库显式 DDL、17 个既有迁移、管理资产、实际引用槽位与服务调用顺序。应用使用既有 `MYSQL_DATABASE`。 |
| [映射清单](package/mappings/catalog.json) | 三组关系映射及三组图映射候选，列出用途、关键物理字段/标签/边、语义 IRI 和版本。C2 正式配置由 A5 有效 Mapping 派生。 |
| [知识种子](package/knowledge/seeds.json) 与 [创建次序](package/knowledge/order.json) | B2/B3 十类共 41 个候选，依赖按版本解析。B2.4/2.5 保存为离线专业内容。 |
| [场景输入](scenarios/scenarios.json) 与 [独立预期](scenarios/oracle.json) | SC-01–08 的输入、正负预期与授权边界。在业务计算前固定期望，并以清单摘要双检。 |

## 存储与口径

| 主体 | 原始表与键 | 运行事实与图分配 |
| --- | --- | --- |
| 客户、合同、订单、承诺 | `customers.customer_id`、`customer_contracts.contract_version_id`、`customer_orders.order_id`、`atp_commitments.commitment_id` | MySQL 订单和承诺；客户等级以订单最小维度携带。客户/合同版本的适用关系在图。候选 OTD 直读表 `metric_results` 只含经同口径校核的固定切片。 |
| 物料、采购、现场库存 | `items.item_id`，成品与组件角色沿同键；工厂与库位、`inventory.inventory_id`、`inventory_inbound.inbound_id`、`purchase_orders.po_id` | MySQL 交易数量/状态/时间；图存物料、工厂库位及必要身份。图金额和定点数用可精确转换的十进制文本，日期用 ISO 日期文本，待 C1 确认转换与边界。 |
| 产品结构与供应约束 | `bom_headers.bom_id`、`bom_items.bom_line_id`、`bom_alternatives.alternative_id`、`item_suppliers.qualification_id`、`quality_certifications.cert_id` | Neo4j 保留版本头、行、适用替代、供货资格和认证；版本头→行→组件可追溯共用叶子。替代比例每个替代单位覆盖多少原料单位。 |
| 工单、工艺、产能 | 工单 `prod_order_id`，实际工序 `operation_id`，模板 `routing_operation_id`，工作中心 `wc_id` | MySQL 工单/实际工序/日历/班次/维护，图以路线、模板、依赖、资源、换型承载结构。实际工序依赖暂留源清单，运行扩展须有 D 用途。 |

同名共有表的列、主/唯一键、物理 FK 和数据在两份 SQL 内一致。共同表对仅存在于源或图的目标保留**逻辑外键**，以完整源数据离线验证；管理库不承担这些业务事实。基于 PRE-01 的源/事实输入重建设计保留原 25 个表名和本任务所需字段，新增统一物料、合同、认证、工厂、库位和直读结果定义。对历史演示特有字段，如判断解释 JSON、旧成本和用于样板补丁的字段，没有承诺现行 consumer 的 Schema 兼容。LOCAL 如与旧部署共享真实目标，先比对字段白名单和消费者，使用经批准的增量方案。

库存观察时点为 `2026-06-01T00:00:00Z`，需求日 `2026-06-10` 包含当天有效 ETA；数量单位 EA；预留样本为其他需求。生效窗口均左闭右开。BOM 每级按 `父需求 × 用量 × (1 + 损耗率)`，多路径对同物料汇总。OTD 先选承诺版本、同版取最大承诺 ID，再按承诺期 [起,止) 筛选；仅已交付计分。OTD 的独立结果源有自己的期后观察点。证据清单和候选键在本轮未签发真实 G 许可。

## LOCAL 操作入口及恢复

LIVE 项目凭据只从本机批准的凭据入口注入。MySQL 的 `MYSQL_HOST/PORT/DATABASE/USER/PASSWORD` 由受信宿主读，配置样例见 [local.env.example](metadata/local.env.example)。分别使用源端结构/事实只读、平台事实运行只读、域服务、显式迁移及数据初始化专用角色。Neo4j 单独批准图读/写账号和 database。照 [LOCAL 人工与审批清单](validation/LOCAL_HANDOFF.md) 操作。

后续书面批准后的顺序是先验证实例、库存在性与获准范围，再应用管理库计划，随后准备源/事实和图，并按正式服务清单登记资产和配置。`business_data/00-create-empty-schemas.sql` 只供确证目标尚不存在且获准的场合使用，用户的本机两个业务 schema 已存在，应走另行批准的结构审查和装载方案。源、事实 DDL 与 seed 各为独立工件，seed 在每个库独立事务中执行。用客户端默认的遇错停止行为，避免强制续跑。MySQL DDL 隐式提交，失败先保存已执行对象清单并按已批准快照恢复或修订专用补丁。检查同版本键/内容/结构摘要完全匹配时直接复用，防止重复插入。下游只在两个范围均校验后开始。

图在批准的库并发锁定单次装载。先验证已批准隔离范围与唯一键约束，再执行 [图参数计划](package/graph_data/neo4j-parameters.json) 的约束步骤，然后由调用方在一个图数据事务中使用 `stage_graph`。每批必须返回预期匹配数，失败整体回滚。节点与边按稳定 IRI MERGE，已有对象的投影摘要必须一致。真实 Neo4j 约束、事务和读回均待 LOCAL。

需要重新初始化时，另行批准实例、图库、表/演示对象白名单及备份/还原步骤，先冻结写入者并审核对端引用，再处理该白名单。禁止把现有历史测试库作为恢复、迁移或清理目标。当前入口为离线生成、核对和计划，管理生效、持久回执及真实 A4/C1/C2/D/F 验收见 LOCAL 门禁。

实际装载后，在本机终端使用专用只读账号验收。以下 PowerShell 命令从模块根运行，账号、UUID 摘要和图数据库名使用批准后的本机实际值。密码仅输入到本机隐藏提示。

```powershell
$env:PYTHONPATH = (Resolve-Path backend/src).Path
./.venv/Scripts/python.exe -B -m scripts.initialization.supply_chain.validation.local_verify --mysql-user $mysqlReadUser --mysql-target-fingerprint $mysqlFingerprint --neo4j-user $neoReadUser --neo4j-database $neoProjectDatabase
```

此入口先校验离线包及实际 MySQL 结构，再回读新数据。成功时返回两个事实库与管理库的实际计数，并核对 Neo4j 的节点、关系、属性和 MySQL 同源数据。若结构与批准包有差异，脚本停止在结构检查，不读取旧业务行。
