# ABC-VAL-06 最小后端验证工作台报告

执行日期 2026-11-24。沿用 [场景基线](ABC-VAL-01_scenario_baseline_and_execution_plan.md)、[第二阶段范围](ABC-VAL-03_stage2_execution_report.md)、[真实 S2/S3 回执](ABC-VAL-04_s2_s3_real_integration_report.md) 和 [A4 补缺](ABC-VAL-05_a4_execution_context_fix_report.md)。

## 验收状态

| 内容 | 状态 | 证据 |
| --- | --- | --- |
| 三个 JSON API、单页和受管启停 | PASSED（本地实现及测试） | 由既有 FastAPI 应用挂载。离线契约用真实 A/B/C Application Service 和离线仓储。另有实际回环 TCP 待机 HTTP 冒烟及前端脚本交互测试。 |
| 实际 MySQL + Ontop 本次恢复 | BLOCKED | 无凭据预检确认 MySQL 8.4.11 握手、Ontop 5.5.0、Temurin 17.0.20.1、Connector/J 26.10.0 及端口可用。尚无本次通过本机遮蔽输入完成的认证回执。 |
| 本次真实 HTTP 查询及证据 | NOT_RUN | 需本次受管服务首次真实部署。S2/S3 证据保留为历史。 |
| A4 EXECUTION_CONTEXT 真实 2 秒预算 | PARTIAL | 离线保有精确指针、证据、权限、撤销和漂移覆盖。本次真实证据引用、首次和连续五次时延等候启动回执。 |

## 实现及文件

| 文件 | 实现 |
| --- | --- |
| [main.py](../../../backend/src/cognitive_platform/main.py)、[abc_val_rest.py](../../../backend/src/cognitive_platform/abc_val_rest.py) | 挂载状态、查询、证据三条 JSON API 以及同源 HTML。默认应用无装配时返回 NOT_READY。 |
| [abc_val_workbench.py](../../../backend/src/cognitive_platform/abc_val_workbench.py) | 从真实应用入口读取正式选择与当前绑定，并执行实际 C2 单跳确认可用性。chain 用订单 IRI 关联两次单跳结果。COUNT 使用 BE-08，随后按确切快照授权读回。A4 结果含本次观察耗时。 |
| [abc_val_workbench.html](../../../backend/src/cognitive_platform/abc_val_workbench.html) | 单文件原生 HTML/CSS/JS，展示场景、查询及证据，提示空结果、拒绝和不可用。 |
| [demo.py](../../../scripts/poc/abc_val/demo.py) | 固定本机 URL、临时凭据和进程所有权、独立试运行、自动 HTTP 冒烟、状态和安全停止。存量角色权限沿用。工作台连接工厂对专用角色及 schema 按需复用有界连接池，读取仍通过原服务和每次事务。 |
| [real_run.py](../../../scripts/poc/abc_val/real_run.py)、[real_ontop.py](../../../scripts/poc/abc_val/real_ontop.py)、[scenario.py](../../../scripts/poc/abc_val/scenario.py) | 复用既有 A/B/C 真实装配。工作台启动时要求已有 B1/A123/A6/C1，仅按新运行 ID 正式发布独立 Mapping。坏例部署可停止单个受管进程。 |
| [测试装配](../../../backend/tests/fixtures/abc_val.py)、[工作台契约测试](../../../backend/tests/contract/test_abc_val_workbench.py)、[接口契约](../../../contracts/ABC-VAL-06_workbench_contract.md) | 固定身份、协议、保密、权限和回归覆盖。 |

固定 HTTP 地址为 `http://127.0.0.1:18730/abc-val`，Ontop 使用核验的私有回环端口 18720–18723。操作员通过浏览器原生 HTTP Basic，网页下拉框从已批准的 VIP/KEY 用例中选择。后端为各用例构造独立 User、Application 和 G1 范围。证据所有者按实际执行主体建立，GET 在投影 A4 之前和返回之前分别核对 BE-08 证据与依赖。状态中的持久指针与 READY 分开，READY 要求当前绑定验证和一次实际 C2 单跳成功。默认补充现场角色、SQL 和配置的公开编号，界面隐藏凭据、连接串、内部异常或范围明细。

## 测试记录

在仓库根目录设置 `PYTHONPATH=<仓库>/backend/src`、`PYTHON_DOTENV_DISABLED=1`、`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`，让 pytest 选择 unit/contract 范围。`$base` 取各次独立目录。

```powershell
$base=".tmp/abc-val-demo-tests-$([guid]::NewGuid().ToString('N'))"
& ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp $base backend/tests/contract/test_abc_val_workbench.py --tb=short
$base=".tmp/abc-val-demo-final-$([guid]::NewGuid().ToString('N'))"
& ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp $base backend/tests/unit backend/tests/contract
```

