# ABC-VAL A4 EXECUTION_CONTEXT 集成补缺报告

核验日期 2026-11-24。依据 [ABC-VAL-01](ABC-VAL-01_scenario_baseline_and_execution_plan.md)、[ABC-VAL-03](ABC-VAL-03_stage2_execution_report.md)、[ABC-VAL-04](ABC-VAL-04_s2_s3_real_integration_report.md)、[BE-09 任务书](../BE-09_a4_asset_discovery_and_context_backend.md)及 [A4 公开契约](../../../contracts/BE-09_a4_discovery_context_contract.md)。

| 分项 | 状态 | 结论 |
| --- | --- | --- |
| 定位、最小修复、离线行为及契约 | PASSED | 移除每轮执行引用里嵌套的第二条派生读取路径。返回前复核、双身份、兼容证明、证据授权及 2 秒预算均保留。 |
| 本轮真实 MySQL / 既有 BE-08 证据验证 | NOT_RUN | 等待本轮限定授权。旧回执不能提供修复后的真实耗时。 |
| EXECUTION_CONTEXT 最终状态 | PARTIAL | 新装配在离线全链通过，包括可重复的耗时模型。已停的旧 C2 部署无法按现有规则作为当前可用绑定，真实正例待核验。 |
| 最小验证 API 调用准入 | PARTIAL | 内部调用签名、授权裁剪和失败形态已经通过离线验证。真实环境下的当前执行证据引用以及时延预算仍待确认。 |

## 1. 根因与耗时证据

ABC-VAL-04 第三次真实回执定位到 EXECUTION_CONTEXT 返回前再次调用 B1 专业复核时，A4 观察钟已经超过 2 秒。第五次运行确认 SUMMARY 和 STANDARD 成功，EXECUTION_CONTEXT 仍报告 UNAVAILABLE。旧回执尚无真实各段时钟或 MySQL 连接计时。 [第三次真实回执的调用栈](../../../.tmp/abc-val-real-dba-03/result.json) · [第五次真实回执](../../../.tmp/abc-val-real-dba-05/result.json)

本轮用同一离线场景实际调用 A4、A123/A6、A5、B1、C1、C2 和 BE-08 服务。旧装配的每次 A4 执行引用读取先调用 BE-08 全量依赖协调，随后配置读取又进入 C2 的完整依赖核验。同一个正式 Mapping 在 BE-08 和 C2 各取一次派生输入。每次派生反复读取 B1 包及 C1 来源、资源和结构。A4 为防止漂移和撤权要做两轮观察，放大了该重复。旧真实仓储每开启一次仓储事务都会走连接工厂，C1 物理结构证明另有事实库连接，BE-08 证据还会发起独立连接。重复派生和连接准备的放大关系由调用计数和注入延迟实验复现。旧实测中每次真实连接准备、SQL 和上游调用各自耗时仍需授权后测量。 [BE-08 原依赖观察](../../../backend/src/cognitive_platform/be08_integration.py) · [C2 公开状态入口](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py) · [实际 C1 结构证明装配](../../../scripts/poc/abc_val/real_run.py)

| 首次离线 A4 调用分段 | 旧装配调用次数 / 含子调用毫秒 | 新装配调用次数 / 含子调用毫秒 |
| --- | ---: | ---: |
| A4 资产和状态摘要 | 2 / 0.313 | 2 / 0.294 |
| A4 B1 专业信息 | 2 / 12.219 | 2 / 13.072 |
| A4 执行引用 | 2 / 53.242 | 2 / 29.996 |
| C2 当前状态 | 2 / 33.811 | 2 / 29.524 |
| A5 派生输入 | 4 / 33.240 | 2 / 13.297 |
| A5 正式修订 | 8 / 0.327 | 4 / 0.125 |
| B1 包 / A6 当前状态 | 18 / 45.655，8 / 0.337 | 14 / 31.858，6 / 0.188 |
| C1 来源 / 资源 | 50 / 1.189，54 / 1.274 | 26 / 0.448，30 / 0.540 |
| BE-08 证据授权与确切读回 | 2 / 0.189 | 2 / 0.232 |
| 仓储事务、事实证明、证据的潜在连接打开次数 | 162 + 24 + 2 = 188 | 96 + 12 + 2 = 110 |

各层耗时含被调用方法，行间不能相加。潜在连接计数按 ABC-VAL-04 的实际工厂行为映射；在本轮内存运行中没有 TCP、MySQL 或 JDBC 连接。无延迟时，旧装配首次 **65.85 ms**、四次重复 **51.55–71.67 ms**；新装配首次 **43.43 ms**、四次重复 **40.78–43.05 ms**。两组各 5 次均返回 COMPATIBLE 和同一请求预期的证据 ID。首次指各新建离线夹具中的第一次 A4 请求。真实 MySQL/JDBC 冷启动仍为 NOT_RUN。

将每个连接准备位置注入固定 **14 ms** 的离线模型。旧装配首次 **2785.47 ms**，三次 **2785.47–2906.79 ms**，全部 UNAVAILABLE。首次触发预算后少了部分尾部复核，实际模拟准备执行 182 次、累计 2643.87 ms。新装配首次 **1787.91 ms**，三次 **1787.91–1903.66 ms**，全部 COMPATIBLE 且取得正确证据，首次模拟准备 110 次、累计 1608.42 ms。A4 的同步检查只能在每次同步调用前后判断预算，因此旧装配的异常返回可以晚于 2 秒。延迟值是验证模型参数，不能用作真实本机数据库延迟。

## 2. 最小修复及文件

A4 每轮仍通过同一个 ExecutionReferences Port 调用。新适配先用配置绑定的 C2 公开 `get_runtime_status` 读取当前有效状态，由 C2 重做 A6/B1、A5 正式修订、C1 结构与可用性及 Runtime 配置绑定检查。BE-08 只投影这一轮 C2 已核验结果，再匹配 A4 本轮观察到的资产、B1 锚点及摘要、A6 生效修订和审核修订/证明。对同一次投影调用既有 `EvidenceReader.read`。其范围授权和精确快照比较沿用原实现，只有成功证据被投影为 ID。A4 在返回前再次独立获取当前快照、兼容证明、证据权限，以及原有 A123/A6/B1 观察。证据缺失、状态失败或权限撤销时只裁剪证据 ID。当前依赖不一致或不可用时返回 NOT_READY。必要读取超预算按既有契约报告 UNAVAILABLE。

| 文件 | 修改 |
| --- | --- |
| [be08_c2.py](../../../backend/src/cognitive_platform/be08_c2.py) | 增加面向 A4 的确切快照投影，从当前 C2 状态匹配完整 A6 版本与固定查询。 |
| [be08_a4.py](../../../backend/src/cognitive_platform/be08_a4.py) | 实现 A4 已有的执行引用只读 Port，复用 BE-08 已授权的证据 Reader。实验场景的证据 ID 来自受信装配。 |
| [real_run.py](../../../scripts/poc/abc_val/real_run.py)、[abc_val.py](../../../backend/tests/fixtures/abc_val.py) | 将真实场景和离线夹具的 A4 接到同一个窄 Port。 |
| [专项契约测试](../../../backend/tests/contract/test_abc_val_a4_context.py)、[离线计时入口](../../../scripts/poc/abc_val/a4_profile.py) | 覆盖精确版本、不同主体、缺失/失败/漂移证据、过程中撤权/正式漂移、缺运行绑定、无写入、2 秒观察限。计时工具比较旧装配与修复装配。 |

BE-08 自身执行的前后核验和证据权威保持原样。A4 观察预算、公开契约、C2 激活规则及 D/G 源码保留。本次无跨请求缓存。

## 3. 运行与回归

在仓库根目录使用现有 Python，设置以下环境然后运行。`$base` 应指向每次独立的临时目录。

```powershell
$env:PYTHONPATH=(Resolve-Path ./backend/src).Path
$env:PYTHON_DOTENV_DISABLED='1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTEST_ADDOPTS=''
$env:PYTEST_PLUGINS=''
$base=".tmp/abc-val-a4-tests-$([guid]::NewGuid().ToString('N'))"

& ./.venv/Scripts/python.exe -B -m scripts.poc.abc_val.a4_profile --repeats 5
& ./.venv/Scripts/python.exe -B -m scripts.poc.abc_val.a4_profile --repeats 3 --connect-ms 14
& ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp $base backend/tests/contract/test_abc_val_a4_context.py backend/tests/contract/test_abc_val_scenario.py backend/tests/contract/test_be09_a4_contract.py backend/tests/unit/test_be09_a4_service.py backend/tests/contract/test_be08_integration_contract.py backend/tests/unit/test_be08_integration.py backend/tests/contract/test_be10_c2_contract.py
$base=".tmp/abc-val-a4-full-$([guid]::NewGuid().ToString('N'))"
& ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp $base backend/tests/unit backend/tests/contract
```