- 首轮 HTTP 专项退出 1（4 passed、5 failed）。离线夹具没有公开 BE-02 装配，且新适配调用了离线与真实夹具签名顺序不同的便捷方法。工作台改用 C2 公开 `execute_semantic_query`，直接建立受控 `QueryRequest`，夹具显式提供 BE-02 访问装配。首次修复回归退出 0（9 passed）；后补了存量指针下实际查询探测失败和证据读取时发生配置漂移的回归。
- 完整 unit/contract 退出 0，485 passed in 34.67s。现有 Starlette/httpx 弃用警告 1 条。此次包含 11 个工作台专项用例。
- 实际 TCP 待机 HTTP 冒烟用 `python -B -` 启动 Uvicorn 回环临时端口。实测未认证页面 401、已认证页面 200、状态 NOT_READY、查询 503，随后协作停止。退出 0。待机验证与真实查询验收独立。
- 受管启停冒烟用 `python -B -` 在独立测试状态目录启动实际工作进程。固定回环 18730、受权页面 200、状态 NOT_READY、两次 up 保持同一运行 ID、down 协作终止并留下 STOPPED。退出 0，过程中无 MySQL 或 Ontop 连接。
- 用本机 `node --check` 检查 HTML 内联脚本，退出 0。用 `node -` 的最小 DOM 和 fetch 测试展示隔离，核对状态、同源 POST 路径/请求、正常行、空集、漂移及证据拒绝，退出 0。Node 不参与部署或构建。
- 无凭据 MySQL 握手、组件版本及端口预检退出 0。`demo status` 报 NOT_RUNNING，未发现本次正在运行的 FastAPI/Ontop 或新增解锁角色。
- 实际真实启动尝试使用本机交互进程，发起后会话未保留。非交互输入保护实测退出 2，原因为 MASKED_LOCAL_CONSOLE_REQUIRED。当前需完成本机遮蔽输入，已有非生产证明、UUID 和权限将在写入之前由执行器重新验证。

## 本机启动、验收、停止

```powershell
Set-Location C:\enterprise-cognitive-platform
$env:PYTHONPATH=(Resolve-Path .\backend\src).Path
$env:PYTHON_DOTENV_DISABLED='1'
.\.venv\Scripts\python.exe -B -m scripts.poc.abc_val.demo up
```

1. 在本机终端设定至少 16 字符的专用操作员口令。真实模式随后要求本机 DBA 遮蔽输入，将新生成的专用角色凭据经子进程管道注入。DBA 连接留在监督进程，不进入 FastAPI，也不写入文件、HTML 或普通日志。
2. 保持监督窗口。在浏览器打开 `http://127.0.0.1:18730/abc-val`，用户名 `operator`，使用刚设定的本机操作员口令。若只需查看故障页面，可运行 `demo up --standby`，该模式不连接 MySQL。
3. 点击刷新状态，确认当前 Ontop 查询可用。选 VIP 和 KEY 分别点击组合业务链，验证只得到 SO1001、SO1002，各关联 FG_A100。分别执行订单 COUNT，检查实际值、C2 配置、范围引用、证据 ID 及 A4 状态和耗时。用另一主体读原证据应拒绝。
4. 同一环境下运行 `.\.venv\Scripts\python.exe -B -m scripts.poc.abc_val.demo status` 查看监督和脱敏冒烟回执。交互式命令可用操作员口令当场检查真实 API。运行 `.\.venv\Scripts\python.exe -B -m scripts.poc.abc_val.demo down` 请求协作停止，再查状态确认退出并复锁。操作仅影响该运行的进程和账号。

## 持久保留与运行边界

默认从 ABC-VAL-04 的已完成回执预检。如本机保留了更新的符合条件回执，可向 `demo up` 加 `--checkpoint .tmp/<运行目录>/result.json`。

运行目录、受管状态和脱敏回执在 `.tmp/abc-val-demo/`。Windows 文件租约保障单运行，固定端口预检先于账号恢复。使用既有两个 schema、真实种子、B1、A1/A6 和 C1。每次新的可信启动重新发布独立 Demo Mapping，C2 重新验证工件、真实私有监听和 SQL 范围，经一次性可信确认显式激活。旧持久指针及证据保留。HTTP 查询与证据索引绑定当前运行；服务重启后应在新的当前配置下生成用来演示的证据。启动、停止与恢复不重建 schema、不重播迁移、不影响历史账号。

切换和停止异常时保留状态以对账。监督租约释放但仍有未核验进程或账号状态时返回 RECONCILIATION_REQUIRED，并保留进程和账号记录给管理员确认。新角色只有 `abcval_a5`、`abcval_c2`、`abcval_be08`、`abcval_readback` 和 `abcval_ontop` 纳入恢复清单。正常关闭复锁本运行恢复的角色。Ontop 保持回环且限三张合成事实表，浏览器仅通过受保护的 FastAPI 工作台调用公开服务。正式 F/D/G 实现另行验收。本次交付保留在仓库，待负责人完成浏览器验收。