| 验证 | 实际退出码与结果 |
| --- | --- |
| 无延迟分段计时 | 0，改前改后各 5 次合格 |
| 14 ms 延迟模型 | 0，旧装配 3 次复现 UNAVAILABLE，新装配 3 次均通过 |
| 新契约、ABC-VAL、A4、BE-08 和 C2 受影响回归 | 0，176 passed in 29.84s。现有 Starlette/httpx 弃用警告 1 条。 |
| 全量 unit/contract | 0，474 passed in 38.84s，现有警告 1 条。 |

## 4. 真实核验门禁与最小恢复申请

申请在项目负责人前次确认的非生产 MySQL `127.0.0.1:3306`（UUID `f81673cb-c2d0-11f1-a7b7-2ceafc278d1d`）对现存 `ecp_abcval_meta`、`ecp_abcval_facts` 做 A4 专项读取。精确目标为资产 `317df48ae9394df19c63688e075ada5e`、Mapping `abc-val-replay-e061711db5` 正式 r1、C2 r1 digest `7b13096292148c3dd51a0a65f59cf37963bd5d95e91389f1abf3c6d551c673d6`，BE-08 证据 `b6850e5dc04b46d3969494217bab4f91`。使用已有 VIP、KEY 和专项兼容/审核证明装配。 [最终脱敏回执](../../../.tmp/abc-val-real-dba-05/result.json)

- **最小账号。** 请 DBA 仅临时恢复 `abcval_readback@127.0.0.1`，通过本机遮蔽渠道提供会话凭据。若旧临时凭据不可用，批准 DBA 只为此账号轮换临时凭据并解锁。实际权限先用 `CURRENT_USER()` 和 `SHOW GRANTS` 核对。维持既有 SELECT 授予。调用只读取 A123 资产和责任、A6 当前事件、B1 包/审核/技术模型、A5 正式修订和确切快照、C1 来源与资源、C2 指针与配置、BE-08 单条证据，以及三张事实表的结构和只读可用性探测。业务读取经各自公开 Service 和 BE-08 Reader。结束由 DBA 再锁定此账号并核对。其余专用账号继续锁定。
- **Ontop 判断。** A4 取引用既不执行 SPARQL 也不重跑 COUNT，但其 C2 现行公开状态读取须核验当前已激活配置的真实部署绑定。ABC-VAL-04 的部署用已启动的进程身份生成 `instance_ref`；此目标对应回环 18720 的 PID 44020，回执确认已经停止。仅恢复 MySQL 足以诊断连接、读取持久状态和验证缺绑定降级。现存证据仍可按确切历史快照走授权 Reader。要取得当前 COMPATIBLE 正例，必须有受信且匹配的当前部署绑定。仅启动一个新进程不能沿用旧进程的绑定。本申请仅涵盖 MySQL 只读核验，Ontop 保持停止。
- **获批后观察。** 先核对实例身份、账号有效权限及确切指针。使用只读连接工厂，记录每个连接准备、事务调用和 A4 摘要/专业/执行段的耗时与次数，分别记录首次和连续至少五次 A4 调用、VIP/KEY 权限裁剪及返回前复核。若绑定仍不可用，将当前执行引用实测记为 NOT_READY 或对应预算错误，并单独记录 BE-08 既有证据的授权读回。此路径不生成新证据。
- **负责人决策。** 若需要在本任务签收真实 COMPATIBLE，请指定一个仍有可信当前绑定、包含可复核证据的已批准场景，或单独确认怎样按现有 C2 规则恢复/重新验证部署。若后者需要新候选或显式激活，须另批相应状态写入和证据关联，超出本次 A4 只读范围。接口与性能结论在真实正例获得后再签收。

本轮停在授权门禁。正式前端、验证 API 和 HTML 调试页留待另行任务。
